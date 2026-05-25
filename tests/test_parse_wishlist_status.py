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


def test_dedupe_keeps_one(tmp_path):
    content = """\
| Status | Priority | Album | Artist | Year | Label | Why | Vinyl | Discogs ID |
|--------|----------|-------|--------|------|-------|-----|-------|------------|
| [x] | ⭐ | Kind of Blue | Miles Davis | 1959 | Columbia | Essential | 🟢 | |
| [ ] | ⭐ | Kind of Blue | Miles Davis | 1959 | Columbia | Essential | 🟢 | |
"""
    items = parse_wishlist(_tmp_guide(tmp_path, content))
    assert len(items) == 1
    assert items[0].album == "Kind of Blue"
