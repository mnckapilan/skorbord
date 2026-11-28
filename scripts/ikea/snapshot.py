# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx>=0.28,<1"]
# ///
"""Snapshot the IKEA GB catalogue with one store's stock and aisle/bin locations.

    uv run scripts/ikea/snapshot.py              # today's snapshot (resumes if interrupted)
    uv run scripts/ikea/snapshot.py --fresh      # discard today's cache and refetch everything
    uv run scripts/ikea/snapshot.py --stock-only # keep today's product list, refetch stock

Writes data/ikea/<YYYY-MM-DD>/products.json (one JSON array, jq-friendly) plus stats.json, and
points data/ikea/latest at it. See scripts/ikea/README.md for jq recipes.

These are the unofficial endpoints behind ikea.com; they can change without notice. The output
is a snapshot for drafting game content and is never read by the app.

Politeness: requests are sequential with a minimum gap, back off on 429/5xx (honouring
Retry-After) and slow down for the rest of the run after any 429. Every response is cached
(gzipped) under the snapshot's raw/ dir, so a rerun on the same day only fetches what's missing.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
import shutil
import sys
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

SITE = "https://www.ikea.com"
SEARCH = "https://sik.search.blue.cdtapps.com/gb/en"
STOCK = "https://api.ingka.ikea.com/cia/availabilities/sto"
# Public client id that ikea.com's own product pages send to the availability API.
STOCK_HEADERS = {
    "Accept": "application/json;version=2",
    "X-Client-Id": "b6c117e5-ae61-4ef5-b4cc-e0b1e37f0631",
    "Referer": f"{SITE}/",
}
PAGE = 1000  # products per category-list request (the API accepts this)
STOCK_BATCH = 50  # API maximum
USER_AGENT = "skorbord-snapshot/1.0 (+one-off game prep)"

Json = dict[str, Any]


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", file=sys.stderr, flush=True)


class Fetcher:
    """Sequential, throttled, retrying HTTP client with a gzipped on-disk cache."""

    def __init__(self, cache: Path, min_interval: float) -> None:
        self.cache = cache
        self.min_interval = min_interval
        self.client = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"},
            timeout=httpx.Timeout(30.0),
            follow_redirects=True,
        )
        self._last = 0.0
        self.requests = 0
        self.cache_hits = 0

    def _wait(self) -> None:
        gap = self.min_interval + random.uniform(0, self.min_interval / 2)
        delay = self._last + gap - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        self._last = time.monotonic()

    def get(
        self,
        key: str,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        ok: tuple[int, ...] = (200,),
    ) -> bytes:
        path = self.cache / f"{key}.gz"
        if path.exists():
            self.cache_hits += 1
            return gzip.decompress(path.read_bytes())
        for attempt in range(8):
            self._wait()
            self.requests += 1
            try:
                r = self.client.get(url, params=params, headers=headers)
            except httpx.TransportError as e:
                wait = min(120.0, 2.0 * 2**attempt)
                log(f"  network error ({e!r}); retrying in {wait:.0f}s")
                time.sleep(wait)
                continue
            if r.status_code in ok:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(gzip.compress(r.content))
                tmp.replace(path)
                return r.content
            if r.status_code == 429 or r.status_code >= 500:
                retry_after = r.headers.get("Retry-After", "")
                wait = float(retry_after) if retry_after.isdigit() else min(120.0, 2.0 * 2**attempt)
                if r.status_code == 429:
                    self.min_interval = min(5.0, self.min_interval * 2)
                    log(f"  rate limited; slowing to {self.min_interval:.2f}s between requests")
                log(f"  HTTP {r.status_code} for {key}; retrying in {wait:.0f}s")
                time.sleep(wait)
                continue
            raise RuntimeError(f"HTTP {r.status_code} for {r.url}: {r.text[:300]}")
        raise RuntimeError(f"giving up on {url} after repeated failures")

    def json(self, key: str, url: str, **kw: Any) -> Json:
        return json.loads(self.get(key, url, **kw))


# --- sitemaps -------------------------------------------------------------------------------

LOC = re.compile(r"<loc>([^<]+)</loc>")


def sitemap_urls(f: Fetcher, kind: str) -> list[str]:
    index = f.get("sitemaps/index", f"{SITE}/sitemaps/sitemap.xml").decode()
    maps = [u for u in LOC.findall(index) if re.search(rf"/{kind}-en-GB_\d+\.xml$", u)]
    urls: list[str] = []
    for m in maps:
        urls += LOC.findall(f.get(f"sitemaps/{Path(m).stem}", m).decode())
    return urls


def category_ids(f: Fetcher) -> list[str]:
    ids = {
        m.group(1)
        for u in sitemap_urls(f, "cat")
        if (m := re.search(r"/cat/[^/]*-([a-z]*\d+)/?$", u))
    }
    # Top-level categories (e.g. st001) first, so most products arrive early.
    return sorted(ids, key=lambda c: (not re.fullmatch(r"[a-z]{2,3}\d{3}", c), c))


def sitemap_items(f: Fetcher) -> dict[str, str]:
    """item_no -> ART/SPR for every product page in the UK sitemap."""
    out: dict[str, str] = {}
    for u in sitemap_urls(f, "prod"):
        if m := re.search(r"-(s?)(\d{8})/?$", u):
            out[m.group(2)] = "SPR" if m.group(1) else "ART"
    return out


# --- products -------------------------------------------------------------------------------


def category_products(f: Fetcher, cat: str) -> Iterator[Json]:
    start = 0
    while True:
        res = f.json(
            f"categories/{cat}/{start}",
            f"{SEARCH}/product-list-page/more-products",
            params={
                "category": cat,
                "start": start,
                "end": start + PAGE,
                "c": "listaf",
                "v": "20240110",
                "sort": "RELEVANCE",
            },
            ok=(200, 404),
        )
        window = (res.get("moreProducts") or {}).get("productWindow") or []
        yield from window
        if len(window) < PAGE:
            return
        start += PAGE


def money(part: Json | None) -> float | None:
    if not part or not part.get("wholeNumber"):
        return None
    whole = re.sub(r"\D", "", part["wholeNumber"])
    dec = re.sub(r"\D", "", part.get("decimals") or "")
    return float(f"{whole}.{dec}" if dec else whole)


def flatten(p: Json, parent: Json | None = None) -> Json:
    """One catalogue row. Variants inherit category fields from their listed parent."""
    base = parent or p
    price = p.get("salesPrice") or {}
    ad = price.get("advertisement") or {}
    biz = base.get("businessStructure") or {}
    return {
        "item_no": p["itemNo"],
        "item_type": p.get("itemType"),
        "name": p.get("name"),
        "type": p.get("typeName"),
        "measure": p.get("itemMeasureReferenceText") or None,
        "design": p.get("validDesignText") or None,
        "price_gbp": price.get("numeral"),
        "previous_price_gbp": money(price.get("previous")),
        "price_tags": price.get("tags") or [],
        "offer": ad.get("text"),
        "offer_family_only": "IKEAFamily" in (ad.get("validForCustomers") or []),
        "colours": [c["name"] for c in p.get("colors") or base.get("colors") or []],
        "category_path": [c["name"] for c in base.get("categoryPath") or []],
        "product_area": biz.get("productAreaName"),
        "business": biz.get("homeFurnishingBusinessName"),
        "rating": p.get("ratingValue"),
        "rating_count": p.get("ratingCount"),
        "badge": (p.get("badge") or {}).get("text"),
        "online_sellable": p.get("onlineSellable"),
        "last_chance": p.get("lastChance"),
        "variant_of": parent["itemNo"] if parent else None,
        "url": p.get("pipUrl"),
        "image": p.get("mainImageUrl"),
    }


def crawl_products(f: Fetcher, cats: list[str]) -> dict[str, Json]:
    rows: dict[str, Json] = {}
    for i, cat in enumerate(cats, 1):
        before = len(rows)
        for p in category_products(f, cat):
            for item, parent in [(p, None)] + [
                (v, p) for v in (p.get("gprDescription") or {}).get("variants") or []
            ]:
                row = rows.get(item["itemNo"])
                if row is None or (row["variant_of"] and parent is None):
                    found = row["categories"] if row else []
                    row = rows[item["itemNo"]] = flatten(item, parent) | {"categories": found}
                if cat not in row["categories"]:
                    row["categories"].append(cat)
        if i % 25 == 0 or i == len(cats) or len(rows) - before > 500:
            log(f"categories {i}/{len(cats)} ({cat}): {len(rows)} products, {f.requests} requests")
    return rows


# --- stock ----------------------------------------------------------------------------------


def location(loc: Json) -> Json:
    ab = loc.get("aisleAndBin") or {}
    names = loc.get("divisionNames") or [{}]
    return {
        "area": names[0].get("name") or loc.get("division"),
        "division": loc.get("division"),
        "aisle": ab.get("aisle"),
        "bin": ab.get("bin"),
    }


def availability(a: Json) -> Json:
    cc = (a.get("buyingOption") or {}).get("cashCarry") or {}
    av = cc.get("availability") or {}
    return {
        "in_range": (cc.get("range") or {}).get("inRange"),
        "quantity": av.get("quantity"),
        "stock_level": ((av.get("probability") or {}).get("thisDay") or {}).get("messageType"),
        "updated": av.get("updateDateTime"),
        "locations": [],
    }


def fetch_stock(f: Fetcher, store: str, item_nos: list[str], tag: str) -> tuple[Json, Json]:
    """Returns (item_no -> availability, set item_no -> [child item_nos])."""
    stock: Json = {}
    children: Json = {}
    batches = [item_nos[i : i + STOCK_BATCH] for i in range(0, len(item_nos), STOCK_BATCH)]
    for n, batch in enumerate(batches, 1):
        res = f.json(
            f"stock/{tag}/{batch[0]}-{len(batch)}",
            f"{STOCK}/{store}",
            params={
                "itemNos": ",".join(batch),
                "expand": "StoresList,SalesLocations,ChildItems",
            },
            headers=STOCK_HEADERS,
            ok=(200, 404),  # 404 = none of the batch is known to the store
        )
        for a in res.get("availabilities") or []:
            no = a["itemKey"]["itemNo"]
            stock[no] = availability(a)
            if kids := a.get("childAvailabilities"):
                children[no] = [k["itemKey"]["itemNo"] for k in kids]
                for k in kids:
                    stock.setdefault(k["itemKey"]["itemNo"], availability(k))
        for s in res.get("salesLocations") or []:
            entry = stock.setdefault(s["itemKey"]["itemNo"], availability({}))
            entry["locations"] = [location(loc) for loc in s.get("salesLocations") or []]
        if n % 50 == 0 or n == len(batches):
            log(f"stock ({tag}) {n}/{len(batches)} batches, {f.requests} requests")
    return stock, children


# --- main -----------------------------------------------------------------------------------


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--store", default="144", help="IKEA store code (144 = Croydon)")
    ap.add_argument("--out", type=Path, default=Path("data/ikea"))
    ap.add_argument("--date", help="snapshot date to write/resume (default: today, London)")
    ap.add_argument("--interval", type=float, default=0.4, help="min seconds between requests")
    ap.add_argument("--fresh", action="store_true", help="discard this date's cache first")
    ap.add_argument("--stock-only", action="store_true", help="refetch only stock")
    ap.add_argument("--limit-categories", type=int, help="crawl only the first N (for testing)")
    args = ap.parse_args()

    date = args.date or datetime.now(ZoneInfo("Europe/London")).date().isoformat()
    snap = args.out / date
    raw = snap / "raw"
    if args.fresh and raw.exists():
        shutil.rmtree(raw)
    if args.stock_only and (raw / "stock").exists():
        shutil.rmtree(raw / "stock")
    f = Fetcher(raw, args.interval)
    started = time.monotonic()

    cats = category_ids(f)[: args.limit_categories]
    log(f"{len(cats)} categories")
    rows = crawl_products(f, cats)

    stock, children = fetch_stock(f, args.store, sorted(rows), "items")
    missing_kids = sorted({k for ks in children.values() for k in ks} - set(rows))
    log(f"{len(missing_kids)} set packages not in the catalogue listing; fetching their stock")
    # ChildItems entries carry no locations; a direct lookup of each package does.
    stock |= fetch_stock(f, args.store, missing_kids, "packages")[0]

    for no, row in rows.items():
        row["store"] = stock.get(no)
        if no in children:
            row["packages"] = [
                {
                    "item_no": k,
                    "name": (rows.get(k) or {}).get("name"),
                    "type": (rows.get(k) or {}).get("type"),
                    "store": stock.get(k),
                }
                for k in children[no]
            ]

    in_sitemap = sitemap_items(f)
    not_listed = sorted(set(in_sitemap) - set(rows))
    out_rows = sorted(rows.values(), key=lambda r: r["item_no"])
    stats = {
        "date": date,
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "store": args.store,
        "products": len(out_rows),
        "by_type": {t: sum(r["item_type"] == t for r in out_rows) for t in ("ART", "SPR")},
        "in_store_range": sum(bool((r["store"] or {}).get("in_range")) for r in out_rows),
        "in_stock": sum(bool((r["store"] or {}).get("quantity")) for r in out_rows),
        "with_aisle": sum(
            any(loc["aisle"] for loc in (r["store"] or {}).get("locations", [])) for r in out_rows
        ),
        "categories_crawled": len(cats),
        "sitemap_products": len(in_sitemap),
        "sitemap_not_listed": len(not_listed),
        "sitemap_not_listed_by_type": {
            t: sum(in_sitemap[n] == t for n in not_listed) for t in ("ART", "SPR")
        },
        "requests": f.requests,
        "cache_hits": f.cache_hits,
        "seconds": round(time.monotonic() - started),
    }
    (snap / "products.json").write_text(json.dumps(out_rows, ensure_ascii=False, indent=1))
    (snap / "not_listed.json").write_text(json.dumps(not_listed))
    (snap / "stats.json").write_text(json.dumps(stats, indent=1))
    latest = args.out / "latest"
    latest.unlink(missing_ok=True)
    latest.symlink_to(date)
    log(json.dumps(stats))


if __name__ == "__main__":
    main()
