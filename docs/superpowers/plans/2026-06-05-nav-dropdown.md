# Nav Dropdown Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the flat genre tab row in the wishlist tracker UI with a compact dropdown button and clean up the filter/sort bar.

**Architecture:** All changes are inside the `PAGE` string in `tracker/web.py` — HTML, CSS, and a small JS snippet. No Flask routes, template variables, or Python logic changes. Tests use the Flask test client and assert on rendered HTML.

**Tech Stack:** Python, Flask (test client), unittest

---

## File Map

| File | Action |
|------|--------|
| `tracker/web.py` | Modify `PAGE` string — CSS and HTML only |
| `tests/test_nav.py` | Create — new tests for the nav HTML |

---

## Task 1: Write failing tests for the new nav

**Files:**
- Create: `tests/test_nav.py`

- [ ] **Step 1: Create the test file**

```python
"""Tests for the genre-dropdown nav bar."""
import unittest
from unittest.mock import patch


class TestNavDropdown(unittest.TestCase):
    def setUp(self):
        from tracker.web import app
        app.config["TESTING"] = True
        self.client = app.test_client()

    def _get_index(self, source=None):
        url = f"/?source={source}" if source else "/"
        with patch("tracker.web.db") as mock_db:
            mock_db.sources.return_value = ["jazz_vinyl_collection", "reggae_vinyl_classics", "soul_vinyl_classics"]
            mock_db.listings.return_value = []
            mock_db.dismissed_ids.return_value = set()
            return self.client.get(url)

    def test_genre_dropdown_button_present(self):
        """Nav bar has a <details> dropdown element."""
        r = self._get_index()
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'class="genre-dropdown"', r.data)

    def test_all_genres_option_present(self):
        """Dropdown contains an 'All genres' option."""
        r = self._get_index()
        self.assertIn(b"All genres", r.data)

    def test_sources_listed_in_dropdown(self):
        """Each source appears in the dropdown."""
        r = self._get_index()
        self.assertIn(b"jazz_vinyl_collection", r.data)
        self.assertIn(b"reggae_vinyl_classics", r.data)
        self.assertIn(b"soul_vinyl_classics", r.data)

    def test_active_source_shown_in_button_label(self):
        """Selected genre name appears in the summary button."""
        r = self._get_index(source="jazz_vinyl_collection")
        self.assertIn(b"jazz_vinyl_collection", r.data)

    def test_old_flat_tabs_gone(self):
        """The old .tabs div is no longer rendered."""
        r = self._get_index()
        self.assertNotIn(b'class="tabs"', r.data)

    def test_tools_link_in_nav_bar(self):
        """Tools link appears in the nav bar (not as an orange pill)."""
        r = self._get_index()
        self.assertIn(b"/tools", r.data)
        self.assertNotIn(b'class="tools-btn"', r.data)

    def test_refresh_button_in_nav_bar(self):
        """Refresh button is present in the nav bar."""
        r = self._get_index()
        self.assertIn(b"doTrackerRefresh", r.data)

    def test_filter_bar_present(self):
        """Filter/sort bar still renders."""
        r = self._get_index()
        self.assertIn(b"Best deal", r.data)
        self.assertIn(b"Lowest price", r.data)
        self.assertIn(b"Priority", r.data)

    def test_filter_active_link_uses_underline_class(self):
        """Active filter link uses new underline style class, not black pill."""
        r = self._get_index()
        self.assertIn(b'class="filter-active"', r.data)
```

- [ ] **Step 2: Run the tests — they should all fail**

```bash
python -m pytest tests/test_nav.py -v
```

Expected: all 9 tests FAIL (ImportError on `db.sources` mock or assertion failures on missing elements).

---

## Task 2: Replace the CSS in `PAGE`

**Files:**
- Modify: `tracker/web.py` lines 32–37 and 69–76

- [ ] **Step 1: Replace the `.tabs` CSS block and update adjacent styles**

In `tracker/web.py`, find and replace this CSS block (lines 32–37):

```css
.tabs { padding: 12px 24px; background: #fff; border-bottom: 1px solid #e0e0e0; }
.tabs a { margin-right: 16px; text-decoration: none; color: #555; padding: 6px 10px; border-radius: 4px; }
.tabs a.active { background: #1a1a1a; color: #fff; }
.filters { padding: 8px 24px; background: #fafaf8; border-bottom: 1px solid #e0e0e0; font-size: 13px; }
.filters a { margin-right: 12px; text-decoration: none; color: #666; }
.filters a.active { color: #1a1a1a; font-weight: 600; }
```

Replace with:

```css
.nav-bar { padding: 8px 20px; background: #fff; border-bottom: 1px solid #e0e0e0; display: flex; align-items: center; gap: 10px; }
.genre-dropdown { position: relative; }
.genre-dropdown summary { list-style: none; background: #1a1a1a; color: #fff; border: none; border-radius: 6px; padding: 7px 14px; font-size: 13px; font-weight: 600; cursor: pointer; display: flex; align-items: center; gap: 6px; user-select: none; }
.genre-dropdown summary::-webkit-details-marker { display: none; }
.genre-dropdown summary .chevron { font-size: 10px; opacity: 0.6; }
.genre-menu { position: absolute; top: calc(100% + 6px); left: 0; background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; box-shadow: 0 4px 16px rgba(0,0,0,0.12); min-width: 210px; z-index: 100; overflow: hidden; }
.genre-menu a { display: block; padding: 9px 14px; font-size: 13px; color: #333; text-decoration: none; border-bottom: 1px solid #f0f0ee; }
.genre-menu a:last-child { border-bottom: none; }
.genre-menu a:hover { background: #fafaf8; }
.genre-menu a.genre-active { font-weight: 600; color: #1a1a1a; }
.genre-menu hr { margin: 4px 0; border: none; border-top: 1px solid #e8e8e6; }
.nav-actions { margin-left: auto; display: flex; align-items: center; gap: 6px; }
.nav-tools { background: #fff; border: 1px solid #d0d0d0; color: #555; border-radius: 5px; padding: 5px 12px; font-size: 12px; text-decoration: none; }
.nav-tools:hover { background: #f0f0ec; }
.nav-refresh { background: #fff; border: 1px solid #d0d0d0; color: #555; border-radius: 5px; padding: 5px 11px; font-size: 12px; cursor: pointer; }
.nav-refresh:hover { background: #f0f0ec; }
.nav-refresh:disabled { opacity: 0.5; cursor: default; }
.filters { padding: 8px 24px; background: #fafaf8; border-bottom: 1px solid #e0e0e0; font-size: 13px; display: flex; align-items: center; flex-wrap: wrap; gap: 4px; }
.filters .filter-label { color: #aaa; margin-right: 2px; }
.filters a { margin-right: 8px; text-decoration: none; color: #666; }
.filter-active { color: #1a1a1a !important; font-weight: 600; border-bottom: 2px solid #1a1a1a; padding-bottom: 1px; }
```

- [ ] **Step 2: Remove the old Tools + Refresh button CSS (lines 69–76)**

Find and remove:

```css
a.tools-btn { background: #d97706; color: #fff !important; padding: 5px 13px; border-radius: 20px; font-size: 13px; font-weight: 600; text-decoration: none; margin-left: auto; white-space: nowrap; }
a.tools-btn:hover { background: #b45309; }
button.refresh-btn { background: #fff; border: 1px solid #d0d0d0; color: #444; padding: 4px 11px; border-radius: 4px; cursor: pointer; font-size: 12px; margin-left: auto; }
button.refresh-btn:hover { background: #f0f0ec; }
button.refresh-btn:disabled { opacity: 0.5; cursor: default; }
```

(The `#refresh-drawer` and `#refresh-status` CSS lines stay — that functionality is unchanged.)

---

## Task 3: Replace the HTML nav and filter sections

**Files:**
- Modify: `tracker/web.py` lines 84–106

- [ ] **Step 1: Replace the `.tabs` div and `.filters` div**

Find this block (lines 84–106):

```html
<div class="tabs">
  <a href="{{ url_for('index') }}" class="{{ 'active' if not current_source else '' }}">All</a>
  {% for s in sources %}
    <a href="{{ url_for('index', source=s) }}" class="{{ 'active' if current_source == s else '' }}">{{ s }}</a>
  {% endfor %}
  <a href="{{ url_for('tools_index') }}" class="tools-btn">⚙ Tools</a>
</div>

<div class="filters" style="display:flex;align-items:center;flex-wrap:wrap;gap:4px;">
  <span>Filter:
  <a href="?{{ qs_with(filter='all') }}" class="{{ 'active' if filt=='all' else '' }}">All</a>
  <a href="?{{ qs_with(filter='deals') }}" class="{{ 'active' if filt=='deals' else '' }}">Deals only (🔥/👍)</a>
  &nbsp;|&nbsp; Sort:
  <a href="?{{ qs_with(sort='delta') }}" class="{{ 'active' if sort=='delta' else '' }}">Best deal</a>
  <a href="?{{ qs_with(sort='price') }}" class="{{ 'active' if sort=='price' else '' }}">Lowest price</a>
  <a href="?{{ qs_with(sort='priority') }}" class="{{ 'active' if sort=='priority' else '' }}">Priority</a>
  </span>
  <button class="refresh-btn" id="refresh-btn" onclick="doTrackerRefresh()">↻ Refresh</button>
</div>
```

Replace with:

```html
<div class="nav-bar">
  <details class="genre-dropdown" id="genre-dropdown">
    <summary>
      {% if current_source %}{{ current_source }}{% else %}All genres{% endif %}
      <span class="chevron">▾</span>
    </summary>
    <div class="genre-menu">
      <a href="{{ url_for('index') }}" {% if not current_source %}class="genre-active"{% endif %}>All genres</a>
      <hr>
      {% for s in sources %}
        <a href="{{ url_for('index', source=s) }}" {% if current_source == s %}class="genre-active"{% endif %}>{{ s }}</a>
      {% endfor %}
    </div>
  </details>
  <div class="nav-actions">
    <a href="{{ url_for('tools_index') }}" class="nav-tools">⚙ Tools</a>
    <button class="nav-refresh" id="refresh-btn" onclick="doTrackerRefresh()">↻ Refresh</button>
  </div>
</div>

<div class="filters">
  <span class="filter-label">Filter:</span>
  <a href="?{{ qs_with(filter='all') }}" class="{{ 'filter-active' if filt=='all' else '' }}">All</a>
  <a href="?{{ qs_with(filter='deals') }}" class="{{ 'filter-active' if filt=='deals' else '' }}">Deals only (🔥/👍)</a>
  &nbsp;|&nbsp;
  <span class="filter-label">Sort:</span>
  <a href="?{{ qs_with(sort='delta') }}" class="{{ 'filter-active' if sort=='delta' else '' }}">Best deal</a>
  <a href="?{{ qs_with(sort='price') }}" class="{{ 'filter-active' if sort=='price' else '' }}">Lowest price</a>
  <a href="?{{ qs_with(sort='priority') }}" class="{{ 'filter-active' if sort=='priority' else '' }}">Priority</a>
</div>
```

---

## Task 4: Add the close-on-outside-click JS snippet

**Files:**
- Modify: `tracker/web.py` — inside the `<script>` block near the bottom of `PAGE`

The `<script>` block already exists (it contains `doTrackerRefresh`). Add this snippet at the top of that block, before `function doTrackerRefresh()`:

- [ ] **Step 1: Add the outside-click handler**

Find the opening `<script>` tag in `PAGE` and insert immediately after it:

```js
document.addEventListener('click', function(e) {
  var dd = document.getElementById('genre-dropdown');
  if (dd && !dd.contains(e.target)) dd.removeAttribute('open');
});
```

---

## Task 5: Run tests — they should now pass

- [ ] **Step 1: Run the nav tests**

```bash
python -m pytest tests/test_nav.py -v
```

Expected: all 9 tests PASS.

- [ ] **Step 2: Run the full test suite to check for regressions**

```bash
python -m pytest tests/ -v
```

Expected: all tests PASS. Fix any failures before committing.

- [ ] **Step 3: Commit**

```bash
git add tracker/web.py tests/test_nav.py
git commit -m "feat: replace flat genre tabs with dropdown nav"
```

---

## Self-Review

**Spec coverage:**
- [x] Genre dropdown with "All genres" + list of sources — Task 3
- [x] Active genre shown in button label — Task 3 (`{% if current_source %}`)
- [x] Close on outside click — Task 4
- [x] Tools + Refresh moved to nav bar as outlined buttons — Task 2 + 3
- [x] Orange tools-btn removed — Task 2
- [x] Filter/sort bar labels subtler (`filter-label` class) — Task 2 + 3
- [x] Active filter uses underline style (`filter-active`) — Task 2 + 3
- [x] Inline `style=""` removed from `.filters` div — Task 3

**Placeholder scan:** None found.

**Type/name consistency:**
- `genre-dropdown` id used in Task 3 HTML and Task 4 JS — consistent.
- `filter-active` class defined in Task 2 CSS, applied in Task 3 HTML, tested in Task 1 — consistent.
- `nav-refresh` class defined in Task 2 CSS, used in Task 3 HTML — consistent. `id="refresh-btn"` kept so existing `doTrackerRefresh` JS still targets it — consistent.
