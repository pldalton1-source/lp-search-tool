"""Tests for tracker.store_parser."""
import textwrap
import unittest
from pathlib import Path
import tempfile, os

from tracker.store_parser import StoreItem, _genre_from_path, parse_store_items


SAMPLE_MD = textwrap.dedent("""\
    # Jazz Guide

    | Status | Priority | Album | Artist | Year | Label | Why It Matters | Vinyl | Discogs ID |
    |--------|----------|-------|--------|------|-------|----------------|-------|------------|
    | `[ ]` | ⭐ | **Kind of Blue** | Miles Davis | 1959 | Columbia | Great album. | 🟢 |  |
    | `[ ]` | 🎵 | **Mingus Ah Um** | Charles Mingus | 1959 | Columbia | Also great. | 🟡 | 7654321 |
    | `[x]` | ⭐ | **A Love Supreme** | John Coltrane | 1965 | Impulse! | Owned. | 🔴 |  |
""")


class TestGenreFromPath(unittest.TestCase):
    def test_jazz_file(self):
        self.assertEqual(_genre_from_path(Path("jazz_vinyl_collection.md")), "Jazz")

    def test_reggae_file(self):
        self.assertEqual(_genre_from_path(Path("reggae_vinyl_classics.md")), "Reggae")

    def test_soul_file(self):
        self.assertEqual(_genre_from_path(Path("soul_vinyl_classics.md")), "Soul / R&B")

    def test_unknown_file_falls_back_to_stem(self):
        result = _genre_from_path(Path("world_vinyl_guide.md"))
        self.assertIsInstance(result, str)
        self.assertTrue(len(result) > 0)


class TestParseStoreItems(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix="_jazz_vinyl_collection.md",
            delete=False, dir="/tmp"
        )
        self.tmp.write(SAMPLE_MD)
        self.tmp.close()
        self.path = Path(self.tmp.name)

    def tearDown(self):
        os.unlink(self.tmp.name)

    def test_extracts_artist_and_album(self):
        items = parse_store_items([self.path])
        titles = {i.album for i in items}
        self.assertIn("Kind of Blue", titles)
        self.assertIn("Mingus Ah Um", titles)

    def test_extracts_year(self):
        items = parse_store_items([self.path])
        blues = next(i for i in items if i.album == "Kind of Blue")
        self.assertEqual(blues.year, "1959")

    def test_extracts_rarity(self):
        items = parse_store_items([self.path])
        blues = next(i for i in items if i.album == "Kind of Blue")
        self.assertEqual(blues.rarity, "🟢")
        mingus = next(i for i in items if i.album == "Mingus Ah Um")
        self.assertEqual(mingus.rarity, "🟡")

    def test_extracts_discogs_id(self):
        items = parse_store_items([self.path])
        mingus = next(i for i in items if i.album == "Mingus Ah Um")
        self.assertEqual(mingus.discogs_id, 7654321)

    def test_no_discogs_id_returns_none(self):
        items = parse_store_items([self.path])
        blues = next(i for i in items if i.album == "Kind of Blue")
        self.assertIsNone(blues.discogs_id)

    def test_genre_derived_from_filename(self):
        items = parse_store_items([self.path])
        # filename contains "jazz" → "Jazz"
        self.assertTrue(all("jazz" in i.genre.lower() for i in items))

    def test_priority_must(self):
        items = parse_store_items([self.path])
        blues = next(i for i in items if i.album == "Kind of Blue")
        self.assertEqual(blues.priority, "must")

    def test_priority_essential(self):
        items = parse_store_items([self.path])
        mingus = next(i for i in items if i.album == "Mingus Ah Um")
        self.assertEqual(mingus.priority, "essential")

    def test_status_owned(self):
        items = parse_store_items([self.path])
        coltrane = next(i for i in items if i.album == "A Love Supreme")
        self.assertEqual(coltrane.status, "owned")

    def test_deduplicates_across_files(self):
        # Same record in two files — should appear once
        items = parse_store_items([self.path, self.path])
        albums = [i.album for i in items]
        self.assertEqual(len(albums), len(set(albums)))


if __name__ == "__main__":
    unittest.main()
