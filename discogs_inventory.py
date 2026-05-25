"""
discogs_inventory.py — Pull any Discogs seller's full inventory to CSV.

Usage:
    python discogs_inventory.py <username>
    python discogs_inventory.py CabinFloorRecords
    python discogs_inventory.py CabinFloorRecords --sort price_asc
    python discogs_inventory.py CabinFloorRecords --format Vinyl

Sort options: listed, price_asc, price_desc, artist, label, catno, audio, title, mcat
"""

import os
import requests
import time
import csv
import sys
import argparse
from pathlib import Path
from datetime import datetime

RETRY_WAIT = 65  # seconds to back off on a 429
MIN_INTERVAL = 1.5  # ~40 req/min — safely under the 60/min cap

_last_request = 0.0

# ── Config ────────────────────────────────────────────────────────────────────
def _load_token() -> str:
    _secrets = Path(__file__).resolve().parent / "secrets.env"
    if _secrets.exists():
        for line in _secrets.read_text().splitlines():
            if line.startswith("DISCOGS_TOKEN="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("DISCOGS_TOKEN", "")

TOKEN = _load_token()
PER_PAGE = 100
HEADERS = {
    "Authorization": f"Discogs token={TOKEN}",
    "User-Agent": "DiscogsInventoryFetcher/1.0",
}
# ──────────────────────────────────────────────────────────────────────────────


SORT_ALIASES = {
    "price_asc": ("price", "asc"),
    "price_desc": ("price", "desc"),
}

# Discogs returns specific subformats (LP, 7", Cass, CD, etc.) in release.format,
# not parent groupings like "Vinyl". Map common aliases to substrings to look for.
FORMAT_ALIASES = {
    "vinyl": ["lp", '12"', '10"', '7"', "vinyl"],
    "cd": ["cd"],
    "cassette": ["cass"],
    "tape": ["cass"],
}


def matches_format(release_format: str, format_filter: str) -> bool:
    fmt = release_format.lower()
    needles = FORMAT_ALIASES.get(format_filter.lower(), [format_filter.lower()])
    return any(n in fmt for n in needles)


def _throttle() -> None:
    global _last_request
    elapsed = time.time() - _last_request
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    _last_request = time.time()


def fetch_inventory(username: str, sort: str = "listed", format_filter: str = None) -> list[dict]:
    """Fetch all listings from a seller's inventory."""
    all_listings = []
    page = 1
    total_pages = None

    sort_field, sort_order = SORT_ALIASES.get(sort, (sort, "asc"))

    print(f"\nFetching inventory for: {username}")
    if format_filter:
        print(f"  Filtering by format: {format_filter}")
    print(f"  Sort: {sort_field} ({sort_order})")
    print()

    while True:
        url = f"https://api.discogs.com/users/{username}/inventory"
        params = {
            "per_page": PER_PAGE,
            "page": page,
            "sort": sort_field,
            "sort_order": sort_order,
        }

        _throttle()
        r = requests.get(url, headers=HEADERS, params=params)

        if r.status_code == 429:
            print(f"  429 on page {page} — waiting {RETRY_WAIT}s before retry...")
            time.sleep(RETRY_WAIT)
            continue
        elif r.status_code == 404:
            print(f"Error: Seller '{username}' not found on Discogs.")
            sys.exit(1)
        elif r.status_code == 401:
            print("Error: Invalid API token. Check secrets.env.")
            sys.exit(1)
        elif r.status_code != 200:
            print(f"Error on page {page}: {r.status_code} — {r.text}")
            break

        data = r.json()
        pagination = data.get("pagination", {})
        listings = data.get("listings", [])

        if total_pages is None:
            total_pages = pagination.get("pages", 1)
            total_items = pagination.get("items", 0)
            print(f"  Found {total_items} listings across {total_pages} page(s).\n")

        all_listings.extend(listings)
        print(f"  Page {page}/{total_pages} — {len(all_listings)} listings fetched so far...")

        if page >= total_pages:
            break
        page += 1

    if format_filter:
        before = len(all_listings)
        all_listings = [
            l for l in all_listings
            if matches_format(l.get("release", {}).get("format", ""), format_filter)
        ]
        print(f"\n  Format filter applied: {before} → {len(all_listings)} listings")

    return all_listings


def save_to_csv(listings: list[dict], username: str, output_path: Path = None) -> Path:
    """Save listings to a CSV file. Returns the path written."""
    if output_path is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        output_path = Path(f"{username}_inventory_{timestamp}.csv")

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "id", "title", "artist", "label", "format",
            "media_condition", "sleeve_condition",
            "price", "currency", "ships_from", "url"
        ])
        for l in listings:
            release = l.get("release", {})
            writer.writerow([
                l.get("id"),
                release.get("title", ""),
                release.get("artist", ""),
                release.get("label", ""),
                release.get("format", ""),
                l.get("condition", ""),
                l.get("sleeve_condition", ""),
                l.get("price", {}).get("value", ""),
                l.get("price", {}).get("currency", ""),
                l.get("ships_from", ""),
                l.get("uri", ""),
            ])

    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="Download a Discogs seller's inventory to CSV."
    )
    parser.add_argument("username", help="Discogs seller username")
    parser.add_argument(
        "--sort",
        default="listed",
        choices=["listed", "price_asc", "price_desc", "artist", "label", "catno", "audio", "title", "mcat"],
        help="Sort order (default: listed)",
    )
    parser.add_argument(
        "--format",
        dest="format_filter",
        default=None,
        help='Filter by format keyword, e.g. "Vinyl", "CD", "Cassette"',
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output CSV filename (default: <username>_inventory_<timestamp>.csv)",
    )

    args = parser.parse_args()

    listings = fetch_inventory(
        username=args.username,
        sort=args.sort,
        format_filter=args.format_filter,
    )

    if not listings:
        print("\nNo listings found. Nothing saved.")
        sys.exit(0)

    output_path = save_to_csv(
        listings=listings,
        username=args.username,
        output_path=Path(args.output) if args.output else None,
    )

    print(f"\n✓ Done! {len(listings)} listings saved to: {output_path}")


if __name__ == "__main__":
    main()
