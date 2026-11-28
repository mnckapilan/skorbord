import asyncio
from collections.abc import AsyncGenerator
from typing import Any, cast

from fastapi import FastAPI, Request

from skorbord.api import events
from skorbord.events import Broker


async def test_stream_hello_then_changed_then_cleanup(app: FastAPI) -> None:
    broker = Broker()
    app.state.broker = broker
    resp = await events(cast(Request, type("R", (), {"app": app})()))
    gen = cast(AsyncGenerator[Any], resp.body_iterator)

    first = await asyncio.wait_for(anext(gen), 1)
    assert first.event == "hello"
    assert broker.subscriber_count == 1

    broker.publish()
    second = await asyncio.wait_for(anext(gen), 1)
    assert second.event == "changed"

    await gen.aclose()
    assert broker.subscriber_count == 0
