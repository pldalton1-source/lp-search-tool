# Cart Analyzer — Design Spec

**Date:** 2026-05-23  
**Status:** Approved

---

## Problem

The Discogs API has no cart endpoint. Patrick wants to analyze the packages in his live cart (items grouped by seller) to determine which are good buys — factoring in item prices, shipping, and how each item's price compares to market (median/average from sales history).

---

## Solution

A standalone `cart_analyze.py` script. Three stages:

1. **Scrape** — load `cookies.cache`, fetch the Discogs cart page, parse items into per-seller packages with shipping costs
2. **Enrich** — fetch sales history (avg, median, high, low) per release via `tracker.scraper.fetch_sales_history` (same as `seller_match.py`)
3. **Analyze & report** — score each package, print ranked summary to terminal, write full item-level CSV

---

## Data Model

```
Package
  seller: str
  items: list[CartItem]
  shipping: float | None      # None → prompt user

CartItem
  title: str
  artist: str
  price: float
  listing_id: int
  release_id: int | None      # needed for sales history lookup
  sales_avg: float | None
  sales_median: float | None
  sales_high: float | None
  sales_low: float | None
  vs_median: float | None     # (median - price) / median; positive = below market
  vs_avg: float | None
```

---

## Scraping

- URL: `https://www.discogs.com/sell/cart`
- Auth: `cookies.cache` (existing file, same format used elsewhere in the project)
- Items parsed from cart HTML: title, artist, price, listing ID, release ID
- Shipping scraped from per-seller shipping summary row
- If shipping shows a placeholder ("Seller will provide shipping", etc.) → `shipping = None`

---

## Prompting

For each seller with `shipping = None`:

```
Shipping cost for [seller] (press Enter to skip): $
```

Sellers skipped (Enter pressed) are excluded from analysis with a printed note.

---

## Scoring

### Per item
| Metric | Formula |
|--------|---------|
| vs. median | `(median - price) / median` |
| vs. avg | `(avg - price) / avg` |

Positive = priced below market. Items with no sales history are flagged `no data` and excluded from package score calculation.

### Per package
| Metric | Formula |
|--------|---------|
| Item total | sum of item prices |
| Grand total | item total + shipping |
| Amortized shipping | shipping ÷ item count |
| Effective price/record | grand total ÷ item count |
| Package score | price-weighted mean of per-item vs-median values |

Packages ranked by **package score descending** (higher = better deal relative to market).

---

## Output

### Terminal
Ranked package summary, e.g.:
```
1. carbadynamite  [score: +0.18]  4 records  $42.00 + $8.00 shipping = $50.00  ($12.50/record)
   Fela Kuti — Zombie         $12.00  (median $18.00, -33%)
   Lee Perry — Super Ape      $10.00  (median $14.00, -29%)
   King Tubby — Dub Massive   $10.00  (no data)
   ...
```

### CSV
Full item-level detail with all computed fields. Timestamped filename: `cart_analysis_YYYYMMDD_HHMM.csv`.

---

## Usage

```bash
python cart_analyze.py
python cart_analyze.py --cookies path/to/cookies.cache
python cart_analyze.py --output my_analysis.csv
python cart_analyze.py --no-sales       # skip sales history fetch (faster)
```

---

## Dependencies

- `cookies.cache` — existing file, no new auth setup required
- `tracker.scraper.fetch_sales_history` — reused from `seller_match.py`
- `requests` + `beautifulsoup4` — already in the project
- No new database, no persistent state

---

## Out of Scope

- Wishlist cross-reference (priority ⭐/🎵 per cart item) — possible follow-on
- Automatic cart modification (adding/removing items)
- Multi-currency normalization (assume all prices in same currency)
