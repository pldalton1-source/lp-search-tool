# Wantlist-First Refresh Design

**Date:** 2026-06-10  
**Status:** Approved

## Problem

The current refresh loop makes ~994 individual API calls to `/database/search` to resolve Discogs release IDs from album/artist text — one call per wishlist item. Since the wantlist is already uploaded to Discogs, those release IDs are available in a single paginated fetch (~10 API calls).

## Decision

Replace text-search resolution with a direct Discogs wantlist fetch. Drop the `wishlist_items` table and treat `releases` as the first-class entity, populated directly from the Discogs wantlist API.

## Data Model

### Before

```
wishlist_items (id, source_file, album, artist, priority)
    ↓ wishlist_item_id FK
releases (id, wishlist_item_id, title, artist, year, label, thumb, sales_*)
    ↓ release_id FK
listings (id, release_id, price, ...)
```

### After

```
releases (id PK, title, artist, year, label, thumb, resolved_at, sales_*)
    ↓ release_id FK
listings (id PK, release_id, price, ...)
```

`wishlist_items` is dropped. `releases.wishlist_item_id` is removed.

### Migration

SQLite requires recreating the `releases` table to drop a column. Steps:
1. Create `releases_new` without `wishlist_item_id`
2. Copy all rows from `releases`
3. Drop `releases`, rename `releases_new` → `releases`
4. Drop `wishlist_items`

Existing release rows (including sales data) and all listings survive intact.

## Refresh Loop

### Before

```
parse markdown files → upsert wishlist_items →
for each item: /database/search (994 API calls) → upsert releases →
for each release: scrape listings
```

### After

```
WantlistClient.get_wantlist_wants() (~10 API calls) →
upsert releases (INSERT OR IGNORE — preserves existing sales data) →
for each release: scrape listings
```

### Functions deleted from refresh.py

- `parse_wishlist` import
- `upsert_wishlist()`
- `get_wishlist_items()`
- `resolve_releases()`

### New method: WantlistClient.get_wantlist_wants()

Returns a list of dicts, one per wantlist entry:

```python
{
    "release_id": int,
    "title": str,
    "artist": str,
    "year": int | None,
    "label": str | None,
    "thumb": str | None,
}
```

Sourced from `basic_information` on each want object. Paginated identically to `get_wantlist_ids()`.

## Query Updates

### bundle.py

- Remove `JOIN wishlist_items w ON w.id = r.wishlist_item_id`
- Replace `w.album` → `r.title`, `w.artist` → `r.artist`
- Remove `w.priority` — drop `BundleListing.priority`, `PRIORITY_WEIGHTS`, `PRIORITY_SYMBOLS`
- `score_bundle()` becomes a flat price-weighted average savings % (no priority weighting)

### web.py

- Same join removal and column substitution as bundle.py

## Files Changed

| File | Change |
|------|--------|
| `tracker/db.py` | Schema update + migration function |
| `tracker/wantlist_client.py` | Add `get_wantlist_wants()` |
| `tracker/refresh.py` | Rewrite `run_refresh()`, delete 4 functions |
| `tracker/bundle.py` | Remove `wishlist_items` join, drop priority |
| `tracker/web.py` | Remove `wishlist_items` join |

## What Doesn't Change

- `scrape_and_store()` logic
- `_refresh_sales_history()` logic
- `scoring.py`
- All alert logic
- `listings` table schema
- `seller_match.py` (operates on markdown files independently)
