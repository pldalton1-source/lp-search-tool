# Cart Analyzer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `cart_analyze.py` — a CLI script that scrapes the live Discogs cart, fetches sales history per item, scores each seller package by how item prices compare to market medians, and prints a ranked summary plus CSV.

**Architecture:** Three layers — pure data models + scoring (`tracker/cart_analysis.py`), cart HTML scraping (`tracker/cart_scraper.py`), and CLI orchestration (`cart_analyze.py`). Reuses `tracker/scraper._load_cookie()` and `fetch_sales_history()` unchanged.

**Tech Stack:** `curl_cffi`, `beautifulsoup4`, `lxml`, `unittest`, Python 3.11+ dataclasses

---

## File Structure

| File | Role |
|------|------|
| `tracker/cart_analysis.py` | `CartItem`, `Package` dataclasses; pure scoring functions |
| `tracker/cart_scraper.py` | `fetch_cart_html()`, `parse_cart()` |
| `cart_analyze.py` | CLI entry point — orchestrates scrape → enrich → score → output |
| `tests/test_cart_analysis.py` | Unit tests for all scoring logic |
| `tests/test_cart_scraper.py` | Unit tests for HTML parsing (fixture-based) |

---

## Task 1: Data Models and Scoring (`tracker/cart_analysis.py`)

**Files:**
- Create: `tracker/cart_analysis.py`
- Create: `tests/test_cart_analysis.py`

- [ ] **Step 1: Write failing tests for `CartItem` and `Package`**

```python
# tests/test_cart_analysis.py
import unittest
from tracker.cart_analysis import CartItem, Package, score_item, score_package, compute_package_metrics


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


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
cd /Users/patrickdalton/Documents/Claude/Projects/Music_search
python -m pytest tests/test_cart_analysis.py -v 2>&1 | head -20
```

Expected: `ModuleNotFoundError: No module named 'tracker.cart_analysis'`

- [ ] **Step 3: Implement `tracker/cart_analysis.py`**

```python
"""Data models and pure scoring functions for cart package analysis."""
from dataclasses import dataclass


@dataclass
class CartItem:
    title: str
    artist: str
    price: float
    listing_id: int
    release_id: int | None
    sales_avg: float | None
    sales_median: float | None
    sales_high: float | None
    sales_low: float | None
    vs_median: float | None   # (median - price) / median; positive = below market
    vs_avg: float | None


@dataclass
class Package:
    seller: str
    items: list[CartItem]
    shipping: float | None    # None until confirmed via scrape or prompt


def score_item(
    price: float,
    median: float | None,
    avg: float | None,
) -> tuple[float | None, float | None]:
    """Return (vs_median, vs_avg). Positive means priced below market."""
    vs_median = (median - price) / median if median is not None else None
    vs_avg = (avg - price) / avg if avg is not None else None
    return vs_median, vs_avg


def score_package(package: Package) -> float | None:
    """Price-weighted mean of vs_median across items that have sales data.

    Returns None if no item has sales data.
    """
    weighted_sum = 0.0
    total_weight = 0.0
    for item in package.items:
        if item.vs_median is None:
            continue
        weighted_sum += item.vs_median * item.price
        total_weight += item.price
    if total_weight == 0.0:
        return None
    return weighted_sum / total_weight


def compute_package_metrics(package: Package) -> dict:
    """Return aggregate metrics for a package."""
    item_total = sum(i.price for i in package.items)
    n = len(package.items)
    shipping = package.shipping or 0.0
    grand_total = item_total + shipping
    amortized = (package.shipping / n) if (package.shipping is not None and n > 0) else None
    effective = (grand_total / n) if n > 0 else None
    return {
        "item_total": item_total,
        "grand_total": grand_total,
        "amortized_shipping": amortized,
        "effective_price_per_record": effective,
    }
```

- [ ] **Step 4: Run tests to confirm they pass**

```bash
python -m pytest tests/test_cart_analysis.py -v
```

Expected: all 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add tracker/cart_analysis.py tests/test_cart_analysis.py
git commit -m "feat: cart analysis data models and scoring functions"
```

---

## Task 2: Discover Cart Page HTML Structure

**Files:**
- Create: `_inspect_cart.py` (temporary, deleted after Task 3)

This task has no automated tests — it's exploratory. The goal is to capture the raw cart HTML so the parser in Task 3 uses real selectors.

- [ ] **Step 1: Write a one-off fetch script**

```python
# _inspect_cart.py
"""Temporary: fetch the Discogs cart page and dump HTML for inspection."""
from pathlib import Path
from curl_cffi import requests
from tracker.scraper import _load_cookie

COOKIE = _load_cookie()
URL = "https://www.discogs.com/sell/cart"

r = requests.get(URL, impersonate="chrome131", headers={"Cookie": COOKIE}, timeout=30)
print(f"Status: {r.status_code}")
Path("_cart_debug.html").write_text(r.text, encoding="utf-8")
print("HTML saved to _cart_debug.html")
```

- [ ] **Step 2: Run it**

```bash
python _inspect_cart.py
```

Expected: `Status: 200` and `_cart_debug.html` created.

- [ ] **Step 3: Inspect the HTML to find selectors**

Open `_cart_debug.html` in a browser or editor. Find:

1. The container element that wraps each seller's group of items
2. The seller username within that container
3. The per-item rows: title, artist, price
4. The shipping cost row per seller (may be a `<td>` with "Shipping" label)
5. The listing URL per item (to extract `listing_id`)
6. The release URL per item (to extract `release_id` — found in the album/release link href)

Note the exact CSS selectors or tag/class patterns for each. You will use these in Task 3.

Common patterns to look for:
- Seller groups often in `<div class="cart_seller_...">` or `<table>` sections with a seller header
- Items in `<tr>` rows within each group
- Price in a `<span>` with a class like `price`
- Shipping in a row with text "Shipping" or a class like `shipping`

- [ ] **Step 4: Clean up**

```bash
rm _inspect_cart.py _cart_debug.html
```

---

## Task 3: Cart HTML Parser (`tracker/cart_scraper.py`)

**Files:**
- Create: `tracker/cart_scraper.py`
- Create: `tests/test_cart_scraper.py`

> **Before writing code:** Use the CSS selectors and structure you found in Task 2. The fixture HTML in the tests should mirror the real cart structure.

- [ ] **Step 1: Write a minimal fixture and failing tests**

```python
# tests/test_cart_scraper.py
"""Tests for cart HTML parsing. Fixture mirrors real Discogs cart structure
(adjust class names if they differ from what Task 2 revealed)."""
import unittest
from tracker.cart_scraper import parse_cart

# Minimal cart HTML fixture — two sellers, one with shipping, one without.
# *** Update these class names / structure after Task 2 inspection. ***
FIXTURE_HTML = """
<html><body>
<div class="cart_listing_group">
  <div class="cart_seller_header">
    <a href="/seller/carbadynamite/profile">carbadynamite</a>
  </div>
  <table>
    <tr class="cart_item">
      <td class="item_description">
        <a href="/sell/item/111222333">Zombie</a>
        <a href="/release/987654">Fela Kuti</a>
      </td>
      <td class="item_artist_title">Fela Kuti</td>
      <td class="item_price"><span class="price" data-pricevalue="12.00" data-currency="USD">$12.00</span></td>
    </tr>
    <tr class="cart_item">
      <td class="item_description">
        <a href="/sell/item/444555666">Super Ape</a>
        <a href="/release/111222">Lee Perry</a>
      </td>
      <td class="item_artist_title">Lee Perry</td>
      <td class="item_price"><span class="price" data-pricevalue="10.00" data-currency="USD">$10.00</span></td>
    </tr>
  </table>
  <tr class="cart_shipping">
    <td>Shipping</td>
    <td><span>$8.00</span></td>
  </tr>
</div>
<div class="cart_listing_group">
  <div class="cart_seller_header">
    <a href="/seller/funkymann/profile">funkymann</a>
  </div>
  <table>
    <tr class="cart_item">
      <td class="item_description">
        <a href="/sell/item/777888999">Dub Massive</a>
        <a href="/release/333444">King Tubby</a>
      </td>
      <td class="item_artist_title">King Tubby</td>
      <td class="item_price"><span class="price" data-pricevalue="10.00" data-currency="USD">$10.00</span></td>
    </tr>
  </table>
  <tr class="cart_shipping">
    <td>Shipping</td>
    <td><span>Seller will provide shipping</span></td>
  </tr>
</div>
</body></html>
"""


class TestParseCart(unittest.TestCase):
    def setUp(self):
        self.packages = parse_cart(FIXTURE_HTML)

    def test_two_packages(self):
        self.assertEqual(len(self.packages), 2)

    def test_seller_names(self):
        sellers = [p.seller for p in self.packages]
        self.assertIn("carbadynamite", sellers)
        self.assertIn("funkymann", sellers)

    def test_carbadynamite_items(self):
        pkg = next(p for p in self.packages if p.seller == "carbadynamite")
        self.assertEqual(len(pkg.items), 2)
        self.assertEqual(pkg.items[0].title, "Zombie")
        self.assertAlmostEqual(pkg.items[0].price, 12.0)
        self.assertEqual(pkg.items[0].listing_id, 111222333)
        self.assertEqual(pkg.items[0].release_id, 987654)

    def test_shipping_parsed(self):
        pkg = next(p for p in self.packages if p.seller == "carbadynamite")
        self.assertAlmostEqual(pkg.shipping, 8.0)

    def test_missing_shipping_is_none(self):
        pkg = next(p for p in self.packages if p.seller == "funkymann")
        self.assertIsNone(pkg.shipping)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
python -m pytest tests/test_cart_scraper.py -v 2>&1 | head -10
```

Expected: `ModuleNotFoundError: No module named 'tracker.cart_scraper'`

- [ ] **Step 3: Implement `tracker/cart_scraper.py`**

> **Important:** The selectors below (`cart_listing_group`, `cart_seller_header`, `cart_item`, etc.) are placeholders based on common Discogs patterns. Replace them with the actual selectors you found in Task 2.

```python
"""Scrape the Discogs cart page into a list of Package objects."""
import re
import time
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests
from tracker.cart_analysis import CartItem, Package
from tracker.scraper import _load_cookie, USER_IMPERSONATE, MIN_INTERVAL

_last_request = 0.0
CART_URL = "https://www.discogs.com/sell/cart"


def _throttle():
    global _last_request
    elapsed = time.time() - _last_request
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    _last_request = time.time()


def fetch_cart_html(cookie: str | None = None) -> str:
    """Fetch the Discogs cart page HTML."""
    _throttle()
    if cookie is None:
        cookie = _load_cookie()
    headers = {"Cookie": cookie} if cookie else {}
    r = cffi_requests.get(CART_URL, impersonate=USER_IMPERSONATE, headers=headers, timeout=30)
    r.raise_for_status()
    return r.text


def _parse_price(text: str) -> float | None:
    """Extract a dollar amount from text like '$12.00'."""
    m = re.search(r"\$([0-9,]+\.[0-9]{2})", text)
    return float(m.group(1).replace(",", "")) if m else None


def _parse_listing_id(href: str) -> int | None:
    m = re.search(r"/sell/item/(\d+)", href)
    return int(m.group(1)) if m else None


def _parse_release_id(href: str) -> int | None:
    m = re.search(r"/release/(\d+)", href)
    return int(m.group(1)) if m else None


def parse_cart(html: str) -> list[Package]:
    """Parse Discogs cart HTML into a list of Package objects.

    Each Package groups items from one seller with their shipping cost.
    Shipping is None when the seller hasn't set a rate.

    *** Update CSS selectors below if they differ from Task 2 findings. ***
    """
    soup = BeautifulSoup(html, "lxml")
    packages: list[Package] = []

    for group in soup.select("div.cart_listing_group"):
        # Seller name
        seller_link = group.select_one("div.cart_seller_header a[href*='/seller/']")
        if not seller_link:
            continue
        seller = seller_link.get_text(strip=True)

        # Items
        items: list[CartItem] = []
        for row in group.select("tr.cart_item"):
            desc = row.select_one("td.item_description")
            if not desc:
                continue

            listing_link = desc.select_one("a[href*='/sell/item/']")
            release_link = desc.select_one("a[href*='/release/']")
            artist_td = row.select_one("td.item_artist_title")

            title = listing_link.get_text(strip=True) if listing_link else ""
            artist = artist_td.get_text(strip=True) if artist_td else ""
            listing_id = _parse_listing_id(listing_link["href"]) if listing_link else None
            release_id = _parse_release_id(release_link["href"]) if release_link else None

            price_span = row.select_one("td.item_price span.price")
            price_val = price_span.get("data-pricevalue") if price_span else None
            try:
                price = float(price_val) if price_val else None
            except ValueError:
                price = None

            if price is None or listing_id is None:
                continue

            items.append(CartItem(
                title=title,
                artist=artist,
                price=price,
                listing_id=listing_id,
                release_id=release_id,
                sales_avg=None,
                sales_median=None,
                sales_high=None,
                sales_low=None,
                vs_median=None,
                vs_avg=None,
            ))

        # Shipping
        shipping: float | None = None
        ship_row = group.select_one("tr.cart_shipping")
        if ship_row:
            tds = ship_row.find_all("td")
            if len(tds) >= 2:
                shipping = _parse_price(tds[-1].get_text())

        if items:
            packages.append(Package(seller=seller, items=items, shipping=shipping))

    return packages
```

- [ ] **Step 4: Run tests — fix selectors if needed**

```bash
python -m pytest tests/test_cart_scraper.py -v
```

If tests fail due to selector mismatches, update both the fixture HTML and the selectors in `parse_cart()` to match what Task 2 revealed from the real cart page. Tests and implementation must agree on the same HTML structure.

Expected once aligned: all 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add tracker/cart_scraper.py tests/test_cart_scraper.py
git commit -m "feat: cart HTML scraper and parser"
```

---

## Task 4: Sales History Enrichment

**Files:**
- Modify: `tracker/cart_analysis.py` (add `enrich_with_sales`)
- Modify: `tests/test_cart_analysis.py` (add enrichment tests)

- [ ] **Step 1: Write failing tests**

Add to `tests/test_cart_analysis.py`:

```python
from tracker.cart_analysis import enrich_with_sales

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
        enriched = enrich_with_sales(item, {123: {"avg": 14.0, "median": 15.0}})
        self.assertIsNone(enriched.vs_median)
```

- [ ] **Step 2: Run to confirm failure**

```bash
python -m pytest tests/test_cart_analysis.py::TestEnrichWithSales -v 2>&1 | head -10
```

Expected: `ImportError: cannot import name 'enrich_with_sales'`

- [ ] **Step 3: Add `enrich_with_sales` to `tracker/cart_analysis.py`**

Append to the file after `compute_package_metrics`:

```python
def enrich_with_sales(item: CartItem, sales: dict[int, dict]) -> CartItem:
    """Return a new CartItem with sales data and vs_median/vs_avg filled in.

    `sales` maps release_id → {median, avg, high, low} (from fetch_sales_history).
    """
    if item.release_id is None:
        return item
    data = sales.get(item.release_id)
    if not data:
        return item
    median = data.get("median")
    avg = data.get("avg")
    vs_median, vs_avg = score_item(item.price, median, avg)
    return CartItem(
        title=item.title,
        artist=item.artist,
        price=item.price,
        listing_id=item.listing_id,
        release_id=item.release_id,
        sales_avg=avg,
        sales_median=median,
        sales_high=data.get("high"),
        sales_low=data.get("low"),
        vs_median=vs_median,
        vs_avg=vs_avg,
    )
```

- [ ] **Step 4: Run all analysis tests**

```bash
python -m pytest tests/test_cart_analysis.py -v
```

Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add tracker/cart_analysis.py tests/test_cart_analysis.py
git commit -m "feat: enrich cart items with sales history data"
```

---

## Task 5: CLI Orchestration (`cart_analyze.py`)

**Files:**
- Create: `cart_analyze.py`
- Modify: `tests/test_cart_analysis.py` (add CLI helper tests)

- [ ] **Step 1: Write failing tests for CLI helpers**

Add to `tests/test_cart_analysis.py`:

```python
import sys
import io
import unittest
from unittest.mock import patch

# We'll add build_arg_parser and prompt_missing_shipping to cart_analyze.py
# Import them here:
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cart_analyze import build_arg_parser, prompt_missing_shipping
from tracker.cart_analysis import CartItem, Package

class TestBuildArgParser(unittest.TestCase):
    def test_defaults(self):
        parser = build_arg_parser()
        args = parser.parse_args([])
        self.assertIsNone(args.cookies)
        self.assertIsNone(args.output)
        self.assertFalse(args.no_sales)

    def test_no_sales_flag(self):
        parser = build_arg_parser()
        args = parser.parse_args(["--no-sales"])
        self.assertTrue(args.no_sales)


class TestPromptMissingShipping(unittest.TestCase):
    def _pkg(self, seller, shipping):
        return Package(seller=seller, items=[], shipping=shipping)

    def test_known_shipping_not_prompted(self):
        pkg = self._pkg("carbadynamite", 8.0)
        with patch("builtins.input") as mock_input:
            result = prompt_missing_shipping(pkg)
            mock_input.assert_not_called()
        self.assertAlmostEqual(result.shipping, 8.0)

    def test_unknown_shipping_prompts_and_parses(self):
        pkg = self._pkg("funkymann", None)
        with patch("builtins.input", return_value="6.50"):
            result = prompt_missing_shipping(pkg)
        self.assertAlmostEqual(result.shipping, 6.50)

    def test_empty_input_returns_none(self):
        pkg = self._pkg("funkymann", None)
        with patch("builtins.input", return_value=""):
            result = prompt_missing_shipping(pkg)
        self.assertIsNone(result.shipping)
```

Also add `from pathlib import Path` at the top of `tests/test_cart_analysis.py`.

- [ ] **Step 2: Run to confirm failure**

```bash
python -m pytest tests/test_cart_analysis.py::TestBuildArgParser tests/test_cart_analysis.py::TestPromptMissingShipping -v 2>&1 | head -10
```

Expected: `ModuleNotFoundError: No module named 'cart_analyze'`

- [ ] **Step 3: Implement `cart_analyze.py`**

```python
"""
cart_analyze.py — Analyze your live Discogs cart by seller package.

Scrapes the Discogs cart, fetches sales history per item, scores each
seller package by how prices compare to market medians, prints a ranked
summary, and writes a CSV.

Usage:
    python cart_analyze.py
    python cart_analyze.py --cookies path/to/cookies.cache
    python cart_analyze.py --output my_analysis.csv
    python cart_analyze.py --no-sales
"""
import argparse
import csv
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from tracker.cart_analysis import (
    CartItem, Package,
    enrich_with_sales, score_package, compute_package_metrics,
)
from tracker.cart_scraper import fetch_cart_html, parse_cart
from tracker.scraper import fetch_sales_history

PROJECT_ROOT = Path(__file__).resolve().parent

CSV_COLUMNS = [
    "seller", "shipping", "package_score", "grand_total", "effective_price_per_record",
    "item_count", "title", "artist", "price",
    "sales_median", "sales_avg", "sales_high", "sales_low",
    "vs_median", "vs_avg", "listing_id", "release_id",
]


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze your Discogs cart: score seller packages by market value."
    )
    parser.add_argument("--cookies", default=None,
                        help="Path to cookies.cache (default: auto-detected)")
    parser.add_argument("--output", default=None,
                        help="CSV output path (default: cart_analysis_<timestamp>.csv)")
    parser.add_argument("--no-sales", action="store_true",
                        help="Skip sales history fetch (faster, no market scores)")
    return parser


def prompt_missing_shipping(package: Package) -> Package:
    """If shipping is unknown, prompt the user. Returns updated Package."""
    if package.shipping is not None:
        return package
    raw = input(f"  Shipping cost for {package.seller} (press Enter to skip): $").strip()
    if not raw:
        return package
    try:
        return Package(seller=package.seller, items=package.items, shipping=float(raw))
    except ValueError:
        print(f"  Invalid amount, skipping {package.seller}.")
        return package


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "n/a"
    return f"{val:+.1%}"


def _fmt_usd(val: float | None) -> str:
    if val is None:
        return "?"
    return f"${val:.2f}"


def print_summary(packages: list[Package], scores: list[float | None], metrics: list[dict]):
    ranked = sorted(
        zip(packages, scores, metrics),
        key=lambda t: (t[1] is None, -(t[1] or 0)),
    )
    print()
    for rank, (pkg, score, m) in enumerate(ranked, 1):
        score_str = _fmt_pct(score) if score is not None else "no data"
        print(
            f"{rank}. {pkg.seller}  [score: {score_str}]  "
            f"{len(pkg.items)} record(s)  "
            f"{_fmt_usd(m['item_total'])} + {_fmt_usd(pkg.shipping)} shipping = "
            f"{_fmt_usd(m['grand_total'])}  "
            f"({_fmt_usd(m['effective_price_per_record'])}/record)"
        )
        for item in pkg.items:
            no_data = item.sales_median is None
            median_str = f"median {_fmt_usd(item.sales_median)}, {_fmt_pct(item.vs_median)}" if not no_data else "no data"
            print(f"   {item.artist} — {item.title}   {_fmt_usd(item.price)}  ({median_str})")
        print()


def save_csv(packages: list[Package], scores: list[float | None],
             metrics: list[dict], path: Path) -> Path:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for pkg, score, m in zip(packages, scores, metrics):
            for item in pkg.items:
                writer.writerow([
                    pkg.seller, pkg.shipping, score, m["grand_total"],
                    m["effective_price_per_record"], len(pkg.items),
                    item.title, item.artist, item.price,
                    item.sales_median, item.sales_avg, item.sales_high, item.sales_low,
                    item.vs_median, item.vs_avg, item.listing_id, item.release_id,
                ])
    return path


def main(argv=None):
    args = build_arg_parser().parse_args(argv)

    cookie: str | None = None
    if args.cookies:
        p = Path(args.cookies)
        if not p.exists():
            print(f"Error: cookies file not found: {p}", file=sys.stderr)
            sys.exit(1)
        cookie = p.read_text().strip()

    print("Fetching cart from Discogs...")
    html = fetch_cart_html(cookie=cookie)
    packages = parse_cart(html)

    if not packages:
        print("Your cart appears to be empty or could not be parsed.")
        sys.exit(0)

    print(f"Found {len(packages)} seller package(s).\n")

    # Prompt for missing shipping
    print("Checking shipping costs...")
    packages = [prompt_missing_shipping(p) for p in packages]
    skipped = [p for p in packages if p.shipping is None]
    packages = [p for p in packages if p.shipping is not None]
    if skipped:
        print(f"\nSkipped (no shipping provided): {', '.join(s.seller for s in skipped)}")

    if not packages:
        print("No packages to analyze.")
        sys.exit(0)

    # Fetch sales history
    if not args.no_sales:
        release_ids = sorted({
            item.release_id
            for pkg in packages
            for item in pkg.items
            if item.release_id is not None
        })
        print(f"\nFetching sales history for {len(release_ids)} release(s)...")
        sales: dict[int, dict] = {}
        for rid in release_ids:
            try:
                data = fetch_sales_history(rid)
                if data:
                    sales[rid] = data
            except Exception as e:
                print(f"  history error for release {rid}: {e}")

        packages = [
            Package(
                seller=pkg.seller,
                shipping=pkg.shipping,
                items=[enrich_with_sales(item, sales) for item in pkg.items],
            )
            for pkg in packages
        ]

    # Score and report
    scores = [score_package(pkg) for pkg in packages]
    metrics = [compute_package_metrics(pkg) for pkg in packages]

    print_summary(packages, scores, metrics)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    output_path = Path(args.output) if args.output else PROJECT_ROOT / f"cart_analysis_{timestamp}.csv"
    save_csv(packages, scores, metrics, output_path)
    print(f"CSV saved: {output_path}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run all tests**

```bash
python -m pytest tests/test_cart_analysis.py -v
```

Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
git add cart_analyze.py tests/test_cart_analysis.py
git commit -m "feat: cart_analyze CLI — scrape, score, and report seller packages"
```

---

## Task 6: End-to-End Smoke Test

**Files:** none new — this is a live run.

- [ ] **Step 1: Run against your real cart**

```bash
python cart_analyze.py
```

Confirm:
- Cart items appear grouped by seller
- Missing shipping prompts appear for sellers where Discogs didn't show a rate
- Sales history fetches print progress
- Terminal summary shows ranked packages with market comparisons
- CSV is created in the project root

- [ ] **Step 2: If parser produces empty packages, debug**

```bash
python -c "
from tracker.cart_scraper import fetch_cart_html, parse_cart
html = fetch_cart_html()
pkgs = parse_cart(html)
print(f'{len(pkgs)} packages')
for p in pkgs:
    print(p.seller, len(p.items), 'items')
"
```

If `len(pkgs) == 0`, the CSS selectors in `parse_cart()` don't match the real page. Re-run the Task 2 inspection step, update selectors in `tracker/cart_scraper.py`, and update the fixture in `tests/test_cart_scraper.py` to match.

- [ ] **Step 3: Final commit**

```bash
git add -p  # stage any selector fixes
git commit -m "fix: align cart parser selectors with live Discogs HTML"
```

---

## Self-Review

**Spec coverage:**
- ✅ Scrape live cart using cookies.cache → Task 2 + Task 3
- ✅ Prompt for missing shipping → Task 5 (`prompt_missing_shipping`)
- ✅ Fetch sales history per item → Task 4 + Task 5 (reuses `fetch_sales_history`)
- ✅ Score by vs-median, price-weighted per package → Task 1 (`score_package`)
- ✅ Item-level detail in output → Task 5 (`print_summary`, `save_csv`)
- ✅ CSV output → Task 5 (`save_csv`)
- ✅ CLI flags (`--cookies`, `--output`, `--no-sales`) → Task 5 (`build_arg_parser`)

**Placeholder scan:** No TBDs. Selector names in Task 3 explicitly flagged as "update after Task 2" — this is intentional, not a placeholder.

**Type consistency:** `CartItem` and `Package` defined once in `tracker/cart_analysis.py`, imported everywhere else. `enrich_with_sales` returns `CartItem` (not mutated). `score_package` takes `Package`. All consistent.
