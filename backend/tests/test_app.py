from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient

from app import main as main_module
from app.main import app


def test_health_endpoint_returns_request_id() -> None:
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.headers.get("X-Request-ID")


def _capture_uvicorn_run(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    captured: dict[str, Any] = {}

    def fake_run(target: Any, **kwargs: Any) -> None:
        captured["target"] = target
        captured.update(kwargs)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    return captured


def test_dev_server_uses_configured_host_port_and_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_uvicorn_run(monkeypatch)
    monkeypatch.setattr(main_module.settings, "uvicorn_loop", "asyncio:SelectorEventLoop")

    main_module.run_dev_server()

    assert captured["target"] is main_module.app
    assert captured["host"] == main_module.settings.host
    assert captured["port"] == main_module.settings.port
    assert captured["loop"] == "asyncio:SelectorEventLoop"


def test_dev_server_uses_import_string_when_reload_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_uvicorn_run(monkeypatch)
    monkeypatch.setattr(main_module.settings, "uvicorn_reload", True)

    main_module.run_dev_server()

    assert captured["target"] == "app.main:app"
    assert captured["reload"] is True
