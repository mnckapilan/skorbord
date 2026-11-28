import pytest
from fastapi.testclient import TestClient

from skorbord.settings import DEFAULT_ADMIN_KEY, Settings


def test_health(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_openapi_available_and_typed(client: TestClient) -> None:
    r = client.get("/openapi.json")
    assert r.status_code == 200
    spec = r.json()
    assert {"/api/health", "/api/games/{game_id}", "/api/events"} <= set(spec["paths"])
    game_schema = spec["paths"]["/api/games/{game_id}"]["get"]["responses"]["200"]["content"]
    assert "GameView" in game_schema["application/json"]["schema"]["$ref"]


def test_startup_creates_data_dir_and_db(client: TestClient, settings: Settings) -> None:
    assert settings.db_path.is_file()
    assert settings.photos_dir.is_dir()


def test_settings_defaults_and_warning(caplog: pytest.LogCaptureFixture) -> None:
    s = Settings()
    assert s.admin_key.get_secret_value() == DEFAULT_ADMIN_KEY
    assert DEFAULT_ADMIN_KEY not in repr(s)


def test_insecure_default_logs_warning(caplog: pytest.LogCaptureFixture) -> None:
    Settings().warn_if_insecure()
    assert "insecure default" in caplog.text


def test_custom_admin_key_no_warning(caplog: pytest.LogCaptureFixture) -> None:
    Settings(admin_key="s3cret").warn_if_insecure()  # type: ignore[arg-type]
    assert "insecure default" not in caplog.text


def test_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATA_DIR", "/data")
    monkeypatch.setenv("ADMIN_KEY", "abc")
    s = Settings()
    assert str(s.data_dir) == "/data"
    assert s.admin_key.get_secret_value() == "abc"
