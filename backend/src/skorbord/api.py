"""HTTP API (mounted at /api)."""

from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sse_starlette import EventSourceResponse, ServerSentEvent

from skorbord.events import Broker
from skorbord.schema import Game, PublicGame

router = APIRouter(prefix="/api")


class Health(BaseModel):
    status: str = "ok"


@router.get("/health")
async def health() -> Health:
    return Health()


@router.get("/game")
async def get_game(request: Request) -> PublicGame:
    game: Game = request.app.state.game
    return game.public()


@router.get("/events", response_class=EventSourceResponse, response_model=None)
async def events(request: Request) -> EventSourceResponse:
    broker: Broker = request.app.state.broker

    async def stream() -> AsyncIterator[ServerSentEvent]:
        queue = broker.subscribe()
        try:
            yield ServerSentEvent(event="hello", data="ok")
            while True:
                await queue.get()
                yield ServerSentEvent(event="changed", data="changed")
        finally:
            broker.unsubscribe(queue)

    return EventSourceResponse(stream(), ping=15)
