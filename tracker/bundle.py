"""Bundle finder: group DB listings by seller, score by price-weighted savings."""
from dataclasses import dataclass

from tracker import db

# Qualifying media conditions: VG or better (full Discogs label strings)
_QUALIFYING_FULL = {
    "mint (m)",
    "near mint (nm or m-)",
    "very good plus (vg+)",
    "very good (vg)",
}

# Short-form aliases (case-insensitive) for robustness
_QUALIFYING_SHORT = {"m", "nm", "nm (or m-)", "vg+", "vg"}


def is_qualifying_condition(condition: str) -> bool:
    """Return True if media condition is Very Good or better."""
    normed = (condition or "").strip().lower()
    return normed in _QUALIFYING_FULL or normed in _QUALIFYING_SHORT


@dataclass(frozen=True)
class BundleListing:
    album: str
    artist: str
    media_condition: str
    sleeve_condition: str
    price: float
    total: float
    url: str
    median: float | None
    delta_pct: float | None


@dataclass(frozen=True)
class Bundle:
    seller: str
    listings: tuple[BundleListing, ...]
    score: float | None       # signed %, positive = below market; None if no median data
    scored_count: int
    total_cost: float


def score_bundle(listings: list[BundleListing]) -> tuple[float | None, int]:
    """Return (bundle_score %, scored_count).

    Price-weighted average savings vs. sales_median.
    Positive score = listings priced below market median.
    Only listings with non-null median contribute.
    """
    weighted_sum = 0.0
    total_weight = 0.0
    scored = 0
    for item in listings:
        if item.median is None or item.median == 0:
            continue
        item_score = (item.median - item.price) / item.median
        weight = item.price
        weighted_sum += item_score * weight
        total_weight += weight
        scored += 1
    if total_weight == 0.0:
        return None, 0
    return (weighted_sum / total_weight) * 100, scored


def fetch_bundles(min_records: int = 3) -> list[Bundle]:
    """Query DB, group qualifying listings by seller, return scored bundles.

    Qualifying = dismissed=0 AND media condition VG or better.
    Bundles with fewer than min_records listings are excluded.
    Sorted: scored bundles by score descending, null-score bundles last.
    """
    sql = """
        SELECT
            l.seller,
            r.title AS album,
            r.artist,
            l.media_condition,
            l.sleeve_condition,
            l.price,
            l.total,
            l.url,
            COALESCE(r.sales_median, r.sales_avg) AS median,
            l.delta_pct
        FROM listings l
        JOIN releases r ON r.id = l.release_id
        WHERE l.dismissed = 0
          AND l.seller IS NOT NULL
          AND l.seller != ''
        ORDER BY l.seller, r.title
    """
    by_seller: dict[str, list[BundleListing]] = {}
    with db.conn() as c:
        for row in c.execute(sql):
            if not is_qualifying_condition(row["media_condition"]):
                continue
            seller = row["seller"]
            if seller not in by_seller:
                by_seller[seller] = []
            by_seller[seller].append(BundleListing(
                album=row["album"] or "",
                artist=row["artist"] or "",
                media_condition=row["media_condition"] or "",
                sleeve_condition=row["sleeve_condition"] or "",
                price=float(row["price"] or 0),
                total=float(row["total"] or row["price"] or 0),
                url=row["url"] or "",
                median=float(row["median"]) if row["median"] is not None else None,
                delta_pct=float(row["delta_pct"]) if row["delta_pct"] is not None else None,
            ))

    bundles: list[Bundle] = []
    for seller, listings in by_seller.items():
        if len(listings) < min_records:
            continue
        sorted_listings = sorted(listings, key=lambda x: x.album.lower())
        bundle_score, scored_count = score_bundle(listings)
        bundles.append(Bundle(
            seller=seller,
            listings=tuple(sorted_listings),
            score=bundle_score,
            scored_count=scored_count,
            total_cost=sum(item.total for item in listings),
        ))

    bundles.sort(key=lambda b: (b.score is None, -(b.score or 0)))
    return bundles
