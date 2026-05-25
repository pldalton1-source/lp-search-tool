"""Fuzzy-match Discogs seller listings against parsed wishlist items.

Pure functions only — no network, no file I/O. See tests/test_match.py.
"""
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from tracker.parse_wishlist import WishlistItem

# ── Normalization ─────────────────────────────────────────────────────────────

_DISAMBIG_SUFFIX = re.compile(r"\s*\(\d+\)\s*$")     # Discogs "Funkadelic (2)"
_BRACKETED = re.compile(r"[\(\[\{].*?[\)\]\}]")       # (2009 Remaster), [reissue]
_NON_ALNUM = re.compile(r"[^a-z0-9]+")

_REPLACEMENTS = (
    ("&", " and "),
    ("vol.", " volume "),
    ("vol ", " volume "),
    ("pt.", " part "),
    ("pt ", " part "),
)


def normalize(text: str) -> str:
    """Lowercase, strip accents/punctuation/edition-notes for loose comparison."""
    if not text:
        return ""
    # strip accents
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip()
    text = _DISAMBIG_SUFFIX.sub("", text)
    for needle, repl in _REPLACEMENTS:
        text = text.replace(needle, repl)
    text = _BRACKETED.sub(" ", text)
    text = _NON_ALNUM.sub(" ", text).strip()
    if text.startswith("the "):
        text = text[4:]
    return re.sub(r"\s+", " ", text).strip()


def score(a: str, b: str) -> float:
    """Similarity 0.0–1.0 of two strings after normalization. Empty → 0.0."""
    na, nb = normalize(a), normalize(b)
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


# ── Matching ──────────────────────────────────────────────────────────────────


@dataclass
class Match:
    priority: str
    source_file: str
    wishlist_artist: str
    wishlist_album: str
    listing_artist: str
    listing_title: str
    score: int                # 0–100, the min of artist/album similarity
    media_condition: str
    sleeve_condition: str
    price: float | None
    currency: str
    ships_from: str
    url: str
    listing_id: int | None
    release_id: int | None


def _release_fields(listing: dict) -> tuple[str, str, int | None]:
    release = listing.get("release") or {}
    return (
        release.get("artist", "") or "",
        release.get("title", "") or "",
        release.get("id"),
    )


def match_inventory(
    listings: list[dict],
    items: list[WishlistItem],
    min_score: float = 0.8,
) -> list[Match]:
    """Return a Match for every (listing, best-matching wishlist item) pair.

    A pair qualifies when min(artist_similarity, album_similarity) >= min_score.
    Each listing yields at most one Match (its best wishlist item); the same
    wishlist record can be matched by multiple listings (separate copies).
    """
    matches: list[Match] = []
    for listing in listings:
        l_artist, l_title, l_release_id = _release_fields(listing)
        best_item = None
        best_pair = (0.0, 0.0)  # (min_score, album_score) — for tie-breaking
        for item in items:
            artist_s = score(l_artist, item.artist)
            album_s = score(l_title, item.album)
            pair_min = min(artist_s, album_s)
            if pair_min < min_score:
                continue
            candidate = (pair_min, album_s)
            if candidate > best_pair:
                best_pair = candidate
                best_item = item
        if best_item is None:
            continue
        price = (listing.get("price") or {})
        matches.append(
            Match(
                priority=best_item.priority,
                source_file=best_item.source_file,
                wishlist_artist=best_item.artist,
                wishlist_album=best_item.album,
                listing_artist=l_artist,
                listing_title=l_title,
                score=round(best_pair[0] * 100),
                media_condition=listing.get("condition", "") or "",
                sleeve_condition=listing.get("sleeve_condition", "") or "",
                price=price.get("value"),
                currency=price.get("currency", "") or "",
                ships_from=listing.get("ships_from", "") or "",
                url=listing.get("uri", "") or "",
                listing_id=listing.get("id"),
                release_id=l_release_id,
            )
        )
    return matches
