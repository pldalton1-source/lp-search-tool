"""
cart_analyze.py — Analyze your live Discogs cart by seller package.

Scrapes your Discogs cart, fetches sales history per item, scores each
seller package by how prices compare to market medians, prints a ranked
summary, and writes a timestamped CSV.

Usage:
    python cart_analyze.py
    python cart_analyze.py --cookies path/to/cookies.cache
    python cart_analyze.py --output my_analysis.csv
    python cart_analyze.py --no-sales
"""
import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

from tracker.cart_analysis import (
    CartItem, Package,
    enrich_with_sales, score_package, compute_package_metrics,
)
from tracker.cart_scraper import fetch_cart_html, parse_cart
from tracker.scraper import fetch_sales_history

PROJECT_ROOT = Path(__file__).resolve().parent

CSV_COLUMNS = [
    "seller", "shipping", "package_score", "grand_total", "effective_price_per_record",
    "item_count", "title", "artist", "price",
    "sales_median", "sales_avg", "sales_high", "sales_low",
    "vs_median", "vs_avg", "listing_id", "release_id",
]


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze your Discogs cart: score seller packages by market value."
    )
    parser.add_argument("--cookies", default=None,
                        help="Path to cookies.cache (default: auto-detected)")
    parser.add_argument("--output", default=None,
                        help="CSV output path (default: cart_analysis_<timestamp>.csv)")
    parser.add_argument("--no-sales", action="store_true",
                        help="Skip sales history fetch (faster, no market scores)")
    parser.add_argument(
        "--shipping-json",
        default=None,
        metavar="PATH",
        help="JSON file mapping seller name to shipping amount (used by web UI)",
    )
    return parser


def prompt_missing_shipping(package: Package) -> Package:
    """If shipping is unknown, prompt the user. Returns a new Package with shipping set."""
    if package.shipping is not None:
        return package
    raw = input(f"  Shipping cost for {package.seller} (press Enter to skip): $").strip()
    if not raw:
        return package
    try:
        return Package(seller=package.seller, items=package.items, shipping=float(raw))
    except ValueError:
        print(f"  Invalid amount, skipping {package.seller}.")
        return package


def _apply_shipping_json(package: Package, shipping_map: dict[str, float]) -> Package:
    """Return new Package with shipping pre-filled from map, if not already set."""
    if package.shipping is not None:
        return package
    amount = shipping_map.get(package.seller)
    if amount is None:
        return package
    return Package(seller=package.seller, items=package.items, shipping=amount)


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "n/a"
    return f"{val:+.1%}"


def _fmt_usd(val: float | None) -> str:
    if val is None:
        return "?"
    return f"${val:.2f}"


def print_summary(packages: list[Package], scores: list[float | None], metrics: list[dict]) -> None:
    ranked = sorted(
        zip(packages, scores, metrics),
        key=lambda t: (t[1] is None, -(t[1] or 0)),
    )
    print()
    for rank, (pkg, score, m) in enumerate(ranked, 1):
        score_str = _fmt_pct(score) if score is not None else "no data"
        print(
            f"{rank}. {pkg.seller}  [score: {score_str}]  "
            f"{len(pkg.items)} record(s)  "
            f"{_fmt_usd(m['item_total'])} + {_fmt_usd(pkg.shipping)} shipping = "
            f"{_fmt_usd(m['grand_total'])}  "
            f"({_fmt_usd(m['effective_price_per_record'])}/record)"
        )
        for item in pkg.items:
            no_data = item.sales_median is None
            median_str = (
                f"median {_fmt_usd(item.sales_median)}, {_fmt_pct(item.vs_median)}"
                if not no_data else "no data"
            )
            print(f"   {item.artist} — {item.title}   {_fmt_usd(item.price)}  ({median_str})")
        print()


def save_csv(
    packages: list[Package],
    scores: list[float | None],
    metrics: list[dict],
    path: Path,
) -> Path:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for pkg, score, m in zip(packages, scores, metrics):
            for item in pkg.items:
                writer.writerow([
                    pkg.seller, pkg.shipping, score, m["grand_total"],
                    m["effective_price_per_record"], len(pkg.items),
                    item.title, item.artist, item.price,
                    item.sales_median, item.sales_avg, item.sales_high, item.sales_low,
                    item.vs_median, item.vs_avg, item.listing_id, item.release_id,
                ])
    return path


def main(argv: list[str] | None = None) -> None:
    args = build_arg_parser().parse_args(argv)

    cookie: str | None = None
    if args.cookies:
        p = Path(args.cookies)
        if not p.exists():
            print(f"Error: cookies file not found: {p}", file=sys.stderr)
            sys.exit(1)
        cookie = p.read_text().strip()

    print("Fetching cart from Discogs...")
    html = fetch_cart_html(cookie=cookie)
    packages = parse_cart(html)

    if not packages:
        print("Your cart appears to be empty or could not be parsed.")
        sys.exit(0)

    print(f"Found {len(packages)} seller package(s).\n")

    # Pre-fill shipping from JSON if provided (web UI path)
    shipping_map: dict[str, float] = {}
    if args.shipping_json:
        json_path = Path(args.shipping_json)
        if not json_path.exists():
            print(f"Error: --shipping-json file not found: {args.shipping_json}", file=sys.stderr)
            sys.exit(1)
        try:
            shipping_map = json.loads(json_path.read_text())
        except json.JSONDecodeError as exc:
            print(f"Error: --shipping-json contains invalid JSON: {exc}", file=sys.stderr)
            sys.exit(1)
    packages = [_apply_shipping_json(p, shipping_map) for p in packages]

    print("Checking shipping costs...")
    packages = [prompt_missing_shipping(p) for p in packages]
    skipped = [p for p in packages if p.shipping is None]
    packages = [p for p in packages if p.shipping is not None]

    if skipped:
        print(f"\nSkipped (no shipping provided): {', '.join(s.seller for s in skipped)}\n")

    if not packages:
        print("No packages to analyze (all sellers skipped).")
        sys.exit(0)

    if not args.no_sales:
        release_ids = sorted({
            item.release_id
            for pkg in packages
            for item in pkg.items
            if item.release_id is not None
        })
        print(f"Fetching sales history for {len(release_ids)} release(s)...")
        sales: dict[int, dict] = {}
        for rid in release_ids:
            try:
                data = fetch_sales_history(rid)
                if data:
                    sales[rid] = data
            except Exception as e:
                print(f"  history error for release {rid}: {e}")

        packages = [
            Package(
                seller=pkg.seller,
                shipping=pkg.shipping,
                items=[enrich_with_sales(item, sales) for item in pkg.items],
            )
            for pkg in packages
        ]

    scores = [score_package(pkg) for pkg in packages]
    metrics = [compute_package_metrics(pkg) for pkg in packages]

    print_summary(packages, scores, metrics)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    output_path = (
        Path(args.output) if args.output
        else PROJECT_ROOT / f"cart_analysis_{timestamp}.csv"
    )
    save_csv(packages, scores, metrics, output_path)
    print(f"CSV saved: {output_path}")


if __name__ == "__main__":
    main()
