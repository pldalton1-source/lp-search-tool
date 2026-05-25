# Seller Inventory ↔ Wishlist Matcher — Design

**Date:** 2026-05-12
**Status:** Implemented (`seller_match.py`, `tracker/match.py`, `tests/test_match.py`, `tests/test_seller_match.py`)

## Problem

We want a repeatable way to point at any Discogs seller and find out which records
from our wishlist (the genre `.md` guides) they currently have for sale, with prices
and conditions. First target: `https://www.discogs.com/seller/carbadynamite/profile`.

## Goal

One command:

```
python seller_match.py carbadynamite
python seller_match.py https://www.discogs.com/seller/carbadynamite/profile
python seller_match.py carbadynamite --min-score 80 --format Vinyl --output matches.csv
```

Produces:
1. The seller's full raw inventory CSV (same shape as the existing `CabinFloorRecords` dump).
2. A `matches` CSV: the subset that overlaps the wishlist, with a confidence score.
3. A console summary.

No database, no web UI, no persisted state. Re-runnable any day against any seller.

## Non-goals

- Price history / change alerts over time → that is the (separate, not-yet-built) `tracker/` work.
- Storing seller inventory in `tracker.db`.
- Resolving exact Discogs release IDs for wishlist rows (the `Discogs ID` column in the guides) — out of scope here.

## Architecture

```
seller_match.py (new, CLI entrypoint)
  ├─ parse seller arg            -> username  (bare name OR .../seller/<name>/profile URL)
  ├─ discogs_inventory.fetch_inventory(username, format_filter)   [reuse]
  ├─ discogs_inventory.save_to_csv(...)                           [reuse]  -> raw inventory CSV
  ├─ tracker.parse_wishlist.parse_all(<discovered .md files>)     [reuse]  -> [WishlistItem]
  ├─ tracker.match.match_inventory(listings, wishlist_items, min_score)  [new]
  └─ write matches CSV + print summary
```

### Component: seller-arg parsing (in `seller_match.py`)

- If the arg contains `discogs.com`, extract the segment after `/seller/` (strip a trailing
  `/profile`, query string, fragment).
- Otherwise treat the arg as a bare username.
- Empty result → argparse-style error and exit 2.

### Component: wishlist file discovery (in `seller_match.py`)

- Scan the project root (the directory containing `CLAUDE.md`) for markdown guides.
- Match files by glob: `*_vinyl_*.md`, `*_vinyl_collection.md`, `*_vinyl_classics.md`,
  plus the explicit names listed in `CLAUDE.md` (`jazz_vinyl_collection.md`,
  `reggae_vinyl_classics.md`, `latin_vinyl_guide.md`, `soul_vinyl_classics.md`,
  `blues_vinyl_classics.md`). De-dupe.
- `--wishlist-glob` flag to override.
- Zero files found → clear error, exit 1.

### Component: `tracker/match.py` (new)

Pure functions, no I/O, fully unit-testable.

```python
def normalize(text: str) -> str
def score(a: str, b: str) -> float          # 0.0–1.0, via difflib.SequenceMatcher
def match_inventory(listings: list[dict],
                    items: list[WishlistItem],
                    min_score: float) -> list[Match]
```

`normalize(text)`:
- Unicode NFKD decompose, drop combining marks (strip accents).
- Lowercase.
- Strip Discogs disambiguation suffix: a trailing ` (\d+)` (e.g. `Funkadelic (2)` → `funkadelic`).
- Remove a leading `the `.
- Replace `&` → `and`; `vol.`/`vol ` → `volume `; `pt.`/`pt ` → `part `.
- Remove anything in `()` or `[]` (reissue/edition/format notes).
- Strip all remaining non-alphanumeric to single spaces; collapse whitespace; trim.

`score(a, b)`: `SequenceMatcher(None, normalize(a), normalize(b)).ratio()`. If either side
is empty after normalization, return 0.0.

`match_inventory(...)`:
- For each listing, compute against every wishlist item:
  `artist_score = score(listing_artist, item.artist)`, `album_score = score(listing_title, item.album)`.
  Listing-side fields come from `listing["release"]["artist"]` and `["title"]`.
- A pair qualifies when `min(artist_score, album_score) >= min_score`.
- Among qualifying items for a listing, keep the one with the highest
  `(min(artist_score, album_score), album_score)`.
- Emit a `Match` dataclass: wishlist item (priority, source_file, artist, album),
  listing fields (artist, title, media_condition, sleeve_condition, price, currency,
  ships_from, url, listing id), and `score = round(min(artist_score, album_score) * 100)`.
- Multiple listings can match the same wishlist item (different copies) — all are emitted.

### Component: output (in `seller_match.py`)

- Raw inventory CSV: via existing `save_to_csv` → `<username>_inventory_<YYYYMMDD_HHMM>.csv`
  (unless `--output` only governs the matches file — see below).
- Matches CSV: `<username>_wishlist_matches_<YYYYMMDD_HHMM>.csv` (or `--output <path>`).
  Columns, in order:
  `priority, source_file, wishlist_artist, wishlist_album, listing_artist, listing_title, score, media_condition, sleeve_condition, price, currency, ships_from, url`
- Sort: priority rank (`must` > `essential` > `normal`), then `score` desc, then price asc.
- Console summary:
  - `Pulled N listings from <username>.`
  - `M wishlist matches  (X ⭐ must-own, Y 🎵 essential, Z other)`
  - Top up to 15 matches printed as `⭐ Artist — Album  ·  $price cond  ·  score`
  - Paths of both CSVs written.

## CLI

**Vinyl-only by default.** `fetch_inventory` is always called with a format filter of
`"Vinyl"` (→ `lp` / `12"` / `10"` / `7"` substrings, via `discogs_inventory.FORMAT_ALIASES`)
unless overridden. `resolve_format_filter(args)`: `--all-formats` → `None` (no filter);
`--format X` → `X` (narrower, e.g. `LP`); otherwise → `"Vinyl"`. `--all-formats` and
`--format` are mutually exclusive.

```
seller_match.py <seller>            positional: username or seller profile URL
  --min-score INT     match threshold 0–100 (default 80)
  --format STR        narrow the format (e.g. "LP", "7\""); default is all vinyl
  --all-formats       disable the format filter (include CDs, cassettes, …)
  --output PATH       matches CSV path (default auto-named); raw inventory always auto-named
  --wishlist-glob STR override the wishlist file discovery glob
  --no-raw            skip writing the raw inventory CSV (matches only)
```

## Error handling

- Unknown seller → `fetch_inventory` already prints `Seller '<x>' not found` and `sys.exit(1)`. Reuse.
- Bad/expired token → `fetch_inventory` already handles 401. Reuse.
- No wishlist `.md` files discovered → `print` error, `sys.exit(1)`.
- Empty inventory → write the raw CSV (if not `--no-raw`), print "0 listings — nothing to match", exit 0.
- Zero matches → still write an (empty-bodied, header-only) matches CSV; summary says "0 wishlist matches".

## Testing

`tests/test_match.py` (stdlib `unittest` or `pytest` — match whatever the repo settles on; no test
runner config exists yet, so `pytest` with plain `assert`):

- `normalize`:
  - `"The Funkadelic"` → `"funkadelic"`; `"Funkadelic (2)"` → `"funkadelic"`
  - `"Kind Of Blue [reissue]"` → `"kind of blue"`
  - `"Maggot Brain"` unchanged-ish; accents stripped (`"Café"` → `"cafe"`)
  - `"Aja, Vol. 2"` → `"aja volume 2"`
- `score`:
  - identical-after-normalize pair ≥ 0.99
  - `"Kind of Blue"` vs `"Kind Of Blue (2009 Remaster)"` ≥ 0.80
  - `"Maggot Brain"` vs `"Cosmic Slop"` < 0.5
  - empty input → 0.0
- `match_inventory`:
  - a fixture listing for Funkadelic / Maggot Brain matches a wishlist item `("Maggot Brain", "Funkadelic")` with score ≥ 80, priority/source carried through
  - a listing for an artist on the wishlist but a different album does NOT match
  - two listings for the same wishlist record both appear in results
  - threshold respected: raising `min_score` to 95 drops a fuzzy-but-not-exact match

Live inventory fetch is exercised manually (`python seller_match.py carbadynamite`), consistent
with how `discogs_inventory.py` and `tracker/discogs_client.py` are used today — not mocked.

## Files touched / added

- `seller_match.py` — new, CLI entrypoint (~120–150 lines).
- `tracker/match.py` — new, pure matching logic (~80 lines).
- `tests/test_match.py` — new.
- No changes to `discogs_inventory.py`, `tracker/parse_wishlist.py`, or `tracker.db`.

## Notes

- Project is not a git repository, so the design doc / code changes are not committed; this
  spec lives at `docs/superpowers/specs/2026-05-12-seller-wishlist-matcher-design.md`.
- Discogs API token currently lives in source (`discogs_inventory.py`, `tracker/discogs_client.py`).
  Not introducing that pattern anew — `seller_match.py` reuses `discogs_inventory`'s module-level
  config. Moving the token to an env var is a reasonable follow-up but out of scope.
