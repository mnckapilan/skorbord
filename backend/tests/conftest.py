from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from helpers import FakeClock, FakeJudge
from sample_content import SAMPLE
from skorbord.app import create_app
from skorbord.settings import Settings


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def settings(data_dir: Path, tmp_path: Path) -> Settings:
    # static_dir points at a missing dir by default so tests never depend on a frontend build.
    # The key is set explicitly so a real OPENROUTER_API_KEY in the environment is never used.
    # Rate limits are off: tests create many games from one client (test_limits.py turns them on).
    return Settings(
        data_dir=data_dir,
        static_dir=tmp_path / "no-static",
        openrouter_api_key=None,
        rate_limits=False,
    )


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def judge() -> FakeJudge:
    return FakeJudge()


@pytest.fixture
def app(settings: Settings, clock: FakeClock, judge: FakeJudge) -> FastAPI:
    return create_app(settings, clock=clock, judge=judge, content=SAMPLE)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:  # context manager runs lifespan
        yield c
