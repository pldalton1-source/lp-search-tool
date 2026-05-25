"""Tests for generate_store_guide — pure logic only (no iCloud writes)."""
import json
import unittest
from pathlib import Path

from tracker.store_parser import StoreItem


def _item(artist, album, priority="must", rarity="🟢", discogs_id=None, year="1970", genre="Jazz"):
    return StoreItem(
        artist=artist, album=album, year=year,
        priority=priority, rarity=rarity, genre=genre,
        discogs_id=discogs_id, status="want",
    )


class TestBuildRecords(unittest.TestCase):
    def test_includes_price_when_discogs_id_matches(self):
        from generate_store_guide import build_records
        items = [_item("Miles Davis", "Kind of Blue", discogs_id=123)]
        prices = {"123": {"avg": 14.00, "median": 12.50, "low": 8.0, "high": 22.0}}
        records = build_records(items, prices)
        self.assertEqual(records[0]["avg"], 14.00)
        self.assertEqual(records[0]["median"], 12.50)

    def test_prices_none_when_no_discogs_id(self):
        from generate_store_guide import build_records
        items = [_item("Artist", "Album", discogs_id=None)]
        records = build_records(items, {})
        self.assertIsNone(records[0]["avg"])
        self.assertIsNone(records[0]["median"])

    def test_prices_none_when_not_in_cache(self):
        from generate_store_guide import build_records
        items = [_item("Artist", "Album", discogs_id=999)]
        records = build_records(items, {})
        self.assertIsNone(records[0]["avg"])

    def test_priority_label_must(self):
        from generate_store_guide import build_records
        items = [_item("A", "B", priority="must")]
        records = build_records(items, {})
        self.assertEqual(records[0]["priority_label"], "⭐")

    def test_priority_label_essential(self):
        from generate_store_guide import build_records
        items = [_item("A", "B", priority="essential")]
        records = build_records(items, {})
        self.assertEqual(records[0]["priority_label"], "🎵")

    def test_sorted_must_before_essential(self):
        from generate_store_guide import build_records
        items = [
            _item("Z Artist", "Z Album", priority="essential"),
            _item("A Artist", "A Album", priority="must"),
        ]
        records = build_records(items, {})
        self.assertEqual(records[0]["priority"], "must")
        self.assertEqual(records[1]["priority"], "essential")


class TestGenerate(unittest.TestCase):
    def test_generate_writes_valid_html(self):
        from generate_store_guide import generate
        import tempfile

        items = [_item("Miles Davis", "Kind of Blue", discogs_id=123)]
        prices = {"123": {"avg": 14.00, "median": 12.50, "low": 8.0, "high": 22.0}}

        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "guide.html"
            from unittest.mock import patch
            with patch("generate_store_guide.parse_store_items", return_value=items), \
                 patch("generate_store_guide.find_guide_paths", return_value=[]), \
                 patch("generate_store_guide.PRICES_PATH", Path(tmpdir) / "prices.json"):
                Path(tmpdir, "prices.json").write_text(json.dumps(prices))
                generate(out)

            html = out.read_text()
            self.assertIn("<!doctype html", html.lower())
            self.assertIn("Miles Davis", html)
            self.assertNotIn("__RECORDS_JSON__", html)
            self.assertNotIn("__GENRES_JSON__", html)
            self.assertNotIn("__GENERATED_AT__", html)

    def test_generate_creates_parent_dirs(self):
        from generate_store_guide import generate
        import tempfile
        from unittest.mock import patch

        items = [_item("A", "B")]
        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "nested" / "deep" / "guide.html"
            with patch("generate_store_guide.parse_store_items", return_value=items), \
                 patch("generate_store_guide.find_guide_paths", return_value=[]), \
                 patch("generate_store_guide.PRICES_PATH", Path(tmpdir) / "prices.json"):
                generate(out)
            self.assertTrue(out.exists())


if __name__ == "__main__":
    unittest.main()
