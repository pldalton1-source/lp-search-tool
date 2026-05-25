"""Thin Discogs API client for search + marketplace stats."""
import os
import time
import requests
from pathlib import Path

RETRY_WAIT = 65  # seconds to back off on a 429
MIN_INTERVAL = 1.5  # ~40 req/min — safely under the 60/min cap

_last_request = 0.0

def _load_token() -> str:
    _secrets = Path(__file__).resolve().parent.parent / "secrets.env"
    if _secrets.exists():
        for line in _secrets.read_text().splitlines():
            if line.startswith("DISCOGS_TOKEN="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("DISCOGS_TOKEN", "")

TOKEN = _load_token()
BASE = "https://api.discogs.com"
HEADERS = {
    "Authorization": f"Discogs token={TOKEN}",
    "User-Agent": "VinylWishlistTracker/0.1",
}


def _throttle() -> None:
    global _last_request
    elapsed = time.time() - _last_request
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    _last_request = time.time()


def _get(path: str, params: dict | None = None) -> dict | None:
    _throttle()
    url = f"{BASE}{path}" if path.startswith("/") else path
    r = requests.get(url, headers=HEADERS, params=params, timeout=30)
    if r.status_code == 429:
        print(f"  429 — waiting {RETRY_WAIT}s before retry...")
        time.sleep(RETRY_WAIT)
        return _get(path, params)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def search_release(album: str, artist: str) -> dict | None:
    """Return the top matching release for (album, artist), or None."""
    data = _get("/database/search", {
        "type": "release",
        "release_title": album,
        "artist": artist,
        "per_page": 5,
    })
    if not data:
        return None
    results = data.get("results", [])
    if not results:
        return None
    # prefer non-promo, non-test-pressing; first result usually fine
    return results[0]


def marketplace_stats(release_id: int, currency: str = "USD") -> dict | None:
    """Return {lowest, median, highest, num_for_sale} or None."""
    data = _get(f"/marketplace/stats/{release_id}", {"curr_abbr": currency})
    if not data:
        return None
    lowest = (data.get("lowest_price") or {}).get("value")
    return {
        "lowest": lowest,
        "median": None,  # filled by /marketplace/price_suggestions if needed
        "highest": None,
        "num_for_sale": data.get("num_for_sale"),
    }


def price_suggestions(release_id: int) -> dict | None:
    """Return condition→price map. Median we use = VG+ suggestion."""
    data = _get(f"/marketplace/price_suggestions/{release_id}")
    if not data:
        return None
    out = {}
    for cond, info in data.items():
        if isinstance(info, dict) and "value" in info:
            out[cond] = info["value"]
    return out


if __name__ == "__main__":
    import sys
    res = search_release(sys.argv[1], sys.argv[2])
    print(res)
    if res:
        rid = res["id"]
        print("stats:", marketplace_stats(rid))
        print("suggestions:", price_suggestions(rid))
