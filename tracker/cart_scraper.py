"""Scrape the Discogs cart page into a list of Package objects."""
import re
import time
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests

from tracker.cart_analysis import CartItem, Package
from tracker.scraper import USER_IMPERSONATE, _load_cookie, MIN_INTERVAL

CART_URL = "https://www.discogs.com/sell/cart"

_last_request = 0.0


def _throttle() -> None:
    global _last_request
    elapsed = time.time() - _last_request
    if elapsed < MIN_INTERVAL:
        time.sleep(MIN_INTERVAL - elapsed)
    _last_request = time.time()


def fetch_cart_html(cookie: str | None = None) -> str:
    """Fetch the Discogs cart page HTML, authenticated via cookie."""
    _throttle()
    if cookie is None:
        cookie = _load_cookie()
    headers = {"Cookie": cookie} if cookie else {}
    r = cffi_requests.get(
        CART_URL,
        impersonate=USER_IMPERSONATE,
        headers=headers,
        timeout=30,
    )
    r.raise_for_status()
    return r.text


def _parse_price(text: str) -> float | None:
    """Extract USD dollar amount from strings like '$28.34USD' or '$1,200.00USD'."""
    m = re.search(r"\$([0-9,]+\.[0-9]{2})", text)
    return float(m.group(1).replace(",", "")) if m else None


def _parse_listing_id(href: str) -> int | None:
    """Extract listing ID from a /sell/item/<id> href."""
    m = re.search(r"/sell/item/(\d+)", href)
    return int(m.group(1)) if m else None


def _parse_item_row(row) -> CartItem | None:
    """Parse a single tr.order_row into a CartItem, or return None if required fields are missing."""
    release_id_str = row.get("data-release-id")
    if not release_id_str:
        return None
    try:
        release_id = int(release_id_str)
    except ValueError:
        return None

    item_link = row.select_one("a.item_link")
    if not item_link:
        return None

    href = item_link.get("href", "")
    listing_id = _parse_listing_id(href)
    if listing_id is None:
        return None

    raw_text = item_link.get_text(strip=True)
    parts = raw_text.split(" - ", 1)
    if len(parts) != 2:
        return None
    artist = parts[0].strip()
    title = parts[1].strip()

    price_td = row.select_one("td.price")
    if not price_td:
        return None
    price = _parse_price(price_td.get_text(strip=True))
    if price is None:
        return None

    return CartItem(
        title=title,
        artist=artist,
        price=price,
        listing_id=listing_id,
        release_id=release_id,
        sales_avg=None,
        sales_median=None,
        sales_high=None,
        sales_low=None,
        vs_median=None,
        vs_avg=None,
    )


def parse_cart(html: str) -> list[Package]:
    """Parse Discogs cart HTML into a list of Package objects.

    Each div.order_container groups one seller's items plus their shipping summary.
    """
    soup = BeautifulSoup(html, "lxml")
    packages: list[Package] = []

    for container in soup.select("div.order_container"):
        username_span = container.select_one("span.linked_username")
        if not username_span:
            continue
        seller = username_span.get_text(strip=True)

        items: list[CartItem] = []
        for row in container.select("tr.order_row"):
            item = _parse_item_row(row)
            if item is not None:
                items.append(item)

        shipping_td = container.select_one("td.order_shipping_amount")
        shipping: float | None = None
        if shipping_td:
            shipping_text = shipping_td.get_text(strip=True)
            if shipping_text:
                shipping = _parse_price(shipping_text)

        packages.append(Package(seller=seller, items=items, shipping=shipping))

    return packages
