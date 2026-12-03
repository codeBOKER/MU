"""Thin WAHA HTTP client — the only place that knows WAHA's REST shapes."""

import base64
import copy
import logging
from urllib.parse import quote, urljoin, urlparse

import httpx

logger = logging.getLogger(__name__)


class WahaError(Exception):
    """A WAHA API call that did not succeed."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class WahaClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        session: str,
        timeout: float,
        media_timeout: float,
        voice_convert: bool,
        max_media_bytes: int,
    ):
        self.base_url = base_url.rstrip("/") + "/"
        self.session = session
        self.voice_convert = voice_convert
        self.max_media_bytes = max_media_bytes
        headers = {"X-Api-Key": api_key} if api_key else {}
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers=headers,
            timeout=timeout,
        )
        self.media_timeout = media_timeout

    def for_session(self, session: str) -> "WahaClient":
        """Return a session-scoped view that shares this client's HTTP pool."""
        scoped = copy.copy(self)
        scoped.session = session
        return scoped

    async def close(self) -> None:
        await self.client.aclose()

    @staticmethod
    def _message_id(body: dict) -> str | None:
        value = body.get("id")
        if value is None and isinstance(body.get("_data"), dict):
            value = body["_data"].get("id")
        return str(value) if value is not None else None

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        fallback = f"WAHA API failed (HTTP {response.status_code})"
        try:
            body = response.json()
        except Exception:
            return response.text[:300] or fallback
        if isinstance(body, dict):
            for key in ("message", "error", "detail"):
                value = body.get(key)
                if isinstance(value, str) and value:
                    return value
                if isinstance(value, dict) and isinstance(value.get("message"), str):
                    return value["message"]
        return fallback

    async def _post(self, path: str, body: dict) -> dict:
        try:
            response = await self.client.post(path, json=body)
        except httpx.HTTPError as exc:
            raise WahaError(f"WAHA is unreachable: {exc}") from exc
        if response.status_code >= 400:
            raise WahaError(
                self._error_message(response), status_code=response.status_code
            )
        try:
            data = response.json()
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    async def _get(
        self, path: str, params: dict | None = None
    ) -> dict | list | str | None:
        try:
            response = await self.client.get(path, params=params)
        except httpx.HTTPError as exc:
            logger.warning("WAHA request GET %s failed: %s", path, exc)
            return None
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            logger.warning(
                "WAHA GET %s returned %s: %s",
                path,
                response.status_code,
                self._error_message(response),
            )
            return None
        try:
            return response.json()
        except Exception:
            text = response.text.strip()
            return text if text else None

    async def get_lid_pn(self, lid: str) -> str | None:
        """Resolve an @lid to its phone number JID (@c.us), or None."""
        if not lid or not lid.lower().endswith("@lid"):
            return None
        encoded_lid = quote(lid, safe="")
        data = await self._get(f"/api/{self.session}/lids/{encoded_lid}")
        if isinstance(data, dict):
            pn = data.get("pn") or data.get("phoneNumber") or data.get("id")
            if isinstance(pn, str) and pn.strip():
                return pn.strip()
        elif isinstance(data, str) and data.strip():
            return data.strip()
        return None

    async def get_contact(self, contact_id: str) -> dict | None:
        """Fetch contact details from WAHA contacts API."""
        if not contact_id:
            return None
        data = await self._get(
            "/api/contacts",
            params={"contactId": contact_id, "session": self.session},
        )
        if isinstance(data, dict):
            return data
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return data[0]
        return None

    async def get_contact_profile_picture(self, contact_id: str) -> dict | None:
        """Fetch WAHA's cached profile-picture URL for a contact.

        WAHA caches this lookup for 24 hours. Avoid forcing a refresh because
        WhatsApp can rate-limit frequent profile-picture requests.
        """
        if not contact_id:
            return None
        data = await self._get(
            "/api/contacts/profile-picture",
            params={"contactId": contact_id, "session": self.session},
        )
        return data if isinstance(data, dict) else None

    async def ensure_session(self, webhook_url: str, hmac_key: str) -> None:
        """Create + start the configured session if it does not exist yet.

        Best-effort setup: callers log and continue when WAHA is not up yet.
        Existing sessions are left untouched (recreating would log the user
        out); change their webhook in the WAHA dashboard instead.
        """
        try:
            existing = await self.client.get(f"/api/sessions/{self.session}")
        except httpx.HTTPError as exc:
            raise WahaError(f"WAHA is unreachable: {exc}") from exc
        if existing.status_code == 200:
            logger.info("WAHA session '%s' already exists", self.session)
            return
        if existing.status_code in (401, 403):
            raise WahaError(
                self._error_message(existing), status_code=existing.status_code
            )
        if existing.status_code != 404:
            raise WahaError(
                self._error_message(existing), status_code=existing.status_code
            )

        body = self._build_create_session_body(webhook_url, hmac_key)
        created = await self._post("/api/sessions", body)
        logger.info(
            "WAHA session '%s' created (status=%s)",
            self.session,
            created.get("status"),
        )

    def _build_create_session_body(self, webhook_url: str, hmac_key: str) -> dict:
        body: dict = {"name": self.session, "start": True}
        if webhook_url:
            webhook: dict = {
                "url": webhook_url,
                "events": ["message", "session.status"],
                "retries": {"policy": "constant", "delaySeconds": 2, "attempts": 15},
            }
            if hmac_key:
                webhook["hmac"] = {"key": hmac_key}
            body["config"] = {"webhooks": [webhook]}
        return body

    def _normalize_session(self, data: dict | None, *, exists: bool = True) -> dict:
        if not isinstance(data, dict):
            return {
                "session": self.session,
                "status": "STOPPED",
                "exists": False,
                "me": None,
            }
        me = data.get("me")
        return {
            "session": data.get("name") or self.session,
            "status": str(data.get("status") or "UNKNOWN").upper(),
            "exists": exists,
            "me": me if isinstance(me, dict) else None,
        }

    async def get_session_status(self) -> dict:
        """Return normalized WAHA session status (STOPPED when session is absent)."""
        try:
            response = await self.client.get(f"/api/sessions/{self.session}")
        except httpx.HTTPError as exc:
            raise WahaError(f"WAHA is unreachable: {exc}", status_code=502) from exc
        if response.status_code == 404:
            return self._normalize_session(None, exists=False)
        if response.status_code >= 400:
            raise WahaError(
                self._error_message(response), status_code=response.status_code
            )
        try:
            data = response.json()
        except Exception:
            data = {}
        return self._normalize_session(data if isinstance(data, dict) else {}, exists=True)

    async def start_session(self, webhook_url: str = "", hmac_key: str = "") -> dict:
        """Ensure the session exists and is started for QR login."""
        try:
            existing = await self.client.get(f"/api/sessions/{self.session}")
        except httpx.HTTPError as exc:
            raise WahaError(f"WAHA is unreachable: {exc}", status_code=502) from exc

        if existing.status_code == 404:
            created = await self._post(
                "/api/sessions", self._build_create_session_body(webhook_url, hmac_key)
            )
            return self._normalize_session(created, exists=True)
        if existing.status_code >= 400:
            raise WahaError(
                self._error_message(existing), status_code=existing.status_code
            )

        data = existing.json() if existing.content else {}
        current = self._normalize_session(data if isinstance(data, dict) else {}, exists=True)
        if current["status"] in ("WORKING", "STARTING", "SCAN_QR_CODE"):
            return current

        started = await self._post(f"/api/sessions/{self.session}/start", {})
        if started:
            return self._normalize_session(started, exists=True)
        return await self.get_session_status()

    async def restart_session(self, webhook_url: str = "", hmac_key: str = "") -> dict:
        """Restart an existing WAHA session (or create+start if missing)."""
        try:
            response = await self.client.post(
                f"/api/sessions/{self.session}/restart", json={}
            )
        except httpx.HTTPError as exc:
            raise WahaError(f"WAHA is unreachable: {exc}", status_code=502) from exc
        if response.status_code == 404:
            return await self.start_session(webhook_url, hmac_key)
        if response.status_code >= 400:
            raise WahaError(
                self._error_message(response), status_code=response.status_code
            )
        try:
            data = response.json()
        except Exception:
            data = {}
        return self._normalize_session(data, exists=True) if data else await self.get_session_status()

    async def logout_session(self) -> dict:
        """Log out the current WAHA WhatsApp session."""
        try:
            response = await self.client.post(
                f"/api/sessions/{self.session}/logout", json={}
            )
        except httpx.HTTPError as exc:
            raise WahaError(f"WAHA is unreachable: {exc}", status_code=502) from exc
        if response.status_code == 404:
            return self._normalize_session(None, exists=False)
        if response.status_code >= 400:
            raise WahaError(
                self._error_message(response), status_code=response.status_code
            )
        return await self.get_session_status()

    async def get_qr_code(self) -> dict:
        """Fetch the WAHA QR code image as a data: URI for browser rendering."""
        try:
            response = await self.client.get(
                f"/api/{self.session}/auth/qr",
                params={"format": "image"},
            )
        except httpx.HTTPError as exc:
            raise WahaError(f"WAHA is unreachable: {exc}", status_code=502) from exc

        if response.status_code >= 400:
            raise WahaError(
                self._error_message(response), status_code=response.status_code
            )

        content_type = (
            response.headers.get("content-type", "")
            .split(";", 1)[0]
            .strip()
            .lower()
        )
        if content_type.startswith("image/") or response.content.startswith(b"\x89PNG"):
            mime = content_type if content_type.startswith("image/") else "image/png"
            b64 = base64.b64encode(response.content).decode("ascii")
            return {
                "session": self.session,
                "mimetype": mime,
                "qr_data_uri": f"data:{mime};base64,{b64}",
            }

        try:
            body = response.json()
        except Exception as exc:
            raise WahaError("Unexpected QR response from WAHA", status_code=502) from exc

        if isinstance(body, dict) and isinstance(body.get("data"), str) and body["data"]:
            mime = str(body.get("mimetype") or "image/png")
            data_str = body["data"]
            qr_data_uri = (
                data_str
                if data_str.startswith("data:")
                else f"data:{mime};base64,{data_str}"
            )
            return {
                "session": self.session,
                "mimetype": mime,
                "qr_data_uri": qr_data_uri,
            }

        raise WahaError("QR code is not available yet", status_code=409)

    async def get_chats_overview(self, limit: int = 30, offset: int = 0) -> list[dict]:
        """Fetch recent chats overview (falls back to /chats if /chats/overview is 404)."""
        params = {"limit": limit, "offset": offset}
        for path in (
            f"/api/{self.session}/chats/overview",
            f"/api/{self.session}/chats",
        ):
            try:
                response = await self.client.get(path, params=params)
            except httpx.HTTPError as exc:
                raise WahaError(f"WAHA is unreachable: {exc}", status_code=502) from exc
            if response.status_code == 404:
                continue
            if response.status_code >= 400:
                raise WahaError(
                    self._error_message(response), status_code=response.status_code
                )
            try:
                data = response.json()
            except Exception as exc:
                raise WahaError("Invalid JSON from WAHA chats API", status_code=502) from exc
            return data if isinstance(data, list) else []
        return []

    async def get_chat_messages(self, chat_id: str, limit: int = 20) -> list[dict]:
        """Fetch recent messages for one chat (best-effort, no media download)."""
        encoded_chat = quote(chat_id, safe="")
        data = await self._get(
            f"/api/{self.session}/chats/{encoded_chat}/messages",
            params={"limit": limit, "downloadMedia": "false"},
        )
        return data if isinstance(data, list) else []

    async def get_chat_picture(self, chat_id: str) -> dict | None:
        """Fetch the chat's cached profile-picture URL."""
        if not chat_id:
            return None
        encoded_chat = quote(chat_id, safe="")
        data = await self._get(
            f"/api/{self.session}/chats/{encoded_chat}/picture"
        )
        return data if isinstance(data, dict) else None

    async def send_text(self, chat_id: str, text: str) -> dict:
        return await self._post(
            "/api/sendText",
            {"session": self.session, "chatId": chat_id, "text": text},
        )

    async def send_image(
        self,
        chat_id: str,
        *,
        data: str,
        mimetype: str,
        filename: str,
        caption: str | None,
    ) -> dict:
        body: dict = {
            "session": self.session,
            "chatId": chat_id,
            "file": {"mimetype": mimetype, "filename": filename, "data": data},
        }
        if caption:
            body["caption"] = caption
        return await self._post("/api/sendImage", body)

    async def send_document(
        self,
        chat_id: str,
        *,
        data: str,
        mimetype: str,
        filename: str,
        caption: str | None,
    ) -> dict:
        body: dict = {
            "session": self.session,
            "chatId": chat_id,
            "file": {"mimetype": mimetype, "filename": filename, "data": data},
        }
        if caption:
            body["caption"] = caption
        return await self._post("/api/sendFile", body)

    async def send_voice(
        self,
        chat_id: str,
        *,
        data: str,
        mimetype: str,
        filename: str,
    ) -> dict:
        return await self._post(
            "/api/sendVoice",
            {
                "session": self.session,
                "chatId": chat_id,
                "file": {"mimetype": mimetype, "filename": filename, "data": data},
                "convert": self.voice_convert,
            },
        )

    def _media_target_url(self, url: str) -> str:
        """Rebase WAHA-internal file URLs (e.g. http://localhost:3000/api/files/...) onto self.base_url."""
        parsed = urlparse(url)
        if not parsed.scheme:
            return urljoin(self.base_url, url.lstrip("/"))
        if parsed.hostname in {"localhost", "127.0.0.1", "0.0.0.0"} or parsed.path.startswith("/api/files/"):
            path_and_query = parsed.path.lstrip("/")
            if parsed.query:
                path_and_query = f"{path_and_query}?{parsed.query}"
            return urljoin(self.base_url, path_and_query)
        return url

    async def download_media(self, url: str) -> tuple[bytes, str] | None:
        """Download a WAHA media object (API-key protected), bounded in size."""
        target = self._media_target_url(url)
        try:
            async with self.client.stream(
                "GET", target, timeout=self.media_timeout
            ) as response:
                if response.status_code >= 400:
                    logger.warning(
                        "WAHA media download failed (HTTP %s): %s",
                        response.status_code,
                        target,
                    )
                    return None
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > self.max_media_bytes:
                        logger.warning(
                            "WAHA media too large (>%d bytes): %s",
                            self.max_media_bytes,
                            target,
                        )
                        return None
                    chunks.append(chunk)
                mime = response.headers.get("content-type", "application/octet-stream")
                return b"".join(chunks), mime.split(";", 1)[0].strip()
        except httpx.HTTPError as exc:
            logger.warning("WAHA media download failed: %s", exc)
            return None
