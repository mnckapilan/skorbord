import asyncio
from collections.abc import AsyncGenerator
from typing import Any, cast

from fastapi import FastAPI, Request

from skorbord.api import _ping, events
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


async def test_keepalive_is_a_named_event(app: FastAPI) -> None:
    # SSE comments are invisible to JavaScript; the client's watchdog needs to see the pings.
    app.state.broker = Broker()
    resp = await events(cast(Request, type("R", (), {"app": app})()))
    assert resp.ping_interval == 15
    assert resp.ping_message_factory is _ping
    ping = _ping()
    assert ping.event == "ping"
    assert ping.data  # an event with empty data is never dispatched by EventSource
    await cast(AsyncGenerator[Any], resp.body_iterator).aclose()
