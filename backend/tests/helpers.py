from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

START = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)


class FakeClock:
    """A controllable `now`: call it for the time, `advance` to move it forward."""

    def __init__(self, now: datetime = START) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@dataclass(frozen=True)
class GameCtx:
    id: str
    admin_token: str

    @property
    def admin(self) -> dict[str, str]:
        return {"X-Admin-Token": self.admin_token}

    @property
    def path(self) -> str:
        return f"/api/games/{self.id}"


def create_game(client: TestClient, title: str | None = None) -> GameCtx:
    r = client.post("/api/games", json={} if title is None else {"title": title})
    assert r.status_code == 201
    body = r.json()
    return GameCtx(body["game_id"], body["admin_token"])


def add_team(client: TestClient, game: GameCtx, name: str, **extra: Any) -> dict[str, Any]:
    r = client.post(f"{game.path}/teams", json={"name": name, **extra}, headers=game.admin)
    assert r.status_code == 201, r.text
    team: dict[str, Any] = r.json()
    return team


def join(client: TestClient, invite_code: str, name: str) -> dict[str, Any]:
    r = client.post(f"/api/join/{invite_code}", json={"name": name})
    assert r.status_code == 201, r.text
    session: dict[str, Any] = r.json()
    return session


def bearer(session: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['token']}"}
