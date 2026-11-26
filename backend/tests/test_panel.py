from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flowpilot.config import get_settings
from flowpilot.main import create_app


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def panel_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(
        "<!doctype html><html><body><div id='root'>FlowPilot</div></body></html>",
        encoding="utf-8",
    )
    (assets / "app-abc.js").write_text("console.log('flowpilot');", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("GIZLI_ICERIK", encoding="utf-8")
    return dist


def test_panel_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLOWPILOT_PANEL_DIR", "")
    client = TestClient(create_app())
    assert client.get("/").status_code == 404
    assert client.get("/giris").status_code == 404
    assert client.get("/health").status_code == 200


def test_panel_missing_index_raises_on_startup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    monkeypatch.setenv("FLOWPILOT_PANEL_DIR", str(empty_dir))
    with pytest.raises(RuntimeError, match="index.html"):
        create_app()

    monkeypatch.setenv("FLOWPILOT_PANEL_DIR", str(tmp_path / "nonexistent"))
    with pytest.raises(RuntimeError, match="index.html"):
        create_app()


def test_panel_serves_root_spa_assets_and_cache_headers(
    monkeypatch: pytest.MonkeyPatch, panel_dist: Path
) -> None:
    monkeypatch.setenv("FLOWPILOT_PANEL_DIR", str(panel_dist))
    client = TestClient(create_app())

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "text/html" in root_resp.headers["content-type"]
    assert "FlowPilot" in root_resp.text
    assert "no-cache" in root_resp.headers["cache-control"]
    assert "no-store" in root_resp.headers["cache-control"]

    for spa_path in ("/giris", "/eposta/123e4567-e89b-12d3-a456-426614174000"):
        spa_resp = client.get(spa_path)
        assert spa_resp.status_code == 200
        assert "text/html" in spa_resp.headers["content-type"]
        assert "FlowPilot" in spa_resp.text
        assert "no-cache" in spa_resp.headers["cache-control"]

    asset_resp = client.get("/assets/app-abc.js")
    assert asset_resp.status_code == 200
    assert "javascript" in asset_resp.headers["content-type"]
    assert "console.log('flowpilot');" in asset_resp.text
    assert "immutable" in asset_resp.headers["cache-control"]
    assert "max-age=31536000" in asset_resp.headers["cache-control"]


def test_panel_keeps_api_and_health_routes(
    monkeypatch: pytest.MonkeyPatch, panel_dist: Path
) -> None:
    monkeypatch.setenv("FLOWPILOT_PANEL_DIR", str(panel_dist))
    client = TestClient(create_app())

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    auth_cfg = client.get("/api/auth/config")
    assert auth_cfg.status_code == 200
    assert "demo_mode" in auth_cfg.json()

    not_found_get = client.get("/api/yok")
    assert not_found_get.status_code == 404
    assert not_found_get.json() == {"detail": "Not Found"}

    not_found_post = client.post("/api/yok")
    assert not_found_post.status_code == 404
    assert not_found_post.json() == {"detail": "Not Found"}


def test_panel_returns_404_for_missing_assets_and_files(
    monkeypatch: pytest.MonkeyPatch, panel_dist: Path
) -> None:
    monkeypatch.setenv("FLOWPILOT_PANEL_DIR", str(panel_dist))
    client = TestClient(create_app())

    for missing in ("/assets/app-OLD.js", "/assets/yok", "/favicon.ico", "/robots.txt"):
        resp = client.get(missing)
        assert resp.status_code == 404

    # Ara parçada nokta içeren SPA yolu uzantı sayılmaz; index.html döner.
    # (Son parçadaki nokta ise dosya uzantısı sayılarak 404 döner.)
    dotted_spa = client.get("/v1.0/ayarlar")
    assert dotted_spa.status_code == 200
    assert "text/html" in dotted_spa.headers["content-type"]
    assert "FlowPilot" in dotted_spa.text


def test_panel_blocks_path_traversal(monkeypatch: pytest.MonkeyPatch, panel_dist: Path) -> None:
    monkeypatch.setenv("FLOWPILOT_PANEL_DIR", str(panel_dist))
    client = TestClient(create_app())

    for bad_path in (
        "/%2e%2e/secret.txt",
        "/assets/%2e%2e/%2e%2e/secret.txt",
        "/%2e%2e%5csecret.txt",
        "/C:/Windows/win.ini",
    ):
        resp = client.get(bad_path)
        assert resp.status_code == 404
        assert "GIZLI_ICERIK" not in resp.text
