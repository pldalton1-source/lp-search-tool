"""Generate store_guide.html and publish to iCloud Drive.

Usage:
    python generate_store_guide.py
    python generate_store_guide.py --output /path/to/file.html
"""
import argparse
import json
from datetime import datetime
from pathlib import Path

from tracker.store_parser import StoreItem, find_guide_paths, parse_store_items

PROJECT_ROOT = Path(__file__).resolve().parent
PRICES_PATH = PROJECT_ROOT / "store_prices.json"
TEMPLATE_PATH = PROJECT_ROOT / "tracker" / "templates" / "store_guide.html"
ICLOUD_DIR = Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "Vinyl"
DEFAULT_OUTPUT = ICLOUD_DIR / "store_guide.html"

PRIORITY_LABEL = {"must": "⭐", "essential": "🎵", "normal": "·"}


def build_records(items: list[StoreItem], prices: dict[str, dict]) -> list[dict]:
    records = []
    for item in items:
        price_data = prices.get(str(item.discogs_id)) if item.discogs_id else None
        records.append({
            "artist": item.artist,
            "album": item.album,
            "year": item.year,
            "priority": item.priority,
            "priority_label": PRIORITY_LABEL[item.priority],
            "rarity": item.rarity,
            "genre": item.genre,
            "discogs_id": item.discogs_id,
            "avg": price_data.get("avg") if price_data else None,
            "median": price_data.get("median") if price_data else None,
        })
    rank = {"must": 0, "essential": 1, "normal": 2}
    records.sort(key=lambda r: (rank[r["priority"]], r["artist"].lower(), r["album"].lower()))
    return records


def generate(output_path: Path = DEFAULT_OUTPUT) -> None:
    paths = find_guide_paths(PROJECT_ROOT)
    items = parse_store_items(paths)

    prices: dict[str, dict] = {}
    if PRICES_PATH.exists():
        prices = json.loads(PRICES_PATH.read_text())
    else:
        print("Warning: store_prices.json not found — run refresh_store_prices.py for pricing data")

    records = build_records(items, prices)
    genres = sorted({r["genre"] for r in records})

    template = TEMPLATE_PATH.read_text()
    html = (template
            .replace("__RECORDS_JSON__", json.dumps(records, ensure_ascii=False))
            .replace("__GENRES_JSON__", json.dumps(genres, ensure_ascii=False))
            .replace("__GENERATED_AT__", datetime.now().strftime("%Y-%m-%d %H:%M")))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(f"Written {len(records)} records → {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate vinyl store guide HTML.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help="Output path (default: iCloud Drive/Vinyl/store_guide.html)")
    args = parser.parse_args()
    generate(args.output)
