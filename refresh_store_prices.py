"""Fetch Discogs sales history for all wishlist records that have a Discogs ID.

Usage:
    python refresh_store_prices.py
    python refresh_store_prices.py --dry-run

Writes store_prices.json at project root. Safe to re-run — overwrites previous cache.
Records without a Discogs ID are silently skipped.
"""
import argparse
import json
from pathlib import Path

from tracker.store_parser import find_guide_paths, parse_store_items
from tracker.scraper import fetch_sales_history

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = PROJECT_ROOT / "store_prices.json"


def refresh(
    output_path: Path = DEFAULT_OUTPUT,
    dry_run: bool = False,
) -> dict[str, dict]:
    paths = find_guide_paths(PROJECT_ROOT)
    items = parse_store_items(paths)
    with_id = [it for it in items if it.discogs_id is not None]
    print(f"{len(items)} records total, {len(with_id)} have Discogs IDs")

    prices: dict[str, dict] = {}
    if output_path.exists():
        prices = json.loads(output_path.read_text())

    for i, item in enumerate(with_id, 1):
        key = str(item.discogs_id)
        print(f"[{i}/{len(with_id)}] {item.artist} — {item.album} (#{item.discogs_id})", end=" ", flush=True)
        if dry_run:
            print("(dry run)")
            continue
        stats = fetch_sales_history(item.discogs_id)
        if stats:
            prices[key] = stats
            avg = stats.get("avg")
            med = stats.get("median")
            print(f"avg=${avg:.2f} median=${med:.2f}" if avg and med else "fetched (no data)")
        else:
            print("no data")

    if not dry_run:
        output_path.write_text(json.dumps(prices, indent=2))
        print(f"\nWrote {len(prices)} price records to {output_path}")

    return prices


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Refresh Discogs sales price cache.")
    parser.add_argument("--dry-run", action="store_true", help="Fetch but do not write")
    args = parser.parse_args()
    refresh(dry_run=args.dry_run)
