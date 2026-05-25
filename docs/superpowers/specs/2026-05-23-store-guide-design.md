# Store Guide — Design Spec
_2026-05-23_

## Overview

A self-contained mobile HTML app for use at record stores. Patrick runs a script before leaving home; the result is uploaded to iCloud Drive and opens in Safari on iPhone. Search, filter, and sort the full wishlist. Mark records as "Got it" in-store; export the list at home to update markdown files and Discogs.

---

## Goals

- Fast artist/album search on iPhone while in a record store
- See priority (⭐/🎵), rarity (🟢🟡🔴🔵), and Discogs avg/median price for any record
- Mark records as owned in-store; export a CSV of purchases
- Works fully offline once opened in Safari
- One command to refresh and publish before leaving home

---

## Data Pipeline

### Sources
- All genre markdown files parsed by `tracker/parse_wishlist.py`
- Fields extracted per record: artist, album, year, priority, rarity tier, genre (from source filename), Discogs ID

### Pricing cache
- `refresh_store_prices.py` fetches Discogs sales history for all records that have a Discogs ID
- Writes `store_prices.json` at the project root
- Uses `tracker/rate_limiter.py` to avoid Discogs rate limits
- Run this occasionally — before a trip, or when prices feel stale
- Records without a Discogs ID show "—" for price

### Generation
- `generate_store_guide.py` merges wishlist data + `store_prices.json`
- Embeds the full dataset as a JSON blob in a `<script>` tag
- Writes `store_guide.html` to `~/Library/Mobile Documents/com~apple~CloudDocs/Vinyl/`
- macOS iCloud sync handles delivery to iPhone automatically

### Workflow
```
# Refresh prices (occasionally, before a trip):
python refresh_store_prices.py

# Always run before leaving:
python generate_store_guide.py
# → store_guide.html appears in iCloud Drive / Vinyl /
```

---

## UI Structure

### App shell
- `<meta name="apple-mobile-web-app-capable">` + `apple-touch-icon` so "Add to Home Screen" gives a proper icon and full-screen launch
- Dark header bar with app title and an Export button
- Search bar pinned below header — filters in real time as you type across artist and album fields
- Filter/sort bar: Genre pill selector (All + each genre) and Priority pill selector (All / ⭐ Must-own / 🎵 Classic)

### Main view — Artist list
- Alphabetically sorted list of artists
- Each row: artist name + faint album count badge (e.g. "4 albums")
- Artists with zero matching albums collapse out when filters are active
- Tap an artist row to expand inline and show their album cards (accordion)

### Album card
Each card inside an expanded artist shows:
- Album title + year
- Priority badge (⭐ or 🎵)
- Rarity dot (🟢🟡🔴🔵)
- Genre tag
- Avg price / Median price side by side (or "—" if no data)
- "Got it" toggle button — taps to mark as owned; visual state change (filled, green)

### Search behaviour
- Real-time filter across artist name and album title as you type
- Matching artists expand automatically; non-matching artists collapse
- Clears with an ✕ button

---

## Persistence & Export

### localStorage
- "Got it" state stored per record using a stable slug key (artist + album, lowercased, slugified)
- Survives closing Safari, rebooting the phone, and regenerating the HTML (keys are stable across generations)
- Count of marked items shown in header ("3 got")

### Export
- Export button in header
- Produces a CSV with columns: Artist, Album, Year, Genre, Priority, Rarity, Avg Price, Median Price
- On iPhone, triggers a share sheet (download / share to Notes / Mail / etc.)

---

## File Structure

New files at project root:
```
refresh_store_prices.py     # fetch + cache Discogs pricing
generate_store_guide.py     # parse guides + merge + write HTML to iCloud
store_prices.json           # generated cache (gitignored)
store_guide.html            # generated output (gitignored)
```

No changes to existing `tracker/` module — both scripts import from it.

---

## Out of Scope

- Automatic/scheduled price refresh
- Two-way sync back to markdown files (export CSV is the hand-off)
- Hosting, auth, or any server component
- Non-vinyl formats
