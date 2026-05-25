"""Parse genre markdown files into StoreItem records for the store guide."""
import re
from dataclasses import dataclass
from pathlib import Path

from tracker.parse_wishlist import (
    BULLET_RE,
    _clean_cell,
    _detect_priority,
    _detect_status,
    _index_of,
)

GENRE_MAP = {
    "jazz": "Jazz",
    "reggae": "Reggae",
    "latin": "Latin",
    "soul": "Soul / R&B",
    "blues": "Blues",
    "afrobeat": "Afrobeat / West African",
    "westafrican": "Afrobeat / West African",
    "gospel": "Gospel",
    "ethiopian": "Ethiopian",
    "new_orleans": "New Orleans",
    "northafrican": "North African / Middle Eastern",
    "southafrican": "South African",
    "brazilian": "Brazilian",
}

RARITY_CELLS = {"🟢", "🟡", "🔴", "🔵"}

WISHLIST_GLOBS = ("*_vinyl_*.md", "*vinyl_collection*.md", "*vinyl_classics*.md")

_MAX_HEADER_CELL_LEN = 60  # guards against data rows that contain header-sounding words

_PRIORITY_RANK = {"must": 2, "essential": 1, "normal": 0}


@dataclass(frozen=True)
class StoreItem:
    artist: str
    album: str
    year: str
    priority: str       # "must" / "essential" / "normal"
    rarity: str         # "🟢" / "🟡" / "🔴" / "🔵" / ""
    genre: str
    discogs_id: int | None
    status: str         # "want" / "owned" / "searching" / "digital"


def find_guide_paths(root: Path) -> list[Path]:
    """Return sorted list of all genre guide markdown paths under *root*."""
    paths: set[Path] = set()
    for glob in WISHLIST_GLOBS:
        paths.update(root.glob(glob))
    return sorted(paths)


def _genre_from_path(path: Path) -> str:
    stem = path.stem.lower()
    for key, label in GENRE_MAP.items():
        if key in stem:
            return label
    return path.stem.replace("_", " ").title()


def _parse_store_table(path: Path) -> list[StoreItem]:
    genre = _genre_from_path(path)
    items = []
    headers = None
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            headers = None
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        low = [c.lower() for c in cells]
        if (
            _index_of(low, "album", "recording", "title") is not None
            and _index_of(low, "artist") is not None
            and all(len(c) < _MAX_HEADER_CELL_LEN for c in cells)
        ):
            headers = low
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if not headers:
            continue

        ai = _index_of(headers, "album", "recording", "title")
        ri = _index_of(headers, "artist")
        yi = _index_of(headers, "year")
        vi = _index_of(headers, "vinyl")
        di = _index_of(headers, "discogs")

        if ai is None or ri is None or max(ai, ri) >= len(cells):
            continue

        album = _clean_cell(cells[ai])
        artist = _clean_cell(cells[ri])
        if not album or not artist or album.lower() in ("album", "recording", "title"):
            continue

        year = _clean_cell(cells[yi]) if yi is not None and yi < len(cells) else ""
        rarity_raw = cells[vi].strip() if vi is not None and vi < len(cells) else ""
        rarity = rarity_raw if rarity_raw in RARITY_CELLS else ""

        discogs_id = None
        if di is not None and di < len(cells):
            raw = cells[di].strip()
            if raw.isdigit():
                discogs_id = int(raw)

        items.append(StoreItem(
            artist=artist,
            album=album,
            year=year,
            priority=_detect_priority(stripped),
            rarity=rarity,
            genre=genre,
            discogs_id=discogs_id,
            status=_detect_status(stripped),
        ))
    return items


def _parse_store_bullets(path: Path) -> list[StoreItem]:
    """Parse bullet-format entries (used by brazilian_vinyl_guide.md and similar)."""
    genre = _genre_from_path(path)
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
        items.append(StoreItem(
            artist=artist,
            album=album,
            year="",
            priority=_detect_priority(s),
            rarity="",
            genre=genre,
            discogs_id=None,
            status=_detect_status(s),
        ))
    return items


def parse_store_items(paths: list[Path]) -> list[StoreItem]:
    """Parse all genre guide files, dedup by (artist, album), keep highest priority."""
    seen: dict[tuple[str, str], StoreItem] = {}
    for path in paths:
        for item in _parse_store_table(path) + _parse_store_bullets(path):
            key = (item.artist.lower(), item.album.lower())
            if key not in seen or _PRIORITY_RANK[item.priority] > _PRIORITY_RANK[seen[key].priority]:
                seen[key] = item
    return list(seen.values())
