"""Media storage — local disk or S3-compatible API (ADR-003).

Local disk is the development default. S3-compatible storage supports AWS S3,
Cloudflare R2, Spaces, B2 and MinIO. Storage is optional when explicitly
disabled; callers preserve the existing log-and-continue behavior.

boto3 and filesystem operations run through `asyncio.to_thread` so the event
loop stays free. The S3 client is lazy so local and disabled deployments do
not pay the boto3 setup cost.
"""

import asyncio
import base64
import logging
import mimetypes
import uuid
from pathlib import Path, PurePosixPath

from app.core.config import settings

logger = logging.getLogger(__name__)

PRESIGN_EXPIRES_SECONDS = 300

# Object keys for media stored by the ingest pipeline. Anything else in
# messages.media_url (e.g. a tool-produced absolute URL) is not ours to serve.
MEDIA_KEY_PREFIX = "media/"

# Explicit map for the mimes WhatsApp actually sends; mimetypes covers the
# long tail (its jpeg pick varies by platform, hence the override).
_EXT_BY_MIME = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/webm": "webm",
    "video/mp4": "mp4",
    "application/pdf": "pdf",
    "application/msword": "doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
}

_client = None
_presign_client = None


def is_configured() -> bool:
    return settings.resolved_storage_backend != "disabled"


def uses_local_backend() -> bool:
    return settings.resolved_storage_backend == "local"


def _local_path(key: str) -> Path:
    """Resolve an object key under the configured media directory safely."""
    relative = PurePosixPath(key)
    if (
        relative.is_absolute()
        or not relative.parts
        or relative.parts[0] != MEDIA_KEY_PREFIX.rstrip("/")
        or any(part in {"", ".", ".."} for part in relative.parts)
    ):
        raise ValueError("invalid media key")

    root = Path(settings.media_local_path).expanduser()
    if not root.is_absolute():
        root = Path.cwd() / root
    root = root.resolve()
    target = root.joinpath(*relative.parts).resolve()
    if not target.is_relative_to(root):
        raise ValueError("media key escapes local media directory")
    return target


def _build_client(endpoint_url: str | None):
    """Import boto3 only when storage is actually used (lazy singletons)."""
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.storage_access_key,
        aws_secret_access_key=settings.storage_secret_key,
        region_name=settings.storage_region,
        # Path-style keeps MinIO and friends happy; harmless on AWS.
        config=Config(s3={"addressing_style": "path"}),
    )


def _get_client():
    global _client
    if _client is None:
        _client = _build_client(settings.storage_endpoint_url)
    return _client


def _get_presign_client():
    """Presigned URLs embed the signing endpoint — in split-horizon setups
    (docker-compose: core uploads via http://minio:9000, the browser only
    reaches http://localhost:9000) signing must use the PUBLIC endpoint.
    Presigning is local computation, so a second client costs nothing."""
    global _presign_client
    if _presign_client is None:
        public = settings.storage_public_endpoint_url
        if public and public != settings.storage_endpoint_url:
            _presign_client = _build_client(public)
        else:
            _presign_client = _get_client()
    return _presign_client


def ext_for_mime(mime: str) -> str:
    ext = _EXT_BY_MIME.get(mime)
    if ext is None:
        guessed = mimetypes.guess_extension(mime)
        ext = guessed.lstrip(".") if guessed else "bin"
    return ext


def media_key(contact_id: uuid.UUID, message_id: uuid.UUID, mime: str) -> str:
    return f"{MEDIA_KEY_PREFIX}{contact_id}/{message_id}.{ext_for_mime(mime)}"


def is_media_key(value: str | None) -> bool:
    return bool(value and value.startswith(MEDIA_KEY_PREFIX))


def parse_data_uri(uri: str) -> tuple[str, bytes]:
    """'data:<mime>;base64,<payload>' → (mime, bytes). Raises ValueError."""
    header, _, payload = uri.partition(",")
    if not payload or not header.startswith("data:"):
        raise ValueError("malformed data URI")
    mime = header.removeprefix("data:").split(";", 1)[0] or "application/octet-stream"
    return mime, base64.b64decode(payload)


async def put_data_uri(
    contact_id: uuid.UUID, message_id: uuid.UUID, data_uri: str
) -> str:
    """Upload an inline `data:` URI under the canonical media key; return it.

    Shared by inbound (ingest) and outbound (operator messages) persistence.
    Raises on failure — callers apply the log-and-NULL posture (ADR-003).
    """
    mime, data = parse_data_uri(data_uri)
    key = media_key(contact_id, message_id, mime)
    await put_media(key, data, mime)
    return key


async def put_media(key: str, data: bytes, content_type: str) -> None:
    """Upload one object. Raises on failure — callers decide the fallback."""
    if uses_local_backend():
        path = _local_path(key)

        def write_file() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await asyncio.to_thread(write_file)
        return
    client = _get_client()
    await asyncio.to_thread(
        client.put_object,
        Bucket=settings.storage_bucket,
        Key=key,
        Body=data,
        ContentType=content_type,
    )


async def get_media(key: str) -> tuple[str, bytes]:
    """Download one object → (content_type, bytes). Raises on failure.

    Used by the coalesce worker (ADR-008) to re-hydrate persisted inbound media
    back into a `data:` URI for a deferred turn — the bytes were uploaded at
    ingest and only the object key is on the message row.
    """
    if uses_local_backend():
        path = _local_path(key)
        data = await asyncio.to_thread(path.read_bytes)
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return content_type, data
    client = _get_client()
    response = await asyncio.to_thread(
        client.get_object, Bucket=settings.storage_bucket, Key=key
    )
    body = await asyncio.to_thread(response["Body"].read)
    return response.get("ContentType") or "application/octet-stream", body


async def get_media_data_uri(key: str) -> str:
    """Re-hydrate a stored object as a base64 `data:` URI (mirror of put_data_uri)."""
    content_type, data = await get_media(key)
    return f"data:{content_type};base64,{base64.b64encode(data).decode()}"


def presigned_get(key: str, expires: int = PRESIGN_EXPIRES_SECONDS) -> str:
    """Short-lived GET URL — local computation, no network round-trip."""
    client = _get_presign_client()
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.storage_bucket, "Key": key},
        ExpiresIn=expires,
    )
