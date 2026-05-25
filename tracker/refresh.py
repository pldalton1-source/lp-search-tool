"""Main refresh loop: parse wishlist → resolve releases → scrape → score → store."""
from datetime import datetime
from pathlib import Path

from datetime import timedelta

from tracker import db, scoring, alerts
from tracker.parse_wishlist import parse_all
from tracker.discogs_client import _get
from tracker.scraper import fetch_release_listings, fetch_sales_history, SHIPPING_FALLBACK

SALES_TTL_DAYS = 7

ROOT = Path(__file__).resolve().parent.parent
WISHLISTS = sorted(ROOT.glob("*_vinyl_*.md"))
RELEASES_PER_ITEM = 3  # how many top search hits to scrape per wishlist entry


def upsert_wishlist(items):
    with db.conn() as c:
        for it in items:
            c.execute(
                "INSERT OR IGNORE INTO wishlist_items(source_file, album, artist, priority) VALUES (?,?,?,?)",
                (it.source_file, it.album, it.artist, it.priority),
            )


def get_wishlist_items():
    with db.conn() as c:
        return list(c.execute("SELECT * FROM wishlist_items"))


def resolve_releases(wi_id: int, album: str, artist: str, limit: int):
    """Search Discogs DB for vinyl releases and store top N for this wishlist item."""
    data = _get("/database/search", {
        "type": "release",
        "release_title": album,
        "artist": artist,
        "format": "Vinyl",
        "per_page": limit,
    })
    if not data:
        return []
    out = []
    with db.conn() as c:
        for r in data.get("results", [])[:limit]:
            rid = r["id"]
            c.execute("""
                INSERT OR IGNORE INTO releases(id, wishlist_item_id, title, artist, year, label, thumb, resolved_at)
                VALUES (?,?,?,?,?,?,?,?)
            """, (
                rid, wi_id, r.get("title"), artist,
                int(r["year"]) if r.get("year") and str(r["year"]).isdigit() else None,
                ", ".join(r.get("label", [])) if isinstance(r.get("label"), list) else r.get("label"),
                r.get("thumb"),
                datetime.utcnow().isoformat(),
            ))
            out.append(rid)
    return out


def get_releases_for_item(wi_id: int) -> list[int]:
    with db.conn() as c:
        return [row["id"] for row in c.execute(
            "SELECT id FROM releases WHERE wishlist_item_id = ?", (wi_id,)
        )]


def _refresh_sales_history(rid: int):
    """Fetch sales history if not cached or stale, persist on releases row."""
    with db.conn() as c:
        row = c.execute(
            "SELECT sales_median, sales_fetched_at FROM releases WHERE id = ?", (rid,)
        ).fetchone()
    fetched = row["sales_fetched_at"] if row else None
    if fetched:
        try:
            age = datetime.utcnow() - datetime.fromisoformat(fetched)
            if age < timedelta(days=SALES_TTL_DAYS) and row["sales_median"] is not None:
                return  # still fresh
        except Exception:
            pass
    try:
        stats = fetch_sales_history(rid)
    except Exception as e:
        print(f"  history error for release {rid}: {e}")
        return
    now = datetime.utcnow().isoformat()
    with db.conn() as c:
        if stats:
            c.execute("""
                UPDATE releases SET
                    sales_median = ?, sales_avg = ?, sales_low = ?, sales_high = ?,
                    sales_last_sold = ?, sales_fetched_at = ?
                WHERE id = ?
            """, (stats["median"], stats["avg"], stats["low"], stats["high"],
                  stats["last_sold"], now, rid))
        else:
            c.execute("UPDATE releases SET sales_fetched_at = ? WHERE id = ?", (now, rid))


def scrape_and_store(wi_id: int, release_ids: list[int]) -> list[int]:
    """Scrape all release IDs for one wishlist item, score, store. Return list of NEW listing IDs."""
    # Refresh per-release sales history first
    for rid in release_ids:
        _refresh_sales_history(rid)

    # Pull each release's sales median (fallback to avg if median missing)
    with db.conn() as c:
        release_median: dict[int, float | None] = {}
        for rid in release_ids:
            row = c.execute(
                "SELECT sales_median, sales_avg FROM releases WHERE id = ?", (rid,)
            ).fetchone()
            if row:
                release_median[rid] = row["sales_median"] or row["sales_avg"]
            else:
                release_median[rid] = None

    all_listings = []
    for rid in release_ids:
        try:
            ls = fetch_release_listings(rid)
        except Exception as e:
            print(f"  scrape error for release {rid}: {e}")
            continue
        all_listings.extend(ls)

    def _total(l):
        ship = l.shipping_usd if l.shipping_usd is not None else SHIPPING_FALLBACK
        return l.price_usd + ship, l.shipping_usd is None

    new_listing_ids = []
    now = datetime.utcnow().isoformat()
    with db.conn() as c:
        for l in all_listings:
            total, was_fallback = _total(l)
            med = release_median.get(l.release_id)
            delta = ((total - med) / med * 100) if med else None
            tag = scoring.deal_tag(delta)

            existed = c.execute(
                "SELECT 1 FROM listings WHERE id = ?", (l.listing_id,)
            ).fetchone() is not None

            c.execute("""
                INSERT INTO listings(
                    id, release_id, price, shipping, total, shipping_was_fallback,
                    currency, media_condition, sleeve_condition, seller, ships_from, url,
                    delta_pct, deal_tag, first_seen, last_seen, dismissed, notified
                ) VALUES (?,?,?,?,?,?, 'USD',?,?,?,?,?,?,?,?,?,0,0)
                ON CONFLICT(id) DO UPDATE SET
                    price=excluded.price,
                    shipping=excluded.shipping,
                    total=excluded.total,
                    shipping_was_fallback=excluded.shipping_was_fallback,
                    delta_pct=excluded.delta_pct,
                    deal_tag=excluded.deal_tag,
                    last_seen=excluded.last_seen
            """, (
                l.listing_id, l.release_id, l.price_usd, l.shipping_usd, total,
                1 if was_fallback else 0,
                l.media_condition, l.sleeve_condition, l.seller, l.ships_from, l.url,
                delta, tag, now, now,
            ))
            if not existed:
                new_listing_ids.append(l.listing_id)
    return new_listing_ids


def run_refresh(only_new_releases: bool = False):
    print("Parsing wishlists...")
    items = parse_all(WISHLISTS)
    print(f"  {len(items)} unique wishlist entries")
    upsert_wishlist(items)

    rows = get_wishlist_items()
    print(f"\nResolving releases (up to {RELEASES_PER_ITEM} per item)...")
    for i, row in enumerate(rows, 1):
        existing = get_releases_for_item(row["id"])
        if existing:
            continue
        print(f"  [{i}/{len(rows)}] {row['artist']} — {row['album']}")
        try:
            resolve_releases(row["id"], row["album"], row["artist"], RELEASES_PER_ITEM)
        except Exception as e:
            print(f"    error: {e}")

    print("\nScraping marketplace listings...")
    new_count = 0
    deal_listings = []
    for i, row in enumerate(rows, 1):
        rids = get_releases_for_item(row["id"])
        if not rids:
            continue
        print(f"  [{i}/{len(rows)}] {row['artist']} — {row['album']} ({len(rids)} releases)")
        new_ids = scrape_and_store(row["id"], rids)
        new_count += len(new_ids)
        if new_ids:
            with db.conn() as c:
                for lid in new_ids:
                    r = c.execute(
                        "SELECT * FROM listings WHERE id = ?", (lid,)
                    ).fetchone()
                    if r and r["deal_tag"] in ("🔥", "👍"):
                        deal_listings.append((row, r))

    print(f"\n{new_count} new listings; {len(deal_listings)} new deals")
    for row, r in deal_listings:
        title = f"Deal: {row['artist']} — {row['album']}"
        msg = f"{r['deal_tag']} ${r['total']:.2f} ({r['delta_pct']:+.0f}%) {r['media_condition']}"
        alerts.notify(title, msg, r["url"])
        with db.conn() as c:
            c.execute("UPDATE listings SET notified = 1 WHERE id = ?", (r["id"],))


def rescore_all():
    """Fetch sales history for any release missing it, then re-tag all listings."""
    with db.conn() as c:
        rids = [row["id"] for row in c.execute(
            "SELECT id FROM releases WHERE sales_fetched_at IS NULL"
        )]
    print(f"Fetching sales history for {len(rids)} releases...")
    for i, rid in enumerate(rids, 1):
        if i % 25 == 0:
            print(f"  {i}/{len(rids)}")
        _refresh_sales_history(rid)

    print("Rescoring listings against per-release median...")
    with db.conn() as c:
        all_listings = list(c.execute("""
            SELECT l.id, l.release_id, l.total,
                   COALESCE(r.sales_median, r.sales_avg) AS med
            FROM listings l JOIN releases r ON r.id = l.release_id
        """))
        updated = 0
        for row in all_listings:
            med = row["med"]
            delta = ((row["total"] - med) / med * 100) if med else None
            tag = scoring.deal_tag(delta)
            c.execute(
                "UPDATE listings SET delta_pct = ?, deal_tag = ? WHERE id = ?",
                (delta, tag, row["id"]),
            )
            updated += 1
    print(f"Rescored {updated} listings.")


if __name__ == "__main__":
    db.init_db()
    run_refresh()
