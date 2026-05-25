# Tools UI — Design Spec
_2026-05-24_

## Overview

Add a "Tools" tab to the existing Flask app (`tracker/web.py`) exposing three script launchers: Seller Match, Cart Analyze, and Store Guide. Each launcher has a form for inputs, streams live terminal output via Server-Sent Events, and renders a smart results panel with a small visualization on completion.

---

## Goals

- Run seller_match.py, cart_analyze.py, generate_store_guide.py (and refresh_store_prices.py) from the browser without touching a terminal
- See live output while scripts run (rate-limited Discogs calls can take several minutes)
- Per-script smart summaries with simple visualizations — not a generic log dump
- Fully contained in the existing Flask app; no new servers, no new dependencies beyond what's already installed

---

## Architecture

### New files

```
tracker/tools_runner.py          # shared subprocess + SSE logic
tracker/templates/tools/
    base.html                    # shared Tools layout (nav, output panel, JS)
    seller_match.html
    cart_analyze.html
    store_guide.html
```

### Modified files

```
tracker/web.py                   # add /tools/* routes and nav tab
```

### Shared module: tools_runner.py

- `run_script(cmd: list[str]) -> Generator[str, None, None]` — launches subprocess, yields SSE-formatted lines (`data: <line>\n\n`), yields a final `data: [DONE]\n\n` or `data: [ERROR]\n\n` event with exit code
- Merges stdout and stderr into a single stream (interleaved as they arrive)
- No state — each SSE request spawns a fresh subprocess

### Routes

| Route | Method | Purpose |
|-------|--------|---------|
| `GET /tools` | GET | Redirect to `/tools/seller-match` |
| `GET /tools/seller-match` | GET | Render form |
| `POST /tools/seller-match/run` | POST | Validate inputs, return SSE stream |
| `GET /tools/cart-analyze` | GET | Render form |
| `POST /tools/cart-analyze/run` | POST | Validate inputs, return SSE stream |
| `GET /tools/store-guide` | GET | Render form |
| `POST /tools/store-guide/refresh-prices` | POST | SSE stream for refresh_store_prices.py |
| `POST /tools/store-guide/generate` | POST | SSE stream for generate_store_guide.py |

---

## Per-Script Design

### Seller Match (`/tools/seller-match`)

**Inputs:**
- Seller username or Discogs profile URL (text field, required)
- Min score (range slider, default 80, range 60–100)
- Format (dropdown: Vinyl [default] / LP / All Formats)

**Validation:** Seller field must be non-empty before Run button is enabled (client-side).

**Live output:** Terminal output panel streams via SSE. Scrolls to bottom automatically.

**Completion panel:**
- Match count badge (e.g. "14 matches found")
- Horizontal bar chart of top 10 matches: artist + album as label, score (0–100) as bar width, score value shown at end of bar. Bars colored by score: ≥90 green, 75–89 yellow, <75 grey.
- Link to generated CSV file (filename shown, downloadable)

**Error state:** Output panel border turns red; stderr shown in full.

---

### Cart Analyze (`/tools/cart-analyze`)

**Inputs:**
- Cookies path (text field, prefilled with `cookies.cache`)
- Skip sales history toggle (checkbox, default off)

**Live output:** Terminal output panel streams via SSE.

**Shipping prompts:** When the script emits a line matching `"Enter shipping for <seller>"`, the UI surfaces an inline text input + Submit button directly in the output panel rather than requiring terminal interaction. The submitted value is written to the subprocess stdin.

**Completion panel:**
- Ranked package table: columns — Seller / Score / Grand Total / Items. Score column rendered as a colored horizontal bar (positive scores green, negative red, zero grey). Table sorted by score descending, None scores at bottom.
- Link to generated CSV (timestamped filename shown, downloadable)

**Error state:** Output panel border turns red; stderr shown in full.

---

### Store Guide (`/tools/store-guide`)

**Two independent actions** on one page (not a form + run — two separate buttons):

**Refresh Prices button** — runs `refresh_store_prices.py`
- Live output panel below the button
- Completion: "N prices updated" message + last-refreshed timestamp

**Generate Guide button** — runs `generate_store_guide.py`
- Live output panel below the button
- Completion panel:
  - Horizontal bar chart: record count by genre (bar per genre, sorted by count descending)
  - iCloud path displayed as a copyable code string
  - Last-generated timestamp

**Error state:** Relevant output panel border turns red.

---

## Error Handling

- Script exits non-zero → output panel border turns red, full stderr displayed
- Subprocess fails to launch (missing file, bad Python path) → immediate error message in panel
- Shipping prompt timeout (60 seconds with no user input) → subprocess killed, error shown
- Form validation: required fields checked client-side before enabling Run

---

## Navigation

The existing nav bar gains a "Tools" tab. Active tab highlighted per current route. Tools sub-pages share a consistent layout: page title, script description, input form, output panel, results panel (hidden until run completes).

---

## Testing

**Unit tests** (`tests/test_tools_runner.py`):
- `run_script` yields correct SSE event format
- `[DONE]` event emitted on exit code 0
- `[ERROR]` event emitted on non-zero exit code
- stdout and stderr both appear in stream

**Integration tests** (`tests/test_tools_routes.py`):
- Each GET route returns 200 with expected form fields
- Each POST route with mocked subprocess yields SSE stream and correct terminal events
- Shipping prompt detection: correct SSE event type emitted when trigger line appears

**Not tested:** HTML/JS visualization layer — manual verification sufficient.

---

## Out of Scope

- Authentication / access control on the Tools routes
- Run history or job queue (one active run per route at a time)
- Cancelling a running script mid-stream
- Scheduled / automated script runs
- Mobile optimization of the Tools pages (desktop Flask UI only)
