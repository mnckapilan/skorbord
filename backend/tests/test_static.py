from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from skorbord.app import create_app
from skorbord.settings import Settings


@pytest.fixture
def static_client(tmp_path: Path) -> Iterator[TestClient]:
    static = tmp_path / "dist"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>INDEX</html>")
    (static / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("nope")
    settings = Settings(data_dir=tmp_path / "data", static_dir=static)
    with TestClient(create_app(settings)) as c:
        yield c


def test_missing_static_dir_is_skipped(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 200
    assert client.get("/").status_code == 404


def test_serves_index_and_assets(static_client: TestClient) -> None:
    assert "INDEX" in static_client.get("/").text
    assert static_client.get("/assets/app.js").text == "console.log(1)"


def test_spa_fallback(static_client: TestClient) -> None:
    r = static_client.get("/some/client/route")
    assert r.status_code == 200
    assert "INDEX" in r.text


def test_api_not_shadowed(static_client: TestClient) -> None:
    assert static_client.get("/api/health").json() == {"status": "ok"}
    assert static_client.get("/api/nope").status_code == 404
    assert static_client.get("/api").status_code == 404
    assert "paths" in static_client.get("/openapi.json").json()


def test_no_path_traversal(static_client: TestClient) -> None:
    r = static_client.get("/..%2Fsecret.txt")
    assert "nope" not in r.text


def test_static_dir_without_index_404(tmp_path: Path) -> None:
    static = tmp_path / "dist"
    static.mkdir()
    settings = Settings(data_dir=tmp_path / "data", static_dir=static)
    with TestClient(create_app(settings)) as c:
        assert c.get("/anything").status_code == 404
