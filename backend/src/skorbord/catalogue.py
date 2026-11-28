"""IKEA catalogue: a read-only SQLite file kept next to the game DB, never inside it.

This is reference data, not game data. It is built offline from a snapshot made by
`scripts/ikea/snapshot.py` (`python -m skorbord.catalogue build <snapshot dir>`), uploaded
by the operator (`PUT /api/catalogue`), and replaced in one step. The game DB's migrations
never touch it. The file carries its own format version (`PRAGMA user_version`); a file in
the wrong format is rejected instead of migrated.

Judging reads it (judging.py) when an answer arrives and stores the verdict once, with the
item and price it matched, so uploading a new snapshot never changes a decided answer.
"""

import argparse
import json
import logging
import os
import re
import sqlite3
import unicodedata
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from skorbord.models import CatalogueItem, CatalogueLocation, CataloguePackage, CatalogueStatus

logger = logging.getLogger(__name__)

FORMAT_VERSION = 1

SCHEMA = """
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- One row per catalogue item; `raw` keeps the snapshot's full record as JSON.
CREATE TABLE products (
    item_no TEXT PRIMARY KEY,
    item_type TEXT NOT NULL,          -- ART (single item) or SPR (set)
    name TEXT,
    type TEXT,
    measure TEXT,
    design TEXT,
    price_gbp REAL,
    previous_price_gbp REAL,
    offer TEXT,
    offer_family_only INTEGER NOT NULL DEFAULT 0,
    category TEXT,                    -- top-level category name
    product_area TEXT,
    rating REAL,
    rating_count INTEGER,
    badge TEXT,
    online_sellable INTEGER,
    last_chance INTEGER,
    variant_of TEXT,
    url TEXT,
    image TEXT,
    search TEXT NOT NULL,             -- name, type and design folded by fold() for search
    raw TEXT NOT NULL
);

CREATE TABLE product_categories (
    item_no TEXT NOT NULL REFERENCES products(item_no),
    category TEXT NOT NULL,           -- category id, e.g. st001, 10382
    PRIMARY KEY (item_no, category)
);
CREATE INDEX idx_product_categories_category ON product_categories (category);

CREATE TABLE price_tags (
    item_no TEXT NOT NULL REFERENCES products(item_no),
    tag TEXT NOT NULL,                -- e.g. NEW_LOWER_PRICE, NEW_PRODUCT
    PRIMARY KEY (item_no, tag)
);

-- Stock at the snapshot's store, for products and for set packages (which may not be products).
CREATE TABLE stock (
    item_no TEXT PRIMARY KEY,
    in_range INTEGER,
    quantity INTEGER,
    stock_level TEXT,
    updated TEXT
);

CREATE TABLE locations (
    item_no TEXT NOT NULL,
    seq INTEGER NOT NULL,
    area TEXT,
    division TEXT,
    aisle TEXT,
    bin TEXT,
    PRIMARY KEY (item_no, seq)
);
CREATE INDEX idx_locations_aisle ON locations (aisle, bin);

CREATE TABLE packages (
    set_item_no TEXT NOT NULL REFERENCES products(item_no),
    seq INTEGER NOT NULL,
    package_item_no TEXT NOT NULL,
    name TEXT,
    type TEXT,
    PRIMARY KEY (set_item_no, seq)
);
"""

_NON_DIGIT = re.compile(r"\D")


def fold(text: str) -> str:
    """Lowercase without accents, so 'hokgok' and 'HÖKGÖK' match (SQLite LIKE is ASCII-only)."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def normalize_item_no(text: str) -> str | None:
    """'002.638.50', 'S29006978' or ' 00263850 ' -> '00263850'; None unless 8 digits."""
    digits = _NON_DIGIT.sub("", text)
    return digits if len(digits) == 8 else None


def format_item_no(item_no: str) -> str:
    """'60477037' -> '604.770.37', as printed on price tags."""
    return f"{item_no[:3]}.{item_no[3:6]}.{item_no[6:]}" if len(item_no) == 8 else item_no


def item_summary(item: CatalogueItem, full: bool = False) -> str:
    """'NOJIG Organiser · £0.25'; with `full`, also design, size, stock and aisles."""
    price = "no price" if item.price_gbp is None else f"£{item.price_gbp:.2f}"
    name = " ".join(w for w in (item.name, item.type) if w) or item.item_no
    if not full:
        return f"{name} · {price}"
    parts = [name, item.design, item.measure, price]
    if item.quantity is not None:
        parts.append(f"{item.quantity} in stock")
    aisles = [
        f"aisle {loc.aisle}/{loc.bin}" if loc.bin else f"aisle {loc.aisle}"
        for loc in [*item.locations, *(loc for p in item.packages for loc in p.locations)]
        if loc.aisle
    ]
    parts.extend(dict.fromkeys(aisles))
    return ", ".join(p for p in parts if p)


# --- build ---------------------------------------------------------------------------------


def _bool(v: Any) -> int | None:
    return None if v is None else int(bool(v))


def _insert_stock(conn: sqlite3.Connection, item_no: str, store: Mapping[str, Any] | None) -> None:
    if not store:
        return
    conn.execute(
        "INSERT OR REPLACE INTO stock VALUES (?, ?, ?, ?, ?)",
        (
            item_no,
            _bool(store.get("in_range")),
            store.get("quantity"),
            store.get("stock_level"),
            store.get("updated"),
        ),
    )
    conn.execute("DELETE FROM locations WHERE item_no = ?", (item_no,))
    conn.executemany(
        "INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?)",
        [
            (item_no, i, loc.get("area"), loc.get("division"), loc.get("aisle"), loc.get("bin"))
            for i, loc in enumerate(store.get("locations") or [])
        ],
    )


def build(rows: Iterable[Mapping[str, Any]], meta: Mapping[str, str], path: Path) -> int:
    """Write a fresh catalogue DB at `path` from snapshot rows; returns the product count."""
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        conn.executescript(SCHEMA)
        conn.execute("BEGIN")
        count = 0
        for r in rows:
            no = r["item_no"]
            conn.execute(
                "INSERT INTO products VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    no,
                    r["item_type"],
                    r.get("name"),
                    r.get("type"),
                    r.get("measure"),
                    r.get("design"),
                    r.get("price_gbp"),
                    r.get("previous_price_gbp"),
                    r.get("offer"),
                    int(bool(r.get("offer_family_only"))),
                    (r.get("category_path") or [None])[0],
                    r.get("product_area"),
                    r.get("rating"),
                    r.get("rating_count"),
                    r.get("badge"),
                    _bool(r.get("online_sellable")),
                    _bool(r.get("last_chance")),
                    r.get("variant_of"),
                    r.get("url"),
                    r.get("image"),
                    fold(" ".join(r.get(k) or "" for k in ("name", "type", "design"))),
                    json.dumps(r, ensure_ascii=False),
                ),
            )
            conn.executemany(
                "INSERT OR IGNORE INTO product_categories VALUES (?, ?)",
                [(no, c) for c in r.get("categories") or []],
            )
            conn.executemany(
                "INSERT OR IGNORE INTO price_tags VALUES (?, ?)",
                [(no, t) for t in r.get("price_tags") or []],
            )
            _insert_stock(conn, no, r.get("store"))
            for i, pkg in enumerate(r.get("packages") or []):
                conn.execute(
                    "INSERT INTO packages VALUES (?, ?, ?, ?, ?)",
                    (no, i, pkg["item_no"], pkg.get("name"), pkg.get("type")),
                )
                _insert_stock(conn, pkg["item_no"], pkg.get("store"))
            count += 1
        meta_rows = [*meta.items(), ("products", str(count))]
        conn.executemany("INSERT INTO meta VALUES (?, ?)", meta_rows)
        conn.execute(f"PRAGMA user_version = {FORMAT_VERSION}")
        conn.execute("COMMIT")
        conn.execute("VACUUM")
    finally:
        conn.close()
    return count


# --- read ----------------------------------------------------------------------------------


class InvalidCatalogueError(Exception):
    pass


def _opt_bool(v: int | None) -> bool | None:
    return None if v is None else bool(v)


class Catalogue:
    """A read-only connection to one catalogue file."""

    def __init__(self, path: Path) -> None:
        conn = sqlite3.connect(
            f"{path.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False
        )
        conn.row_factory = sqlite3.Row
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            rows = conn.execute("SELECT key, value FROM meta") if version == FORMAT_VERSION else []
            meta = {r["key"]: r["value"] for r in rows}
        except sqlite3.DatabaseError as e:
            conn.close()
            raise InvalidCatalogueError(str(e)) from e
        if version != FORMAT_VERSION:
            conn.close()
            raise InvalidCatalogueError(f"format version {version}, expected {FORMAT_VERSION}")
        self._conn = conn
        self.meta = meta

    def close(self) -> None:
        self._conn.close()

    def status(self, referenced: Iterable[str] = ()) -> CatalogueStatus:
        return CatalogueStatus(
            loaded=True,
            snapshot_date=self.meta.get("date"),
            fetched_at=self.meta.get("fetched_at"),
            store=self.meta.get("store"),
            products=int(self.meta.get("products", "0")),
            missing_items=sorted({n for n in referenced if self.item(n) is None}),
        )

    def _locations(self, item_no: str) -> list[CatalogueLocation]:
        rows = self._conn.execute(
            "SELECT area, aisle, bin FROM locations WHERE item_no = ? ORDER BY seq", (item_no,)
        )
        return [CatalogueLocation(area=r["area"], aisle=r["aisle"], bin=r["bin"]) for r in rows]

    def _stock(self, item_no: str) -> sqlite3.Row | None:
        row: sqlite3.Row | None = self._conn.execute(
            "SELECT * FROM stock WHERE item_no = ?", (item_no,)
        ).fetchone()
        return row

    def _item(self, p: sqlite3.Row) -> CatalogueItem:
        no = p["item_no"]
        stock = self._stock(no)
        packages = []
        for k in self._conn.execute(
            "SELECT package_item_no, name, type FROM packages WHERE set_item_no = ? ORDER BY seq",
            (no,),
        ):
            k_no = k["package_item_no"]
            k_stock = self._stock(k_no)
            packages.append(
                CataloguePackage(
                    item_no=k_no,
                    name=k["name"],
                    type=k["type"],
                    quantity=k_stock["quantity"] if k_stock else None,
                    locations=self._locations(k_no),
                )
            )
        return CatalogueItem(
            item_no=no,
            item_type=p["item_type"],
            name=p["name"],
            type=p["type"],
            measure=p["measure"],
            design=p["design"],
            price_gbp=p["price_gbp"],
            previous_price_gbp=p["previous_price_gbp"],
            category=p["category"],
            rating=p["rating"],
            rating_count=p["rating_count"],
            url=p["url"],
            image=p["image"],
            in_range=_opt_bool(stock["in_range"]) if stock else None,
            quantity=stock["quantity"] if stock else None,
            stock_level=stock["stock_level"] if stock else None,
            locations=self._locations(no),
            packages=packages,
        )

    def item(self, item_no: str) -> CatalogueItem | None:
        no = normalize_item_no(item_no)
        if no is None:
            return None
        p = self._conn.execute("SELECT * FROM products WHERE item_no = ?", (no,)).fetchone()
        return None if p is None else self._item(p)

    def search(self, query: str, limit: int = 20) -> list[CatalogueItem]:
        """By item number, else by name or type; items in stock at the store first."""
        if (hit := self.item(query)) is not None:
            return [hit]
        words = fold(query).split()
        if not words:
            return []
        where = " AND ".join("p.search LIKE ? ESCAPE '\\'" for _ in words)
        params: list[Any] = [f"%{_escape_like(w)}%" for w in words]
        rows = self._conn.execute(
            f"SELECT p.* FROM products p LEFT JOIN stock s ON s.item_no = p.item_no "
            f"WHERE {where} ORDER BY coalesce(s.quantity, 0) > 0 DESC, p.name, p.item_no "
            f"LIMIT ?",
            [*params, limit],
        )
        return [self._item(p) for p in rows]


def _escape_like(word: str) -> str:
    return word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class CatalogueStore:
    """Owns the catalogue file on disk and the open `Catalogue` (if any)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.current: Catalogue | None = None

    def load(self) -> None:
        if not self.path.exists():
            logger.info("no IKEA catalogue at %s; item-based challenges need the host", self.path)
            return
        try:
            self.current = Catalogue(self.path)
        except InvalidCatalogueError as e:
            logger.warning("ignoring IKEA catalogue at %s: %s", self.path, e)

    def replace(self, candidate: Path) -> Catalogue:
        """Validate `candidate` (same directory as `path`), then swap it in atomically."""
        try:
            Catalogue(candidate).close()
        except InvalidCatalogueError:
            candidate.unlink(missing_ok=True)
            raise
        old = self.current
        os.replace(candidate, self.path)
        self.current = Catalogue(self.path)
        if old is not None:
            old.close()
        return self.current

    def close(self) -> None:
        if self.current is not None:
            self.current.close()
            self.current = None


# --- CLI -----------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m skorbord.catalogue")
    sub = ap.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build ikea.db from a snapshot directory")
    b.add_argument("snapshot", type=Path, help="e.g. data/ikea/latest")
    b.add_argument("-o", "--out", type=Path, help="default: <snapshot>/ikea.db")
    args = ap.parse_args(argv)

    snap: Path = args.snapshot
    out: Path = args.out or snap / "ikea.db"
    stats = json.loads((snap / "stats.json").read_text())
    rows = json.loads((snap / "products.json").read_text())
    meta = {k: str(stats[k]) for k in ("date", "fetched_at", "store")}
    tmp = out.with_suffix(".tmp")
    count = build(rows, meta, tmp)
    os.replace(tmp, out)
    print(f"{count} products -> {out}")


if __name__ == "__main__":  # pragma: no cover
    main()
