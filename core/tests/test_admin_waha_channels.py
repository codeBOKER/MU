"""Managed multi-account WhatsApp API and webhook tests."""

import hashlib
import hmac
import json
import uuid

import pytest
from sqlmodel import select

from app.core.config import settings
from app.models import WahaChannel, WahaRuntime
from app.services import waha_channels
from app.services.waha_api import WahaApi, WahaApiError
from app.services.waha_manager import WahaRuntimeConnection, WahaRuntimeError
from app.services.admin_service import create_admin_access_token


@pytest.fixture
def admin_headers() -> dict:
    token = create_admin_access_token(uuid.uuid4(), "admin@test.local", "super_admin")
    return {"Authorization": f"Bearer {token}"}


class FakeWahaApi:
    sessions: dict[str, dict] = {}
    created: list[str] = []
    started: list[str] = []
    restarted: list[str] = []
    disconnected: list[str] = []
    deleted: list[str] = []
    qr_calls: list[str] = []
    updated: list[tuple[str, str]] = []

    def __init__(self, connection):
        self.connection = connection

    async def close(self):
        return None

    async def get_status(self, session_id):
        if session_id not in self.sessions:
            raise WahaApiError("WAHA_SESSION_NOT_FOUND", 404, "session missing")
        return {"name": session_id, **self.sessions[session_id]}

    async def create_session(self, session_id, webhook_url, webhook_secret):
        self.created.append(session_id)
        self.sessions[session_id] = {
            "status": "SCAN_QR_CODE",
            "me": None,
            "config": {
                "webhooks": [WahaApi.webhook_config(webhook_url, webhook_secret)]
            },
        }
        return {"name": session_id, **self.sessions[session_id]}

    async def update_session_config(
        self, session_id, webhook_url, webhook_secret, current_config=None
    ):
        self.updated.append((session_id, webhook_url))
        config = dict(current_config or {})
        config["webhooks"] = [WahaApi.webhook_config(webhook_url, webhook_secret)]
        self.sessions[session_id]["config"] = config
        return {"name": session_id, **self.sessions[session_id]}

    async def start_session(self, session_id):
        self.started.append(session_id)
        self.sessions[session_id] = {"status": "SCAN_QR_CODE", "me": None}
        return {"name": session_id, **self.sessions[session_id]}

    async def restart_session(self, session_id):
        self.restarted.append(session_id)
        self.sessions[session_id] = {"status": "SCAN_QR_CODE", "me": None}
        return {"name": session_id, **self.sessions[session_id]}

    async def disconnect_session(self, session_id):
        self.disconnected.append(session_id)
        self.sessions[session_id] = {"status": "STOPPED", "me": None}
        return {"name": session_id, **self.sessions[session_id]}

    async def stop_session(self, session_id):
        self.sessions[session_id] = {"status": "STOPPED", "me": None}
        return {"name": session_id, **self.sessions[session_id]}

    async def delete_session(self, session_id):
        self.deleted.append(session_id)
        self.sessions.pop(session_id, None)

    async def get_qr(self, session_id):
        self.qr_calls.append(session_id)
        return {
            "session": session_id,
            "mimetype": "image/png",
            "qr_data_uri": "data:image/png;base64,QUJD",
        }


@pytest.fixture(autouse=True)
def setup_fake_waha(monkeypatch):
    FakeWahaApi.sessions.clear()
    FakeWahaApi.created.clear()
    FakeWahaApi.started.clear()
    FakeWahaApi.restarted.clear()
    FakeWahaApi.disconnected.clear()
    FakeWahaApi.deleted.clear()
    FakeWahaApi.qr_calls.clear()
    FakeWahaApi.updated.clear()
    connection = WahaRuntimeConnection(
        "http://waha-private:3000", "private-api-key", "private-webhook-secret"
    )

    async def ready(_session):
        return connection

    monkeypatch.setattr(waha_channels, "ensure_runtime", ready)
    monkeypatch.setattr(waha_channels, "WahaApi", FakeWahaApi)
    monkeypatch.setattr(settings, "waha_webhook_url", "http://core:8090/webhooks/waha")


def payload(request_id=None, **overrides):
    return {
        "display_name": "Main store",
        "request_id": str(request_id or uuid.uuid4()),
        **overrides,
    }


async def test_create_multiple_accounts_and_duplicate_request_is_idempotent(
    client, session, admin_headers
):
    first_id = uuid.uuid4()
    first = await client.post(
        "/admin/waha/channels", json=payload(first_id), headers=admin_headers
    )
    duplicate = await client.post(
        "/admin/waha/channels", json=payload(first_id), headers=admin_headers
    )
    second = await client.post(
        "/admin/waha/channels",
        json=payload(uuid.uuid4(), display_name="Backup store"),
        headers=admin_headers,
    )

    assert first.status_code == duplicate.status_code == second.status_code == 201
    assert first.json()["id"] == duplicate.json()["id"]
    assert first.json()["session_id"] == duplicate.json()["session_id"]
    assert first.json()["session_id"] != second.json()["session_id"]
    assert len(FakeWahaApi.created) == 2
    assert len((await session.exec(select(WahaChannel))).all()) == 2
    assert "api_key" not in first.json()


async def test_managed_account_endpoints_require_admin_jwt(client):
    assert (await client.get("/admin/waha/channels")).status_code == 401
    assert (await client.post("/admin/waha/channels", json=payload())).status_code == 401


async def test_private_runtime_credentials_require_configured_internal_key(client):
    response = await client.get("/internal/waha/runtime")

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "INTERNAL_API_KEY_REQUIRED"


async def test_docker_unavailable_is_returned_and_recorded_for_admin(
    client, session, admin_headers, monkeypatch
):
    async def unavailable(_session):
        raise WahaRuntimeError(
            "DOCKER_UNAVAILABLE", 503, "Docker Engine is unavailable."
        )

    monkeypatch.setattr(waha_channels, "ensure_runtime", unavailable)
    response = await client.post(
        "/admin/waha/channels", json=payload(), headers=admin_headers
    )
    channels = (await session.exec(select(WahaChannel))).all()

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "DOCKER_UNAVAILABLE"
    assert len(channels) == 1
    assert channels[0].status == "FAILED"
    assert channels[0].last_error == "Docker Engine is unavailable."


async def test_qr_status_restart_and_disconnect(client, admin_headers):
    create = await client.post(
        "/admin/waha/channels", json=payload(), headers=admin_headers
    )
    channel_id = create.json()["id"]
    session_id = create.json()["session_id"]

    qr = await client.get(
        f"/admin/waha/channels/{channel_id}/qr", headers=admin_headers
    )
    status = await client.get(
        f"/admin/waha/channels/{channel_id}/status", headers=admin_headers
    )
    restart = await client.post(
        f"/admin/waha/channels/{channel_id}/restart", headers=admin_headers
    )
    disconnect = await client.post(
        f"/admin/waha/channels/{channel_id}/disconnect", headers=admin_headers
    )

    assert qr.status_code == 200
    assert qr.json()["qr_data_uri"] == "data:image/png;base64,QUJD"
    assert qr.json()["channel_id"] == channel_id
    assert status.json()["status"] == "SCAN_QR_CODE"
    assert restart.json()["status"] == "SCAN_QR_CODE"
    assert disconnect.json()["status"] == "STOPPED"
    assert FakeWahaApi.qr_calls == [session_id]
    assert FakeWahaApi.restarted == [session_id]
    assert FakeWahaApi.disconnected == [session_id]


async def test_delete_removes_waha_session_and_keeps_history_mapping(
    client, session, admin_headers
):
    create = await client.post(
        "/admin/waha/channels", json=payload(), headers=admin_headers
    )
    channel_id = create.json()["id"]
    session_id = create.json()["session_id"]

    deleted = await client.delete(
        f"/admin/waha/channels/{channel_id}", headers=admin_headers
    )
    listed = await client.get("/admin/waha/channels", headers=admin_headers)
    persisted = await session.get(WahaChannel, uuid.UUID(channel_id))

    assert deleted.status_code == 204
    assert listed.json() == []
    assert persisted is not None and persisted.is_deleted is True
    assert FakeWahaApi.deleted == [session_id]


async def test_restore_reuses_existing_session_after_core_restart(
    client, session, admin_headers
):
    create = await client.post(
        "/admin/waha/channels", json=payload(), headers=admin_headers
    )
    channel_id = uuid.UUID(create.json()["id"])
    session_id = create.json()["session_id"]
    created_count = len(FakeWahaApi.created)

    await waha_channels.restore_channels(session)

    restored = await session.get(WahaChannel, channel_id)
    assert len(FakeWahaApi.created) == created_count == 1
    assert FakeWahaApi.updated == []
    assert restored.status == "SCAN_QR_CODE"
    assert session_id in FakeWahaApi.sessions


async def test_restore_repairs_old_native_core_webhook_url(session, monkeypatch):
    connection = WahaRuntimeConnection(
        "http://127.0.0.1:39123", "private-api-key", "private-webhook-secret"
    )

    async def native_ready(_session):
        return connection

    monkeypatch.setattr(waha_channels, "ensure_runtime", native_ready)
    monkeypatch.setattr(settings, "waha_webhook_url", None)
    channel = WahaChannel(session_id="chasqui_native", display_name="Native")
    session.add(channel)
    await session.flush()
    FakeWahaApi.sessions[channel.session_id] = {
        "status": "WORKING",
        "me": {"id": "51999888777@c.us"},
        "config": {
            "webhooks": [
                {
                    "url": "http://core:8090/webhooks/waha",
                    "events": sorted(WahaApi.WEBHOOK_EVENTS),
                    "hmac": {"key": "previous-secret"},
                }
            ]
        },
    }

    await waha_channels.restore_channels(session)

    assert FakeWahaApi.updated == [
        (channel.session_id, "http://host.docker.internal:8090/webhooks/waha")
    ]
    assert FakeWahaApi.sessions[channel.session_id]["config"]["webhooks"][0]["url"] == (
        "http://host.docker.internal:8090/webhooks/waha"
    )


async def test_webhook_updates_channel_status_and_rejects_bad_hmac(
    client, session
):
    waha_channel = WahaChannel(session_id="chasqui_test", display_name="Store")
    session.add(waha_channel)
    session.add(
        WahaRuntime(id=1, api_key="api-secret", webhook_secret="hook-secret")
    )
    await session.flush()
    event = {
        "event": "session.status",
        "session": "chasqui_test",
        "payload": {
            "status": "WORKING",
            "me": {"id": "51999888777@c.us", "pushName": "Store phone"},
        },
    }
    raw = json.dumps(event, separators=(",", ":")).encode()
    signature = hmac.new(b"hook-secret", raw, hashlib.sha512).hexdigest()

    denied = await client.post("/webhooks/waha", content=raw)
    accepted = await client.post(
        "/webhooks/waha",
        content=raw,
        headers={"X-Webhook-Hmac": signature, "X-Webhook-Hmac-Algorithm": "sha512"},
    )

    assert denied.status_code == 401
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "updated"
    await session.refresh(waha_channel)
    assert waha_channel.status == "WORKING"
    assert waha_channel.me["pushName"] == "Store phone"
    assert waha_channel.last_connected_at is not None


async def test_webhook_forwards_message_to_existing_gateway(
    client, session, monkeypatch
):
    from app.controllers import waha_webhook

    waha_channel = WahaChannel(session_id="chasqui_test", display_name="Store")
    session.add(waha_channel)
    session.add(
        WahaRuntime(id=1, api_key="api-secret", webhook_secret="hook-secret")
    )
    await session.flush()
    monkeypatch.setattr(settings, "channel_whatsapp_waha_url", "http://gateway:8003")
    event = {"event": "message", "session": "chasqui_test", "payload": {}}
    raw = json.dumps(event, separators=(",", ":")).encode()
    signature = hmac.new(b"hook-secret", raw, hashlib.sha512).hexdigest()
    calls = []

    class Response:
        status_code = 200

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, url, content, headers):
            calls.append((url, content, headers))
            return Response()

    monkeypatch.setattr(waha_webhook.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "internal_api_key", "core-adapter-key")
    response = await client.post(
        "/webhooks/waha",
        content=raw,
        headers={"X-Webhook-Hmac": signature, "X-Webhook-Hmac-Algorithm": "sha512"},
    )
    ack_event = {
        "event": "message.ack",
        "session": "chasqui_test",
        "payload": {"id": "true_51999888777@c.us_ABC", "ackName": "ERROR"},
    }
    ack_raw = json.dumps(ack_event, separators=(",", ":")).encode()
    ack_signature = hmac.new(b"hook-secret", ack_raw, hashlib.sha512).hexdigest()
    ack_response = await client.post(
        "/webhooks/waha",
        content=ack_raw,
        headers={
            "X-Webhook-Hmac": ack_signature,
            "X-Webhook-Hmac-Algorithm": "sha512",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"status": "forwarded"}
    assert ack_response.status_code == 200
    assert ack_response.json() == {"status": "forwarded"}
    assert calls == [
        (
            "http://gateway:8003/internal/webhook",
            raw,
            {"X-Internal-API-Key": "core-adapter-key"},
        ),
        (
            "http://gateway:8003/internal/webhook",
            ack_raw,
            {"X-Internal-API-Key": "core-adapter-key"},
        ),
    ]
