"""Parse wishlist markdown files into structured items."""
import re
from dataclasses import dataclass
from pathlib import Path


_STATUS_MAP = {"x": "owned", " ": "want", "": "want", "~": "searching", "?": "digital"}


def _detect_status(row_text: str) -> str:
    m = re.search(r"\[([\sx?~]?)\]", row_text)
    if not m:
        return "unknown"
    return _STATUS_MAP.get(m.group(1).strip(), "unknown")


@dataclass
class WishlistItem:
    source_file: str
    album: str
    artist: str
    priority: str  # "must" / "essential" / "normal"
    status: str = "unknown"  # "want" / "owned" / "searching" / "digital" / "unknown"


def _detect_priority(row_text: str) -> str:
    if "⭐" in row_text:
        return "must"
    if "🎵" in row_text:
        return "essential"
    return "normal"


def _index_of(headers: list[str], *candidates: str) -> int | None:
    """Return the index of the first header matching any candidate substring."""
    for i, h in enumerate(headers):
        for c in candidates:
            if c in h:
                return i
    return None


def _clean_cell(s: str) -> str:
    s = re.sub(r"[*_`]", "", s).strip()
    # strip leading bullet markers and status boxes
    s = re.sub(r"^\[[\sx?~]?\]\s*", "", s)
    s = re.sub(r"^[⭐🎵🟢🟡🔴🔵🏁✅]+\s*", "", s)
    return s.strip()


def _parse_tables(path: Path) -> list[WishlistItem]:
    items = []
    headers = None
    text = path.read_text()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            headers = None
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        low = [c.lower() for c in cells]
        # Header rows have an "album"-like column AND all cells are short (column names,
        # not prose). The length guard prevents data rows whose "Why It Matters" text
        # contains words like "album" or "artist" from being misidentified as headers.
        if _index_of(low, "album", "recording", "title") is not None and \
           _index_of(low, "artist") is not None and \
           all(len(c) < 60 for c in cells):
            headers = low
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if not headers:
            continue
        ai = _index_of(headers, "album", "recording", "title")
        ri = _index_of(headers, "artist")
        if ai is None or ri is None or max(ai, ri) >= len(cells):
            continue
        album = _clean_cell(cells[ai])
        artist = _clean_cell(cells[ri])
        if not album or not artist or album.lower() in ("album", "recording", "title"):
            continue
        items.append(WishlistItem(path.name, album, artist, _detect_priority(stripped),
                                  _detect_status(stripped)))
    return items


# Bullet-list lines like:
#   **⭐ [ ] Caetano Veloso — *Caetano Veloso* (Philips Brazil, 1969)**
#   **🎵 [ ] Artist Name — *Album Title* (Label, Year)**
BULLET_RE = re.compile(
    r"""^\*\*                          # opens with **
        (?P<pri>[⭐🎵]*)?\s*           # optional priority marker
        \[[\sx?~]?\]\s*                # status box [ ] [x] [?] [~]
        (?P<artist>[^—–-]+?)\s*[—–-]\s*  # artist before em/en/hyphen
        \*(?P<album>[^*]+)\*           # *album title*
        """,
    re.VERBOSE,
)


def _parse_bullets(path: Path) -> list[WishlistItem]:
    items = []
    for line in path.read_text().splitlines():
        s = line.strip()
        m = BULLET_RE.match(s)
        if not m:
            continue
        artist = m.group("artist").strip()
        album = m.group("album").strip()
        if not artist or not album:
            continue
        pri = _detect_priority(s)
        items.append(WishlistItem(path.name, album, artist, pri, _detect_status(s)))
    return items


def parse_wishlist(path: Path) -> list[WishlistItem]:
    """Parse a wishlist file using both table and bullet formats."""
    items = _parse_tables(path) + _parse_bullets(path)
    # Dedupe within file by (album, artist) keeping highest priority
    seen: dict[tuple[str, str], WishlistItem] = {}
    rank = {"must": 2, "essential": 1, "normal": 0}
    for it in items:
        key = (it.album.lower(), it.artist.lower())
        if key not in seen or rank[it.priority] > rank[seen[key].priority]:
            seen[key] = it
    return list(seen.values())


def parse_all(paths: list[Path]) -> list[WishlistItem]:
    seen = {}
    for p in paths:
        for it in parse_wishlist(p):
            key = (it.album.lower(), it.artist.lower())
            # keep highest-priority duplicate
            rank = {"must": 2, "essential": 1, "normal": 0}
            if key not in seen or rank[it.priority] > rank[seen[key].priority]:
                seen[key] = it
    return list(seen.values())


if __name__ == "__main__":
    import sys
    items = parse_all([Path(p) for p in sys.argv[1:]])
    print(f"{len(items)} items")
    for it in items[:5]:
        print(f"  [{it.priority}] {it.artist} — {it.album}")
