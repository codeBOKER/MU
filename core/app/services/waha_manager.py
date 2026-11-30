"""Docker lifecycle and authenticated API access for the shared WAHA container."""

import asyncio
import logging
import secrets
import socket
from dataclasses import dataclass

import docker
import httpx
from docker.errors import APIError, DockerException, NotFound
from sqlalchemy import text
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import settings
from app.models import WahaRuntime

logger = logging.getLogger(__name__)
_runtime_lock = asyncio.Lock()
_RUNTIME_ADVISORY_LOCK = 781240991


class WahaRuntimeError(Exception):
    def __init__(self, code: str, status_code: int, message: str):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.message = message


@dataclass(frozen=True)
class WahaRuntimeConnection:
    base_url: str
    api_key: str
    webhook_secret: str


def _docker_error(exc: Exception) -> WahaRuntimeError:
    logger.error("WAHA Docker lifecycle failed: %s", exc)
    if isinstance(exc, APIError) and getattr(exc, "status_code", None) == 404:
        return WahaRuntimeError(
            "WAHA_IMAGE_UNAVAILABLE", 502,
            f"Could not find or pull the configured WAHA image ({settings.waha_docker_image}).",
        )
    if isinstance(exc, DockerException):
        return WahaRuntimeError(
            "DOCKER_UNAVAILABLE", 503,
            "Docker Engine is unavailable. Start Docker Engine and allow Core to access its socket.",
        )
    return WahaRuntimeError(
        "WAHA_CONTAINER_FAILED", 502,
        "Could not create or start the managed WAHA container. Check the Core logs for details.",
    )


def _core_network(client) -> str | None:
    if settings.waha_docker_network:
        try:
            return client.networks.get(settings.waha_docker_network).name
        except NotFound as exc:
            raise WahaRuntimeError(
                "DOCKER_NETWORK_NOT_FOUND", 503,
                f"Configured Docker network '{settings.waha_docker_network}' does not exist.",
            ) from exc
    try:
        current = client.containers.get(socket.gethostname())
        current.reload()
        networks = current.attrs.get("NetworkSettings", {}).get("Networks", {})
        for name in networks:
            if name not in {"bridge", "host", "none"}:
                return name
    except (NotFound, DockerException):
        return None
    return None


def _get_or_create_container(api_key: str) -> tuple[str, str | None, int | None]:
    """Return (base URL, network name, host port), creating/reusing one container."""
    client = docker.from_env()
    try:
        client.ping()
        network = _core_network(client)
        try:
            container = client.containers.get(settings.waha_docker_container_name)
            container.reload()
            attached = container.attrs.get("NetworkSettings", {}).get("Networks", {})
            if network and network not in attached:
                client.networks.get(network).connect(
                    container, aliases=[settings.waha_docker_container_name]
                )
                container.reload()
            if container.status != "running":
                container.start()
                container.reload()
        except NotFound:
            try:
                client.volumes.get(settings.waha_docker_volume)
            except NotFound:
                client.volumes.create(
                    name=settings.waha_docker_volume,
                    labels={"io.chasqui.managed-by": "core", "io.chasqui.component": "waha"},
                )
            image = settings.waha_docker_image
            try:
                client.images.get(image)
            except NotFound:
                logger.info("Pulling WAHA image %s", image)
                client.images.pull(image)

            environment = {
                "WHATSAPP_DEFAULT_ENGINE": "GOWS",
                "WAHA_API_KEY": api_key,
                "WAHA_DASHBOARD_USERNAME": "admin",
                "WAHA_DASHBOARD_PASSWORD": secrets.token_urlsafe(32),
            }
            options = {
                "name": settings.waha_docker_container_name,
                "image": image,
                "detach": True,
                "environment": environment,
                "volumes": {settings.waha_docker_volume: {"bind": "/app/.sessions", "mode": "rw"}},
                "restart_policy": {"Name": "unless-stopped"},
                "labels": {
                    "io.chasqui.managed-by": "core",
                    "io.chasqui.component": "waha",
                    "io.chasqui.engine": "GOWS",
                },
                "log_config": docker.types.LogConfig(
                    type="json-file", config={"max-size": "10m", "max-file": "3"}
                ),
            }
            if network:
                options["network"] = network
            else:
                # Native Core dev installs can reach the daemon container via
                # loopback only. The WAHA management API is never public.
                options["ports"] = {"3000/tcp": ("127.0.0.1", None)}
                options["extra_hosts"] = {"host.docker.internal": "host-gateway"}
            try:
                container = client.containers.run(**options)
            except APIError as exc:
                # A different Core worker may have won the create race.
                if getattr(exc, "status_code", None) not in (400, 409):
                    raise
                container = client.containers.get(settings.waha_docker_container_name)
                if container.status != "running":
                    container.start()
            container.reload()

        if network:
            return f"http://{settings.waha_docker_container_name}:3000", network, None
        port = (
            container.attrs.get("NetworkSettings", {})
            .get("Ports", {})
            .get("3000/tcp", [{}])[0]
            .get("HostPort")
        )
        if not port:
            raise WahaRuntimeError(
                "WAHA_PORT_UNAVAILABLE", 502,
                "The managed WAHA container has no private API port mapping.",
            )
        return f"http://127.0.0.1:{port}", None, int(port)
    finally:
        client.close()


async def _wait_until_ready(connection: WahaRuntimeConnection) -> None:
    deadline = asyncio.get_running_loop().time() + settings.waha_start_timeout_seconds
    last_error = "WAHA did not become ready before the startup timeout."
    while asyncio.get_running_loop().time() < deadline:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(
                    f"{connection.base_url}/api/sessions",
                    headers={"X-Api-Key": connection.api_key},
                )
            if response.status_code == 200:
                return
            if response.status_code in (401, 403):
                raise WahaRuntimeError(
                    "WAHA_AUTH_FAILED", 502,
                    "The managed WAHA API rejected its stored authentication key.",
                )
            last_error = f"WAHA health check returned HTTP {response.status_code}."
        except WahaRuntimeError:
            raise
        except httpx.HTTPError as exc:
            last_error = str(exc)
        await asyncio.sleep(1)
    raise WahaRuntimeError(
        "WAHA_START_TIMEOUT", 504,
        f"WAHA did not become ready in time: {last_error}",
    )


async def _cached_connection_ready(connection: WahaRuntimeConnection) -> bool:
    """Avoid Docker Engine calls on each status poll when WAHA is already up."""
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            response = await client.get(
                f"{connection.base_url}/api/sessions",
                headers={"X-Api-Key": connection.api_key},
            )
    except httpx.HTTPError:
        return False
    if response.status_code in (401, 403):
        raise WahaRuntimeError(
            "WAHA_AUTH_FAILED", 502,
            "The managed WAHA API rejected its stored authentication key.",
        )
    return response.status_code == 200


async def ensure_runtime(session: AsyncSession) -> WahaRuntimeConnection:
    """Create or reuse one persistent GOWS container, safe across workers."""
    async with _runtime_lock:
        await session.exec(
            text("SELECT pg_advisory_xact_lock(:lock_id)").bindparams(
                lock_id=_RUNTIME_ADVISORY_LOCK
            )
        )
        runtime = await session.get(WahaRuntime, 1)
        if runtime is None:
            runtime = WahaRuntime(
                id=1,
                api_key=secrets.token_urlsafe(36),
                webhook_secret=secrets.token_urlsafe(36),
            )
            session.add(runtime)
            await session.flush()
        if runtime.base_url:
            cached = WahaRuntimeConnection(
                runtime.base_url, runtime.api_key, runtime.webhook_secret
            )
            if await _cached_connection_ready(cached):
                return cached
        try:
            base_url, _, _ = await asyncio.to_thread(
                _get_or_create_container, runtime.api_key
            )
        except WahaRuntimeError:
            raise
        except Exception as exc:
            raise _docker_error(exc) from exc
        runtime.base_url = base_url
        session.add(runtime)
        connection = WahaRuntimeConnection(
            base_url=base_url,
            api_key=runtime.api_key,
            webhook_secret=runtime.webhook_secret,
        )
        await _wait_until_ready(connection)
        return connection


async def get_runtime_secrets(session: AsyncSession) -> WahaRuntime | None:
    return await session.get(WahaRuntime, 1)


async def get_connection(session: AsyncSession) -> WahaRuntimeConnection:
    runtime = await get_runtime_secrets(session)
    if runtime is None:
        raise WahaRuntimeError(
            "WAHA_NOT_INITIALIZED", 503,
            "The managed WAHA runtime has not been initialized yet.",
        )
    if not runtime.base_url:
        try:
            base_url, _, _ = await asyncio.to_thread(
                _get_or_create_container, runtime.api_key
            )
        except WahaRuntimeError:
            raise
        except Exception as exc:
            raise _docker_error(exc) from exc
        runtime.base_url = base_url
        session.add(runtime)
    return WahaRuntimeConnection(
        runtime.base_url, runtime.api_key, runtime.webhook_secret
    )

