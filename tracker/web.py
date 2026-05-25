"""Flask UI for the wishlist tracker."""
from datetime import datetime, timedelta
from flask import Flask, request, redirect, url_for, render_template_string

from tracker import db

app = Flask(__name__)

PAGE = """
<!doctype html>
<html><head>
<title>Vinyl Wishlist Tracker</title>
<style>
body { font-family: -apple-system, system-ui, sans-serif; margin: 0; background: #f5f5f3; color: #1a1a1a; }
header { padding: 16px 24px; background: #1a1a1a; color: #fff; display: flex; justify-content: space-between; align-items: center; }
header h1 { margin: 0; font-size: 18px; }
header .meta { font-size: 12px; opacity: 0.7; }
.tabs { padding: 12px 24px; background: #fff; border-bottom: 1px solid #e0e0e0; }
.tabs a { margin-right: 16px; text-decoration: none; color: #555; padding: 6px 10px; border-radius: 4px; }
.tabs a.active { background: #1a1a1a; color: #fff; }
.filters { padding: 8px 24px; background: #fafaf8; border-bottom: 1px solid #e0e0e0; font-size: 13px; }
.filters a { margin-right: 12px; text-decoration: none; color: #666; }
.filters a.active { color: #1a1a1a; font-weight: 600; }

.album { background: #fff; margin: 0; border-bottom: 1px solid #eee; }
.album summary { padding: 12px 18px; cursor: pointer; display: grid; grid-template-columns: 32px 1fr 100px 100px 110px 80px; gap: 12px; align-items: center; font-size: 13px; }
.album summary::-webkit-details-marker { display: none; }
.album summary:hover { background: #fafaf8; }
.album[open] summary { background: #f0f0ec; border-bottom: 1px solid #e0e0e0; }
.album .tag { font-size: 20px; }
.album .album-title { font-weight: 600; }
.album .album-artist { color: #666; font-size: 12px; }
.album .priority-must { color: #d97706; font-weight: 600; }
.album .priority-essential { color: #059669; }
.album .priority-normal { color: #999; }
.album .stat { text-align: right; font-variant-numeric: tabular-nums; }
.album .stat-label { font-size: 10px; color: #888; text-transform: uppercase; letter-spacing: 0.4px; }
.album .delta-good { color: #1a7e3c; font-weight: 600; }
.album .delta-bad { color: #b03a2e; }
.album .count { text-align: center; color: #666; font-size: 12px; }

.listings { padding: 0 18px 14px 64px; background: #fafaf8; }
.listings table { width: 100%; border-collapse: collapse; font-size: 12px; }
.listings th, .listings td { padding: 6px 10px; text-align: left; border-bottom: 1px solid #eee; vertical-align: top; }
.listings th { color: #888; text-transform: uppercase; letter-spacing: 0.4px; font-size: 10px; font-weight: 600; }
.listings tr.dismissed td { opacity: 0.45; }
a.listing { color: #2563eb; text-decoration: none; }
a.listing:hover { text-decoration: underline; }
.fb { font-size: 10px; color: #999; }
form.dismiss { display: inline; }
button.dismiss { background: none; border: 1px solid #ccc; padding: 3px 7px; border-radius: 3px; cursor: pointer; font-size: 10px; color: #666; }
button.dismiss:hover { background: #f0f0ec; }
.empty { padding: 60px; text-align: center; color: #888; }
.no-history { color: #aaa; font-style: italic; font-size: 11px; }
</style>
</head><body>
<header>
  <h1>🎶 Vinyl Wishlist Tracker</h1>
  <div class="meta">{{ total }} listings · {{ groups|length }} albums with hits · {{ deal_count }} deal listings</div>
</header>

<div class="tabs">
  <a href="{{ url_for('index') }}" class="{{ 'active' if not current_source else '' }}">All</a>
  {% for s in sources %}
    <a href="{{ url_for('index', source=s) }}" class="{{ 'active' if current_source == s else '' }}">{{ s }}</a>
  {% endfor %}
</div>

<div class="filters">
  Filter:
  <a href="?{{ qs_with(filter='all') }}" class="{{ 'active' if filt=='all' else '' }}">All</a>
  <a href="?{{ qs_with(filter='deals') }}" class="{{ 'active' if filt=='deals' else '' }}">Deals only (🔥/👍)</a>
  &nbsp;|&nbsp; Sort:
  <a href="?{{ qs_with(sort='delta') }}" class="{{ 'active' if sort=='delta' else '' }}">Best deal</a>
  <a href="?{{ qs_with(sort='price') }}" class="{{ 'active' if sort=='price' else '' }}">Lowest price</a>
  <a href="?{{ qs_with(sort='priority') }}" class="{{ 'active' if sort=='priority' else '' }}">Priority</a>
</div>

{% if groups %}
{% for g in groups %}
<details class="album" {% if loop.index <= 5 %}open{% endif %}>
  <summary>
    <span class="tag">{{ g.best_tag }}</span>
    <div>
      <div class="album-title">{{ g.album }}</div>
      <div class="album-artist">{{ g.artist }} · <span class="priority-{{ g.priority }}">{{ g.priority }}</span> · <span class="fb">{{ g.source_file.replace('_vinyl', '').replace('.md', '') }}</span></div>
    </div>
    <div class="stat">
      <div>${{ "%.2f"|format(g.best_total) }}</div>
      <div class="stat-label">best total</div>
    </div>
    <div class="stat">
      <div>{% if g.best_median %}${{ "%.2f"|format(g.best_median) }}{% else %}<span class="no-history">no history</span>{% endif %}</div>
      <div class="stat-label">median</div>
    </div>
    <div class="stat {% if g.best_delta is not none and g.best_delta < 0 %}delta-good{% elif g.best_delta is not none %}delta-bad{% endif %}">
      <div>{% if g.best_delta is not none %}{{ "%+.0f"|format(g.best_delta) }}%{% else %}—{% endif %}</div>
      <div class="stat-label">vs median</div>
    </div>
    <div class="count">{{ g.count }} listing{{ 's' if g.count != 1 else '' }}</div>
  </summary>
  <div class="listings">
    <table>
      <thead><tr><th></th><th>Pressing</th><th>Cond</th><th>Total</th><th>Median</th><th>Δ</th><th>Seller</th><th></th></tr></thead>
      <tbody>
      {% for r in g.listings %}
      <tr class="{{ 'dismissed' if r.dismissed else '' }}">
        <td>{{ r.deal_tag }}</td>
        <td>
          <a class="listing" href="{{ r.url }}" target="_blank">{{ r.release_title or 'view listing' }}</a>
          <div class="fb">release {{ r.release_id }}</div>
        </td>
        <td>{{ r.media_condition }}<div class="fb">slv: {{ r.sleeve_condition or '—' }}</div></td>
        <td>${{ "%.2f"|format(r.total) }}<div class="fb">${{ "%.2f"|format(r.price) }} + ${{ "%.2f"|format(r.shipping) if r.shipping is not none else "7.00 (est)" }}</div></td>
        <td>{% if r.median %}${{ "%.2f"|format(r.median) }}{% else %}—{% endif %}</td>
        <td class="{{ 'delta-good' if r.delta_pct is not none and r.delta_pct < 0 else 'delta-bad' if r.delta_pct is not none else '' }}">{% if r.delta_pct is not none %}{{ "%+.0f"|format(r.delta_pct) }}%{% else %}—{% endif %}</td>
        <td>{{ r.seller }}<div class="fb">{{ r.ships_from }}</div></td>
        <td>
          <form class="dismiss" method="post" action="{{ url_for('dismiss', listing_id=r.id) }}">
            <button class="dismiss" type="submit">{{ 'Undismiss' if r.dismissed else 'Dismiss' }}</button>
          </form>
        </td>
      </tr>
      {% endfor %}
      </tbody>
    </table>
  </div>
</details>
{% endfor %}
<div style="padding: 14px 24px; font-size: 11px; color: #888;">
  Median pulled from each release's Discogs sales history. "(est)" = shipping not disclosed; $7 fallback used.
</div>
{% else %}
<div class="empty">No listings match. Run <code>python tracker.py refresh</code> to fetch.</div>
{% endif %}

</body></html>
"""


@app.route("/")
def index():
    src = request.args.get("source")
    filt = request.args.get("filter", "all")
    sort = request.args.get("sort", "delta")

    rank = {"🔥": 0, "👍": 1, "➖": 2, "⚠️": 3, "?": 4}
    pri_rank = {"must": 0, "essential": 1, "normal": 2}

    sql = """
        SELECT l.*, r.title AS release_title,
               COALESCE(r.sales_median, r.sales_avg) AS median,
               w.id AS wi_id, w.album, w.artist, w.priority, w.source_file
        FROM listings l
        JOIN releases r ON r.id = l.release_id
        JOIN wishlist_items w ON w.id = r.wishlist_item_id
    """
    where = []
    params = []
    if src:
        where.append("w.source_file = ?")
        params.append(src)
    if filt == "deals":
        where.append("l.deal_tag IN ('🔥','👍')")
    if where:
        sql += " WHERE " + " AND ".join(where)

    with db.conn() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
        sources = [r[0] for r in c.execute(
            "SELECT DISTINCT source_file FROM wishlist_items ORDER BY source_file"
        )]
        total = c.execute("SELECT COUNT(*) FROM listings WHERE dismissed=0").fetchone()[0]
        deal_count = c.execute(
            "SELECT COUNT(*) FROM listings WHERE dismissed=0 AND deal_tag IN ('🔥','👍')"
        ).fetchone()[0]

    # Group by wishlist item
    groups: dict[int, dict] = {}
    for r in rows:
        wi = r["wi_id"]
        if wi not in groups:
            groups[wi] = {
                "wi_id": wi, "album": r["album"], "artist": r["artist"],
                "priority": r["priority"], "source_file": r["source_file"],
                "listings": [],
            }
        groups[wi]["listings"].append(r)

    # Sort listings inside each group by best deal first, take top 5 visible
    out = []
    for g in groups.values():
        listings = sorted(
            g["listings"],
            key=lambda x: (x["dismissed"], rank.get(x["deal_tag"], 5),
                           x["delta_pct"] if x["delta_pct"] is not None else 999),
        )
        active = [l for l in listings if not l["dismissed"]]
        best = active[0] if active else listings[0]
        g["listings"] = listings[:5]
        g["count"] = len(active)
        g["best_tag"] = best["deal_tag"]
        g["best_total"] = best["total"]
        g["best_median"] = best["median"]
        g["best_delta"] = best["delta_pct"]
        out.append(g)

    if sort == "price":
        out.sort(key=lambda g: g["best_total"])
    elif sort == "priority":
        out.sort(key=lambda g: (pri_rank.get(g["priority"], 99), g["best_delta"] if g["best_delta"] is not None else 999))
    else:  # delta
        out.sort(key=lambda g: (rank.get(g["best_tag"], 5),
                                g["best_delta"] if g["best_delta"] is not None else 999))

    def qs_with(**kwargs):
        p = {"source": src, "filter": filt, "sort": sort}
        p.update(kwargs)
        return "&".join(f"{k}={v}" for k, v in p.items() if v)

    return render_template_string(
        PAGE,
        groups=out,
        sources=sources,
        current_source=src,
        filt=filt,
        sort=sort,
        total=total,
        deal_count=deal_count,
        qs_with=qs_with,
    )


@app.route("/dismiss/<int:listing_id>", methods=["POST"])
def dismiss(listing_id):
    with db.conn() as c:
        cur = c.execute("SELECT dismissed FROM listings WHERE id = ?", (listing_id,)).fetchone()
        new_val = 0 if cur and cur["dismissed"] else 1
        c.execute("UPDATE listings SET dismissed = ? WHERE id = ?", (new_val, listing_id))
    return redirect(request.referrer or url_for("index"))


def serve(host="127.0.0.1", port=5000):
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    serve()
