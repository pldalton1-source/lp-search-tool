"""Tests for refresh_store_prices — logic only, no network calls."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import tempfile

from tracker.store_parser import StoreItem


def _make_item(artist: str, album: str, discogs_id: int | None = None) -> "StoreItem":
    return StoreItem(
        artist=artist, album=album, year="1970",
        priority="must", rarity="🟢", genre="Jazz",
        discogs_id=discogs_id, status="want",
    )


class TestRefreshLogic(unittest.TestCase):
    def test_refresh_writes_prices_for_items_with_discogs_id(self):
        from refresh_store_prices import refresh

        items = [
            _make_item("Miles Davis", "Kind of Blue", discogs_id=123),
            _make_item("John Coltrane", "A Love Supreme", discogs_id=None),
        ]
        fake_stats = {"median": 12.50, "avg": 14.00, "low": 8.00, "high": 22.00, "last_sold": None}

        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "prices.json"
            with patch("refresh_store_prices.parse_store_items", return_value=items), \
                 patch("refresh_store_prices.find_guide_paths", return_value=[]), \
                 patch("refresh_store_prices.fetch_sales_history", return_value=fake_stats):
                refresh(output_path=output)

            data = json.loads(output.read_text())
            self.assertIn("123", data)
            self.assertNotIn("None", data)
            self.assertEqual(data["123"]["median"], 12.50)

    def test_refresh_skips_items_without_discogs_id(self):
        from refresh_store_prices import refresh

        items = [_make_item("Artist", "Album", discogs_id=None)]

        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "prices.json"
            with patch("refresh_store_prices.parse_store_items", return_value=items), \
                 patch("refresh_store_prices.find_guide_paths", return_value=[]), \
                 patch("refresh_store_prices.fetch_sales_history") as mock_fetch:
                refresh(output_path=output)
                mock_fetch.assert_not_called()

    def test_dry_run_does_not_write(self):
        from refresh_store_prices import refresh

        items = [_make_item("Artist", "Album", discogs_id=999)]
        fake_stats = {"median": 10.0, "avg": 11.0, "low": 8.0, "high": 15.0, "last_sold": None}

        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "prices.json"
            with patch("refresh_store_prices.parse_store_items", return_value=items), \
                 patch("refresh_store_prices.find_guide_paths", return_value=[]), \
                 patch("refresh_store_prices.fetch_sales_history", return_value=fake_stats):
                refresh(output_path=output, dry_run=True)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
