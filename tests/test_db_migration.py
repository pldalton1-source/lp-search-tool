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
        self.assertIn("releases", tables)
        self.assertIn("listings", tables)


if __name__ == "__main__":
    unittest.main()
