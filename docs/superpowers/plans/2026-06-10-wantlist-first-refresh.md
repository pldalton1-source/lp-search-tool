# Wantlist-First Refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace 994 per-item Discogs text searches with a single paginated wantlist fetch, dropping the `wishlist_items` table and treating `releases` as the first-class entity.

**Architecture:** `WantlistClient.get_wantlist_wants()` fetches the full wantlist (~10 API calls) and returns structured dicts with release metadata. `run_refresh()` upserts those directly into `releases` then scrapes listings. `wishlist_items` table and all code that reads/writes it is deleted.

**Tech Stack:** Python, SQLite, `requests`, `unittest`, `pytest`

---

## File Map

| File | Change |
|------|--------|
| `tracker/db.py` | Update `SCHEMA` (remove `wishlist_items`, drop `wishlist_item_id` from `releases`); add `migrate_schema()` |
| `tracker/wantlist_client.py` | Add `get_wantlist_wants()` method |
| `tracker/refresh.py` | Rewrite `run_refresh()`; simplify `scrape_and_store()` signature; delete 4 functions |
| `tracker/bundle.py` | Remove `priority` field, `PRIORITY_WEIGHTS`, `PRIORITY_SYMBOLS`; simplify `score_bundle()`; update SQL |
| `tracker/web.py` | Remove `wishlist_items` join in `index()`; remove genre dropdown/source filter; remove priority sort; update template |
| `tests/test_bundle.py` | Remove `wishlist_items` seeding; remove priority tests; update `_listing()` helper |
| `tests/test_wantlist_client.py` | New — tests for `get_wantlist_wants()` |

---

## Task 1: DB schema migration

**Files:**
- Modify: `tracker/db.py`
- Test: `tests/test_db_migration.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/test_db_migration.py`:

```python
"""Tests for schema migration: drop wishlist_items, drop wishlist_item_id from releases."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class TestMigrateSchema(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self._db_path = Path(self._tmp.name)
        self._patcher = patch("tracker.db.DB_PATH", self._db_path)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()
        self._db_path.unlink(missing_ok=True)

    def _seed_old_schema(self, c):
        c.executescript("""
            CREATE TABLE IF NOT EXISTS wishlist_items (
                id INTEGER PRIMARY KEY,
                source_file TEXT NOT NULL,
                album TEXT NOT NULL,
                artist TEXT NOT NULL,
                priority TEXT,
                UNIQUE(source_file, album, artist)
            );
            CREATE TABLE IF NOT EXISTS releases (
                id INTEGER PRIMARY KEY,
                wishlist_item_id INTEGER,
                title TEXT,
                artist TEXT,
                year INTEGER,
                label TEXT,
                thumb TEXT,
                resolved_at TEXT,
                sales_median REAL,
                sales_avg REAL,
                sales_low REAL,
                sales_high REAL,
                sales_last_sold TEXT,
                sales_fetched_at TEXT
            );
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY,
                release_id INTEGER,
                price REAL,
                total REAL
            );
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT);
            INSERT INTO wishlist_items(id,source_file,album,artist,priority)
                VALUES (1,'jazz.md','Kind of Blue','Miles Davis','must');
            INSERT INTO releases(id,wishlist_item_id,title,artist,sales_median)
                VALUES (101,1,'Kind of Blue','Miles Davis',25.0);
            INSERT INTO listings(id,release_id,price,total)
                VALUES (1,101,20.0,27.0);
        """)

    def test_migrate_drops_wishlist_items(self):
        from tracker import db
        with sqlite3.connect(self._db_path) as c:
            self._seed_old_schema(c)
            c.commit()
        db.migrate_schema()
        with sqlite3.connect(self._db_path) as c:
            tables = {r[0] for r in c.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
        self.assertNotIn("wishlist_items", tables)

    def test_migrate_drops_wishlist_item_id_column(self):
        from tracker import db
        with sqlite3.connect(self._db_path) as c:
            self._seed_old_schema(c)
            c.commit()
        db.migrate_schema()
        with sqlite3.connect(self._db_path) as c:
            cols = {r[1] for r in c.execute("PRAGMA table_info(releases)")}
        self.assertNotIn("wishlist_item_id", cols)

    def test_migrate_preserves_release_rows(self):
        from tracker import db
        with sqlite3.connect(self._db_path) as c:
            self._seed_old_schema(c)
            c.commit()
        db.migrate_schema()
        with sqlite3.connect(self._db_path) as c:
            count = c.execute("SELECT COUNT(*) FROM releases").fetchone()[0]
        self.assertEqual(count, 1)

    def test_migrate_preserves_listing_rows(self):
        from tracker import db
        with sqlite3.connect(self._db_path) as c:
            self._seed_old_schema(c)
            c.commit()
        db.migrate_schema()
        with sqlite3.connect(self._db_path) as c:
            count = c.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
        self.assertEqual(count, 1)

    def test_migrate_idempotent(self):
        from tracker import db
        db.init_db()  # fresh new-schema DB
        db.migrate_schema()  # should not raise even with no wishlist_items table
        with sqlite3.connect(self._db_path) as c:
            tables = {r[0] for r in c.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
        self.assertNotIn("wishlist_items", tables)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd /Users/patrickdalton/Documents/Claude/Projects/Music_search
python -m pytest tests/test_db_migration.py -v
```

Expected: FAIL with `AttributeError: module 'tracker.db' has no attribute 'migrate_schema'`

- [ ] **Step 3: Update SCHEMA and add migrate_schema() in tracker/db.py**

Replace the `SCHEMA` constant and add `migrate_schema()`. The new schema removes `wishlist_items` entirely and removes `wishlist_item_id` from `releases`:

```python
SCHEMA = """
CREATE TABLE IF NOT EXISTS releases (
    id INTEGER PRIMARY KEY,           -- discogs release id
    title TEXT,
    artist TEXT,
    year INTEGER,
    label TEXT,
    thumb TEXT,
    resolved_at TEXT,
    sales_median REAL,
    sales_avg REAL,
    sales_low REAL,
    sales_high REAL,
    sales_last_sold TEXT,
    sales_fetched_at TEXT
);

CREATE TABLE IF NOT EXISTS price_stats (
    release_id INTEGER PRIMARY KEY REFERENCES releases(id),
    lowest REAL,
    median REAL,
    highest REAL,
    num_for_sale INTEGER,
    fetched_at TEXT
);

CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY,           -- discogs listing id
    release_id INTEGER REFERENCES releases(id),
    price REAL,
    shipping REAL,
    total REAL,
    shipping_was_fallback INTEGER,
    currency TEXT,
    media_condition TEXT,
    sleeve_condition TEXT,
    seller TEXT,
    ships_from TEXT,
    url TEXT,
    delta_pct REAL,
    deal_tag TEXT,
    first_seen TEXT,
    last_seen TEXT,
    dismissed INTEGER DEFAULT 0,
    notified INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE INDEX IF NOT EXISTS idx_listings_release ON listings(release_id);
CREATE INDEX IF NOT EXISTS idx_listings_last_seen ON listings(last_seen);
"""
```

Then add `migrate_schema()` after `init_db()`:

```python
def migrate_schema() -> None:
    """Migrate existing DB to drop wishlist_items and wishlist_item_id from releases.

    Safe to run on a DB that already has the new schema (idempotent).
    """
    with conn() as c:
        tables = {r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        cols = {r[1] for r in c.execute("PRAGMA table_info(releases)")}

        if "wishlist_item_id" in cols:
            c.execute("ALTER TABLE releases DROP COLUMN wishlist_item_id")

        if "wishlist_items" in tables:
            c.execute("DROP TABLE wishlist_items")
```

- [ ] **Step 4: Run test to verify it passes**

```bash
python -m pytest tests/test_db_migration.py -v
```

Expected: all 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add tracker/db.py tests/test_db_migration.py
git commit -m "feat: drop wishlist_items table; add migrate_schema()"
```

---

## Task 2: WantlistClient.get_wantlist_wants()

**Files:**
- Modify: `tracker/wantlist_client.py`
- Test: `tests/test_wantlist_client.py` (new)

- [ ] **Step 1: Write the failing test**

Create `tests/test_wantlist_client.py`:

```python
"""Unit tests for WantlistClient.get_wantlist_wants()."""
import unittest
from unittest.mock import patch, MagicMock
import json

from tracker.wantlist_client import WantlistClient


def _make_want(release_id, title, artist, year=1970, label="Blue Note", thumb="http://t.jpg"):
    return {
        "basic_information": {
            "id": release_id,
            "title": title,
            "artists": [{"name": artist}],
            "year": year,
            "labels": [{"name": label}],
            "thumb": thumb,
        }
    }


def _mock_response(wants, pages=1, page=1):
    r = MagicMock()
    r.status_code = 200
    r.json.return_value = {
        "wants": wants,
        "pagination": {"pages": pages, "page": page},
    }
    return r


class TestGetWantlistWants(unittest.TestCase):
    def _client(self):
        return WantlistClient(token="tok", username="testuser")

    @patch("tracker.wantlist_client._get_with_retry")
    def test_returns_list_of_dicts(self, mock_get):
        mock_get.return_value = _mock_response([
            _make_want(101, "Kind of Blue", "Miles Davis", year=1959, label="Columbia"),
        ])
        client = self._client()
        result = client.get_wantlist_wants()
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 1)

    @patch("tracker.wantlist_client._get_with_retry")
    def test_extracts_release_id(self, mock_get):
        mock_get.return_value = _mock_response([
            _make_want(101, "Kind of Blue", "Miles Davis"),
        ])
        result = self._client().get_wantlist_wants()
        self.assertEqual(result[0]["release_id"], 101)

    @patch("tracker.wantlist_client._get_with_retry")
    def test_extracts_title_and_artist(self, mock_get):
        mock_get.return_value = _mock_response([
            _make_want(101, "Kind of Blue", "Miles Davis"),
        ])
        result = self._client().get_wantlist_wants()
        self.assertEqual(result[0]["title"], "Kind of Blue")
        self.assertEqual(result[0]["artist"], "Miles Davis")

    @patch("tracker.wantlist_client._get_with_retry")
    def test_extracts_year_label_thumb(self, mock_get):
        mock_get.return_value = _mock_response([
            _make_want(101, "Kind of Blue", "Miles Davis", year=1959, label="Columbia", thumb="http://x.jpg"),
        ])
        result = self._client().get_wantlist_wants()
        self.assertEqual(result[0]["year"], 1959)
        self.assertEqual(result[0]["label"], "Columbia")
        self.assertEqual(result[0]["thumb"], "http://x.jpg")

    @patch("tracker.wantlist_client._get_with_retry")
    def test_handles_missing_optional_fields(self, mock_get):
        mock_get.return_value = _mock_response([{
            "basic_information": {"id": 999, "title": "Unknown", "artists": []}
        }])
        result = self._client().get_wantlist_wants()
        self.assertEqual(result[0]["release_id"], 999)
        self.assertIsNone(result[0]["year"])
        self.assertIsNone(result[0]["label"])
        self.assertIsNone(result[0]["artist"])

    @patch("tracker.wantlist_client._get_with_retry")
    def test_paginates_all_pages(self, mock_get):
        page1 = _mock_response([_make_want(1, "A", "A")], pages=2, page=1)
        page2 = _mock_response([_make_want(2, "B", "B")], pages=2, page=2)
        mock_get.side_effect = [page1, page2]
        result = self._client().get_wantlist_wants()
        self.assertEqual(len(result), 2)
        self.assertEqual({r["release_id"] for r in result}, {1, 2})

    @patch("tracker.wantlist_client._get_with_retry")
    def test_skips_want_with_no_basic_information(self, mock_get):
        mock_get.return_value = _mock_response([
            {"basic_information": None},
            _make_want(101, "Kind of Blue", "Miles Davis"),
        ])
        result = self._client().get_wantlist_wants()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["release_id"], 101)

    @patch("tracker.wantlist_client._get_with_retry")
    def test_returns_empty_list_on_404(self, mock_get):
        r = MagicMock()
        r.status_code = 404
        mock_get.return_value = r
        result = self._client().get_wantlist_wants()
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails**

```bash
python -m pytest tests/test_wantlist_client.py -v
```

Expected: FAIL with `AttributeError: 'WantlistClient' object has no attribute 'get_wantlist_wants'`

- [ ] **Step 3: Add get_wantlist_wants() to tracker/wantlist_client.py**

Add this method to the `WantlistClient` class, after `get_wantlist_ids()`:

```python
def get_wantlist_wants(self) -> list[dict]:
    """Return structured want dicts for all wantlist items.

    Each dict: {release_id, title, artist, year, label, thumb}.
    Suitable for direct INSERT OR IGNORE into the releases table.
    """
    wants: list[dict] = []
    page = 1
    while True:
        r = _get_with_retry(
            f"{BASE}/users/{self._username}/wants",
            self._headers,
            params={"per_page": PER_PAGE, "page": page},
        )
        if r.status_code == 404:
            break
        r.raise_for_status()
        data = r.json()
        for want in data.get("wants", []):
            info = want.get("basic_information") or {}
            release_id = info.get("id")
            if not release_id:
                continue
            artists = info.get("artists") or []
            labels = info.get("labels") or []
            wants.append({
                "release_id": release_id,
                "title": info.get("title"),
                "artist": artists[0]["name"] if artists else None,
                "year": info.get("year") or None,
                "label": labels[0]["name"] if labels else None,
                "thumb": info.get("thumb") or None,
            })
        pagination = data.get("pagination", {})
        if page >= pagination.get("pages", 1):
            break
        page += 1
    return wants
```

- [ ] **Step 4: Run test to verify it passes**

```bash
python -m pytest tests/test_wantlist_client.py -v
```

Expected: all 8 tests PASS

- [ ] **Step 5: Commit**

```bash
git add tracker/wantlist_client.py tests/test_wantlist_client.py
git commit -m "feat: add WantlistClient.get_wantlist_wants() returning structured release dicts"
```

---

## Task 3: Rewrite refresh.py

**Files:**
- Modify: `tracker/refresh.py`

No new test file — the refresh loop is tested end-to-end by running it. The unit-testable parts (`scrape_and_store`, `_refresh_sales_history`) are unchanged in logic; only the signature of `scrape_and_store` changes.

- [ ] **Step 1: Verify existing refresh tests still pass before touching anything**

```bash
python -m pytest tests/test_refresh_metadata.py tests/test_refresh_progress.py -v
```

Expected: all PASS (baseline)

- [ ] **Step 2: Rewrite tracker/refresh.py**

Replace the entire file with:

```python
"""Main refresh loop: fetch Discogs wantlist → upsert releases → scrape → score → store."""
from datetime import datetime, timedelta
from pathlib import Path

from tracker import db, scoring, alerts
from tracker.discogs_client import _get
from tracker.scraper import fetch_release_listings, fetch_sales_history, SHIPPING_FALLBACK
from tracker.wantlist_client import WantlistClient

SALES_TTL_DAYS = 7

ROOT = Path(__file__).resolve().parent.parent


def _refresh_sales_history(rid: int) -> None:
    """Fetch sales history if not cached or stale, persist on releases row."""
    with db.conn() as c:
        row = c.execute(
            "SELECT sales_median, sales_fetched_at FROM releases WHERE id = ?", (rid,)
        ).fetchone()
    fetched = row["sales_fetched_at"] if row else None
    if fetched:
        try:
            age = datetime.utcnow() - datetime.fromisoformat(fetched)
            if age < timedelta(days=SALES_TTL_DAYS) and row["sales_median"] is not None:
                return
        except Exception:
            pass
    try:
        stats = fetch_sales_history(rid)
    except Exception as e:
        print(f"  history error for release {rid}: {e}")
        return
    now = datetime.utcnow().isoformat()
    with db.conn() as c:
        if stats:
            c.execute("""
                UPDATE releases SET
                    sales_median = ?, sales_avg = ?, sales_low = ?, sales_high = ?,
                    sales_last_sold = ?, sales_fetched_at = ?
                WHERE id = ?
            """, (stats["median"], stats["avg"], stats["low"], stats["high"],
                  stats["last_sold"], now, rid))
        else:
            c.execute("UPDATE releases SET sales_fetched_at = ? WHERE id = ?", (now, rid))


def scrape_and_store(release_id: int) -> list[int]:
    """Scrape one release, score listings, store. Return list of NEW listing IDs."""
    _refresh_sales_history(release_id)

    with db.conn() as c:
        row = c.execute(
            "SELECT sales_median, sales_avg FROM releases WHERE id = ?", (release_id,)
        ).fetchone()
    release_median = (row["sales_median"] or row["sales_avg"]) if row else None

    try:
        listings = fetch_release_listings(release_id)
    except Exception as e:
        print(f"  scrape error for release {release_id}: {e}")
        return []

    def _total(lst):
        ship = lst.shipping_usd if lst.shipping_usd is not None else SHIPPING_FALLBACK
        return lst.price_usd + ship, lst.shipping_usd is None

    new_listing_ids: list[int] = []
    now = datetime.utcnow().isoformat()
    with db.conn() as c:
        for lst in listings:
            total, was_fallback = _total(lst)
            delta = ((total - release_median) / release_median * 100) if release_median else None
            tag = scoring.deal_tag(delta)

            existed = c.execute(
                "SELECT 1 FROM listings WHERE id = ?", (lst.listing_id,)
            ).fetchone() is not None

            c.execute("""
                INSERT INTO listings(
                    id, release_id, price, shipping, total, shipping_was_fallback,
                    currency, media_condition, sleeve_condition, seller, ships_from, url,
                    delta_pct, deal_tag, first_seen, last_seen, dismissed, notified
                ) VALUES (?,?,?,?,?,?, 'USD',?,?,?,?,?,?,?,?,?,0,0)
                ON CONFLICT(id) DO UPDATE SET
                    price=excluded.price,
                    shipping=excluded.shipping,
                    total=excluded.total,
                    shipping_was_fallback=excluded.shipping_was_fallback,
                    delta_pct=excluded.delta_pct,
                    deal_tag=excluded.deal_tag,
                    last_seen=excluded.last_seen
            """, (
                lst.listing_id, lst.release_id, lst.price_usd, lst.shipping_usd, total,
                1 if was_fallback else 0,
                lst.media_condition, lst.sleeve_condition, lst.seller, lst.ships_from, lst.url,
                delta, tag, now, now,
            ))
            if not existed:
                new_listing_ids.append(lst.listing_id)
    return new_listing_ids


def run_refresh() -> None:
    print("Fetching wantlist from Discogs...")
    client = WantlistClient.from_env()
    wants = client.get_wantlist_wants()
    print(f"  {len(wants)} items in wantlist")

    now = datetime.utcnow().isoformat()
    with db.conn() as c:
        for w in wants:
            c.execute("""
                INSERT OR IGNORE INTO releases(id, title, artist, year, label, thumb, resolved_at)
                VALUES (?,?,?,?,?,?,?)
            """, (w["release_id"], w["title"], w["artist"], w["year"], w["label"], w["thumb"], now))

    with db.conn() as c:
        release_ids = [row["id"] for row in c.execute("SELECT id FROM releases")]

    print(f"\nScraping marketplace listings ({len(release_ids)} releases)...")
    new_count = 0
    deal_listings: list[tuple[dict, dict]] = []

    for i, rid in enumerate(release_ids, 1):
        with db.conn() as c:
            r = c.execute("SELECT title, artist FROM releases WHERE id = ?", (rid,)).fetchone()
        label = f"{r['artist']} — {r['title']}" if r else str(rid)
        print(f"  [{i}/{len(release_ids)}] {label}")
        new_ids = scrape_and_store(rid)
        new_count += len(new_ids)
        if new_ids:
            with db.conn() as c:
                for lid in new_ids:
                    listing = c.execute(
                        "SELECT * FROM listings WHERE id = ?", (lid,)
                    ).fetchone()
                    if listing and listing["deal_tag"] in ("🔥", "👍"):
                        deal_listings.append(({"artist": r["artist"], "title": r["title"]}, dict(listing)))

    print(f"\n{new_count} new listings; {len(deal_listings)} new deals")
    for info, listing in deal_listings:
        title = f"Deal: {info['artist']} — {info['title']}"
        msg = f"{listing['deal_tag']} ${listing['total']:.2f} ({listing['delta_pct']:+.0f}%) {listing['media_condition']}"
        alerts.notify(title, msg, listing["url"])
        with db.conn() as c:
            c.execute("UPDATE listings SET notified = 1 WHERE id = ?", (listing["id"],))

    db.set_meta("last_refreshed_at", datetime.utcnow().isoformat())


def rescore_all() -> None:
    """Fetch sales history for any release missing it, then re-tag all listings."""
    with db.conn() as c:
        rids = [row["id"] for row in c.execute(
            "SELECT id FROM releases WHERE sales_fetched_at IS NULL"
        )]
    print(f"Fetching sales history for {len(rids)} releases...")
    for i, rid in enumerate(rids, 1):
        if i % 25 == 0:
            print(f"  {i}/{len(rids)}")
        _refresh_sales_history(rid)

    print("Rescoring listings against per-release median...")
    with db.conn() as c:
        all_listings = list(c.execute("""
            SELECT l.id, l.release_id, l.total,
                   COALESCE(r.sales_median, r.sales_avg) AS med
            FROM listings l JOIN releases r ON r.id = l.release_id
        """))
        updated = 0
        for row in all_listings:
            med = row["med"]
            delta = ((row["total"] - med) / med * 100) if med else None
            tag = scoring.deal_tag(delta)
            c.execute(
                "UPDATE listings SET delta_pct = ?, deal_tag = ? WHERE id = ?",
                (delta, tag, row["id"]),
            )
            updated += 1
    print(f"Rescored {updated} listings.")


if __name__ == "__main__":
    db.init_db()
    run_refresh()
```

- [ ] **Step 3: Run existing refresh tests to verify they still pass**

```bash
python -m pytest tests/test_refresh_metadata.py tests/test_refresh_progress.py -v
```

Expected: all PASS

- [ ] **Step 4: Commit**

```bash
git add tracker/refresh.py
git commit -m "feat: rewrite run_refresh() to fetch Discogs wantlist directly; drop parse_wishlist path"
```

---

## Task 4: Simplify bundle.py and update its tests

**Files:**
- Modify: `tracker/bundle.py`
- Modify: `tests/test_bundle.py`

- [ ] **Step 1: Rewrite tracker/bundle.py**

Replace the entire file with:

```python
"""Bundle finder: group DB listings by seller, score by price-weighted savings."""
from dataclasses import dataclass

from tracker import db

# Qualifying media conditions: VG or better (full Discogs label strings)
_QUALIFYING_FULL = {
    "mint (m)",
    "near mint (nm or m-)",
    "very good plus (vg+)",
    "very good (vg)",
}

# Short-form aliases (case-insensitive) for robustness
_QUALIFYING_SHORT = {"m", "nm", "nm (or m-)", "vg+", "vg"}


def is_qualifying_condition(condition: str) -> bool:
    """Return True if media condition is Very Good or better."""
    normed = (condition or "").strip().lower()
    return normed in _QUALIFYING_FULL or normed in _QUALIFYING_SHORT


@dataclass(frozen=True)
class BundleListing:
    album: str
    artist: str
    media_condition: str
    sleeve_condition: str
    price: float
    total: float
    url: str
    median: float | None
    delta_pct: float | None


@dataclass(frozen=True)
class Bundle:
    seller: str
    listings: tuple[BundleListing, ...]
    score: float | None       # signed %, positive = below market; None if no median data
    scored_count: int
    total_cost: float


def score_bundle(listings: list[BundleListing]) -> tuple[float | None, int]:
    """Return (bundle_score %, scored_count).

    Price-weighted average savings vs. sales_median.
    Positive score = listings priced below market median.
    Only listings with non-null median contribute.
    """
    weighted_sum = 0.0
    total_weight = 0.0
    scored = 0
    for item in listings:
        if item.median is None or item.median == 0:
            continue
        item_score = (item.median - item.price) / item.median
        weight = item.price
        weighted_sum += item_score * weight
        total_weight += weight
        scored += 1
    if total_weight == 0.0:
        return None, 0
    return (weighted_sum / total_weight) * 100, scored


def fetch_bundles(min_records: int = 3) -> list[Bundle]:
    """Query DB, group qualifying listings by seller, return scored bundles.

    Qualifying = dismissed=0 AND media condition VG or better.
    Bundles with fewer than min_records listings are excluded.
    Sorted: scored bundles by score descending, null-score bundles last.
    """
    sql = """
        SELECT
            l.seller,
            r.title AS album,
            r.artist,
            l.media_condition,
            l.sleeve_condition,
            l.price,
            l.total,
            l.url,
            COALESCE(r.sales_median, r.sales_avg) AS median,
            l.delta_pct
        FROM listings l
        JOIN releases r ON r.id = l.release_id
        WHERE l.dismissed = 0
          AND l.seller IS NOT NULL
          AND l.seller != ''
        ORDER BY l.seller, r.title
    """
    by_seller: dict[str, list[BundleListing]] = {}
    with db.conn() as c:
        for row in c.execute(sql):
            if not is_qualifying_condition(row["media_condition"]):
                continue
            seller = row["seller"]
            if seller not in by_seller:
                by_seller[seller] = []
            by_seller[seller].append(BundleListing(
                album=row["album"] or "",
                artist=row["artist"] or "",
                media_condition=row["media_condition"] or "",
                sleeve_condition=row["sleeve_condition"] or "",
                price=float(row["price"] or 0),
                total=float(row["total"] or row["price"] or 0),
                url=row["url"] or "",
                median=float(row["median"]) if row["median"] is not None else None,
                delta_pct=float(row["delta_pct"]) if row["delta_pct"] is not None else None,
            ))

    bundles: list[Bundle] = []
    for seller, listings in by_seller.items():
        if len(listings) < min_records:
            continue
        sorted_listings = sorted(listings, key=lambda x: x.album.lower())
        bundle_score, scored_count = score_bundle(listings)
        bundles.append(Bundle(
            seller=seller,
            listings=tuple(sorted_listings),
            score=bundle_score,
            scored_count=scored_count,
            total_cost=sum(item.total for item in listings),
        ))

    bundles.sort(key=lambda b: (b.score is None, -(b.score or 0)))
    return bundles
```

- [ ] **Step 2: Run existing bundle tests to see what breaks**

```bash
python -m pytest tests/test_bundle.py -v
```

Expected: several FAIL — `BundleListing` missing `priority`, `PRIORITY_WEIGHTS` import gone, DB seed uses `wishlist_items`

- [ ] **Step 3: Rewrite tests/test_bundle.py**

Replace the entire file with:

```python
"""Unit tests for tracker/bundle.py — scoring and condition normalization."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tracker.bundle import (
    BundleListing,
    Bundle,
    is_qualifying_condition,
    score_bundle,
    fetch_bundles,
)


def _listing(**kwargs) -> BundleListing:
    defaults = dict(
        album="Album", artist="Artist",
        media_condition="Very Good Plus (VG+)", sleeve_condition="Very Good (VG)",
        price=10.0, total=17.0, url="", median=None, delta_pct=None,
    )
    defaults.update(kwargs)
    return BundleListing(**defaults)


class TestIsQualifyingCondition(unittest.TestCase):
    def test_full_form_vg_qualifies(self):
        self.assertTrue(is_qualifying_condition("Very Good (VG)"))

    def test_full_form_vgplus_qualifies(self):
        self.assertTrue(is_qualifying_condition("Very Good Plus (VG+)"))

    def test_full_form_nm_qualifies(self):
        self.assertTrue(is_qualifying_condition("Near Mint (NM or M-)"))

    def test_full_form_mint_qualifies(self):
        self.assertTrue(is_qualifying_condition("Mint (M)"))

    def test_short_form_vg_qualifies(self):
        self.assertTrue(is_qualifying_condition("VG"))

    def test_short_form_vgplus_qualifies(self):
        self.assertTrue(is_qualifying_condition("VG+"))

    def test_short_form_nm_qualifies(self):
        self.assertTrue(is_qualifying_condition("NM"))

    def test_case_insensitive(self):
        self.assertTrue(is_qualifying_condition("very good (vg)"))
        self.assertTrue(is_qualifying_condition("NEAR MINT (NM OR M-)"))

    def test_gplus_does_not_qualify(self):
        self.assertFalse(is_qualifying_condition("Good Plus (G+)"))

    def test_good_does_not_qualify(self):
        self.assertFalse(is_qualifying_condition("Good (G)"))

    def test_fair_does_not_qualify(self):
        self.assertFalse(is_qualifying_condition("Fair (F)"))

    def test_poor_does_not_qualify(self):
        self.assertFalse(is_qualifying_condition("Poor (P)"))

    def test_empty_does_not_qualify(self):
        self.assertFalse(is_qualifying_condition(""))

    def test_none_does_not_qualify(self):
        self.assertFalse(is_qualifying_condition(None))


class TestScoreBundle(unittest.TestCase):
    def test_empty_listings_returns_none(self):
        score, count = score_bundle([])
        self.assertIsNone(score)
        self.assertEqual(count, 0)

    def test_all_no_median_returns_none(self):
        listings = [_listing(median=None), _listing(median=None)]
        score, count = score_bundle(listings)
        self.assertIsNone(score)
        self.assertEqual(count, 0)

    def test_below_median_gives_positive_score(self):
        # price=10, median=20 → item_score = (20-10)/20 = 0.5 → 50%
        listings = [_listing(price=10.0, median=20.0)]
        score, count = score_bundle(listings)
        self.assertAlmostEqual(score, 50.0, places=1)
        self.assertEqual(count, 1)

    def test_above_median_gives_negative_score(self):
        # price=30, median=20 → item_score = (20-30)/20 = -0.5 → -50%
        listings = [_listing(price=30.0, median=20.0)]
        score, count = score_bundle(listings)
        self.assertAlmostEqual(score, -50.0, places=1)
        self.assertEqual(count, 1)

    def test_partial_median_data(self):
        with_median = _listing(price=10.0, median=20.0)
        no_median = _listing(price=5.0, median=None)
        score, count = score_bundle([with_median, no_median])
        self.assertEqual(count, 1)
        self.assertAlmostEqual(score, 50.0, places=1)


class TestFetchBundlesIntegration(unittest.TestCase):
    """Integration tests using a real (temporary) DB."""

    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self._db_path = Path(self._tmp.name)
        self._patcher = patch("tracker.db.DB_PATH", self._db_path)
        self._patcher.start()
        import tracker.db as db_module
        db_module.init_db()

        with db_module.conn() as c:
            c.execute("INSERT INTO releases(id,title,artist,sales_median,sales_avg) VALUES (101,'Kind of Blue','Miles Davis',25.0,26.0)")
            c.execute("INSERT INTO releases(id,title,artist,sales_median,sales_avg) VALUES (102,'A Love Supreme','John Coltrane',40.0,41.0)")
            c.execute("INSERT INTO releases(id,title,artist,sales_median,sales_avg) VALUES (103,'Innervisions','Stevie Wonder',30.0,31.0)")

            # BigSeller has 3 qualifying listings
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (1,101,20.0,27.0,'BigSeller','Very Good Plus (VG+)','Very Good (VG)',0,'http://a')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (2,102,35.0,42.0,'BigSeller','Very Good (VG)','Good Plus (G+)',0,'http://b')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (3,103,28.0,35.0,'BigSeller','Near Mint (NM or M-)','Very Good Plus (VG+)',0,'http://c')")

            # SmallSeller has only 2 → should be excluded
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (4,101,22.0,29.0,'SmallSeller','Very Good Plus (VG+)','Very Good (VG)',0,'http://d')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (5,102,38.0,45.0,'SmallSeller','Very Good (VG)','Fair (F)',0,'http://e')")

    def tearDown(self):
        import tracker.db as db_module
        self._patcher.stop()
        self._db_path.unlink(missing_ok=True)

    def test_seller_with_three_records_included(self):
        bundles = fetch_bundles(min_records=3)
        self.assertIn("BigSeller", [b.seller for b in bundles])

    def test_seller_with_two_records_excluded(self):
        bundles = fetch_bundles(min_records=3)
        self.assertNotIn("SmallSeller", [b.seller for b in bundles])

    def test_gplus_condition_excluded(self):
        import tracker.db as db_module
        with db_module.conn() as c:
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (10,101,15.0,22.0,'BadCondSeller','Good Plus (G+)','Good Plus (G+)',0,'http://x')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (11,102,15.0,22.0,'BadCondSeller','Good Plus (G+)','Very Good (VG)',0,'http://y')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (12,103,15.0,22.0,'BadCondSeller','Good Plus (G+)','Very Good Plus (VG+)',0,'http://z')")
        bundles = fetch_bundles(min_records=3)
        self.assertNotIn("BadCondSeller", [b.seller for b in bundles])

    def test_dismissed_listing_excluded(self):
        import tracker.db as db_module
        with db_module.conn() as c:
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (20,101,10.0,17.0,'DismissedSeller','Very Good Plus (VG+)','Very Good (VG)',1,'http://p')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (21,102,10.0,17.0,'DismissedSeller','Very Good (VG)','Very Good (VG)',1,'http://q')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (22,103,10.0,17.0,'DismissedSeller','Near Mint (NM or M-)','Very Good (VG)',1,'http://r')")
        bundles = fetch_bundles(min_records=3)
        self.assertNotIn("DismissedSeller", [b.seller for b in bundles])

    def test_sleeve_condition_does_not_exclude(self):
        # BigSeller listing 2 has G+ sleeve — should still be in results
        bundles = fetch_bundles(min_records=3)
        big = next(b for b in bundles if b.seller == "BigSeller")
        self.assertEqual(len(big.listings), 3)

    def test_null_score_bundle_sorts_below_scored(self):
        import tracker.db as db_module
        with db_module.conn() as c:
            c.execute("INSERT INTO releases(id,title,artist) VALUES (201,'X','X')")
            c.execute("INSERT INTO releases(id,title,artist) VALUES (202,'Y','Y')")
            c.execute("INSERT INTO releases(id,title,artist) VALUES (203,'Z','Z')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (30,201,10.0,17.0,'NullScoreSeller','Very Good (VG)','Very Good (VG)',0,'http://1')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (31,202,10.0,17.0,'NullScoreSeller','Very Good (VG)','Very Good (VG)',0,'http://2')")
            c.execute("INSERT INTO listings(id,release_id,price,total,seller,media_condition,sleeve_condition,dismissed,url) VALUES (32,203,10.0,17.0,'NullScoreSeller','Very Good (VG)','Very Good (VG)',0,'http://3')")
        bundles = fetch_bundles(min_records=3)
        sellers = [b.seller for b in bundles]
        self.assertIn("NullScoreSeller", sellers)
        self.assertIn("BigSeller", sellers)
        self.assertLess(sellers.index("BigSeller"), sellers.index("NullScoreSeller"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 4: Run bundle tests**

```bash
python -m pytest tests/test_bundle.py -v
```

Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add tracker/bundle.py tests/test_bundle.py
git commit -m "feat: remove priority weighting from bundle scorer; drop wishlist_items join"
```

---

## Task 5: Update web.py

**Files:**
- Modify: `tracker/web.py`

- [ ] **Step 1: Verify web route tests pass before changes**

```bash
python -m pytest tests/test_tools_routes.py -v
```

Expected: all PASS (baseline)

- [ ] **Step 2: Update index() SQL and grouping in tracker/web.py**

Replace the `index()` function (lines 938–1028):

```python
@app.route("/")
def index():
    filt = request.args.get("filter", "all")
    sort = request.args.get("sort", "delta")

    rank = {"🔥": 0, "👍": 1, "➖": 2, "⚠️": 3, "?": 4}

    sql = """
        SELECT l.*, r.title AS release_title, r.title AS album, r.artist,
               COALESCE(r.sales_median, r.sales_avg) AS median,
               r.id AS release_group_id
        FROM listings l
        JOIN releases r ON r.id = l.release_id
    """
    where = []
    params = []
    if filt == "deals":
        where.append("l.deal_tag IN ('🔥','👍')")
    if where:
        sql += " WHERE " + " AND ".join(where)

    with db.conn() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
        total = c.execute("SELECT COUNT(*) FROM listings WHERE dismissed=0").fetchone()[0]
        deal_count = c.execute(
            "SELECT COUNT(*) FROM listings WHERE dismissed=0 AND deal_tag IN ('🔥','👍')"
        ).fetchone()[0]

    groups: dict[int, dict] = {}
    for r in rows:
        gid = r["release_group_id"]
        if gid not in groups:
            groups[gid] = {
                "release_id": gid,
                "album": r["album"],
                "artist": r["artist"],
                "listings": [],
            }
        groups[gid]["listings"].append(r)

    out = []
    for g in groups.values():
        listings = sorted(
            g["listings"],
            key=lambda x: (x["dismissed"], rank.get(x["deal_tag"], 5),
                           x["delta_pct"] if x["delta_pct"] is not None else 999),
        )
        active = [l for l in listings if not l["dismissed"]]
        best = active[0] if active else listings[0]
        g["listings"] = listings[:5]
        g["count"] = len(active)
        g["best_tag"] = best["deal_tag"]
        g["best_total"] = best["total"]
        g["best_median"] = best["median"]
        g["best_delta"] = best["delta_pct"]
        out.append(g)

    if sort == "price":
        out.sort(key=lambda g: g["best_total"])
    else:  # delta
        out.sort(key=lambda g: (rank.get(g["best_tag"], 5),
                                g["best_delta"] if g["best_delta"] is not None else 999))

    def qs_with(**kwargs):
        p = {"filter": filt, "sort": sort}
        p.update(kwargs)
        return "&".join(f"{k}={v}" for k, v in p.items() if v)

    return render_template_string(
        PAGE,
        groups=out,
        filt=filt,
        sort=sort,
        total=total,
        deal_count=deal_count,
        qs_with=qs_with,
    )
```

- [ ] **Step 3: Update the PAGE template constant**

In the `PAGE` string, make these changes:

a) **Header meta** — remove `{{ groups|length }} albums with hits ·` line if it references source, leave total/deal_count as-is. The current line is fine: `{{ total }} listings · {{ groups|length }} albums with hits · {{ deal_count }} deal listings` — keep it.

b) **Remove the genre dropdown** — replace the `<div class="nav-bar">` section. Change:

```html
<div class="nav-bar">
  <details class="genre-dropdown" id="genre-dropdown">
    <summary>
      {% if current_source %}{{ current_source }}{% else %}All genres{% endif %}
      <span class="chevron">▾</span>
    </summary>
    <div class="genre-menu">
      <a href="{{ url_for('index') }}" {% if not current_source %}class="genre-active"{% endif %}>All genres</a>
      <hr>
      {% for s in sources %}
        <a href="{{ url_for('index', source=s) }}" {% if current_source == s %}class="genre-active"{% endif %}>{{ s }}</a>
      {% endfor %}
    </div>
  </details>
  <div class="nav-actions">
    <a href="{{ url_for('tools_index') }}" class="nav-tools">⚙ Tools</a>
    <div>
      <button class="nav-refresh" id="refresh-btn" onclick="doTrackerRefresh()">↻ Refresh</button>
      <div id="last-updated-note"></div>
    </div>
  </div>
</div>
```

to:

```html
<div class="nav-bar">
  <div class="nav-actions">
    <a href="{{ url_for('tools_index') }}" class="nav-tools">⚙ Tools</a>
    <div>
      <button class="nav-refresh" id="refresh-btn" onclick="doTrackerRefresh()">↻ Refresh</button>
      <div id="last-updated-note"></div>
    </div>
  </div>
</div>
```

c) **Remove priority sort** — in the filters bar, change:

```html
  <a href="?{{ qs_with(sort='delta') }}" class="{{ 'filter-active' if sort=='delta' else '' }}">Best deal</a>
  <a href="?{{ qs_with(sort='price') }}" class="{{ 'filter-active' if sort=='price' else '' }}">Lowest price</a>
  <a href="?{{ qs_with(sort='priority') }}" class="{{ 'filter-active' if sort=='priority' else '' }}">Priority</a>
```

to:

```html
  <a href="?{{ qs_with(sort='delta') }}" class="{{ 'filter-active' if sort=='delta' else '' }}">Best deal</a>
  <a href="?{{ qs_with(sort='price') }}" class="{{ 'filter-active' if sort=='price' else '' }}">Lowest price</a>
```

d) **Remove priority/source display in album rows** — change the album-artist div:

```html
      <div class="album-artist">{{ g.artist }} · <span class="priority-{{ g.priority }}">{{ g.priority }}</span> · <span class="fb">{{ g.source_file.replace('_vinyl', '').replace('.md', '') }}</span></div>
```

to:

```html
      <div class="album-artist">{{ g.artist }}</div>
```

- [ ] **Step 4: Update BUNDLE_RESULTS_TEMPLATE and web.py imports**

a) Remove `PRIORITY_SYMBOLS` from the import at the top of `web.py`:

Change:
```python
from tracker.bundle import fetch_bundles, PRIORITY_SYMBOLS
```
to:
```python
from tracker.bundle import fetch_bundles
```

b) In `BUNDLE_RESULTS_TEMPLATE`, remove the priority symbol column. Change the `<thead>` row:

```html
        <tr><th></th><th>Album</th><th>Artist</th><th>Cond</th><th style="text-align:right;">Price</th><th style="text-align:right;">Median</th><th style="text-align:right;">Δ</th></tr>
```

to:

```html
        <tr><th>Album</th><th>Artist</th><th>Cond</th><th style="text-align:right;">Price</th><th style="text-align:right;">Median</th><th style="text-align:right;">Δ</th></tr>
```

And in the `<tbody>` rows, remove the `<td>{{ symbols.get(r.priority, '·') }}</td>` cell:

Change:
```html
        <tr>
          <td>{{ symbols.get(r.priority, '·') }}</td>
          <td><a class="listing" href="{{ r.url }}" target="_blank">{{ r.album }}</a></td>
```

to:

```html
        <tr>
          <td><a class="listing" href="{{ r.url }}" target="_blank">{{ r.album }}</a></td>
```

c) In the `tools_bundle_finder_results` route, remove `symbols=PRIORITY_SYMBOLS` from the `render_template_string` call:

Change:
```python
    return render_template_string(BUNDLE_RESULTS_TEMPLATE, bundles=bundles, symbols=PRIORITY_SYMBOLS)
```

to:

```python
    return render_template_string(BUNDLE_RESULTS_TEMPLATE, bundles=bundles)
```

- [ ] **Step 5: Run web route tests**

```bash
python -m pytest tests/test_tools_routes.py -v
```

Expected: all PASS

- [ ] **Step 6: Run full test suite**

```bash
python -m pytest tests/ -v
```

Expected: all PASS

- [ ] **Step 7: Commit**

```bash
git add tracker/web.py
git commit -m "feat: remove wishlist_items join from web UI; drop genre dropdown and priority sort"
```

---

## Task 6: Run migration on live DB and verify

- [ ] **Step 1: Back up the live DB**

```bash
cp tracker.db tracker.db.backup-$(date +%Y%m%d)
```

- [ ] **Step 2: Run migration**

```bash
python -c "
import tracker.db as db
db.migrate_schema()
print('Migration complete')
"
```

Expected output: `Migration complete` (no errors)

- [ ] **Step 3: Verify schema**

```bash
python -c "
import sqlite3
c = sqlite3.connect('tracker.db')
tables = [r[0] for r in c.execute(\"SELECT name FROM sqlite_master WHERE type='table'\")]
print('Tables:', tables)
cols = [r[1] for r in c.execute('PRAGMA table_info(releases)')]
print('releases cols:', cols)
"
```

Expected: `wishlist_items` not in tables, `wishlist_item_id` not in releases cols

- [ ] **Step 4: Smoke test the web server**

```bash
python tracker.py web &
sleep 2
curl -s http://127.0.0.1:5000/ | grep -c "album-title"
```

Expected: a non-zero number (albums rendering from releases table)

Kill the server: `kill %1`

- [ ] **Step 5: Final commit**

```bash
git add -u
git commit -m "chore: run schema migration on live DB (backup retained)"
```
