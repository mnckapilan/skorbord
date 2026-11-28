import json
import logging
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from helpers import (
    BILLY,
    CANDLE,
    CATALOGUE_META,
    COMBO,
    LAMP,
    MALM,
    MEATBALLS,
    build_catalogue,
    catalogue_rows,
)
from skorbord.catalogue import (
    FORMAT_VERSION,
    Catalogue,
    CatalogueStore,
    InvalidCatalogueError,
    main,
    normalize_item_no,
)


@pytest.fixture
def cat(tmp_path: Path) -> Iterator[Catalogue]:
    c = Catalogue(build_catalogue(tmp_path / "ikea.db"))
    yield c
    c.close()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("00263850", "00263850"),
        ("002.638.50", "00263850"),
        (" S29006978 ", "29006978"),
        ("2638", None),
        ("002638500", None),
        ("", None),
    ],
)
def test_normalize_item_no(raw: str, expected: str | None) -> None:
    assert normalize_item_no(raw) == expected


def test_item_fields(cat: Catalogue) -> None:
    billy = cat.item("002.638.50")
    assert billy is not None
    assert (billy.item_no, billy.item_type, billy.name, billy.type) == (
        BILLY,
        "ART",
        "BILLY",
        "Bookcase",
    )
    assert (billy.price_gbp, billy.category, billy.quantity, billy.in_range) == (
        55.0,
        "Storage furniture",
        122,
        True,
    )
    assert billy.stock_level == "HIGH_IN_STOCK"
    assert [(loc.area, loc.aisle, loc.bin) for loc in billy.locations] == [
        ("Self serve furniture area", "07", "00")
    ]
    assert billy.packages == []
    candle = cat.item(CANDLE)
    assert candle is not None
    assert candle.previous_price_gbp == 1.0
    assert [loc.area for loc in candle.locations] == ["Markethall", "Showroom"]


def test_item_unknown_or_malformed(cat: Catalogue) -> None:
    assert cat.item("99999999") is None
    assert cat.item("billy") is None


def test_item_without_store_data(cat: Catalogue) -> None:
    meatballs = cat.item(MEATBALLS)
    assert meatballs is not None
    assert (meatballs.in_range, meatballs.quantity, meatballs.locations) == (None, None, [])


def test_set_packages(cat: Catalogue) -> None:
    malm = cat.item(MALM)
    assert malm is not None
    assert (malm.item_type, malm.in_range, malm.quantity) == ("SPR", False, None)
    assert [(p.item_no, p.name, p.quantity) for p in malm.packages] == [
        ("80261102", None, None),
        ("90124534", "MALM", 253),
    ]
    assert [(loc.aisle, loc.bin) for loc in malm.packages[1].locations] == [("51", "16")]
    # A package that is not itself a product is still looked up for stock and aisle.
    combo = cat.item(COMBO)
    assert combo is not None
    assert combo.packages[0].quantity == 5
    assert cat.item("60000004") is None


def test_raw_record_kept(tmp_path: Path) -> None:
    path = build_catalogue(tmp_path / "ikea.db")
    conn = sqlite3.connect(path)
    raw = conn.execute("SELECT raw FROM products WHERE item_no = ?", (BILLY,)).fetchone()[0]
    tags = conn.execute("SELECT tag FROM price_tags WHERE item_no = ?", (CANDLE,)).fetchall()
    cats = conn.execute(
        "SELECT category FROM product_categories WHERE item_no = ?", (BILLY,)
    ).fetchall()
    conn.close()
    assert json.loads(raw) == catalogue_rows()[0]
    assert tags == [("NEW_LOWER_PRICE",)]
    assert sorted(c for (c,) in cats) == ["10382", "st001"]


def test_search(cat: Catalogue) -> None:
    assert [i.item_no for i in cat.search("002.638.50")] == [BILLY]
    assert [i.item_no for i in cat.search("billy")] == [BILLY]
    assert [i.item_no for i in cat.search("malm bed")] == [MALM]
    assert [i.item_no for i in cat.search("vanilla")] == [CANDLE]  # design
    for q in ("hökgök", "HOKGOK", "Hokgok candle"):  # case and accents don't matter
        assert [i.item_no for i in cat.search(q)] == [CANDLE]
    assert cat.search("%") == []  # LIKE wildcards are literal
    assert cat.search("_") == []
    assert cat.search("   ") == []
    assert cat.search("nothing-like-this") == []
    # In-stock items first: the lamp (0 in stock) comes after the in-stock ones.
    found = [i.item_no for i in cat.search("a")]
    assert found.index(LAMP) > found.index(BILLY)
    assert len(cat.search("a", limit=2)) == 2


def test_status(cat: Catalogue) -> None:
    status = cat.status([BILLY, "11111111", "22222222"])
    assert status.loaded is True
    assert (status.snapshot_date, status.store, status.products) == ("2026-11-28", "144", 6)
    assert status.fetched_at == CATALOGUE_META["fetched_at"]
    assert status.missing_items == ["11111111", "22222222"]


def test_read_only(cat: Catalogue) -> None:
    with pytest.raises(sqlite3.OperationalError):
        cat._conn.execute("DELETE FROM products")


def test_rejects_wrong_format_and_garbage(tmp_path: Path) -> None:
    old = tmp_path / "old.db"
    conn = sqlite3.connect(old)
    conn.execute(f"PRAGMA user_version = {FORMAT_VERSION + 1}")
    conn.close()
    with pytest.raises(InvalidCatalogueError, match="format version"):
        Catalogue(old)
    garbage = tmp_path / "garbage.db"
    garbage.write_bytes(b"not a database at all, just some bytes" * 100)
    with pytest.raises(InvalidCatalogueError):
        Catalogue(garbage)


def test_store_load_missing_invalid_and_valid(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "ikea.db"
    store = CatalogueStore(path)
    store.load()
    assert store.current is None
    path.write_bytes(b"x" * 4096)
    with caplog.at_level(logging.WARNING):
        store.load()
    assert store.current is None
    assert "ignoring IKEA catalogue" in caplog.text
    build_catalogue(path)
    store.load()
    assert store.current is not None
    store.close()
    assert store.current is None
    store.close()  # idempotent


def test_store_replace(tmp_path: Path) -> None:
    store = CatalogueStore(tmp_path / "ikea.db")
    first = store.replace(build_catalogue(tmp_path / "a.db"))
    assert store.current is first
    assert not (tmp_path / "a.db").exists()
    second = store.replace(build_catalogue(tmp_path / "b.db"))
    assert store.current is second
    with pytest.raises(sqlite3.ProgrammingError):
        first.item(BILLY)  # the old connection was closed
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"x" * 4096)
    with pytest.raises(InvalidCatalogueError):
        store.replace(bad)
    assert not bad.exists()
    assert store.current is second
    assert second.item(BILLY) is not None
    store.close()


def test_build_replaces_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "ikea.db"
    path.write_bytes(b"old junk")
    build_catalogue(path)
    c = Catalogue(path)
    assert c.meta["products"] == "6"
    c.close()


def test_cli_build(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    snap = tmp_path / "2026-11-28"
    snap.mkdir()
    (snap / "products.json").write_text(json.dumps(catalogue_rows()))
    (snap / "stats.json").write_text(json.dumps({**CATALOGUE_META, "products": 6}))
    main(["build", str(snap)])
    assert "6 products" in capsys.readouterr().out
    c = Catalogue(snap / "ikea.db")
    assert c.meta["date"] == "2026-11-28"
    c.close()
    out = tmp_path / "elsewhere.db"
    main(["build", str(snap), "-o", str(out)])
    assert out.exists()
    assert not out.with_suffix(".tmp").exists()
