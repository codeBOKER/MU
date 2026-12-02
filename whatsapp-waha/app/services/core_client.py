"""HTTP client for the HALA core. Posts canonical messages to /ingest."""

import logging

import httpx

logger = logging.getLogger(__name__)


class CoreClient:
    """Async client that forwards canonical messages to the core's /ingest."""

    def __init__(self, base_url: str, api_key: str):
        self.client = httpx.AsyncClient(base_url=base_url, timeout=60.0)
        self.headers = {"X-Internal-API-Key": api_key} if api_key else {}

    async def ingest(self, payload: dict) -> dict | None:
        """POST a canonical message to the core. Returns None on failure."""
        try:
            response = await self.client.post(
                "/ingest", json=payload, headers=self.headers
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            response = exc.response
            request_id = response.headers.get("x-request-id", "unavailable")
            logger.error(
                "core /ingest returned HTTP %s (%s), request_id=%s",
                response.status_code,
                response.reason_phrase,
                request_id,
            )
            return None
        except httpx.RequestError as exc:
            logger.error(
                "core /ingest request failed (%s): %r",
                type(exc).__name__,
                exc,
            )
            return None
        except httpx.HTTPError as exc:
            logger.error(
                "core /ingest HTTP client error (%s): %r",
                type(exc).__name__,
                exc,
            )
            return None

    async def waha_runtime(self) -> dict:
        """Fetch Core-managed WAHA credentials over the internal network."""
        response = await self.client.get("/internal/waha/runtime", headers=self.headers)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise RuntimeError("Core returned an invalid WAHA runtime configuration")
        return data

    async def notify_status(
        self, message_id: str, status: str, code: str | None, detail: str | None
    ) -> None:
        """Forward a WAHA delivery failure through Core's existing status seam."""
        response = await self.client.post(
            "/channel/status",
            json={
                "message_id": message_id,
                "status": status,
                "code": code,
                "detail": detail,
            },
            headers=self.headers,
        )
        response.raise_for_status()

    async def close(self) -> None:
        await self.client.aclose()
