"""Tests for /admin/waha/* (QR login, session lifecycle, and recent chat sync)."""

import uuid

import httpx
import pytest
from sqlmodel import select

from app.core.config import settings
from app.models import Conversation, Message
from app.services import waha_gateway
from app.services.admin_service import create_admin_access_token


@pytest.fixture
def admin_headers() -> dict:
    token = create_admin_access_token(uuid.uuid4(), "admin@test.local", "super_admin")
    return {"Authorization": f"Bearer {token}"}


class _FakeResponse:
    def __init__(self, status_code: int, body: dict):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


class _FakeAsyncClient:
    def __init__(self, handler, recorded: list):
        self._handler = handler
        self._recorded = recorded

    def __call__(self, **kwargs):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def request(self, method, url, params=None, headers=None):
        self._recorded.append(
            {"method": method, "url": url, "params": params, "headers": headers}
        )
        return self._handler(method, url, params, headers)


def _stub_gateway(monkeypatch, handler) -> list:
    recorded: list = []
    monkeypatch.setattr(
        waha_gateway.httpx, "AsyncClient", _FakeAsyncClient(handler, recorded)
    )
    return recorded


async def test_waha_routes_require_admin_jwt(client):
    assert (await client.get("/admin/waha/status")).status_code == 401
    assert (await client.post("/admin/waha/session/start")).status_code == 401
    assert (await client.get("/admin/waha/qr")).status_code == 401
    assert (await client.post("/admin/waha/chats/sync")).status_code == 401


async def test_waha_status_when_unconfigured(client, admin_headers):
    response = await client.get("/admin/waha/status", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["reachable"] is False
    assert body["status"] == "UNCONFIGURED"


async def test_waha_session_and_qr_flow_uses_no_api_key_when_unset(
    client, admin_headers, monkeypatch
):
    monkeypatch.setattr(
        settings, "channel_whatsapp_waha_send_url", "http://waha-gw:8003/send"
    )
    monkeypatch.setattr(settings, "internal_api_key", None)

    def handler(method, url, params, headers):
        if url.endswith("/waha/status"):
            return _FakeResponse(
                200,
                {"session": "default", "status": "SCAN_QR_CODE", "exists": True, "me": None},
            )
        if url.endswith("/waha/session/start"):
            return _FakeResponse(
                200,
                {"session": "default", "status": "SCAN_QR_CODE", "exists": True, "me": None},
            )
        if url.endswith("/waha/qr"):
            return _FakeResponse(
                200,
                {
                    "session": "default",
                    "qr_data_uri": "data:image/png;base64,QUJD",
                    "mimetype": "image/png",
                },
            )
        raise AssertionError(f"Unexpected gateway call: {method} {url}")

    recorded = _stub_gateway(monkeypatch, handler)

    status_resp = await client.get("/admin/waha/status", headers=admin_headers)
    start_resp = await client.post("/admin/waha/session/start", headers=admin_headers)
    qr_resp = await client.get("/admin/waha/qr", headers=admin_headers)

    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "SCAN_QR_CODE"
    assert start_resp.status_code == 200
    assert qr_resp.status_code == 200
    assert qr_resp.json()["qr_data_uri"] == "data:image/png;base64,QUJD"
    # No X-Internal-API-Key header sent when internal_api_key is unset
    assert all(call["headers"] == {} for call in recorded)


async def test_waha_status_reports_unreachable_when_gateway_down(
    client, admin_headers, monkeypatch
):
    monkeypatch.setattr(
        settings, "channel_whatsapp_waha_send_url", "http://waha-gw:8003/send"
    )

    def handler(method, url, params, headers):
        raise httpx.ConnectError("refused")

    _stub_gateway(monkeypatch, handler)

    response = await client.get("/admin/waha/status", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True
    assert body["reachable"] is False
    assert body["status"] == "UNREACHABLE"


async def test_sync_chats_imports_at_least_10_chats_idempotently_without_pending_turns(
    client, session, admin_headers, monkeypatch
):
    monkeypatch.setattr(
        settings, "channel_whatsapp_waha_send_url", "http://waha-gw:8003/send"
    )
    monkeypatch.setattr(settings, "internal_api_key", "static-key")

    sample_chats = [
        {
            "external_id": f"51999000{i:03d}@c.us",
            "wa_id": f"51999000{i:03d}",
            "display_name": f"Customer {i}",
            "metadata": {"waha_chat_id": f"51999000{i:03d}@c.us"},
            "messages": [
                {
                    "wamid": f"wamid_{i}_1",
                    "direction": "in",
                    "type": "text",
                    "text": f"Hello from {i}",
                    "created_at": f"2026-11-27T10:{i:02d}:00+00:00",
                    "raw": {"wamid": f"wamid_{i}_1"},
                },
                {
                    "wamid": f"wamid_{i}_2",
                    "direction": "out",
                    "type": "text",
                    "text": f"Reply to {i}",
                    "created_at": f"2026-11-27T10:{i:02d}:30+00:00",
                    "raw": {"wamid": f"wamid_{i}_2"},
                },
            ],
        }
        for i in range(12)
    ]

    def handler(method, url, params, headers):
        assert url == "http://waha-gw:8003/waha/chats"
        assert headers == {"X-Internal-API-Key": "static-key"}
        return _FakeResponse(200, {"chats": sample_chats, "total": len(sample_chats)})

    _stub_gateway(monkeypatch, handler)

    first = await client.post("/admin/waha/chats/sync", headers=admin_headers)
    assert first.status_code == 200
    body = first.json()
    assert body["fetched_chats"] == 12
    assert body["synced_messages"] == 24
    assert len(body["chats"]) == 12

    # Historical messages are marked processed and never arm debounce
    convs = (await session.exec(select(Conversation))).all()
    assert len(convs) == 12
    assert all(c.debounce_due_at is None for c in convs)
    msgs = (await session.exec(select(Message))).all()
    assert len(msgs) == 24
    assert all(m.processed_at is not None for m in msgs)

    # Contacts are visible in /admin/contacts?channel=whatsapp-waha
    contacts_resp = await client.get(
        "/admin/contacts", params={"channel": "whatsapp-waha"}, headers=admin_headers
    )
    assert contacts_resp.status_code == 200
    assert contacts_resp.json()["total"] == 12

    # Second sync is completely idempotent
    second = await client.post("/admin/waha/chats/sync", headers=admin_headers)
    assert second.status_code == 200
    assert second.json()["fetched_chats"] == 12
    assert second.json()["synced_messages"] == 0
