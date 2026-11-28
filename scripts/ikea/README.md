# IKEA snapshot

Pulls the IKEA GB catalogue plus one store's stock and aisle/bin locations (default: Croydon,
store `144`) for drafting game content. The app never reads this data. Challenges and answers
still go into `backend/src/skorbord/game.py` by hand.

```sh
make ikea-snapshot                       # today's snapshot; resumes if interrupted
make ikea-snapshot ARGS=--stock-only     # same day, refetch only stock (it changes daily)
make ikea-snapshot ARGS=--fresh          # same day, refetch everything
```

A full run takes about 15 minutes and makes roughly 1,500 requests: one at a time, at least
0.4s apart, backing off on 429/5xx. Responses are cached (gzipped) under
`data/ikea/<date>/raw/`, so a rerun on the same day only fetches what's missing. A new day
starts a new snapshot. `data/` is git-ignored.

## Getting it onto the server

The app reads the snapshot as a separate read-only SQLite file, `DATA_DIR/catalogue/ikea.db`
(on Railway: the `/data` volume, so it survives deploys):

```sh
make catalogue                                 # build data/ikea/latest/ikea.db (~60 MB, 2s)
make catalogue-upload                          # to the local dev server (API_PORT)
ADMIN_KEY=... make catalogue-upload \
  CATALOGUE_URL=https://skorbord-production-384aa4de.up.railway.app
```

The upload is gzipped (about 9 MB), needs the server's `ADMIN_KEY` (from the environment or a
git-ignored `.env`), is validated, and swaps the file in one step. Answers already judged keep their verdict
(it's stored with the item and price it matched), so a refresh mid-game only affects new
answers. You can also query it with
`sqlite3 data/ikea/latest/ikea.db` (tables `products`, `stock`, `locations`, `packages`,
`product_categories`, `price_tags`, `meta`; `products.raw` holds the full JSON record).

## How it works

1. The category sitemap (`/sitemaps/cat-en-GB_*.xml`) lists every category ID.
2. Each category is listed 1,000 products at a time (`sik.search.blue.cdtapps.com/.../more-products`).
   Colour/size variants become their own rows (`variant_of` points at the listed parent).
3. Store stock comes from `api.ingka.ikea.com/cia/availabilities/sto/<store>`, 50 items per
   request (the API's limit). For sets (`item_type: "SPR"`, e.g. a MALM bed or a PAX wardrobe)
   each package is looked up too, because only packages have aisle/bin locations.
4. Coverage is checked against the product sitemaps (`stats.json`, `not_listed.json`).

These are the unofficial endpoints behind ikea.com, so any of them can change without notice.

## Output

`data/ikea/latest` points at the newest `data/ikea/<date>/`, which contains:

- `products.json`: one JSON array, one object per item
- `stats.json`: counts, coverage and request totals
- `not_listed.json`: sitemap item numbers that no category listing returned

A row looks like this (trimmed):

```json
{
  "item_no": "00263850", "item_type": "ART", "name": "BILLY", "type": "Bookcase",
  "measure": "80x28x202 cm", "design": "white", "price_gbp": 55.0,
  "previous_price_gbp": null, "price_tags": [], "offer": null, "offer_family_only": false,
  "category_path": ["Storage furniture", "Bookcases & shelving units", "Bookcases"],
  "rating": 4.5, "rating_count": 2148, "badge": "Top seller", "variant_of": null,
  "url": "https://www.ikea.com/gb/en/p/billy-bookcase-white-00263850/",
  "categories": ["st001", "st002", "10382"],
  "store": {
    "in_range": true, "quantity": 122, "stock_level": "HIGH_IN_STOCK",
    "locations": [{"area": "Self serve furniture area", "aisle": "07", "bin": "00"}]
  },
  "packages": [{"item_no": "...", "name": "...", "store": {"...": "..."}}]
}
```

`packages` only appears on sets. Aisle and bin numbers only exist in the Self serve furniture
area. Market Hall and Showroom locations give the area only.

## jq recipes

```sh
P=data/ikea/latest/products.json

# Everything sold at the store today
jq '[.[] | select(.store.quantity > 0)] | length' $P

# Look up by name
jq '.[] | select(.name == "BILLY") | {item_no, type, design, price_gbp, q: .store.quantity}' $P

# Where to find it: self-serve aisle and bin
jq -r '.[] | select(.name == "KALLAX") | .store.locations[]? as $l
  | "\(.type) \(.design // "") -> \($l.area) \($l.aisle // "")/\($l.bin // "")"' $P

# Cheapest in-stock items
jq -r '[.[] | select(.store.quantity > 0 and .price_gbp)] | sort_by(.price_gbp) | .[:20][]
  | "£\(.price_gbp)  \(.name) \(.type)"' $P

# Most expensive single items (not sets) in stock
jq -r '[.[] | select(.item_type == "ART" and .store.quantity > 0)] | sort_by(-.price_gbp)
  | .[:20][] | "£\(.price_gbp)  \(.name) \(.type)"' $P

# Price drops ("new lower price") with the old price
jq -r '.[] | select(.previous_price_gbp) | "\(.name) \(.type): £\(.previous_price_gbp) -> £\(.price_gbp)"' $P

# Everything in one self-serve aisle
jq -r '.[] | select(any(.store.locations[]?; .aisle == "07")) | "\(.name) \(.type) \(.design // "")"' $P

# Count items by category (top level)
jq -r '[.[] | .category_path[0] // "?"] | group_by(.) | map("\(length)\t\(.[0])")[]' $P | sort -rn

# Best rated with plenty of reviews
jq -r '[.[] | select(.rating_count > 500)] | sort_by(-.rating) | .[:15][]
  | "\(.rating) (\(.rating_count))  \(.name) \(.type)"' $P

# Product names ending in "SKOG"
jq -r '[.[] | .name | select(test("SKOG$"))] | unique[]' $P
```
