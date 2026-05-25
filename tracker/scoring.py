"""Compute deal scores and tags."""
from statistics import median


def compute_total(price_usd: float, shipping: float | None) -> tuple[float, bool]:
    """Return (total, was_fallback)."""
    from tracker.scraper import SHIPPING_FALLBACK
    if shipping is None:
        return price_usd + SHIPPING_FALLBACK, True
    return price_usd + shipping, False


def deal_tag(delta_pct: float | None) -> str:
    if delta_pct is None:
        return "?"
    if delta_pct <= -20:
        return "🔥"
    if delta_pct <= -5:
        return "👍"
    if delta_pct <= 5:
        return "➖"
    return "⚠️"


def median_total(totals: list[float]) -> float | None:
    if not totals:
        return None
    return median(totals)
