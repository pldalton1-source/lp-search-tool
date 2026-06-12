"""Discogs wantlist API client.

Credentials loaded from environment:
  DISCOGS_TOKEN    — personal access token
  DISCOGS_USERNAME — your Discogs username

Usage:
    from tracker.wantlist_client import WantlistClient
    client = WantlistClient.from_env()
    ids = client.get_wantlist_ids()
    client.add_to_wantlist(release_id=249504)
"""
import os
import time
import requests
from dotenv import load_dotenv

load_dotenv("secrets.env")

BASE = "https://api.discogs.com"
PER_PAGE = 100
# Shared clock: all callers (WantlistClient + upload_wantlist._get) use this
# so the combined rate never exceeds the 60 req/min cap.
MIN_INTERVAL = 1.1  # ~54 req/min with headroom

_last_request = 0.0


def _throttle() -> None:
    """Global rate-limiter shared by WantlistClient and upload_wantlist._get."""
    global _last_request
    elapsed = time.time() - _last_request
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    _last_request = time.time()


def _get_with_retry(url: str, headers: dict, params: dict | None = None) -> requests.Response:
    """GET with automatic back-off retry for 429 and transient 5xx errors."""
    while True:
        _throttle()
        r = requests.get(url, headers=headers, params=params, timeout=30)
        if r.status_code == 429:
            time.sleep(60)
            continue
        if r.status_code in (500, 502, 503, 504):
            time.sleep(15)
            continue
        return r


class WantlistClient:
    def __init__(self, token: str, username: str) -> None:
        self._token = token
        self._username = username
        self._headers = {
            "Authorization": f"Discogs token={token}",
            "User-Agent": "VinylWishlistUploader/1.0",
        }

    @classmethod
    def from_env(cls) -> "WantlistClient":
        token = os.environ.get("DISCOGS_TOKEN", "")
        username = os.environ.get("DISCOGS_USERNAME", "")
        if not token:
            raise RuntimeError("DISCOGS_TOKEN not set in environment / secrets.env")
        if not username:
            raise RuntimeError("DISCOGS_USERNAME not set in environment / secrets.env")
        return cls(token=token, username=username)

    def get_wantlist_ids(self) -> set[int]:
        """Return the set of release_ids currently in the wantlist."""
        ids: set[int] = set()
        page = 1
        while True:
            r = _get_with_retry(
                f"{BASE}/users/{self._username}/wants",
                self._headers,
                params={"per_page": PER_PAGE, "page": page},
            )
            if r.status_code == 404:
                break
            r.raise_for_status()
            data = r.json()
            for want in data.get("wants", []):
                release_id = (want.get("basic_information") or {}).get("id")
                if release_id:
                    ids.add(release_id)
            pagination = data.get("pagination", {})
            if page >= pagination.get("pages", 1):
                break
            page += 1
        return ids

    def get_wantlist_wants(self) -> list[dict]:
        """Return structured want dicts for all wantlist items.

        Each dict: {release_id, title, artist, year, label, thumb}.
        Suitable for direct INSERT OR IGNORE into the releases table.
        """
        wants: list[dict] = []
        page = 1
        while True:
            r = _get_with_retry(
                f"{BASE}/users/{self._username}/wants",
                self._headers,
                params={"per_page": PER_PAGE, "page": page},
            )
            if r.status_code == 404:
                break
            r.raise_for_status()
            data = r.json()
            for want in data.get("wants", []):
                info = want.get("basic_information") or {}
                release_id = info.get("id")
                if not release_id:
                    continue
                artists = info.get("artists") or []
                labels = info.get("labels") or []
                wants.append({
                    "release_id": release_id,
                    "title": info.get("title") or None,
                    "artist": artists[0]["name"] if artists else None,
                    "year": info.get("year") or None,
                    "label": labels[0]["name"] if labels else None,
                    "thumb": info.get("thumb") or None,
                })
            pagination = data.get("pagination", {})
            if page >= pagination.get("pages", 1):
                break
            page += 1
        return wants

    def add_to_wantlist(self, release_id: int, notes: str = "") -> bool:
        """Add a release to the wantlist. Returns True on success."""
        _throttle()
        try:
            r = requests.put(
                f"{BASE}/users/{self._username}/wants/{release_id}",
                headers=self._headers,
                json={"notes": notes},
                timeout=30,
            )
            if r.status_code == 429:
                time.sleep(60)
                return self.add_to_wantlist(release_id, notes)
            if r.status_code in (500, 502, 503, 504):
                time.sleep(15)
                return self.add_to_wantlist(release_id, notes)
            r.raise_for_status()
            return True
        except Exception:
            return False

    def get_vinyl_versions(self, master_id: int) -> list[int]:
        """Return all vinyl release_ids for a master (paginated)."""
        ids: list[int] = []
        page = 1
        while True:
            r = _get_with_retry(
                f"{BASE}/masters/{master_id}/versions",
                self._headers,
                params={"format": "Vinyl", "per_page": PER_PAGE, "page": page},
            )
            if r.status_code == 404:
                break
            r.raise_for_status()
            data = r.json()
            for v in data.get("versions", []):
                if v.get("id"):
                    ids.append(v["id"])
            pagination = data.get("pagination", {})
            if page >= pagination.get("pages", 1):
                break
            page += 1
        return ids


def get_wantlist_ids(client: WantlistClient) -> set[int]:
    """Module-level convenience wrapper."""
    return client.get_wantlist_ids()
