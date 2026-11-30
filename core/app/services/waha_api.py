"""Small authenticated client for the pinned WAHA HTTP API version."""

import base64
from urllib.parse import quote

import httpx

from app.services.waha_manager import WahaRuntimeConnection


class WahaApiError(Exception):
    def __init__(self, code: str, status_code: int, message: str):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.message = message


class WahaApi:
    WEBHOOK_EVENTS = {
        "message",
        "message.any",
        "message.ack",
        "session.status",
    }

    def __init__(self, connection: WahaRuntimeConnection):
        self.base_url = connection.base_url.rstrip("/")
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"X-Api-Key": connection.api_key},
            timeout=30.0,
        )

    async def close(self) -> None:
        await self.client.aclose()

    @staticmethod
    def _message(response: httpx.Response) -> str:
        try:
            data = response.json()
            if isinstance(data, dict):
                for key in ("message", "error", "detail"):
                    value = data.get(key)
                    if isinstance(value, str) and value:
                        return value[:500]
        except Exception:
            pass
        return f"WAHA API request failed (HTTP {response.status_code})."

    async def _request(self, method: str, path: str, *, json: dict | None = None):
        try:
            response = await self.client.request(method, path, json=json)
        except httpx.HTTPError as exc:
            raise WahaApiError("WAHA_UNREACHABLE", 502, "Could not reach the managed WAHA API.") from exc
        if response.status_code >= 400:
            code = "WAHA_SESSION_NOT_FOUND" if response.status_code == 404 else "WAHA_API_ERROR"
            raise WahaApiError(code, response.status_code, self._message(response))
        if not response.content:
            return {}
        try:
            data = response.json()
        except Exception:
            return {}
        return data if isinstance(data, (dict, list)) else {}

    @staticmethod
    def session_path(session_id: str) -> str:
        return quote(session_id, safe="")

    @classmethod
    def webhook_config(cls, webhook_url: str, webhook_secret: str) -> dict:
        return {
            "url": webhook_url,
            "events": sorted(cls.WEBHOOK_EVENTS),
            "hmac": {"key": webhook_secret},
            "retries": {"policy": "constant", "delaySeconds": 2, "attempts": 15},
        }

    @classmethod
    def has_managed_webhook(cls, data: dict, webhook_url: str) -> bool:
        config = data.get("config") if isinstance(data.get("config"), dict) else {}
        webhooks = config.get("webhooks")
        if not isinstance(webhooks, list):
            return False
        for webhook in webhooks:
            if not isinstance(webhook, dict) or webhook.get("url") != webhook_url:
                continue
            events = webhook.get("events")
            if not isinstance(events, list) or not cls.WEBHOOK_EVENTS.issubset(events):
                continue
            # WAHA may omit the HMAC key when serializing session config. If
            # it does return the setting, make sure signatures remain enabled.
            hmac_config = webhook.get("hmac")
            if hmac_config is None or (
                isinstance(hmac_config, dict) and hmac_config.get("key")
            ):
                return True
        return False

    async def update_session_config(
        self,
        session_id: str,
        webhook_url: str,
        webhook_secret: str,
        current_config: dict | None = None,
    ) -> dict:
        config = dict(current_config or {})
        config["webhooks"] = [self.webhook_config(webhook_url, webhook_secret)]
        config.setdefault(
            "gows",
            {"storage": {"messages": True, "chats": True, "contacts": True}},
        )
        data = await self._request(
            "PUT",
            f"/api/sessions/{self.session_path(session_id)}",
            json={"name": session_id, "config": config},
        )
        return data if isinstance(data, dict) else {}

    async def create_session(self, session_id: str, webhook_url: str, webhook_secret: str) -> dict:
        body = {
            "name": session_id,
            "config": {
                "webhooks": [self.webhook_config(webhook_url, webhook_secret)],
                "gows": {
                    "storage": {
                        "messages": True,
                        "chats": True,
                        "contacts": True,
                    }
                },
            },
        }
        created = await self._request("POST", "/api/sessions", json=body)
        await self.start_session(session_id)
        return created if isinstance(created, dict) else {}

    async def get_status(self, session_id: str) -> dict:
        data = await self._request("GET", f"/api/sessions/{self.session_path(session_id)}")
        return data if isinstance(data, dict) else {}

    async def start_session(self, session_id: str) -> dict:
        data = await self._request(
            "POST", f"/api/sessions/{self.session_path(session_id)}/start", json={}
        )
        return data if isinstance(data, dict) else {}

    async def restart_session(self, session_id: str) -> dict:
        data = await self._request(
            "POST", f"/api/sessions/{self.session_path(session_id)}/restart", json={}
        )
        return data if isinstance(data, dict) else {}

    async def stop_session(self, session_id: str) -> dict:
        data = await self._request(
            "POST", f"/api/sessions/{self.session_path(session_id)}/stop", json={}
        )
        return data if isinstance(data, dict) else {}

    async def disconnect_session(self, session_id: str) -> dict:
        data = await self._request(
            "POST", f"/api/sessions/{self.session_path(session_id)}/logout", json={}
        )
        return data if isinstance(data, dict) else {}

    async def delete_session(self, session_id: str) -> None:
        await self._request("DELETE", f"/api/sessions/{self.session_path(session_id)}")

    async def get_qr(self, session_id: str) -> dict:
        path = f"/api/{self.session_path(session_id)}/auth/qr"
        try:
            response = await self.client.get(path, params={"format": "image"})
        except httpx.HTTPError as exc:
            raise WahaApiError("WAHA_UNREACHABLE", 502, "Could not reach the managed WAHA API.") from exc
        if response.status_code >= 400:
            raise WahaApiError("QR_NOT_AVAILABLE", response.status_code, self._message(response))
        mime = response.headers.get("content-type", "image/png").split(";", 1)[0]
        if mime.startswith("image/"):
            encoded = base64.b64encode(response.content).decode("ascii")
            return {"session": session_id, "mimetype": mime, "qr_data_uri": f"data:{mime};base64,{encoded}"}
        try:
            data = response.json()
        except Exception as exc:
            raise WahaApiError("INVALID_QR_RESPONSE", 502, "WAHA returned an invalid QR response.") from exc
        if isinstance(data, dict) and isinstance(data.get("data"), str) and data["data"]:
            value = data["data"]
            mime = str(data.get("mimetype") or "image/png")
            return {
                "session": session_id,
                "mimetype": mime,
                "qr_data_uri": value if value.startswith("data:") else f"data:{mime};base64,{value}",
            }
        raise WahaApiError("QR_NOT_AVAILABLE", 409, "The QR code is not available yet.")

