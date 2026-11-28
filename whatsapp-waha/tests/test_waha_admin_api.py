"""Tests for WAHA session lifecycle, QR code, and recent direct-chat fetching."""

import base64
import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app import main
from app.core.config import settings
from app.services.chats import fetch_recent_chats
from app.services.waha_client import WahaClient, WahaError


def make_client(**overrides):
    values = dict(
        base_url="http://waha:3000",
        api_key="",
        session="default",
        timeout=5,
        media_timeout=5,
        voice_convert=True,
        max_media_bytes=1024,
    )
    values.update(overrides)
    return WahaClient(**values)


@respx.mock
async def test_client_works_without_api_key_and_reports_absent_session():
    route = respx.get("http://waha:3000/api/sessions/default").mock(
        return_value=httpx.Response(404, json={"message": "not found"})
    )
    waha = make_client(api_key="")
    status = await waha.get_session_status()
    await waha.close()

    assert "X-Api-Key" not in route.calls[0].request.headers
    assert status == {
        "session": "default",
        "status": "STOPPED",
        "exists": False,
        "me": None,
    }


@respx.mock
async def test_start_session_creates_or_starts_stopped_session():
    respx.get("http://waha:3000/api/sessions/default").mock(
        side_effect=[
            httpx.Response(404, json={"message": "not found"}),
            httpx.Response(200, json={"name": "default", "status": "STOPPED"}),
        ]
    )
    create = respx.post("http://waha:3000/api/sessions").mock(
        return_value=httpx.Response(200, json={"name": "default", "status": "STARTING"})
    )
    start = respx.post("http://waha:3000/api/sessions/default/start").mock(
        return_value=httpx.Response(
            200, json={"name": "default", "status": "SCAN_QR_CODE"}
        )
    )
    waha = make_client()

    first = await waha.start_session("", "")
    second = await waha.start_session("http://gw:8003/webhook", "hmac")
    await waha.close()

    assert first["status"] == "STARTING"
    assert json.loads(create.calls[0].request.content) == {
        "name": "default",
        "start": True,
    }
    assert second["status"] == "SCAN_QR_CODE"
    assert start.called


@respx.mock
async def test_get_qr_code_handles_binary_png_and_json_formats():
    png_bytes = b"\x89PNG\r\n\x1a\nfake-qr"
    respx.get("http://waha:3000/api/default/auth/qr").mock(
        side_effect=[
            httpx.Response(
                200, content=png_bytes, headers={"content-type": "image/png"}
            ),
            httpx.Response(
                200,
                json={"mimetype": "image/png", "data": base64.b64encode(b"abc").decode()},
            ),
        ]
    )
    waha = make_client()
    qr1 = await waha.get_qr_code()
    qr2 = await waha.get_qr_code()
    await waha.close()

    assert qr1["qr_data_uri"] == f"data:image/png;base64,{base64.b64encode(png_bytes).decode()}"
    assert qr2["qr_data_uri"] == f"data:image/png;base64,{base64.b64encode(b'abc').decode()}"


@respx.mock
async def test_get_qr_code_raises_when_not_ready():
    respx.get("http://waha:3000/api/default/auth/qr").mock(
        return_value=httpx.Response(422, json={"message": "Session is not in SCAN_QR_CODE"})
    )
    waha = make_client()
    with pytest.raises(WahaError) as exc:
        await waha.get_qr_code()
    await waha.close()

    assert exc.value.status_code == 422


@respx.mock
async def test_fetch_recent_chats_filters_groups_and_fetches_at_least_10():
    overview = [
        {
            "id": "1203630000@g.us",
            "name": "Group Chat",
            "lastMessage": {"timestamp": 1700009999, "body": "group msg"},
        },
        {
            "id": "status@broadcast",
            "name": "Status",
            "lastMessage": {"timestamp": 1700009998, "body": "status"},
        },
        *[
            {
                "id": f"51999000{i:03d}@c.us",
                "name": f"User {i}",
                "lastMessage": {
                    "id": f"msg_{i}",
                    "timestamp": 1700000000 + i,
                    "fromMe": i % 2 == 0,
                    "body": f"Hello {i}",
                },
            }
            for i in range(1, 13)
        ],
    ]
    respx.get("http://waha:3000/api/default/chats/overview").mock(
        return_value=httpx.Response(200, json=overview)
    )
    for i in range(1, 13):
        respx.get(
            f"http://waha:3000/api/default/chats/51999000{i:03d}%40c.us/messages"
        ).mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": f"msg_{i}",
                        "timestamp": 1700000000 + i,
                        "fromMe": i % 2 == 0,
                        "body": f"Hello {i}",
                    }
                ],
            )
        )

    waha = make_client()
    chats = await fetch_recent_chats(waha, limit=12, messages_limit=20)
    await waha.close()

    assert len(chats) == 12
    assert all("@g.us" not in c["external_id"] for c in chats)
    assert chats[0]["external_id"] == "51999000012@c.us"
    assert chats[0]["wa_id"] == "51999000012"
    assert chats[0]["messages"][0]["text"] == "Hello 12"


@respx.mock
def test_waha_admin_gateway_endpoints_work_without_internal_key_or_with_static_key(
    monkeypatch,
):
    waha = make_client(api_key="")
    main.waha_client = waha
    respx.get("http://waha:3000/api/sessions/default").mock(
        return_value=httpx.Response(
            200,
            json={
                "name": "default",
                "status": "WORKING",
                "me": {"id": "51999000111@c.us", "pushName": "Admin Phone"},
            },
        )
    )
    respx.get("http://waha:3000/api/default/chats/overview").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": f"51999000{i:03d}@c.us",
                    "name": f"Contact {i}",
                    "lastMessage": {
                        "id": f"m_{i}",
                        "timestamp": 1700000000 + i,
                        "fromMe": False,
                        "body": f"Hi {i}",
                    },
                }
                for i in range(10)
            ],
        )
    )
    for i in range(10):
        respx.get(
            f"http://waha:3000/api/default/chats/51999000{i:03d}%40c.us/messages"
        ).mock(return_value=httpx.Response(200, json=[]))

    client = TestClient(main.app)

    # 1. No API key required when internal_api_key is unset
    monkeypatch.setattr(settings, "internal_api_key", "")
    status_resp = client.get("/waha/status")
    chats_resp = client.get("/waha/chats?limit=10")
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "WORKING"
    assert chats_resp.status_code == 200
    assert chats_resp.json()["total"] == 10

    # 2. Static API key enforced when configured
    monkeypatch.setattr(settings, "internal_api_key", "static-secret")
    assert client.get("/waha/status").status_code == 401
    assert (
        client.get("/waha/status", headers={"X-Internal-API-Key": "static-secret"}).status_code
        == 200
    )
