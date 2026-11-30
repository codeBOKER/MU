"""Docker lifecycle tests for the Core-managed WAHA container."""

from types import SimpleNamespace

import docker
import pytest

from app.core.config import settings
from app.services import waha_manager


class MissingContainer(Exception):
    pass


class FakeContainer:
    def __init__(self, status="running", host_port="39123", networks=None):
        self.status = status
        self.name = "chasqui-waha"
        self.attrs = {
            "NetworkSettings": {
                "Ports": {"3000/tcp": [{"HostPort": host_port}]},
                "Networks": networks or {},
            }
        }
        self.started = False

    def reload(self):
        return None

    def start(self):
        self.status = "running"
        self.started = True


def client_stub(*, container=None, create=None, image_missing=False, volume_missing=False):
    recorded = {"run": None, "pulled": [], "volume": [], "connected": []}

    def get_container(name):
        if container is None:
            raise MissingContainer(name)
        return container

    class Images:
        def get(self, name):
            if image_missing:
                raise MissingContainer(name)
            return object()

        def pull(self, name):
            recorded["pulled"].append(name)

    class Volumes:
        def get(self, name):
            if volume_missing:
                raise MissingContainer(name)
            return object()

        def create(self, **kwargs):
            recorded["volume"].append(kwargs)

    class Containers:
        def get(self, name):
            return get_container(name)

        def run(self, **kwargs):
            recorded["run"] = kwargs
            return create

    fake = SimpleNamespace(
        ping=lambda: True,
        close=lambda: None,
        containers=Containers(),
        images=Images(),
        volumes=Volumes(),
        networks=SimpleNamespace(
            get=lambda name: SimpleNamespace(
                name=name,
                connect=lambda c, aliases: recorded["connected"].append((c, aliases)),
            )
        ),
    )
    return fake, recorded


def test_reuses_running_managed_container(monkeypatch):
    container = FakeContainer(status="running")
    client, recorded = client_stub(container=container)
    monkeypatch.setattr(waha_manager.docker, "from_env", lambda: client)
    monkeypatch.setattr(waha_manager, "NotFound", MissingContainer)
    monkeypatch.setattr(waha_manager, "_core_network", lambda _: None)

    base_url, network, port = waha_manager._get_or_create_container("api-secret")

    assert base_url == "http://127.0.0.1:39123"
    assert network is None
    assert port == 39123
    assert container.started is False
    assert recorded["run"] is None


def test_starts_stopped_container_and_attaches_to_core_network(monkeypatch):
    container = FakeContainer(status="created", networks={})
    client, recorded = client_stub(container=container)
    monkeypatch.setattr(waha_manager.docker, "from_env", lambda: client)
    monkeypatch.setattr(waha_manager, "NotFound", MissingContainer)
    monkeypatch.setattr(waha_manager, "_core_network", lambda _: "hala_default")

    base_url, network, port = waha_manager._get_or_create_container("api-secret")

    assert base_url == "http://chasqui-waha:3000"
    assert network == "hala_default"
    assert port is None
    assert container.started is True
    assert recorded["connected"] == [(container, ["chasqui-waha"])]


def test_pulls_pinned_image_and_creates_persistent_private_container(monkeypatch):
    container = FakeContainer()
    client, recorded = client_stub(
        create=container,
        image_missing=True,
        volume_missing=True,
    )
    monkeypatch.setattr(waha_manager.docker, "from_env", lambda: client)
    monkeypatch.setattr(waha_manager, "NotFound", MissingContainer)
    monkeypatch.setattr(waha_manager, "_core_network", lambda _: None)
    monkeypatch.setattr(settings, "waha_docker_image", "devlikeapro/waha:gows-2026.10.1")

    waha_manager._get_or_create_container("api-secret")

    assert recorded["pulled"] == ["devlikeapro/waha:gows-2026.10.1"]
    assert recorded["volume"][0]["name"] == settings.waha_docker_volume
    options = recorded["run"]
    assert options["environment"]["WHATSAPP_DEFAULT_ENGINE"] == "GOWS"
    assert options["environment"]["WAHA_API_KEY"] == "api-secret"
    assert options["ports"] == {"3000/tcp": ("127.0.0.1", None)}
    assert options["volumes"][settings.waha_docker_volume]["bind"] == "/app/.sessions"
    assert options["restart_policy"] == {"Name": "unless-stopped"}


def test_docker_unavailable_maps_to_actionable_error(monkeypatch):
    mapped = waha_manager._docker_error(docker.errors.DockerException("socket missing"))
    assert mapped.code == "DOCKER_UNAVAILABLE"
    assert mapped.status_code == 503
