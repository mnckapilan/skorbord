from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from skorbord.catalogue import build
from skorbord.judge import Photo, TagCandidate, TagReading, Verdict, VerdictName

START = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)


class FakeClock:
    """A controllable `now`: call it for the time, `advance` to move it forward."""

    def __init__(self, now: datetime = START) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


class FakeJudge:
    """A judge that never touches the network: records calls, answers with `verdict`."""

    model = "fake-model"

    def __init__(self, verdict: VerdictName = "incorrect", reason: str = "Fake reason") -> None:
        self.verdict: VerdictName = verdict
        self.reason = reason
        self.calls: list[dict[str, Any]] = []
        self.tags: list[TagReading] = []
        self.photo_verdicts: list[Verdict] = []

    async def judge_text(
        self,
        *,
        question: str,
        expected: str,
        accepted: tuple[str, ...],
        criteria: str | None,
        answer: str,
    ) -> Verdict:
        self.calls.append(
            {
                "question": question,
                "expected": expected,
                "accepted": accepted,
                "criteria": criteria,
                "answer": answer,
            }
        )
        return Verdict(verdict=self.verdict, reason=self.reason)

    async def judge_photo(
        self, *, challenge: str, criteria: str | None, photos: Sequence[Photo]
    ) -> Verdict:
        """Answers with the next of `self.photo_verdicts` if any, else `verdict`."""
        self.calls.append(
            {
                "challenge": challenge,
                "criteria": criteria,
                "photo": photos[0].data,
                "mime": photos[0].mime,
                "labels": [p.label for p in photos],
            }
        )
        if self.photo_verdicts:
            return self.photo_verdicts.pop(0)
        return Verdict(verdict=self.verdict, reason=self.reason)

    async def read_tag(
        self,
        *,
        challenge: str,
        criteria: str | None,
        photo: bytes,
        mime: str,
        candidates: list[TagCandidate] | None = None,
    ) -> TagReading:
        """Answers with the next of `self.tags` (a reading per call), else an unreadable tag."""
        self.calls.append(
            {
                "challenge": challenge,
                "criteria": criteria,
                "photo": photo,
                "mime": mime,
                "candidates": candidates,
            }
        )
        if self.tags:
            return self.tags.pop(0)
        return TagReading(status="unreadable", reason="Fake: no tag queued")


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


def create_game(client: TestClient, title: str = "Store Showdown") -> GameCtx:
    r = client.post("/api/games", json={"title": title})
    assert r.status_code == 201
    body = r.json()
    return GameCtx(body["game_id"], body["admin_token"])


def add_team(client: TestClient, game: GameCtx, name: str, **extra: Any) -> dict[str, Any]:
    r = client.post(f"{game.path}/teams", json={"name": name, **extra}, headers=game.admin)
    assert r.status_code == 201, r.text
    team: dict[str, Any] = r.json()
    return team


def join_code(client: TestClient, game_id: str) -> str:
    code: str = client.app.state.db.execute(  # type: ignore[attr-defined]
        "SELECT join_code FROM games WHERE id = ?", (game_id,)
    ).fetchone()[0]
    return code


def join_game(client: TestClient, game_id: str, name: str) -> dict[str, Any]:
    """Join the game with its code: a player in no team yet."""
    r = client.post(f"/api/join/{join_code(client, game_id)}", json={"name": name})
    assert r.status_code == 201, r.text
    session: dict[str, Any] = r.json()
    return session


def join(client: TestClient, team: dict[str, Any], name: str) -> dict[str, Any]:
    """Join the team's game, then pick the team: the session of a player in it."""
    game_id: str = client.app.state.db.execute(  # type: ignore[attr-defined]
        "SELECT game_id FROM teams WHERE id = ?", (team["id"],)
    ).fetchone()[0]
    session = join_game(client, game_id, name)
    r = client.put("/api/me/team", json={"team_id": team["id"]}, headers=bearer(session))
    assert r.status_code == 200, r.text
    return {**session, "team_id": team["id"]}


def bearer(session: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['token']}"}


# --- IKEA catalogue fixtures ---------------------------------------------------------------

BILLY = "00263850"  # single item, self-serve aisle 07 bin 00
CANDLE = "20608733"  # Market Hall, price drop, cheap
MALM = "29006978"  # set: no stock of its own, one package in stock with an aisle
LAMP = "30000001"  # out of stock
MEATBALLS = "40000002"  # no store data at all (food)
COMBO = "50000003"  # set without stock figure; its only package (not a product) is in stock


def _store(
    quantity: int | None, *locs: tuple[str, str | None, str | None], in_range: bool | None = True
) -> dict[str, Any]:
    return {
        "in_range": in_range,
        "quantity": quantity,
        "stock_level": "HIGH_IN_STOCK" if quantity else None,
        "updated": "2026-11-28T11:00:00Z",
        "locations": [
            {"area": a, "division": "X", "aisle": aisle, "bin": bin_} for a, aisle, bin_ in locs
        ],
    }


def catalogue_rows() -> list[dict[str, Any]]:
    """Snapshot rows shaped like scripts/ikea/snapshot.py output."""
    selfserve = "Self serve furniture area"
    return [
        {
            "item_no": BILLY,
            "item_type": "ART",
            "name": "BILLY",
            "type": "Bookcase",
            "measure": "80x28x202 cm",
            "design": "white",
            "price_gbp": 55.0,
            "previous_price_gbp": None,
            "price_tags": [],
            "category_path": ["Storage furniture", "Bookcases"],
            "categories": ["st001", "10382"],
            "rating": 4.5,
            "rating_count": 2148,
            "url": "https://www.ikea.com/gb/en/p/billy-bookcase-white-00263850/",
            "store": _store(122, (selfserve, "07", "00")),
        },
        {
            "item_no": CANDLE,
            "item_type": "ART",
            "name": "HÖKGÖK",
            "type": "Scented candle in glass",
            "design": "Vanilla pale beige",
            "price_gbp": 0.5,
            "previous_price_gbp": 1.0,
            "price_tags": ["NEW_LOWER_PRICE"],
            "offer_family_only": True,
            "category_path": ["Decoration"],
            "categories": ["de001"],
            "store": _store(9880, ("Markethall", None, None), ("Showroom", None, None)),
        },
        {
            "item_no": MALM,
            "item_type": "SPR",
            "name": "MALM",
            "type": "Bed frame, high",
            "price_gbp": 139.0,
            "category_path": ["Beds & mattresses"],
            "store": _store(None, in_range=False),
            "packages": [
                {"item_no": "80261102", "name": None, "store": _store(None, in_range=False)},
                {
                    "item_no": "90124534",
                    "name": "MALM",
                    "type": "Bed frame",
                    "store": _store(253, (selfserve, "51", "16")),
                },
            ],
        },
        {
            "item_no": LAMP,
            "item_type": "ART",
            "name": "FADO",
            "type": "Table lamp",
            "price_gbp": 15.0,
            "category_path": ["Lighting"],
            "store": _store(0, ("Markethall", None, None)),
        },
        {
            "item_no": MEATBALLS,
            "item_type": "ART",
            "name": "HUVUDROLL",
            "type": "Meatballs",
            "price_gbp": 7.95,
            "store": None,
        },
        {
            "item_no": COMBO,
            "item_type": "SPR",
            "name": "JONAXEL",
            "type": "Storage combination",
            "price_gbp": None,
            "store": None,
            "packages": [{"item_no": "60000004", "store": _store(5, (selfserve, "10", "x2"))}],
        },
    ]


CATALOGUE_META = {"date": "2026-11-28", "fetched_at": "2026-11-28T14:27:23+00:00", "store": "144"}


def build_catalogue(path: Path) -> Path:
    build(catalogue_rows(), CATALOGUE_META, path)
    return path
