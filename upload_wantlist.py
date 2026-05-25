"""
upload_wantlist.py — Upload wishlist records to Discogs wantlist.

For each unowned album in the genre guides, finds ALL vinyl pressings in
the Discogs database and adds each one to the authenticated user's wantlist.

Usage:
    python upload_wantlist.py
    python upload_wantlist.py --dry-run
    python upload_wantlist.py --priority must
    python upload_wantlist.py --limit 10 --dry-run
    python upload_wantlist.py --priority essential --dry-run

Credentials: set DISCOGS_TOKEN and DISCOGS_USERNAME in secrets.env.
"""
import argparse
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

from tracker.parse_wishlist import WishlistItem, parse_all
from tracker.wantlist_client import WantlistClient, _throttle

load_dotenv("secrets.env")

PROJECT_ROOT = Path(__file__).resolve().parent

WISHLIST_GLOBS = ("*_vinyl_*.md", "*vinyl_collection*.md", "*vinyl_classics*.md")
WISHLIST_EXPLICIT = (
    "jazz_vinyl_collection.md",
    "reggae_vinyl_classics.md",
    "latin_vinyl_guide.md",
    "soul_vinyl_classics.md",
    "blues_vinyl_classics.md",
)

UPLOADABLE_STATUSES = {"want", "searching", "digital", "unknown"}

BASE = "https://api.discogs.com"


def _get(headers: dict, path: str, params: dict | None = None) -> dict | None:
    """GET with shared throttle and 429 retry."""
    _throttle()
    r = requests.get(f"{BASE}{path}", headers=headers, params=params, timeout=30)
    if r.status_code == 429:
        time.sleep(60)
        return _get(headers, path, params)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def search_master(album: str, artist: str, headers: dict | None = None) -> dict | None:
    """Search for a master release. Returns first result dict or None."""
    if headers is None:
        return None
    data = _get(headers, "/database/search", {
        "type": "master",
        "release_title": album,
        "artist": artist,
        "per_page": 5,
    })
    if not data:
        return None
    results = data.get("results", [])
    return results[0] if results else None


def search_vinyl_releases(album: str, artist: str, headers: dict | None = None) -> list[int]:
    """Fallback: search for vinyl releases directly. Returns list of release_ids."""
    if headers is None:
        return []
    data = _get(headers, "/database/search", {
        "type": "release",
        "release_title": album,
        "artist": artist,
        "format": "Vinyl",
        "per_page": 50,
    })
    if not data:
        return []
    return [r["id"] for r in data.get("results", []) if r.get("id")]


def resolve_vinyl_ids(
    client: WantlistClient,
    album: str,
    artist: str,
    headers: dict | None = None,
) -> list[int]:
    """Return all vinyl release_ids for a given album/artist.

    Prefers master → versions path for complete coverage. Falls back to
    direct release search when no master is found.
    """
    master = search_master(album, artist, headers)
    if master:
        master_id = master.get("master_id") or master.get("id")
        if master_id:
            ids = client.get_vinyl_versions(master_id=master_id)
            if ids:
                return ids
    return search_vinyl_releases(album, artist, headers)


def filter_uploadable(items: list[WishlistItem], priority_filter: str) -> list[WishlistItem]:
    """Remove owned items and apply priority filter."""
    result = [i for i in items if i.status in UPLOADABLE_STATUSES]
    if priority_filter == "must":
        result = [i for i in result if i.priority == "must"]
    elif priority_filter == "essential":
        result = [i for i in result if i.priority in ("must", "essential")]
    return result


def upload_item(
    client: WantlistClient,
    release_ids: list[int],
    existing_ids: set[int],
    dry_run: bool,
) -> dict:
    added = 0
    skipped = 0
    failed = 0
    would_add = 0
    for rid in release_ids:
        if rid in existing_ids:
            skipped += 1
            continue
        if dry_run:
            would_add += 1
        else:
            ok = client.add_to_wantlist(release_id=rid)
            if ok:
                added += 1
                existing_ids.add(rid)
            else:
                failed += 1
    return {"added": added, "skipped": skipped, "failed": failed, "would_add": would_add}


def discover_wishlist_files(root: Path) -> list[Path]:
    found: set[Path] = set()
    for pattern in WISHLIST_GLOBS:
        found.update(root.glob(pattern))
    for name in WISHLIST_EXPLICIT:
        p = root / name
        if p.exists():
            found.add(p)
    return sorted(found)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Upload wishlist records to your Discogs wantlist (vinyl only)."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Preview what would be added without making any changes.",
    )
    parser.add_argument(
        "--priority", choices=["must", "essential", "all"], default="all",
        help="Only upload ⭐ must / 🎵 essential / all (default: all).",
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Stop after processing this many wishlist items (useful for testing).",
    )
    return parser


def main(argv=None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        client = WantlistClient.from_env()
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    headers = {
        "Authorization": f"Discogs token={client._token}",
        "User-Agent": "VinylWishlistUploader/1.0",
    }

    wishlist_files = discover_wishlist_files(PROJECT_ROOT)
    if not wishlist_files:
        print(f"Error: no wishlist markdown guides found in {PROJECT_ROOT}", file=sys.stderr)
        sys.exit(1)

    all_items = parse_all(wishlist_files)
    items = filter_uploadable(all_items, priority_filter=args.priority)

    if args.limit:
        items = items[:args.limit]

    print(f"Wishlist: {len(all_items)} total records, {len(items)} uploadable "
          f"(priority={args.priority}, statuses={sorted(UPLOADABLE_STATUSES)}).")

    if args.dry_run:
        print("DRY RUN — no changes will be made to your Discogs wantlist.\n")
    else:
        print("Fetching your existing Discogs wantlist (to skip duplicates)...")

    existing_ids: set[int] = set()
    if not args.dry_run:
        existing_ids = client.get_wantlist_ids()
        print(f"  {len(existing_ids)} releases already in your wantlist.\n")

    total_added = 0
    total_would_add = 0
    total_skipped = 0
    total_failed = 0
    total_not_found = 0

    for idx, item in enumerate(items, 1):
        print(f"[{idx}/{len(items)}] {item.artist} — {item.album} ...", end=" ", flush=True)

        release_ids = resolve_vinyl_ids(client, item.album, item.artist, headers)

        if not release_ids:
            print("not found on Discogs.")
            total_not_found += 1
            continue

        result = upload_item(client, release_ids, existing_ids, dry_run=args.dry_run)
        total_added += result["added"]
        total_would_add += result["would_add"]
        total_skipped += result["skipped"]
        total_failed += result["failed"]

        if args.dry_run:
            print(f"would add {result['would_add']} vinyl pressings "
                  f"({result['skipped']} already in wantlist).")
        else:
            print(f"added {result['added']} vinyl pressings "
                  f"({result['skipped']} already in wantlist, {result['failed']} failed).")

    print()
    print("=" * 60)
    if args.dry_run:
        print("DRY RUN complete.")
        print(f"  Would add : {total_would_add} vinyl releases across {len(items)} albums")
        print(f"  Skipped   : {total_skipped} (already in wantlist)")
        print(f"  Not found : {total_not_found} albums had no Discogs match")
    else:
        print("Upload complete.")
        print(f"  Added     : {total_added} vinyl releases")
        print(f"  Skipped   : {total_skipped} (already in wantlist)")
        print(f"  Failed    : {total_failed}")
        print(f"  Not found : {total_not_found} albums had no Discogs match")
    print("=" * 60)


if __name__ == "__main__":
    main()
