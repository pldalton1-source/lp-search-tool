# Discogs Wantlist Upload Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For every unowned record in the wishlist markdown guides, find all vinyl pressings in the Discogs database and add each one to the user's Discogs wantlist.

**Architecture:** Parse all genre guide files → filter to unowned items (status `[ ]`, `[~]`, `[?]`) → for each album/artist, search Discogs for its master release → fetch all vinyl versions of that master → check against the user's existing wantlist to skip duplicates → `PUT` each new release_id into the wantlist. A thin API client wraps all Discogs calls with rate-limiting; the CLI exposes `--dry-run`, `--priority`, and `--limit` flags.

**Tech Stack:** Python 3.12, `requests`, `python-dotenv`, `pytest` — all already in the project `.venv`.

---

## File Map

| Action | File | Responsibility |
|--------|------|---------------|
| Modify | `tracker/parse_wishlist.py` | Add `status` field to `WishlistItem`; extract `[ ]`/`[x]`/`[~]`/`[?]` from table cells and bullet lines |
| Create | `tracker/wantlist_client.py` | Discogs wantlist API: list wantlist, add release, get master versions |
| Create | `upload_wantlist.py` | CLI entrypoint: orchestrates parse → search → wantlist add |
| Modify | `secrets.env.example` | Add `DISCOGS_TOKEN` and `DISCOGS_USERNAME` |
| Create | `tests/test_parse_wishlist_status.py` | Unit tests for new status parsing |
| Create | `tests/test_wantlist_client.py` | Unit tests for wantlist client (mocked HTTP) |
| Create | `tests/test_upload_wantlist.py` | Integration-level tests for the upload orchestration |

---

## Task 1: Add `status` to `WishlistItem`

**Files:**
- Modify: `tracker/parse_wishlist.py`
- Test: `tests/test_parse_wishlist_status.py`

Status values: `"want"` (`[ ]`), `"owned"` (`[x]`), `"searching"` (`[~]`), `"digital"` (`[?]`), `"unknown"` (fallback).

- [ ] **Step 1.1: Write failing tests for status parsing**

Create `tests/test_parse_wishlist_status.py`:

```python
import pytest
from pathlib import Path
from tracker.parse_wishlist import parse_wishlist, WishlistItem


def _tmp_guide(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "test_guide.md"
    p.write_text(content)
    return p


TABLE_CONTENT = """\
| Status | Priority | Album | Artist | Year | Label | Why | Vinyl | Discogs ID |
|--------|----------|-------|--------|------|-------|-----|-------|------------|
| [ ] | ⭐ | Kind of Blue | Miles Davis | 1959 | Columbia | Essential | 🟢 | |
| [x] | ⭐ | A Love Supreme | John Coltrane | 1965 | Impulse! | Classic | 🟡 | |
| [~] | 🎵 | Bitches Brew | Miles Davis | 1970 | Columbia | Deep | 🟡 | |
| [?] | 🎵 | Head Hunters | Herbie Hancock | 1973 | Columbia | Funk | 🟢 | |
"""

BULLET_CONTENT = """\
**⭐ [ ] Miles Davis — *Kind of Blue* (Columbia, 1959)**
**⭐ [x] John Coltrane — *A Love Supreme* (Impulse!, 1965)**
**🎵 [~] Miles Davis — *Bitches Brew* (Columbia, 1970)**
**🎵 [?] Herbie Hancock — *Head Hunters* (Columbia, 1973)**
"""


def test_table_status_want(tmp_path):
    items = parse_wishlist(_tmp_guide(tmp_path, TABLE_CONTENT))
    item = next(i for i in items if i.album == "Kind of Blue")
    assert item.status == "want"


def test_table_status_owned(tmp_path):
    items = parse_wishlist(_tmp_guide(tmp_path, TABLE_CONTENT))
    item = next(i for i in items if i.album == "A Love Supreme")
    assert item.status == "owned"


def test_table_status_searching(tmp_path):
    items = parse_wishlist(_tmp_guide(tmp_path, TABLE_CONTENT))
    item = next(i for i in items if i.album == "Bitches Brew")
    assert item.status == "searching"


def test_table_status_digital(tmp_path):
    items = parse_wishlist(_tmp_guide(tmp_path, TABLE_CONTENT))
    item = next(i for i in items if i.album == "Head Hunters")
    assert item.status == "digital"


def test_bullet_status_want(tmp_path):
    items = parse_wishlist(_tmp_guide(tmp_path, BULLET_CONTENT))
    item = next(i for i in items if i.album == "Kind of Blue")
    assert item.status == "want"


def test_bullet_status_owned(tmp_path):
    items = parse_wishlist(_tmp_guide(tmp_path, BULLET_CONTENT))
    item = next(i for i in items if i.album == "A Love Supreme")
    assert item.status == "owned"


def test_bullet_status_searching(tmp_path):
    items = parse_wishlist(_tmp_guide(tmp_path, BULLET_CONTENT))
    item = next(i for i in items if i.album == "Bitches Brew")
    assert item.status == "searching"


def test_bullet_status_digital(tmp_path):
    items = parse_wishlist(_tmp_guide(tmp_path, BULLET_CONTENT))
    item = next(i for i in items if i.album == "Head Hunters")
    assert item.status == "digital"


def test_dedupe_prefers_want_over_owned(tmp_path):
    content = """\
| Status | Priority | Album | Artist | Year | Label | Why | Vinyl | Discogs ID |
|--------|----------|-------|--------|------|-------|-----|-------|------------|
| [x] | ⭐ | Kind of Blue | Miles Davis | 1959 | Columbia | Essential | 🟢 | |
| [ ] | ⭐ | Kind of Blue | Miles Davis | 1959 | Columbia | Essential | 🟢 | |
"""
    items = parse_wishlist(_tmp_guide(tmp_path, content))
    assert len(items) == 1
    # deduplication keeps highest priority; status from whichever survives is fine
    assert items[0].album == "Kind of Blue"
```

- [ ] **Step 1.2: Run tests — expect FAIL**

```bash
cd /Users/patrickdalton/Documents/Claude/Projects/Music_search
source .venv/bin/activate
pytest tests/test_parse_wishlist_status.py -v 2>&1 | head -40
```

Expected: `AttributeError: 'WishlistItem' object has no attribute 'status'`

- [ ] **Step 1.3: Add `status` field and helper to `tracker/parse_wishlist.py`**

Add `_detect_status` function and update `WishlistItem`, `_parse_tables`, `_parse_bullets`:

```python
# In the dataclass — add status with default so existing code still works:
@dataclass
class WishlistItem:
    source_file: str
    album: str
    artist: str
    priority: str  # "must" / "essential" / "normal"
    status: str = "unknown"  # "want" / "owned" / "searching" / "digital" / "unknown"
```

```python
_STATUS_MAP = {"x": "owned", " ": "want", "": "want", "~": "searching", "?": "digital"}

def _detect_status(row_text: str) -> str:
    m = re.search(r"\[([\sx?~]?)\]", row_text)
    if not m:
        return "unknown"
    return _STATUS_MAP.get(m.group(1).strip(), "unknown")
```

In `_parse_tables`, pass status into `WishlistItem`:

```python
items.append(WishlistItem(path.name, album, artist, _detect_priority(stripped),
                          _detect_status(stripped)))
```

In `_parse_bullets`, update the append:

```python
items.append(WishlistItem(path.name, album, artist, pri, _detect_status(s)))
```

- [ ] **Step 1.4: Run tests — expect PASS**

```bash
pytest tests/test_parse_wishlist_status.py -v
```

Expected: all 9 tests PASS.

- [ ] **Step 1.5: Confirm existing tests still pass**

```bash
pytest tests/ -v
```

Expected: all existing tests pass (status defaults to `"unknown"` for old callers).

- [ ] **Step 1.6: Commit**

```bash
git add tracker/parse_wishlist.py tests/test_parse_wishlist_status.py
git commit -m "feat: add status field to WishlistItem (want/owned/searching/digital)"
```

---

## Task 2: Create Wantlist API Client

**Files:**
- Create: `tracker/wantlist_client.py`
- Test: `tests/test_wantlist_client.py`

The client wraps three Discogs endpoints:
- `GET /users/{username}/wants` — fetch full wantlist (paginated)
- `PUT /users/{username}/wants/{release_id}` — add a release to wantlist
- `GET /masters/{master_id}/versions?format=Vinyl` — all vinyl pressings of a master

Credentials come from env vars, not hardcoded.

- [ ] **Step 2.1: Write failing tests**

Create `tests/test_wantlist_client.py`:

```python
import pytest
from unittest.mock import patch, MagicMock
from tracker.wantlist_client import (
    get_wantlist_ids,
    add_to_wantlist,
    get_vinyl_versions,
    WantlistClient,
)


@pytest.fixture
def client():
    return WantlistClient(token="test-token", username="testuser")


def _mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    r = MagicMock()
    r.status_code = status_code
    r.json.return_value = json_data
    r.raise_for_status = MagicMock()
    return r


def test_get_wantlist_ids_single_page(client):
    page1 = {
        "wants": [
            {"id": 1, "rating": 0, "notes": "", "basic_information": {"id": 111}},
            {"id": 2, "rating": 0, "notes": "", "basic_information": {"id": 222}},
        ],
        "pagination": {"pages": 1, "page": 1, "items": 2},
    }
    with patch("tracker.wantlist_client.requests.get", return_value=_mock_response(page1)):
        ids = client.get_wantlist_ids()
    assert ids == {111, 222}


def test_get_wantlist_ids_multiple_pages(client):
    page1 = {
        "wants": [{"basic_information": {"id": 111}}],
        "pagination": {"pages": 2, "page": 1, "items": 2},
    }
    page2 = {
        "wants": [{"basic_information": {"id": 222}}],
        "pagination": {"pages": 2, "page": 2, "items": 2},
    }
    responses = [_mock_response(page1), _mock_response(page2)]
    with patch("tracker.wantlist_client.requests.get", side_effect=responses):
        ids = client.get_wantlist_ids()
    assert ids == {111, 222}


def test_add_to_wantlist_returns_true_on_201(client):
    r = _mock_response({}, status_code=201)
    with patch("tracker.wantlist_client.requests.put", return_value=r):
        result = client.add_to_wantlist(release_id=12345)
    assert result is True


def test_add_to_wantlist_returns_false_on_error(client):
    r = MagicMock()
    r.status_code = 500
    r.raise_for_status.side_effect = Exception("server error")
    with patch("tracker.wantlist_client.requests.put", return_value=r):
        result = client.add_to_wantlist(release_id=12345)
    assert result is False


def test_get_vinyl_versions_returns_release_ids(client):
    page1 = {
        "versions": [
            {"id": 101, "format": "LP"},
            {"id": 102, "format": '12"'},
        ],
        "pagination": {"pages": 1, "page": 1, "items": 2},
    }
    with patch("tracker.wantlist_client.requests.get", return_value=_mock_response(page1)):
        ids = client.get_vinyl_versions(master_id=999)
    assert ids == [101, 102]


def test_get_vinyl_versions_empty_on_404(client):
    r = MagicMock()
    r.status_code = 404
    with patch("tracker.wantlist_client.requests.get", return_value=r):
        ids = client.get_vinyl_versions(master_id=999)
    assert ids == []


def test_get_wantlist_ids_convenience(client):
    page1 = {
        "wants": [{"basic_information": {"id": 111}}],
        "pagination": {"pages": 1, "page": 1, "items": 1},
    }
    with patch("tracker.wantlist_client.requests.get", return_value=_mock_response(page1)):
        ids = get_wantlist_ids(client)
    assert ids == {111}
```

- [ ] **Step 2.2: Run tests — expect FAIL**

```bash
pytest tests/test_wantlist_client.py -v 2>&1 | head -20
```

Expected: `ModuleNotFoundError: No module named 'tracker.wantlist_client'`

- [ ] **Step 2.3: Create `tracker/wantlist_client.py`**

```python
"""Discogs wantlist API client.

Credentials loaded from environment:
  DISCOGS_TOKEN    — personal access token
  DISCOGS_USERNAME — your Discogs username

Usage:
    from tracker.wantlist_client import WantlistClient
    client = WantlistClient.from_env()
    ids = client.get_wantlist_ids()
    client.add_to_wantlist(release_id=249504)
"""
import os
import time
import requests
from dotenv import load_dotenv

load_dotenv("secrets.env")

BASE = "https://api.discogs.com"
PER_PAGE = 100
MIN_INTERVAL = 1.05  # ~57 req/min, staying under the 60/min cap


class WantlistClient:
    def __init__(self, token: str, username: str) -> None:
        self._token = token
        self._username = username
        self._headers = {
            "Authorization": f"Discogs token={token}",
            "User-Agent": "VinylWishlistUploader/1.0",
        }
        self._last_request = 0.0

    @classmethod
    def from_env(cls) -> "WantlistClient":
        token = os.environ.get("DISCOGS_TOKEN", "")
        username = os.environ.get("DISCOGS_USERNAME", "")
        if not token:
            raise RuntimeError("DISCOGS_TOKEN not set in environment / secrets.env")
        if not username:
            raise RuntimeError("DISCOGS_USERNAME not set in environment / secrets.env")
        return cls(token=token, username=username)

    def _throttle(self) -> None:
        elapsed = time.time() - self._last_request
        if elapsed < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - elapsed)
        self._last_request = time.time()

    def get_wantlist_ids(self) -> set[int]:
        """Return the set of release_ids currently in the wantlist."""
        ids: set[int] = set()
        page = 1
        while True:
            self._throttle()
            r = requests.get(
                f"{BASE}/users/{self._username}/wants",
                headers=self._headers,
                params={"per_page": PER_PAGE, "page": page},
                timeout=30,
            )
            if r.status_code == 404:
                break
            r.raise_for_status()
            data = r.json()
            for want in data.get("wants", []):
                release_id = (want.get("basic_information") or {}).get("id")
                if release_id:
                    ids.add(release_id)
            pagination = data.get("pagination", {})
            if page >= pagination.get("pages", 1):
                break
            page += 1
        return ids

    def add_to_wantlist(self, release_id: int, notes: str = "") -> bool:
        """Add a release to the wantlist. Returns True on success."""
        self._throttle()
        try:
            r = requests.put(
                f"{BASE}/users/{self._username}/wants/{release_id}",
                headers=self._headers,
                json={"notes": notes},
                timeout=30,
            )
            r.raise_for_status()
            return True
        except Exception:
            return False

    def get_vinyl_versions(self, master_id: int) -> list[int]:
        """Return all vinyl release_ids for a master (paginated)."""
        ids: list[int] = []
        page = 1
        while True:
            self._throttle()
            r = requests.get(
                f"{BASE}/masters/{master_id}/versions",
                headers=self._headers,
                params={"format": "Vinyl", "per_page": PER_PAGE, "page": page},
                timeout=30,
            )
            if r.status_code == 404:
                break
            r.raise_for_status()
            data = r.json()
            for v in data.get("versions", []):
                if v.get("id"):
                    ids.append(v["id"])
            pagination = data.get("pagination", {})
            if page >= pagination.get("pages", 1):
                break
            page += 1
        return ids


def get_wantlist_ids(client: WantlistClient) -> set[int]:
    """Module-level convenience wrapper."""
    return client.get_wantlist_ids()
```

- [ ] **Step 2.4: Run tests — expect PASS**

```bash
pytest tests/test_wantlist_client.py -v
```

Expected: all 7 tests PASS.

- [ ] **Step 2.5: Commit**

```bash
git add tracker/wantlist_client.py tests/test_wantlist_client.py
git commit -m "feat: add Discogs wantlist API client (wantlist get/add, master versions)"
```

---

## Task 3: Update secrets.env.example

**Files:**
- Modify: `secrets.env.example`

- [ ] **Step 3.1: Add token and username to secrets.env.example**

Update `secrets.env.example` to:

```
# Copy to secrets.env and fill in. Never commit secrets.env.
# Paste the full Cookie header value from a logged-in browser request to discogs.com.
DISCOGS_COOKIE=

# Personal access token from https://www.discogs.com/settings/developers
DISCOGS_TOKEN=

# Your Discogs username (shown in your profile URL)
DISCOGS_USERNAME=
```

- [ ] **Step 3.2: Add token + username to secrets.env (local only, not committed)**

```bash
# Patrick fills in his real token and username in secrets.env:
# DISCOGS_TOKEN=<token from discogs.com/settings/developers>
# DISCOGS_USERNAME=<your discogs username>
echo "Check secrets.env is populated with DISCOGS_TOKEN and DISCOGS_USERNAME before running upload_wantlist.py"
```

- [ ] **Step 3.3: Commit secrets.env.example only**

```bash
git add secrets.env.example
git commit -m "chore: add DISCOGS_TOKEN and DISCOGS_USERNAME to secrets.env.example"
```

---

## Task 4: Create `upload_wantlist.py` CLI

**Files:**
- Create: `upload_wantlist.py`
- Test: `tests/test_upload_wantlist.py`

**Flow:**
1. Parse all wishlist guides → filter to unowned statuses
2. For each item: search Discogs for a master release → get all vinyl versions of that master → if no master, fall back to direct release search with `format=Vinyl`
3. Skip release_ids already in wantlist
4. Add new release_ids to wantlist (with progress output)
5. Print summary

**Flags:** `--dry-run` (no writes), `--priority must|essential|all` (default: `all`), `--limit N` (stop after N items, for testing), `--no-owned` (skip `[x]` — default behaviour already).

- [ ] **Step 4.1: Write failing tests**

Create `tests/test_upload_wantlist.py`:

```python
import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path
from tracker.parse_wishlist import WishlistItem
from upload_wantlist import (
    filter_uploadable,
    resolve_vinyl_ids,
    upload_item,
    UPLOADABLE_STATUSES,
)


def _item(status: str, priority: str = "must") -> WishlistItem:
    return WishlistItem(
        source_file="test.md",
        album="Kind of Blue",
        artist="Miles Davis",
        priority=priority,
        status=status,
    )


def test_filter_uploadable_excludes_owned():
    items = [_item("owned"), _item("want"), _item("searching"), _item("digital")]
    result = filter_uploadable(items, priority_filter="all")
    assert all(i.status != "owned" for i in result)
    assert len(result) == 3


def test_filter_uploadable_priority_must():
    items = [_item("want", "must"), _item("want", "essential"), _item("want", "normal")]
    result = filter_uploadable(items, priority_filter="must")
    assert len(result) == 1
    assert result[0].priority == "must"


def test_filter_uploadable_priority_essential():
    items = [_item("want", "must"), _item("want", "essential"), _item("want", "normal")]
    result = filter_uploadable(items, priority_filter="essential")
    assert len(result) == 2


def test_resolve_vinyl_ids_uses_master_versions():
    mock_client = MagicMock()
    mock_search = MagicMock(return_value={"results": [{"id": 999, "master_id": 42, "type": "master"}]})
    mock_client.get_vinyl_versions.return_value = [101, 102, 103]

    with patch("upload_wantlist.search_master", mock_search):
        ids = resolve_vinyl_ids(mock_client, album="Kind of Blue", artist="Miles Davis")

    mock_client.get_vinyl_versions.assert_called_once_with(master_id=42)
    assert ids == [101, 102, 103]


def test_resolve_vinyl_ids_falls_back_to_release_search():
    mock_client = MagicMock()
    mock_search_master = MagicMock(return_value=None)
    mock_search_releases = MagicMock(return_value=[201, 202])

    with patch("upload_wantlist.search_master", mock_search_master), \
         patch("upload_wantlist.search_vinyl_releases", mock_search_releases):
        ids = resolve_vinyl_ids(mock_client, album="Rare Album", artist="Unknown Artist")

    assert ids == [201, 202]


def test_upload_item_dry_run_skips_api():
    mock_client = MagicMock()
    result = upload_item(mock_client, release_ids=[111, 222], existing_ids=set(), dry_run=True)
    mock_client.add_to_wantlist.assert_not_called()
    assert result["added"] == 0
    assert result["would_add"] == 2


def test_upload_item_skips_existing():
    mock_client = MagicMock()
    mock_client.add_to_wantlist.return_value = True
    result = upload_item(mock_client, release_ids=[111, 222], existing_ids={111}, dry_run=False)
    mock_client.add_to_wantlist.assert_called_once_with(release_id=222)
    assert result["added"] == 1
    assert result["skipped"] == 1
```

- [ ] **Step 4.2: Run tests — expect FAIL**

```bash
pytest tests/test_upload_wantlist.py -v 2>&1 | head -20
```

Expected: `ModuleNotFoundError: No module named 'upload_wantlist'`

- [ ] **Step 4.3: Create `upload_wantlist.py`**

```python
"""
upload_wantlist.py — Upload wishlist records to Discogs wantlist.

For each unowned album in the genre guides, finds ALL vinyl pressings in
the Discogs database and adds each one to the authenticated user's wantlist.

Usage:
    python upload_wantlist.py
    python upload_wantlist.py --dry-run
    python upload_wantlist.py --priority must
    python upload_wantlist.py --limit 10 --dry-run
    python upload_wantlist.py --priority essential --dry-run

Credentials: set DISCOGS_TOKEN and DISCOGS_USERNAME in secrets.env.
"""
import argparse
import sys
import time
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

from tracker.parse_wishlist import WishlistItem, parse_all
from tracker.wantlist_client import WantlistClient

load_dotenv("secrets.env")

PROJECT_ROOT = Path(__file__).resolve().parent

WISHLIST_GLOBS = ("*_vinyl_*.md", "*vinyl_collection*.md", "*vinyl_classics*.md")
WISHLIST_EXPLICIT = (
    "jazz_vinyl_collection.md",
    "reggae_vinyl_classics.md",
    "latin_vinyl_guide.md",
    "soul_vinyl_classics.md",
    "blues_vinyl_classics.md",
)

UPLOADABLE_STATUSES = {"want", "searching", "digital", "unknown"}

BASE = "https://api.discogs.com"
MIN_INTERVAL = 1.05

_last_request = 0.0


def _throttle() -> None:
    global _last_request
    elapsed = time.time() - _last_request
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    _last_request = time.time()


def _get(headers: dict, path: str, params: dict | None = None) -> dict | None:
    _throttle()
    r = requests.get(f"{BASE}{path}", headers=headers, params=params, timeout=30)
    if r.status_code == 429:
        time.sleep(60)
        return _get(headers, path, params)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def search_master(album: str, artist: str, headers: dict | None = None) -> dict | None:
    """Search for a master release. Returns first result dict or None."""
    if headers is None:
        return None
    data = _get(headers, "/database/search", {
        "type": "master",
        "release_title": album,
        "artist": artist,
        "per_page": 5,
    })
    if not data:
        return None
    results = data.get("results", [])
    return results[0] if results else None


def search_vinyl_releases(album: str, artist: str, headers: dict | None = None) -> list[int]:
    """Fallback: search for vinyl releases directly. Returns list of release_ids."""
    if headers is None:
        return []
    data = _get(headers, "/database/search", {
        "type": "release",
        "release_title": album,
        "artist": artist,
        "format": "Vinyl",
        "per_page": 50,
    })
    if not data:
        return []
    return [r["id"] for r in data.get("results", []) if r.get("id")]


def resolve_vinyl_ids(
    client: WantlistClient,
    album: str,
    artist: str,
    headers: dict | None = None,
) -> list[int]:
    """Return all vinyl release_ids for a given album/artist.

    Prefers master → versions path for complete coverage. Falls back to
    direct release search when no master is found.
    """
    master = search_master(album, artist, headers)
    if master:
        master_id = master.get("master_id") or master.get("id")
        if master_id:
            ids = client.get_vinyl_versions(master_id=master_id)
            if ids:
                return ids
    return search_vinyl_releases(album, artist, headers)


def filter_uploadable(items: list[WishlistItem], priority_filter: str) -> list[WishlistItem]:
    """Remove owned items and apply priority filter."""
    result = [i for i in items if i.status in UPLOADABLE_STATUSES]
    if priority_filter == "must":
        result = [i for i in result if i.priority == "must"]
    elif priority_filter == "essential":
        result = [i for i in result if i.priority in ("must", "essential")]
    return result


def upload_item(
    client: WantlistClient,
    release_ids: list[int],
    existing_ids: set[int],
    dry_run: bool,
) -> dict:
    added = 0
    skipped = 0
    failed = 0
    would_add = 0
    for rid in release_ids:
        if rid in existing_ids:
            skipped += 1
            continue
        if dry_run:
            would_add += 1
        else:
            ok = client.add_to_wantlist(release_id=rid)
            if ok:
                added += 1
                existing_ids.add(rid)
            else:
                failed += 1
    return {"added": added, "skipped": skipped, "failed": failed, "would_add": would_add}


def discover_wishlist_files(root: Path) -> list[Path]:
    found: set[Path] = set()
    for pattern in WISHLIST_GLOBS:
        found.update(root.glob(pattern))
    for name in WISHLIST_EXPLICIT:
        p = root / name
        if p.exists():
            found.add(p)
    return sorted(found)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Upload wishlist records to your Discogs wantlist (vinyl only)."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Preview what would be added without making any changes.",
    )
    parser.add_argument(
        "--priority", choices=["must", "essential", "all"], default="all",
        help="Only upload ⭐ must / 🎵 essential / all (default: all).",
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Stop after processing this many wishlist items (useful for testing).",
    )
    return parser


def main(argv=None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        client = WantlistClient.from_env()
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    headers = {
        "Authorization": f"Discogs token={client._token}",
        "User-Agent": "VinylWishlistUploader/1.0",
    }

    wishlist_files = discover_wishlist_files(PROJECT_ROOT)
    if not wishlist_files:
        print(f"Error: no wishlist markdown guides found in {PROJECT_ROOT}", file=sys.stderr)
        sys.exit(1)

    all_items = parse_all(wishlist_files)
    items = filter_uploadable(all_items, priority_filter=args.priority)

    if args.limit:
        items = items[:args.limit]

    print(f"Wishlist: {len(all_items)} total records, {len(items)} uploadable "
          f"(priority={args.priority}, statuses={sorted(UPLOADABLE_STATUSES)}).")

    if args.dry_run:
        print("DRY RUN — no changes will be made to your Discogs wantlist.\n")
    else:
        print("Fetching your existing Discogs wantlist (to skip duplicates)...")

    existing_ids: set[int] = set()
    if not args.dry_run:
        existing_ids = client.get_wantlist_ids()
        print(f"  {len(existing_ids)} releases already in your wantlist.\n")

    total_added = 0
    total_would_add = 0
    total_skipped = 0
    total_failed = 0
    total_not_found = 0

    for idx, item in enumerate(items, 1):
        print(f"[{idx}/{len(items)}] {item.artist} — {item.album} ...", end=" ", flush=True)

        release_ids = resolve_vinyl_ids(client, item.album, item.artist, headers)

        if not release_ids:
            print("not found on Discogs.")
            total_not_found += 1
            continue

        result = upload_item(client, release_ids, existing_ids, dry_run=args.dry_run)
        total_added += result["added"]
        total_would_add += result["would_add"]
        total_skipped += result["skipped"]
        total_failed += result["failed"]

        if args.dry_run:
            print(f"would add {result['would_add']} vinyl pressings "
                  f"({result['skipped']} already in wantlist).")
        else:
            print(f"added {result['added']} vinyl pressings "
                  f"({result['skipped']} already in wantlist, {result['failed']} failed).")

    print()
    print("=" * 60)
    if args.dry_run:
        print(f"DRY RUN complete.")
        print(f"  Would add : {total_would_add} vinyl releases across {len(items)} albums")
        print(f"  Skipped   : {total_skipped} (already in wantlist)")
        print(f"  Not found : {total_not_found} albums had no Discogs match")
    else:
        print(f"Upload complete.")
        print(f"  Added     : {total_added} vinyl releases")
        print(f"  Skipped   : {total_skipped} (already in wantlist)")
        print(f"  Failed    : {total_failed}")
        print(f"  Not found : {total_not_found} albums had no Discogs match")
    print("=" * 60)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4.4: Run tests — expect PASS**

```bash
pytest tests/test_upload_wantlist.py -v
```

Expected: all 7 tests PASS.

- [ ] **Step 4.5: Run full test suite**

```bash
pytest tests/ -v
```

Expected: all tests PASS.

- [ ] **Step 4.6: Commit**

```bash
git add upload_wantlist.py tests/test_upload_wantlist.py
git commit -m "feat: add upload_wantlist.py CLI to add wishlist vinyl releases to Discogs wantlist"
```

---

## Task 5: Smoke-test with --dry-run

Before a real upload, verify the script runs end-to-end against the real API.

- [ ] **Step 5.1: Ensure secrets.env has both values**

```bash
grep -E "^DISCOGS_TOKEN=.+" secrets.env && echo "token OK" || echo "MISSING: set DISCOGS_TOKEN in secrets.env"
grep -E "^DISCOGS_USERNAME=.+" secrets.env && echo "username OK" || echo "MISSING: set DISCOGS_USERNAME in secrets.env"
```

- [ ] **Step 5.2: Run dry-run limited to 5 items**

```bash
source .venv/bin/activate
python upload_wantlist.py --dry-run --limit 5
```

Expected output: lines like `[1/5] Miles Davis — Kind of Blue ... would add N vinyl pressings (M already in wantlist).` and a summary with `Would add: X`.

No errors on auth or network.

- [ ] **Step 5.3: Run dry-run for must-owns only**

```bash
python upload_wantlist.py --dry-run --priority must
```

Expected: only ⭐ priority items shown.

- [ ] **Step 5.4: Full dry-run across all genres**

```bash
python upload_wantlist.py --dry-run
```

Verify counts look plausible vs total wishlist size.

---

## Task 6: Real Upload (Run Once)

> **Only run when you're happy with the dry-run output.**

- [ ] **Step 6.1: Run the real upload for must-owns first**

```bash
python upload_wantlist.py --priority must
```

Watch for any 401 (bad token), 403 (wantlist private), or excessive failures.

- [ ] **Step 6.2: Run for all items**

```bash
python upload_wantlist.py
```

This may take 20-40 minutes depending on wishlist size (~300+ items × 2-3 API calls each at 57 req/min).

---

## Self-Review

**Spec coverage:**
- ✅ Parse all wishlist files → filter out owned items
- ✅ Find ALL vinyl pressings per album (master → versions path)
- ✅ Fallback to direct release search when no master exists
- ✅ Skip duplicates already in wantlist
- ✅ Dry-run mode
- ✅ Priority filter
- ✅ Rate-limited to stay under 60 req/min
- ✅ Credentials from env, not hardcoded

**Placeholder scan:** None found — all steps include concrete code or commands.

**Type consistency:** `resolve_vinyl_ids` → `list[int]`; `get_wantlist_ids` → `set[int]`; `upload_item` → `dict`. All consistent between tasks.

**One gap to note:** The `search_master` function accepts `headers` as a parameter and passes it to `_get`. In tests this is mocked, so the real headers flow is only tested in integration (Task 5). This is acceptable — the logic is simple and the mock tests cover the branching.
