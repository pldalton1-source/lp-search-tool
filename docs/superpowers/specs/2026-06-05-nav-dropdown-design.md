# Nav Dropdown Redesign

**Date:** 2026-06-05  
**Scope:** `tracker/web.py` — `PAGE` template only (HTML/CSS/JS inline)  
**Status:** Approved

## Problem

The current `.tabs` row lists every genre source as a flat horizontal tab. As the collection grows, this row gets cluttered. Users browse one genre at a time, so a flat tab list adds visual noise without helping navigation.

## Solution

Replace the flat genre tab row with a dropdown button showing the active genre. Everything else (filter, sort) stays in its own row below.

## Nav Bar (replaces `.tabs`)

**Structure:**

```
[ Jazz ▾ ]                              [ ⚙ Tools ]  [ ↻ Refresh ]
```

- Left: a `<details>`/`<summary>` dropdown button. Label shows the active genre name, or "All genres" when no source is selected. A `▾` chevron indicates it opens.
- The dropdown list contains: "All genres" (links to `index` with no source), a `<hr>` divider, then all genre sources sorted alphabetically. Active item is bold.
- Clicking a genre navigates to `/?source=<name>`, closing the dropdown.
- Dropdown closes on outside click via a small JS `document` click listener that calls `.removeAttribute('open')` on the `<details>` element when the click target is outside it. (~5 lines, no library needed.)
- Right: "⚙ Tools" as a quiet outlined link-button; "↻ Refresh" as an outlined button. Both use the same style (border + rounded corners, no fill).

**CSS changes:**

- Remove `.tabs a` and `.tabs a.active` styles.
- Add `.genre-dropdown` styles: `<details>` as `position: relative`, `<summary>` styled as a pill button (border, border-radius, padding, no list-marker).
- Add `.genre-menu`: absolute-positioned white card, `border-radius: 8px`, `box-shadow`, `min-width: 200px`. Menu items are `<a>` tags, `display: block`, with hover state.
- Add `.nav-actions`: flex container for Tools + Refresh, `margin-left: auto`.
- Rename `.tabs` to `.nav-bar` for clarity.

## Filter/Sort Bar (`.filters`)

No behavioral changes. Visual cleanup only:

- "Filter:" and "Sort:" labels: change from `color: #666` to `color: #aaa` — subtler.
- Active link: replace the implicit bold with `font-weight: 600; border-bottom: 2px solid #1a1a1a` — underline style instead of competing with the nav button's black pill.
- Remove the inline `↻ Refresh` button (moved to nav bar).
- Remove the inline `style` attribute from the `.filters` div (was added as a quick fix); move `display:flex` into the stylesheet.

## What Does Not Change

- All Flask route logic, template variables (`sources`, `current_source`, `filt`, `sort`), and query-string helpers (`qs_with`) are unchanged.
- The `#refresh-drawer` / SSE streaming behavior is unchanged.
- Album list, listing rows, dismiss flow — all unchanged.

## Files Touched

| File | Change |
|------|--------|
| `tracker/web.py` | Edit `PAGE` string: CSS + HTML for `.tabs` → `.nav-bar` with dropdown |

## Out of Scope

- Tools page (`/tools/*`) navigation — separate concern.
- Mobile/responsive layout — not addressed in this pass.
- Any Flask route changes.
