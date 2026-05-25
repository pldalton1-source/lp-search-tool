"""Tests for seller_match CLI helpers (pure logic only)."""
import unittest

from seller_match import parse_seller_arg, build_arg_parser, resolve_format_filter


class TestParseSellerArg(unittest.TestCase):
    def test_bare_username(self):
        self.assertEqual(parse_seller_arg("carbadynamite"), "carbadynamite")

    def test_profile_url(self):
        self.assertEqual(
            parse_seller_arg("https://www.discogs.com/seller/carbadynamite/profile"),
            "carbadynamite",
        )

    def test_url_without_profile_suffix(self):
        self.assertEqual(
            parse_seller_arg("https://www.discogs.com/seller/carbadynamite"),
            "carbadynamite",
        )

    def test_url_with_query_and_fragment(self):
        self.assertEqual(
            parse_seller_arg("https://www.discogs.com/seller/carbadynamite/profile?foo=1#bar"),
            "carbadynamite",
        )

    def test_strips_whitespace(self):
        self.assertEqual(parse_seller_arg("  carbadynamite  "), "carbadynamite")

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            parse_seller_arg("")
        with self.assertRaises(ValueError):
            parse_seller_arg("https://www.discogs.com/seller//profile")


class TestFormatFilter(unittest.TestCase):
    def _args(self, argv):
        return build_arg_parser().parse_args(argv)

    def test_defaults_to_vinyl(self):
        args = self._args(["carbadynamite"])
        self.assertEqual(resolve_format_filter(args), "Vinyl")

    def test_all_formats_disables_filter(self):
        args = self._args(["carbadynamite", "--all-formats"])
        self.assertIsNone(resolve_format_filter(args))

    def test_explicit_format_overrides_default(self):
        args = self._args(["carbadynamite", "--format", "LP"])
        self.assertEqual(resolve_format_filter(args), "LP")


if __name__ == "__main__":
    unittest.main()
