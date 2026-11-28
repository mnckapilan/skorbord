"""The app shares one SQLite connection, so every use of it must run on the event loop thread.

FastAPI runs a sync (`def`) endpoint or dependency in its thread pool. One that takes the
connection would use it from another thread while the loop uses it too, which corrupts results
(rows from another query, `InterfaceError`, a game that is suddenly "not found"). So anything
that depends on `get_db` must be `async def`.
"""

import inspect

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from skorbord.api import router
from skorbord.deps import get_db


def _sync_db_users(dependant: Dependant, found: set[str]) -> None:
    for sub in dependant.dependencies:
        call = dependant.call
        if sub.call is get_db and call is not None and not inspect.iscoroutinefunction(call):
            found.add(call.__qualname__)
        _sync_db_users(sub, found)


def test_everything_that_takes_the_db_runs_on_the_event_loop(app: FastAPI) -> None:
    found: set[str] = set()
    # Included routers are nested in `app.routes`, so walk the API router itself as well.
    routes = [r for r in [*app.routes, *router.routes] if isinstance(r, APIRoute)]
    assert len(routes) > 20
    for route in routes:
        _sync_db_users(route.dependant, found)
    assert found == set()
