import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import unittest
import cart_analyze
from tracker.cart_analysis import CartItem, Package, score_item, score_package, compute_package_metrics, enrich_with_sales


class TestScoreItem(unittest.TestCase):
    def test_below_median_is_positive(self):
        vs_median, vs_avg = score_item(price=10.0, median=15.0, avg=14.0)
        self.assertAlmostEqual(vs_median, 1/3, places=4)
        self.assertAlmostEqual(vs_avg, 2/7, places=4)

    def test_above_median_is_negative(self):
        vs_median, vs_avg = score_item(price=20.0, median=15.0, avg=14.0)
        self.assertAlmostEqual(vs_median, -1/3, places=4)

    def test_at_median_is_zero(self):
        vs_median, vs_avg = score_item(price=15.0, median=15.0, avg=15.0)
        self.assertAlmostEqual(vs_median, 0.0, places=4)

    def test_missing_median_returns_none(self):
        vs_median, vs_avg = score_item(price=10.0, median=None, avg=14.0)
        self.assertIsNone(vs_median)
        self.assertIsNotNone(vs_avg)

    def test_missing_avg_returns_none(self):
        vs_median, vs_avg = score_item(price=10.0, median=14.0, avg=None)
        self.assertIsNotNone(vs_median)
        self.assertIsNone(vs_avg)


class TestScorePackage(unittest.TestCase):
    def _item(self, price, median):
        return CartItem(
            title="T", artist="A", price=price, listing_id=1,
            release_id=None, sales_avg=None, sales_median=median,
            sales_high=None, sales_low=None,
            vs_median=(median - price) / median if median else None,
            vs_avg=None,
        )

    def test_weighted_by_price(self):
        # item1: $10, median $20 → vs_median=0.5, weight=10
        # item2: $30, median $40 → vs_median=0.25, weight=30
        # weighted avg = (0.5*10 + 0.25*30) / (10+30) = 12.5/40 = 0.3125
        items = [self._item(10, 20), self._item(30, 40)]
        pkg = Package(seller="x", items=items, shipping=5.0)
        self.assertAlmostEqual(score_package(pkg), 0.3125, places=4)

    def test_no_data_items_excluded(self):
        item_with_data = self._item(10, 20)   # vs_median=0.5
        item_no_data = CartItem(
            title="T", artist="A", price=15, listing_id=2,
            release_id=None, sales_avg=None, sales_median=None,
            sales_high=None, sales_low=None, vs_median=None, vs_avg=None,
        )
        pkg = Package(seller="x", items=[item_with_data, item_no_data], shipping=5.0)
        self.assertAlmostEqual(score_package(pkg), 0.5, places=4)

    def test_all_no_data_returns_none(self):
        item = CartItem(
            title="T", artist="A", price=15, listing_id=1,
            release_id=None, sales_avg=None, sales_median=None,
            sales_high=None, sales_low=None, vs_median=None, vs_avg=None,
        )
        pkg = Package(seller="x", items=[item], shipping=5.0)
        self.assertIsNone(score_package(pkg))


class TestComputePackageMetrics(unittest.TestCase):
    def _item(self, price):
        return CartItem(
            title="T", artist="A", price=price, listing_id=1,
            release_id=None, sales_avg=None, sales_median=None,
            sales_high=None, sales_low=None, vs_median=None, vs_avg=None,
        )

    def test_totals(self):
        pkg = Package(seller="x", items=[self._item(10), self._item(20)], shipping=8.0)
        m = compute_package_metrics(pkg)
        self.assertAlmostEqual(m["item_total"], 30.0)
        self.assertAlmostEqual(m["grand_total"], 38.0)
        self.assertAlmostEqual(m["amortized_shipping"], 4.0)
        self.assertAlmostEqual(m["effective_price_per_record"], 19.0)

    def test_no_items(self):
        pkg = Package(seller="x", items=[], shipping=5.0)
        m = compute_package_metrics(pkg)
        self.assertIsNone(m["effective_price_per_record"])
        self.assertIsNone(m["amortized_shipping"])


class TestEnrichWithSales(unittest.TestCase):
    def _bare_item(self, price=10.0, release_id=123):
        return CartItem(
            title="T", artist="A", price=price, listing_id=1,
            release_id=release_id, sales_avg=None, sales_median=None,
            sales_high=None, sales_low=None, vs_median=None, vs_avg=None,
        )

    def test_enriches_item_with_sales_data(self):
        item = self._bare_item(price=10.0)
        sales = {123: {"avg": 14.0, "median": 15.0, "high": 20.0, "low": 8.0}}
        enriched = enrich_with_sales(item, sales)
        self.assertAlmostEqual(enriched.sales_median, 15.0)
        self.assertAlmostEqual(enriched.sales_avg, 14.0)
        self.assertAlmostEqual(enriched.vs_median, 1/3, places=4)
        self.assertAlmostEqual(enriched.vs_avg, 2/7, places=4)

    def test_no_sales_data_leaves_nones(self):
        item = self._bare_item(release_id=999)
        enriched = enrich_with_sales(item, {})
        self.assertIsNone(enriched.vs_median)
        self.assertIsNone(enriched.sales_median)

    def test_no_release_id_leaves_nones(self):
        item = self._bare_item(release_id=None)
        enriched = enrich_with_sales(item, {123: {"avg": 14.0, "median": 15.0, "high": 20.0, "low": 8.0}})
        self.assertIsNone(enriched.vs_median)

    def test_returns_new_item_not_mutated(self):
        item = self._bare_item(price=10.0)
        sales = {123: {"avg": 14.0, "median": 15.0, "high": 20.0, "low": 8.0}}
        enriched = enrich_with_sales(item, sales)
        self.assertIsNone(item.vs_median)  # original unchanged
        self.assertIsNotNone(enriched.vs_median)  # new object has data


class TestBuildArgParser(unittest.TestCase):
    def test_defaults(self):
        from cart_analyze import build_arg_parser
        parser = build_arg_parser()
        args = parser.parse_args([])
        self.assertIsNone(args.cookies)
        self.assertIsNone(args.output)
        self.assertFalse(args.no_sales)

    def test_no_sales_flag(self):
        from cart_analyze import build_arg_parser
        parser = build_arg_parser()
        args = parser.parse_args(["--no-sales"])
        self.assertTrue(args.no_sales)


class TestPromptMissingShipping(unittest.TestCase):
    def _pkg(self, seller, shipping):
        return Package(seller=seller, items=[], shipping=shipping)

    def test_known_shipping_not_prompted(self):
        from cart_analyze import prompt_missing_shipping
        from unittest.mock import patch
        pkg = self._pkg("carbadynamite", 8.0)
        with patch("builtins.input") as mock_input:
            result = prompt_missing_shipping(pkg)
            mock_input.assert_not_called()
        self.assertAlmostEqual(result.shipping, 8.0)

    def test_unknown_shipping_prompts_and_parses(self):
        from cart_analyze import prompt_missing_shipping
        from unittest.mock import patch
        pkg = self._pkg("funkymann", None)
        with patch("builtins.input", return_value="6.50"):
            result = prompt_missing_shipping(pkg)
        self.assertAlmostEqual(result.shipping, 6.50)

    def test_empty_input_returns_none(self):
        from cart_analyze import prompt_missing_shipping
        from unittest.mock import patch
        pkg = self._pkg("funkymann", None)
        with patch("builtins.input", return_value=""):
            result = prompt_missing_shipping(pkg)
        self.assertIsNone(result.shipping)

    def test_invalid_amount_returns_none(self):
        from cart_analyze import prompt_missing_shipping
        from unittest.mock import patch
        pkg = self._pkg("funkymann", None)
        with patch("builtins.input", return_value="notanumber"):
            result = prompt_missing_shipping(pkg)
        self.assertIsNone(result.shipping)




class TestShippingJsonFlag(unittest.TestCase):
    def test_shipping_json_prefills_shipping(self):
        pkg = Package(seller="funkymann", items=[], shipping=None)
        result = cart_analyze._apply_shipping_json(pkg, {"funkymann": 7.5})
        self.assertEqual(result.shipping, 7.5)

    def test_shipping_json_leaves_unknown_seller_as_none(self):
        pkg = Package(seller="unknown_seller", items=[], shipping=None)
        result = cart_analyze._apply_shipping_json(pkg, {"funkymann": 7.5})
        self.assertIsNone(result.shipping)

    def test_shipping_json_does_not_overwrite_existing_shipping(self):
        pkg = Package(seller="funkymann", items=[], shipping=3.0)
        result = cart_analyze._apply_shipping_json(pkg, {"funkymann": 7.5})
        self.assertEqual(result.shipping, 3.0)


if __name__ == "__main__":
    unittest.main()
