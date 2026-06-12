"""Main refresh loop: fetch Discogs wantlist → upsert releases → scrape → score → store."""
from datetime import datetime, timedelta

from tracker import db, scoring, alerts
from tracker.scraper import fetch_release_listings, fetch_sales_history, SHIPPING_FALLBACK
from tracker.wantlist_client import WantlistClient

SALES_TTL_DAYS = 7

def _refresh_sales_history(rid: int) -> None:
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
                return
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


def scrape_and_store(release_id: int) -> list[int]:
    """Scrape one release, score listings, store. Return list of NEW listing IDs."""
    _refresh_sales_history(release_id)

    with db.conn() as c:
        row = c.execute(
            "SELECT sales_median, sales_avg FROM releases WHERE id = ?", (release_id,)
        ).fetchone()
    release_median = (row["sales_median"] or row["sales_avg"]) if row else None

    try:
        listings = fetch_release_listings(release_id)
    except Exception as e:
        print(f"  scrape error for release {release_id}: {e}")
        return []

    def _total(lst):
        ship = lst.shipping_usd if lst.shipping_usd is not None else SHIPPING_FALLBACK
        return lst.price_usd + ship, lst.shipping_usd is None

    new_listing_ids: list[int] = []
    now = datetime.utcnow().isoformat()
    with db.conn() as c:
        for lst in listings:
            total, was_fallback = _total(lst)
            delta = ((total - release_median) / release_median * 100) if release_median else None
            tag = scoring.deal_tag(delta)

            existed = c.execute(
                "SELECT 1 FROM listings WHERE id = ?", (lst.listing_id,)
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
                lst.listing_id, lst.release_id, lst.price_usd, lst.shipping_usd, total,
                1 if was_fallback else 0,
                lst.media_condition, lst.sleeve_condition, lst.seller, lst.ships_from, lst.url,
                delta, tag, now, now,
            ))
            if not existed:
                new_listing_ids.append(lst.listing_id)
    return new_listing_ids


def run_refresh() -> None:
    print("Fetching wantlist from Discogs...")
    client = WantlistClient.from_env()
    wants = client.get_wantlist_wants()
    print(f"  {len(wants)} items in wantlist")

    now = datetime.utcnow().isoformat()
    with db.conn() as c:
        for w in wants:
            c.execute("""
                INSERT OR IGNORE INTO releases(id, title, artist, year, label, thumb, resolved_at)
                VALUES (?,?,?,?,?,?,?)
            """, (w["release_id"], w["title"], w["artist"], w["year"], w["label"], w["thumb"], now))

    with db.conn() as c:
        release_ids = [row["id"] for row in c.execute("SELECT id FROM releases")]

    print(f"\nScraping marketplace listings ({len(release_ids)} releases)...")
    new_count = 0
    deal_listings: list[tuple[dict, dict]] = []

    for i, rid in enumerate(release_ids, 1):
        with db.conn() as c:
            row = c.execute("SELECT title, artist FROM releases WHERE id = ?", (rid,)).fetchone()
        release_info = {"artist": row["artist"], "title": row["title"]} if row else None
        label = f"{release_info['artist']} — {release_info['title']}" if release_info else str(rid)
        print(f"  [{i}/{len(release_ids)}] {label}")
        new_ids = scrape_and_store(rid)
        new_count += len(new_ids)
        if new_ids:
            with db.conn() as c:
                for lid in new_ids:
                    listing = c.execute(
                        "SELECT * FROM listings WHERE id = ?", (lid,)
                    ).fetchone()
                    if listing and listing["deal_tag"] in ("🔥", "👍"):
                        deal_listings.append((release_info or {"artist": str(rid), "title": ""}, dict(listing)))

    print(f"\n{new_count} new listings; {len(deal_listings)} new deals")
    for info, listing in deal_listings:
        title = f"Deal: {info['artist']} — {info['title']}"
        pct = listing["delta_pct"]
        pct_str = f"{pct:+.0f}%" if pct is not None else "n/a"
        msg = f"{listing['deal_tag']} ${listing['total']:.2f} ({pct_str}) {listing['media_condition']}"
        alerts.notify(title, msg, listing["url"])
        with db.conn() as c:
            c.execute("UPDATE listings SET notified = 1 WHERE id = ?", (listing["id"],))

    db.set_meta("last_refreshed_at", datetime.utcnow().isoformat())


def rescore_all() -> None:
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
