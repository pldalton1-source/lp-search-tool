"""Tests for tracker.match — normalize, score, match_inventory."""
import unittest

from tracker.match import normalize, score, match_inventory
from tracker.parse_wishlist import WishlistItem


class TestNormalize(unittest.TestCase):
    def test_strips_leading_the(self):
        self.assertEqual(normalize("The Funkadelic"), "funkadelic")

    def test_strips_discogs_disambiguation_suffix(self):
        self.assertEqual(normalize("Funkadelic (2)"), "funkadelic")

    def test_removes_bracketed_edition_notes(self):
        self.assertEqual(normalize("Kind Of Blue [reissue]"), "kind of blue")

    def test_removes_parenthetical_notes(self):
        self.assertEqual(normalize("Kind Of Blue (2009 Remaster)"), "kind of blue")

    def test_strips_accents(self):
        self.assertEqual(normalize("Café Bleu"), "cafe bleu")

    def test_expands_vol_abbreviation(self):
        self.assertEqual(normalize("Aja, Vol. 2"), "aja volume 2")

    def test_ampersand_becomes_and(self):
        self.assertEqual(normalize("Ike & Tina Turner"), "ike and tina turner")

    def test_lowercases_and_collapses_whitespace(self):
        self.assertEqual(normalize("  Maggot   Brain  "), "maggot brain")

    def test_empty_input(self):
        self.assertEqual(normalize(""), "")
        self.assertEqual(normalize("  "), "")


class TestScore(unittest.TestCase):
    def test_identical_after_normalize(self):
        self.assertGreaterEqual(score("Kind of Blue", "Kind Of Blue"), 0.99)

    def test_reissue_suffix_still_high(self):
        self.assertGreaterEqual(score("Kind of Blue", "Kind Of Blue (2009 Remaster)"), 0.8)

    def test_the_prefix_still_high(self):
        self.assertGreaterEqual(score("Funkadelic", "The Funkadelic"), 0.8)

    def test_different_albums_low(self):
        self.assertLess(score("Maggot Brain", "Cosmic Slop"), 0.5)

    def test_empty_input_is_zero(self):
        self.assertEqual(score("", "Maggot Brain"), 0.0)
        self.assertEqual(score("Maggot Brain", ""), 0.0)


def _listing(artist, title, **kw):
    base = {
        "id": 1,
        "release": {"artist": artist, "title": title},
        "condition": "Near Mint (NM or M-)",
        "sleeve_condition": "Very Good Plus (VG+)",
        "price": {"value": 25.0, "currency": "USD"},
        "ships_from": "United States",
        "uri": "https://www.discogs.com/sell/item/1",
    }
    base.update(kw)
    return base


class TestMatchInventory(unittest.TestCase):
    def setUp(self):
        self.wishlist = [
            WishlistItem(source_file="soul.md", album="Maggot Brain", artist="Funkadelic", priority="must"),
            WishlistItem(source_file="jazz.md", album="Kind of Blue", artist="Miles Davis", priority="essential"),
        ]

    def test_fuzzy_match_carries_priority_and_source(self):
        listings = [_listing("The Funkadelic", "Maggot Brain (2005 Reissue)")]
        matches = match_inventory(listings, self.wishlist, min_score=0.8)
        self.assertEqual(len(matches), 1)
        m = matches[0]
        self.assertEqual(m.wishlist_album, "Maggot Brain")
        self.assertEqual(m.wishlist_artist, "Funkadelic")
        self.assertEqual(m.priority, "must")
        self.assertEqual(m.source_file, "soul.md")
        self.assertGreaterEqual(m.score, 80)

    def test_same_artist_different_album_does_not_match(self):
        listings = [_listing("Funkadelic", "Cosmic Slop")]
        matches = match_inventory(listings, self.wishlist, min_score=0.8)
        self.assertEqual(matches, [])

    def test_multiple_listings_same_record_both_returned(self):
        listings = [
            _listing("Funkadelic", "Maggot Brain", id=10, price={"value": 30.0, "currency": "USD"}),
            _listing("Funkadelic", "Maggot Brain", id=11, price={"value": 45.0, "currency": "USD"}),
        ]
        matches = match_inventory(listings, self.wishlist, min_score=0.8)
        self.assertEqual(len(matches), 2)
        self.assertEqual({m.listing_id for m in matches}, {10, 11})

    def test_threshold_drops_loose_match(self):
        # "Funkadelics" vs "Funkadelic" normalizes to a ~0.95 similarity, not 1.0
        listings = [_listing("Funkadelics", "Maggot Brain")]
        loose = match_inventory(listings, self.wishlist, min_score=0.8)
        strict = match_inventory(listings, self.wishlist, min_score=0.97)
        self.assertEqual(len(loose), 1)
        self.assertEqual(strict, [])

    def test_carries_listing_fields(self):
        listings = [_listing("Miles Davis", "Kind of Blue", id=99)]
        matches = match_inventory(listings, self.wishlist, min_score=0.8)
        self.assertEqual(len(matches), 1)
        m = matches[0]
        self.assertEqual(m.listing_id, 99)
        self.assertEqual(m.price, 25.0)
        self.assertEqual(m.currency, "USD")
        self.assertEqual(m.media_condition, "Near Mint (NM or M-)")
        self.assertEqual(m.sleeve_condition, "Very Good Plus (VG+)")
        self.assertEqual(m.ships_from, "United States")
        self.assertEqual(m.url, "https://www.discogs.com/sell/item/1")
        self.assertEqual(m.listing_title, "Kind of Blue")
        self.assertEqual(m.listing_artist, "Miles Davis")


if __name__ == "__main__":
    unittest.main()
