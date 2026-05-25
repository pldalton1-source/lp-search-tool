"""Scrape Discogs marketplace HTML for a release.

Discogs's marketplace pages are server-rendered HTML behind Cloudflare. We use
curl_cffi with a Chrome TLS fingerprint to get past the bot challenge. When a
DISCOGS_COOKIE is configured, we pass it as a logged-in session, which causes
Discogs to render the actual shipping price inline.
"""
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from curl_cffi import requests
from bs4 import BeautifulSoup

SHIPPING_FALLBACK = 7.00
USER_IMPERSONATE = "chrome131"
MIN_INTERVAL = 1.5  # ~40 req/min — safely under the 60/min cap

COOKIE_CACHE_TTL_SECONDS = 12 * 3600  # 12h: keychain prompt at most twice a day
COOKIE_CACHE_PATH = Path(__file__).resolve().parent.parent / "cookies.cache"

_last_request = 0.0


def _read_cookie_cache(max_age: float | None = COOKIE_CACHE_TTL_SECONDS) -> str | None:
    if not COOKIE_CACHE_PATH.exists():
        return None
    if max_age is not None:
        age = time.time() - COOKIE_CACHE_PATH.stat().st_mtime
        if age > max_age:
            return None
    val = COOKIE_CACHE_PATH.read_text().strip()
    return val or None


def _write_cookie_cache(value: str) -> None:
    COOKIE_CACHE_PATH.write_text(value)
    try:
        COOKIE_CACHE_PATH.chmod(0o600)
    except OSError:
        pass


def _load_cookie() -> str | None:
    """Load Discogs cookies.

    Order of preference:
      1. Fresh on-disk cache (no keychain prompt — used by launchd and back-to-back refreshes).
      2. Live Chrome via pycookiecheat (one keychain prompt; result is cached).
      3. secrets.env DISCOGS_COOKIE=...
      4. Stale on-disk cache (better than nothing — Discogs sessions last weeks).
    """
    cached = _read_cookie_cache()
    if cached:
        return cached

    try:
        from pycookiecheat import chrome_cookies
        cookies = chrome_cookies("https://www.discogs.com/")
        if cookies and ("sid" in cookies or "session" in cookies):
            value = "; ".join(f"{k}={v}" for k, v in cookies.items())
            _write_cookie_cache(value)
            return value
    except Exception:
        pass

    env_file = Path(__file__).resolve().parent.parent / "secrets.env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line.startswith("DISCOGS_COOKIE=") and len(line) > len("DISCOGS_COOKIE="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                _write_cookie_cache(value)
                return value

    env_val = os.environ.get("DISCOGS_COOKIE")
    if env_val:
        return env_val

    # Last resort: stale cache
    return _read_cookie_cache(max_age=None)


COOKIE = _load_cookie()


@dataclass
class Listing:
    listing_id: int
    release_id: int
    price_usd: float
    shipping_usd: float | None  # None when not visible (logged-out)
    media_condition: str
    sleeve_condition: str
    seller: str
    seller_rating_pct: float | None
    ships_from: str
    available_in_us: bool
    url: str


def _throttle() -> None:
    global _last_request
    elapsed = time.time() - _last_request
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    _last_request = time.time()


# VG+ or better
ACCEPTABLE_CONDITIONS = {
    "Mint (M)",
    "Near Mint (NM or M-)",
    "Very Good Plus (VG+)",
}


def _parse_price_usd(price_td) -> float | None:
    """Pull the USD price (using converted_price if listing is foreign)."""
    if not price_td:
        return None
    span = price_td.find("span", class_="price")
    if not span:
        return None
    cur = span.get("data-currency")
    val = span.get("data-pricevalue")
    if cur == "USD" and val:
        try:
            return float(val)
        except ValueError:
            return None
    conv = price_td.find("span", class_="converted_price")
    if conv:
        text = conv.get_text(" ", strip=True)
        m = re.search(r"\$([0-9,]+\.[0-9]{2})", text)
        if m:
            return float(m.group(1).replace(",", ""))
    return None


def _parse_shipping_usd(price_td) -> float | None:
    """Logged-in pages render '+$7.50' inside item_shipping span (alongside a 'shipping' button)."""
    if not price_td:
        return None
    ship_span = price_td.find("span", class_="item_shipping")
    if not ship_span:
        return None
    # Extract text excluding the button label so "shipping" doesn't confuse us
    parts = []
    for child in ship_span.children:
        if getattr(child, "name", None) == "button":
            continue
        parts.append(child.get_text() if hasattr(child, "get_text") else str(child))
    text = " ".join(parts)
    m = re.search(r"\$([0-9,]+\.[0-9]{2})", text)
    if m:
        return float(m.group(1).replace(",", ""))
    return None


def parse_listings(html: str, release_id: int) -> list[Listing]:
    soup = BeautifulSoup(html, "lxml")
    rows = soup.select("tr.shortcut_navigable")
    listings: list[Listing] = []
    for tr in rows:
        link = tr.select_one("a.item_description_title")
        if not link:
            continue
        href = link.get("href", "")
        m = re.search(r"/sell/item/(\d+)", href)
        if not m:
            continue
        listing_id = int(m.group(1))

        # Media condition: first item_condition span (text before sleeve)
        cond_p = tr.select_one("p.item_condition")
        media_cond = ""
        sleeve_cond = ""
        if cond_p:
            # Media condition is in the first span outside the tooltip
            spans = cond_p.find_all("span", recursive=True)
            for s in spans:
                txt = s.get_text(" ", strip=True)
                # match exact known condition strings
                for c in (
                    "Mint (M)",
                    "Near Mint (NM or M-)",
                    "Very Good Plus (VG+)",
                    "Very Good (VG)",
                    "Good Plus (G+)",
                    "Good (G)",
                    "Fair (F)",
                    "Poor (P)",
                ):
                    if txt.startswith(c):
                        media_cond = c
                        break
                if media_cond:
                    break
            sleeve_span = cond_p.select_one("span.item_sleeve_condition")
            if sleeve_span:
                sleeve_cond = sleeve_span.get_text(strip=True)

        # Seller
        seller_link = tr.select_one("td.seller_info a[href*='/seller/']")
        seller = seller_link.get_text(strip=True) if seller_link else ""
        rating_pct = None
        rating_strong = tr.select_one("td.seller_info strong")
        if rating_strong:
            mr = re.search(r"([\d.]+)\s*%", rating_strong.get_text())
            if mr:
                rating_pct = float(mr.group(1))

        # Ships from
        ships_from = ""
        for li in tr.select("td.seller_info li"):
            txt = li.get_text(" ", strip=True)
            if "Ships From" in txt:
                ships_from = txt.split("Ships From:", 1)[-1].strip()
                break

        # Availability in US ("Unavailable in United States" appears for some)
        unavailable = "Unavailable in United States" in tr.get_text()

        # Price (use desktop td.item_price)
        price_td = tr.select_one("td.item_price") or tr.select_one("td")
        price_usd = _parse_price_usd(price_td)
        if price_usd is None:
            continue
        shipping_usd = _parse_shipping_usd(price_td)

        listings.append(Listing(
            listing_id=listing_id,
            release_id=release_id,
            price_usd=price_usd,
            shipping_usd=shipping_usd,
            media_condition=media_cond,
            sleeve_condition=sleeve_cond,
            seller=seller,
            seller_rating_pct=rating_pct,
            ships_from=ships_from,
            available_in_us=not unavailable,
            url=f"https://www.discogs.com{href}",
        ))
    return listings


def fetch_release_listings(release_id: int) -> list[Listing]:
    """Scrape all US, VG+ or better listings for a release.

    We pass ships_from on the URL but still re-filter client-side because
    Discogs returns near-matches.
    """
    _throttle()
    url = (
        f"https://www.discogs.com/sell/release/{release_id}"
        f"?ships_from=United+States&currency=USD"
    )
    headers = {"Cookie": COOKIE} if COOKIE else None
    r = requests.get(url, impersonate=USER_IMPERSONATE, headers=headers, timeout=30)
    if r.status_code != 200:
        return []
    listings = parse_listings(r.text, release_id)
    # Filter client-side
    filtered = [
        l for l in listings
        if l.available_in_us
        and l.ships_from.lower().startswith("united states")
        and l.media_condition in ACCEPTABLE_CONDITIONS
    ]
    return filtered


SALES_STAT_LABELS = {"Median", "Average", "High", "Low"}


def fetch_sales_history(release_id: int) -> dict | None:
    """Scrape /sell/history/{id} for the headline sales stats.

    Returns dict with keys: median, avg, low, high, last_sold (or None if page is empty).
    """
    _throttle()
    url = f"https://www.discogs.com/sell/history/{release_id}?currency=USD"
    headers = {"Cookie": COOKIE} if COOKIE else None
    r = requests.get(url, impersonate=USER_IMPERSONATE, headers=headers, timeout=30)
    if r.status_code != 200:
        return None
    soup = BeautifulSoup(r.text, "lxml")
    out = {"median": None, "avg": None, "low": None, "high": None, "last_sold": None}
    for li in soup.select("ul li"):
        txt = li.get_text(" ", strip=True)
        if txt.startswith("Last sold on"):
            out["last_sold"] = txt.replace("Last sold on", "").strip()
            continue
        small = li.find("small")
        if not small:
            continue
        label = small.get_text(strip=True)
        if label not in SALES_STAT_LABELS:
            continue
        m = re.search(r"\$([0-9,]+\.[0-9]{2})", txt)
        if m:
            value = float(m.group(1).replace(",", ""))
            key = {"Median": "median", "Average": "avg", "High": "high", "Low": "low"}[label]
            out[key] = value
    if out["median"] is None and out["avg"] is None:
        return None
    return out


if __name__ == "__main__":
    import sys
    rid = int(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "history":
        print(fetch_sales_history(rid))
    else:
        ls = fetch_release_listings(rid)
        print(f"{len(ls)} listings for release {rid}")
        for l in ls[:5]:
            print(f"  ${l.price_usd:.2f} [{l.media_condition}] {l.seller} ({l.ships_from}) -> {l.url}")
