"""Data models and pure scoring functions for cart package analysis."""
from dataclasses import dataclass


@dataclass
class CartItem:
    title: str
    artist: str
    price: float
    listing_id: int
    release_id: int | None
    sales_avg: float | None
    sales_median: float | None
    sales_high: float | None
    sales_low: float | None
    vs_median: float | None   # (median - price) / median; positive = below market
    vs_avg: float | None


@dataclass
class Package:
    seller: str
    items: list[CartItem]
    shipping: float | None    # None until confirmed via scrape or prompt


def score_item(
    price: float,
    median: float | None,
    avg: float | None,
) -> tuple[float | None, float | None]:
    """Return (vs_median, vs_avg). Positive means priced below market."""
    vs_median = (median - price) / median if median is not None else None
    vs_avg = (avg - price) / avg if avg is not None else None
    return vs_median, vs_avg


def score_package(package: Package) -> float | None:
    """Price-weighted mean of vs_median across items that have sales data.

    Returns None if no item has sales data.
    """
    weighted_sum = 0.0
    total_weight = 0.0
    for item in package.items:
        if item.vs_median is None:
            continue
        weighted_sum += item.vs_median * item.price
        total_weight += item.price
    if total_weight == 0.0:
        return None
    return weighted_sum / total_weight


def compute_package_metrics(package: Package) -> dict[str, float | None]:
    """Return aggregate metrics for a package."""
    item_total = sum(i.price for i in package.items)
    n = len(package.items)
    shipping = package.shipping or 0.0
    grand_total = item_total + shipping
    amortized = (package.shipping / n) if (package.shipping is not None and n > 0) else None
    effective = (grand_total / n) if n > 0 else None
    return {
        "item_total": item_total,
        "grand_total": grand_total,
        "amortized_shipping": amortized,
        "effective_price_per_record": effective,
    }


def enrich_with_sales(item: CartItem, sales: dict[int, dict]) -> CartItem:
    """Return a new CartItem with sales data and vs_median/vs_avg filled in.

    sales maps release_id → {median, avg, high, low} from fetch_sales_history.
    Returns item unchanged if no release_id or no matching sales data.
    """
    if item.release_id is None:
        return item
    data = sales.get(item.release_id)
    if not data:
        return item
    median = data.get("median")
    avg = data.get("avg")
    vs_median, vs_avg = score_item(item.price, median, avg)
    return CartItem(
        title=item.title,
        artist=item.artist,
        price=item.price,
        listing_id=item.listing_id,
        release_id=item.release_id,
        sales_avg=avg,
        sales_median=median,
        sales_high=data.get("high"),
        sales_low=data.get("low"),
        vs_median=vs_median,
        vs_avg=vs_avg,
    )
