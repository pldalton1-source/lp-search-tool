"""
seller_match.py — Which records from our wishlist is a Discogs seller selling?

Pulls a seller's full inventory, parses our genre wishlist guides, fuzzy-matches
the two, and writes a CSV of the overlap (plus the raw inventory dump).

Usage:
    python seller_match.py carbadynamite
    python seller_match.py https://www.discogs.com/seller/carbadynamite/profile
    python seller_match.py carbadynamite --min-score 85
    python seller_match.py carbadynamite --format LP          # narrower than vinyl
    python seller_match.py carbadynamite --all-formats        # CDs, cassettes too
    python seller_match.py carbadynamite --output matches.csv --no-raw

Vinyl only by default (LP / 12" / 10" / 7"). Repeatable: no state, no DB —
re-run any day against any seller.
"""
import argparse
import csv
import re
import sys
from datetime import datetime
from pathlib import Path

import discogs_inventory
from tracker.match import match_inventory
from tracker.parse_wishlist import parse_all
from tracker.scraper import fetch_sales_history

PROJECT_ROOT = Path(__file__).resolve().parent

# Wishlist guide files: the explicit set named in CLAUDE.md plus anything that
# follows the naming convention, so new genre guides are picked up automatically.
WISHLIST_GLOBS = ("*_vinyl_*.md", "*vinyl_collection*.md", "*vinyl_classics*.md")
WISHLIST_EXPLICIT = (
    "jazz_vinyl_collection.md",
    "reggae_vinyl_classics.md",
    "latin_vinyl_guide.md",
    "soul_vinyl_classics.md",
    "blues_vinyl_classics.md",
)

PRIORITY_RANK = {"must": 2, "essential": 1, "normal": 0}
PRIORITY_SYMBOL = {"must": "⭐", "essential": "🎵", "normal": "·"}

MATCHES_COLUMNS = [
    "priority", "source_file", "wishlist_artist", "wishlist_album",
    "listing_artist", "listing_title", "score",
    "media_condition", "sleeve_condition", "price", "currency", "ships_from", "url",
    "sales_avg", "sales_median", "sales_high", "sales_low",
]


def parse_seller_arg(arg: str) -> str:
    """Extract a Discogs username from a bare name or a seller-profile URL."""
    arg = (arg or "").strip()
    if not arg:
        raise ValueError("Empty seller argument.")
    if "discogs.com" in arg:
        m = re.search(r"/seller/([^/?#]+)", arg)
        username = (m.group(1).strip() if m else "")
    else:
        username = arg
    if not username:
        raise ValueError(f"Could not extract a seller username from: {arg!r}")
    return username


def discover_wishlist_files(root: Path, override_glob: str | None = None) -> list[Path]:
    """Return the wishlist markdown guides in `root` (de-duplicated, sorted)."""
    found: set[Path] = set()
    if override_glob:
        found.update(root.glob(override_glob))
    else:
        for pattern in WISHLIST_GLOBS:
            found.update(root.glob(pattern))
        for name in WISHLIST_EXPLICIT:
            p = root / name
            if p.exists():
                found.add(p)
    return sorted(found)


def _matches_sort_key(m):
    return (-PRIORITY_RANK.get(m.priority, 0), -m.score,
            (m.price if m.price is not None else float("inf")))


def save_matches_csv(matches, path: Path, sales: dict[int | None, dict]) -> Path:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(MATCHES_COLUMNS)
        for m in matches:
            s = sales.get(m.release_id) or {}
            writer.writerow([
                PRIORITY_SYMBOL.get(m.priority, m.priority),
                m.source_file, m.wishlist_artist, m.wishlist_album,
                m.listing_artist, m.listing_title, m.score,
                m.media_condition, m.sleeve_condition,
                m.price if m.price is not None else "", m.currency, m.ships_from, m.url,
                s.get("avg", ""), s.get("median", ""), s.get("high", ""), s.get("low", ""),
            ])
    return path


def print_summary(username: str, n_listings: int, matches, raw_csv, matches_csv,
                  sales: dict[int | None, dict]):
    counts = {"must": 0, "essential": 0, "normal": 0}
    for m in matches:
        counts[m.priority] = counts.get(m.priority, 0) + 1
    print()
    print(f"Pulled {n_listings} listings from {username}.")
    print(f"{len(matches)} wishlist matches  "
          f"({counts['must']} ⭐ must-own, {counts['essential']} 🎵 essential, {counts['normal']} other)")
    if matches:
        print()
        for m in matches[:15]:
            price = f"${m.price:.2f}" if m.price is not None else "?"
            cond = m.media_condition or "?"
            s = sales.get(m.release_id) or {}
            stats_parts = []
            if s.get("avg") is not None:
                stats_parts.append(f"avg ${s['avg']:.2f}")
            if s.get("median") is not None:
                stats_parts.append(f"med ${s['median']:.2f}")
            if s.get("high") is not None:
                stats_parts.append(f"hi ${s['high']:.2f}")
            if s.get("low") is not None:
                stats_parts.append(f"lo ${s['low']:.2f}")
            stats_str = f"  [{', '.join(stats_parts)}]" if stats_parts else ""
            print(f"  {PRIORITY_SYMBOL.get(m.priority, '·')} {m.listing_artist} — {m.listing_title}"
                  f"   ·  {price} {cond}  ·  {m.score}%{stats_str}")
        if len(matches) > 15:
            print(f"  … and {len(matches) - 15} more — see the CSV.")
    print()
    if raw_csv:
        print(f"Raw inventory : {raw_csv}")
    print(f"Wishlist match: {matches_csv}")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Find which wishlist records a Discogs seller has for sale "
                    "(vinyl only by default).")
    parser.add_argument("seller", help="Discogs seller username or profile URL")
    parser.add_argument("--min-score", type=int, default=80,
                        help="Match threshold 0–100 (default: 80)")
    parser.add_argument("--format", dest="format_filter", default=None,
                        help='Narrow the format, e.g. "LP" or "7\\"" (default: all vinyl)')
    parser.add_argument("--all-formats", action="store_true",
                        help="Don't filter by format — include CDs, cassettes, etc.")
    parser.add_argument("--output", default=None,
                        help="Matches CSV path (default: auto-named)")
    parser.add_argument("--wishlist-glob", default=None,
                        help="Override wishlist file discovery glob")
    parser.add_argument("--no-raw", action="store_true",
                        help="Don't write the raw inventory CSV")
    parser.add_argument("--no-sales", action="store_true",
                        help="Skip fetching sales history (avg/median/high/low) for matches")
    return parser


def resolve_format_filter(args) -> str | None:
    """Vinyl by default; --format narrows it; --all-formats removes it."""
    if args.all_formats:
        return None
    if args.format_filter:
        return args.format_filter
    return "Vinyl"


def main(argv=None):
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        username = parse_seller_arg(args.seller)
    except ValueError as e:
        parser.error(str(e))

    if not 0 <= args.min_score <= 100:
        parser.error("--min-score must be between 0 and 100")
    if args.all_formats and args.format_filter:
        parser.error("--all-formats and --format are mutually exclusive")

    format_filter = resolve_format_filter(args)

    wishlist_files = discover_wishlist_files(PROJECT_ROOT, args.wishlist_glob)
    if not wishlist_files:
        print(f"Error: no wishlist markdown guides found in {PROJECT_ROOT}", file=sys.stderr)
        sys.exit(1)
    items = parse_all(wishlist_files)
    print(f"Wishlist: {len(items)} unique records across {len(wishlist_files)} guide(s).")

    listings = discogs_inventory.fetch_inventory(
        username=username, format_filter=format_filter,
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    raw_csv = None
    if not args.no_raw:
        raw_csv = discogs_inventory.save_to_csv(
            listings=listings, username=username,
            output_path=PROJECT_ROOT / f"{username}_inventory_{timestamp}.csv",
        )

    matches = match_inventory(listings, items, min_score=args.min_score / 100)
    matches.sort(key=_matches_sort_key)

    sales: dict[int | None, dict] = {}
    if not args.no_sales and matches:
        unique_release_ids = sorted({m.release_id for m in matches if m.release_id is not None})
        print(f"\nFetching sales history for {len(unique_release_ids)} release(s)...")
        for rid in unique_release_ids:
            try:
                stats = fetch_sales_history(rid)
                if stats:
                    sales[rid] = stats
            except Exception as e:
                print(f"  history error for release {rid}: {e}")

    matches_csv = save_matches_csv(
        matches,
        Path(args.output) if args.output
        else PROJECT_ROOT / f"{username}_wishlist_matches_{timestamp}.csv",
        sales,
    )

    print_summary(username, len(listings), matches, raw_csv, matches_csv, sales)


if __name__ == "__main__":
    main()
