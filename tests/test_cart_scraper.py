"""Tests for tracker.cart_scraper.parse_cart."""
import unittest

from tracker.cart_scraper import parse_cart

# Minimal HTML fixture mirroring the real Discogs cart structure.
# Two sellers: SellerA (2 items, shipping present) and SellerB (1 item, no shipping).
FIXTURE_HTML = """
<html><body>
<div class="orders">

  <!-- Seller A -->
  <div class="order_container clearfix" id="cart-order-1111">
    <div class="box-header-row box-header-row-first responsive_wrap">
      Order from
      <span class="user_thumbnail_with_username">
        <a href="/user/SellerA">
          <span class="linked_username">SellerA</span>
        </a>
      </span>
    </div>
    <div class="order_contents">
      <table class="table_responsive order_list_table">
        <tbody>
          <tr class="odd order_row" data-item-id="100001" data-release-id="555001">
            <td>
              <a class="item_link" href="/sell/item/100001">Aretha Franklin - Lady Soul (LP, Album)</a>
            </td>
            <td class="price">$10.00USD</td>
          </tr>
          <tr class="even order_row" data-item-id="100002" data-release-id="555002">
            <td>
              <a class="item_link" href="/sell/item/100002">Otis Redding - Otis Blue (LP, Album)</a>
            </td>
            <td class="price">$15.50USD</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="order_summary">
      <table>
        <tr>
          <td>Shipping</td>
          <td class="order_summary_value order_shipping_amount">$8.00USD</td>
        </tr>
      </table>
    </div>
  </div>

  <!-- Seller B -->
  <div class="order_container clearfix" id="cart-order-2222">
    <div class="box-header-row box-header-row-first responsive_wrap">
      Order from
      <span class="user_thumbnail_with_username">
        <a href="/user/SellerB">
          <span class="linked_username">SellerB</span>
        </a>
      </span>
    </div>
    <div class="order_contents">
      <table class="table_responsive order_list_table">
        <tbody>
          <tr class="odd order_row" data-item-id="200001" data-release-id="666001">
            <td>
              <a class="item_link" href="/sell/item/200001">Elvin Jones - Poly-Currents (LP, Album)</a>
            </td>
            <td class="price">$28.34USD</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="order_summary">
      <table>
        <tr>
          <td>Shipping</td>
          <td class="order_summary_value order_shipping_amount">
          </td>
        </tr>
      </table>
    </div>
  </div>

</div>
</body></html>
"""


class TestParseCart(unittest.TestCase):
    def setUp(self) -> None:
        self.packages = parse_cart(FIXTURE_HTML)

    def test_two_packages(self) -> None:
        self.assertEqual(len(self.packages), 2)

    def test_seller_names(self) -> None:
        names = [p.seller for p in self.packages]
        self.assertIn("SellerA", names)
        self.assertIn("SellerB", names)

    def test_item_count_per_seller(self) -> None:
        by_seller = {p.seller: p for p in self.packages}
        self.assertEqual(len(by_seller["SellerA"].items), 2)
        self.assertEqual(len(by_seller["SellerB"].items), 1)

    def test_listing_id_parsed(self) -> None:
        by_seller = {p.seller: p for p in self.packages}
        item_ids = [i.listing_id for i in by_seller["SellerA"].items]
        self.assertIn(100001, item_ids)
        self.assertIn(100002, item_ids)

    def test_release_id_parsed(self) -> None:
        by_seller = {p.seller: p for p in self.packages}
        release_ids = [i.release_id for i in by_seller["SellerA"].items]
        self.assertIn(555001, release_ids)
        self.assertIn(555002, release_ids)

    def test_price_parsed(self) -> None:
        by_seller = {p.seller: p for p in self.packages}
        prices = {i.listing_id: i.price for i in by_seller["SellerA"].items}
        self.assertAlmostEqual(prices[100001], 10.00)
        self.assertAlmostEqual(prices[100002], 15.50)

    def test_shipping_parsed(self) -> None:
        by_seller = {p.seller: p for p in self.packages}
        self.assertAlmostEqual(by_seller["SellerA"].shipping, 8.00)

    def test_missing_shipping_is_none(self) -> None:
        by_seller = {p.seller: p for p in self.packages}
        self.assertIsNone(by_seller["SellerB"].shipping)

    def test_artist_title_split(self) -> None:
        by_seller = {p.seller: p for p in self.packages}
        items = {i.listing_id: i for i in by_seller["SellerA"].items}
        self.assertEqual(items[100001].artist, "Aretha Franklin")
        self.assertEqual(items[100001].title, "Lady Soul (LP, Album)")

    def test_sales_fields_are_none(self) -> None:
        """Scraper only populates core fields; sales fields start as None."""
        item = self.packages[0].items[0]
        self.assertIsNone(item.sales_avg)
        self.assertIsNone(item.sales_median)
        self.assertIsNone(item.sales_high)
        self.assertIsNone(item.sales_low)
        self.assertIsNone(item.vs_median)
        self.assertIsNone(item.vs_avg)


if __name__ == "__main__":
    unittest.main()
