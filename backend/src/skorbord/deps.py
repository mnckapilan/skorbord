"""FastAPI dependencies exposing app state (db, content, broker, clock)."""

import sqlite3
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request

from skorbord.catalogue import Catalogue, CatalogueStore
from skorbord.events import Broker
from skorbord.guard import Budget
from skorbord.judge import Judge
from skorbord.schema import Content
from skorbord.settings import Settings


def get_db(request: Request) -> sqlite3.Connection:
    conn: sqlite3.Connection = request.app.state.db
    return conn


def get_content(request: Request) -> Content:
    content: Content = request.app.state.content
    return content


def get_broker(request: Request) -> Broker:
    broker: Broker = request.app.state.broker
    return broker


def get_judge(request: Request) -> Judge:
    judge: Judge = request.app.state.judge
    return judge


def get_budget(request: Request) -> Budget:
    budget: Budget = request.app.state.budget
    return budget


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_catalogue_store(request: Request) -> CatalogueStore:
    store: CatalogueStore = request.app.state.catalogue
    return store


def get_catalogue(request: Request) -> Catalogue | None:
    return get_catalogue_store(request).current


def get_now(request: Request) -> datetime:
    now: datetime = request.app.state.clock()
    return now


Db = Annotated[sqlite3.Connection, Depends(get_db)]
ContentDep = Annotated[Content, Depends(get_content)]
BrokerDep = Annotated[Broker, Depends(get_broker)]
JudgeDep = Annotated[Judge, Depends(get_judge)]
BudgetDep = Annotated[Budget, Depends(get_budget)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
Now = Annotated[datetime, Depends(get_now)]
CatalogueStoreDep = Annotated[CatalogueStore, Depends(get_catalogue_store)]
CatalogueDep = Annotated[Catalogue | None, Depends(get_catalogue)]
