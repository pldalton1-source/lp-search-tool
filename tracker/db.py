"""SQLite storage for the vinyl wishlist tracker."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "tracker.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS wishlist_items (
    id INTEGER PRIMARY KEY,
    source_file TEXT NOT NULL,
    album TEXT NOT NULL,
    artist TEXT NOT NULL,
    priority TEXT,
    UNIQUE(source_file, album, artist)
);

CREATE TABLE IF NOT EXISTS releases (
    id INTEGER PRIMARY KEY,           -- discogs release id
    wishlist_item_id INTEGER REFERENCES wishlist_items(id),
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
    shipping REAL,                    -- null if not disclosed
    total REAL,                       -- price + shipping (or +7 fallback)
    shipping_was_fallback INTEGER,    -- 1 if we used $7 fallback
    currency TEXT,
    media_condition TEXT,
    sleeve_condition TEXT,
    seller TEXT,
    ships_from TEXT,
    url TEXT,
    delta_pct REAL,                   -- vs median; null if no median
    deal_tag TEXT,                    -- 🔥 / 👍 / ➖ / ⚠️
    first_seen TEXT,
    last_seen TEXT,
    dismissed INTEGER DEFAULT 0,
    notified INTEGER DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_listings_release ON listings(release_id);
CREATE INDEX IF NOT EXISTS idx_listings_last_seen ON listings(last_seen);
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        c.executescript(SCHEMA)


if __name__ == "__main__":
    init_db()
    print(f"Initialized {DB_PATH}")
