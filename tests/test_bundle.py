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
