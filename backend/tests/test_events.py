import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from skorbord.events import Broker


async def test_publish_reaches_subscriber() -> None:
    broker = Broker()
    q = broker.subscribe()
    broker.publish()
    assert await asyncio.wait_for(q.get(), 1) == "changed"


async def test_multiple_subscribers_all_notified() -> None:
    broker = Broker()
    qs = [broker.subscribe() for _ in range(3)]
    assert broker.subscriber_count == 3
    broker.publish()
    assert [await asyncio.wait_for(q.get(), 1) for q in qs] == ["changed"] * 3


async def test_unsubscribe_stops_delivery_and_cleans_up() -> None:
    broker = Broker()
    a, b = broker.subscribe(), broker.subscribe()
    broker.unsubscribe(a)
    broker.unsubscribe(a)  # idempotent
    assert broker.subscriber_count == 1
    broker.publish()
    assert a.empty()
    assert b.get_nowait() == "changed"
    broker.unsubscribe(b)
    assert broker.subscriber_count == 0


async def test_publish_without_subscribers_is_noop() -> None:
    Broker().publish()


async def test_pings_coalesce_for_slow_subscriber() -> None:
    broker = Broker()
    q = broker.subscribe()
    for _ in range(5):
        broker.publish()
    assert q.qsize() == 1


def test_app_has_broker(app: FastAPI, client: TestClient) -> None:
    assert isinstance(app.state.broker, Broker)
    assert app.state.broker.subscriber_count == 0


def test_events_route_registered(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert "get" in schema["paths"]["/api/events"]
