"""Flask UI for the wishlist tracker."""
import json
import logging
import sys as _sys
import tempfile
from collections.abc import Generator
from datetime import datetime, timedelta
from pathlib import Path as _Path

from flask import Flask, request, redirect, url_for, render_template_string, Response, stream_with_context, send_file, jsonify

from tracker import db
from tracker.bundle import fetch_bundles
from tracker.tools_runner import run_script as _run_script
from tracker.cart_scraper import fetch_cart_html, parse_cart as _parse_cart

_PYTHON = _sys.executable
_PROJECT_ROOT = _Path(__file__).resolve().parent.parent
_log = logging.getLogger(__name__)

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
.nav-bar { padding: 8px 20px; background: #fff; border-bottom: 1px solid #e0e0e0; display: flex; align-items: center; gap: 10px; }
.genre-dropdown { position: relative; }
.genre-dropdown summary { list-style: none; background: #1a1a1a; color: #fff; border: none; border-radius: 6px; padding: 7px 14px; font-size: 13px; font-weight: 600; cursor: pointer; display: flex; align-items: center; gap: 6px; user-select: none; }
.genre-dropdown summary::-webkit-details-marker { display: none; }
.genre-dropdown summary .chevron { font-size: 10px; opacity: 0.6; }
.genre-menu { position: absolute; top: calc(100% + 6px); left: 0; background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; box-shadow: 0 4px 16px rgba(0,0,0,0.12); min-width: 210px; z-index: 100; overflow: hidden; }
.genre-menu a { display: block; padding: 9px 14px; font-size: 13px; color: #333; text-decoration: none; border-bottom: 1px solid #f0f0ee; }
.genre-menu a:last-child { border-bottom: none; }
.genre-menu a:hover { background: #fafaf8; }
.genre-menu a.genre-active { font-weight: 600; color: #1a1a1a; }
.genre-menu hr { margin: 4px 0; border: none; border-top: 1px solid #e8e8e6; }
.nav-actions { margin-left: auto; display: flex; align-items: center; gap: 6px; }
.nav-tools { background: #fff; border: 1px solid #d0d0d0; color: #555; border-radius: 5px; padding: 5px 12px; font-size: 12px; text-decoration: none; }
.nav-tools:hover { background: #f0f0ec; }
.nav-refresh { background: #fff; border: 1px solid #d0d0d0; color: #555; border-radius: 5px; padding: 5px 11px; font-size: 12px; cursor: pointer; }
.nav-refresh:hover { background: #f0f0ec; }
.nav-refresh:disabled { opacity: 0.5; cursor: default; }
.filters { padding: 8px 24px; background: #fafaf8; border-bottom: 1px solid #e0e0e0; font-size: 13px; display: flex; align-items: center; flex-wrap: wrap; gap: 4px; }
.filters .filter-label { color: #aaa; margin-right: 2px; }
.filters a { margin-right: 8px; text-decoration: none; color: #666; }
.filter-active { color: #1a1a1a !important; font-weight: 600; border-bottom: 2px solid #1a1a1a; padding-bottom: 1px; }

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
#refresh-drawer { display: none; border-top: 3px solid #d97706; background: #1a1a1a; font-size: 12px; }
#refresh-drawer-header { display: flex; align-items: center; gap: 10px; padding: 10px 20px; border-bottom: 1px solid #333; }
#refresh-status { color: #fff; font-size: 13px; font-weight: 600; flex: 1; }
#refresh-eta { color: #aaa; font-size: 11px; }
#refresh-summary { color: #9effa0; font-size: 12px; }
#refresh-toggle { color: #888; font-size: 11px; cursor: pointer; background: none; border: none; padding: 0; }
#refresh-toggle:hover { color: #ccc; }
#refresh-progress-wrap { padding: 6px 20px; }
#refresh-progress { width: 100%; height: 4px; background: #333; border-radius: 2px; overflow: hidden; }
#refresh-progress-bar { height: 100%; width: 0%; background: #d97706; border-radius: 2px; transition: width 0.3s ease; }
#refresh-log-wrap { padding: 8px 20px 12px; }
#refresh-drawer pre { margin: 0; color: #9effa0; font-family: monospace; max-height: 140px; overflow-y: auto; white-space: pre-wrap; font-size: 11px; }
#last-updated-note { font-size: 11px; color: #888; margin-top: 3px; text-align: right; }
@keyframes spin { to { transform: rotate(360deg); } }
.refresh-spinning { display: inline-block; animation: spin 1s linear infinite; }
</style>
</head><body>
<header>
  <h1>🎶 Vinyl Wishlist Tracker</h1>
  <div class="meta">{{ total }} listings · {{ groups|length }} albums with hits · {{ deal_count }} deal listings</div>
</header>

<div class="nav-bar">
  <div class="nav-actions">
    <a href="{{ url_for('tools_index') }}" class="nav-tools">⚙ Tools</a>
    <div>
      <button class="nav-refresh" id="refresh-btn" onclick="doTrackerRefresh()">↻ Refresh</button>
      <div id="last-updated-note"></div>
    </div>
  </div>
</div>

<div class="filters">
  <span class="filter-label">Filter:</span>
  <a href="?{{ qs_with(filter='all') }}" class="{{ 'filter-active' if filt=='all' else '' }}">All</a>
  <a href="?{{ qs_with(filter='deals') }}" class="{{ 'filter-active' if filt=='deals' else '' }}">Deals only (🔥/👍)</a>
  &nbsp;|&nbsp;
  <span class="filter-label">Sort:</span>
  <a href="?{{ qs_with(sort='delta') }}" class="{{ 'filter-active' if sort=='delta' else '' }}">Best deal</a>
  <a href="?{{ qs_with(sort='price') }}" class="{{ 'filter-active' if sort=='price' else '' }}">Lowest price</a>
</div>
<div id="refresh-drawer">
  <div id="refresh-drawer-header">
    <span id="refresh-status">Refreshing…</span>
    <span id="refresh-eta"></span>
    <span id="refresh-summary"></span>
    <button id="refresh-toggle" onclick="document.getElementById('refresh-log-wrap').style.display = document.getElementById('refresh-log-wrap').style.display === 'none' ? 'block' : 'none'">hide log</button>
  </div>
  <div id="refresh-progress-wrap">
    <div id="refresh-progress"><div id="refresh-progress-bar"></div></div>
  </div>
  <div id="refresh-log-wrap">
    <pre id="refresh-log"></pre>
  </div>
</div>

{% if groups %}
{% for g in groups %}
<details class="album" {% if loop.index <= 5 %}open{% endif %}>
  <summary>
    <span class="tag">{{ g.best_tag }}</span>
    <div>
      <div class="album-title">{{ g.album }}</div>
      <div class="album-artist">{{ g.artist }}</div>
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

<script>
function _fmtLastUpdated(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso + 'Z');
    return 'Updated ' + d.toLocaleString([], {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'});
  } catch(e) { return ''; }
}

function _fmtEta(secsRemaining) {
  if (secsRemaining <= 0) return '';
  const m = Math.floor(secsRemaining / 60);
  const s = Math.round(secsRemaining % 60);
  return m > 0 ? m + 'm ' + s + 's left' : s + 's left';
}

(function loadLastUpdated() {
  fetch('/tracker/refresh/last-updated')
    .then(function(r) { return r.json(); })
    .then(function(d) {
      const note = document.getElementById('last-updated-note');
      if (note) note.textContent = _fmtLastUpdated(d.last_refreshed_at);
    })
    .catch(function() {});
})();

function doTrackerRefresh() {
  const btn = document.getElementById('refresh-btn');
  const drawer = document.getElementById('refresh-drawer');
  const log = document.getElementById('refresh-log');
  const status = document.getElementById('refresh-status');
  const eta = document.getElementById('refresh-eta');
  const summary = document.getElementById('refresh-summary');
  const bar = document.getElementById('refresh-progress-bar');
  btn.disabled = true;
  btn.innerHTML = '<span class="refresh-spinning">↻</span> Refreshing…';
  drawer.style.display = 'block';
  log.textContent = '';
  status.textContent = '⏳ Running refresh…';
  eta.textContent = '';
  summary.textContent = '';
  bar.style.width = '0%';
  let lastSummary = '';
  let startTime = Date.now();
  const es = new EventSource('/tracker/refresh');
  es.onmessage = function(e) {
    const text = e.data;
    if (text === '[DONE]') {
      es.close();
      bar.style.width = '100%';
      btn.innerHTML = '✅ Done';
      eta.textContent = '';
      status.textContent = '✅ Refresh complete — reloading…';
      if (lastSummary) summary.textContent = lastSummary;
      setTimeout(function() { location.reload(); }, 1200);
    } else if (text.startsWith('[ERROR')) {
      es.close();
      btn.innerHTML = '❌ Failed';
      btn.disabled = false;
      eta.textContent = '';
      status.textContent = '❌ Refresh failed — see log below';
    } else {
      log.textContent += text + '\n';
      log.scrollTop = log.scrollHeight;
      if (/new listings/.test(text) || /Rescored/.test(text)) lastSummary = text.trim();
      const m = text.match(/\\[(\\d+)\\/(\\d+)\\]/);
      if (m) {
        const cur = parseInt(m[1], 10);
        const tot = parseInt(m[2], 10);
        const pct = tot > 0 ? Math.round(cur / tot * 100) : 0;
        bar.style.width = pct + '%';
        status.textContent = '⏳ ' + pct + '% — ' + cur + ' of ' + tot + ' albums…';
        const elapsed = (Date.now() - startTime) / 1000;
        if (cur > 0) {
          const secsLeft = elapsed / cur * (tot - cur);
          eta.textContent = _fmtEta(secsLeft);
        }
      }
    }
  };
  es.onerror = function() {
    es.close();
    btn.innerHTML = '↻ Refresh';
    btn.disabled = false;
    eta.textContent = '';
    status.textContent = '❌ Connection error — try again';
  };
}
</script>
</body></html>
"""


TOOLS_CSS = """
<style>
body { font-family: -apple-system, system-ui, sans-serif; margin: 0; background: #f5f5f3; color: #1a1a1a; }
header { padding: 16px 24px; background: #1a1a1a; color: #fff; display: flex; justify-content: space-between; align-items: center; }
header h1 { margin: 0; font-size: 18px; }
.tabs { padding: 12px 24px; background: #fff; border-bottom: 1px solid #e0e0e0; }
.tabs a { margin-right: 16px; text-decoration: none; color: #555; padding: 6px 10px; border-radius: 4px; }
.tabs a.active { background: #1a1a1a; color: #fff; }
.tool-body { max-width: 900px; margin: 32px auto; padding: 0 24px; }
.tool-card { background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; padding: 24px; margin-bottom: 24px; }
.tool-card h2 { margin: 0 0 4px; font-size: 16px; }
.tool-card .desc { color: #666; font-size: 13px; margin: 0 0 20px; }
label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 4px; color: #333; }
input[type=text], input[type=number], select {
  width: 100%; box-sizing: border-box; padding: 8px 10px;
  border: 1px solid #ccc; border-radius: 4px; font-size: 13px; margin-bottom: 16px;
}
input[type=range] { width: 100%; margin-bottom: 4px; }
.range-labels { display: flex; justify-content: space-between; font-size: 11px; color: #888; margin-bottom: 16px; }
button.run-btn {
  background: #1a1a1a; color: #fff; border: none; padding: 10px 20px;
  border-radius: 4px; cursor: pointer; font-size: 14px; font-weight: 600;
}
button.run-btn:disabled { background: #999; cursor: default; }
button.run-btn:hover:not(:disabled) { background: #333; }
button.sec-btn {
  background: #f5f5f3; color: #1a1a1a; border: 1px solid #ccc; padding: 8px 16px;
  border-radius: 4px; cursor: pointer; font-size: 13px; margin-right: 8px;
}
.output-panel {
  background: #0f0f0f; color: #d4d4d4; font-family: monospace; font-size: 12px;
  padding: 16px; border-radius: 6px; min-height: 120px; max-height: 400px;
  overflow-y: auto; white-space: pre-wrap; word-break: break-all;
  margin-top: 16px; display: none;
}
.output-panel.active { display: block; }
.output-panel.error { border: 2px solid #e53e3e; }
.results-panel { margin-top: 24px; display: none; }
.results-panel.active { display: block; }
.results-panel h3 { font-size: 14px; margin: 0 0 12px; color: #333; }
.badge { display: inline-block; background: #e6f4ea; color: #1a7e3c; font-weight: 700;
  padding: 4px 10px; border-radius: 12px; font-size: 13px; margin-bottom: 16px; }
.badge.warn { background: #fef3cd; color: #856404; }
.bar-chart { width: 100%; }
.bar-row { display: flex; align-items: center; margin-bottom: 6px; font-size: 12px; }
.bar-label { width: 280px; flex-shrink: 0; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; padding-right: 10px; color: #444; }
.bar-track { flex: 1; background: #f0f0ec; border-radius: 3px; height: 18px;
  position: relative; overflow: hidden; }
.bar-fill { height: 100%; border-radius: 3px; display: flex; align-items: center;
  padding-left: 6px; font-size: 11px; font-weight: 600; color: #fff; box-sizing: border-box; }
.bar-fill.green { background: #1a7e3c; }
.bar-fill.yellow { background: #d97706; }
.bar-fill.grey { background: #999; }
.bar-fill.red { background: #b03a2e; }
table.score-table { width: 100%; border-collapse: collapse; font-size: 12px; }
table.score-table th { text-align: left; color: #888; font-size: 10px; text-transform: uppercase;
  letter-spacing: 0.4px; padding: 6px 10px; border-bottom: 2px solid #e0e0e0; }
table.score-table td { padding: 8px 10px; border-bottom: 1px solid #eee; vertical-align: middle; }
table.score-table .score-bar-cell { width: 160px; }
.inline-score-bar { width: 100%; background: #f0f0ec; border-radius: 3px; height: 14px; overflow: hidden; }
.inline-score-fill { height: 100%; border-radius: 3px; }
.score-num { font-size: 11px; font-weight: 600; margin-left: 4px; }
.score-num.pos { color: #1a7e3c; }
.score-num.neg { color: #b03a2e; }
.csv-link { font-size: 12px; color: #2563eb; text-decoration: none; }
.csv-link:hover { text-decoration: underline; }
.spinner { display: inline-block; width: 14px; height: 14px; border: 2px solid #ccc;
  border-top-color: #1a1a1a; border-radius: 50%; animation: spin 0.8s linear infinite;
  vertical-align: middle; margin-right: 6px; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
"""

TOOLS_JS = """
<script>
function escHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
async function streamRun(url, formData, outputEl, onComplete) {
  outputEl.textContent = '';
  outputEl.classList.remove('error');
  outputEl.classList.add('active');
  let buffer = '';
  try {
    const resp = await fetch(url, {method: 'POST', body: formData});
    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buffer += dec.decode(value, {stream: true});
      const parts = buffer.split('\\n\\n');
      buffer = parts.pop();
      for (const part of parts) {
        const line = part.trim();
        if (!line.startsWith('data: ')) continue;
        const data = line.slice(6);
        if (data.startsWith('[DONE]')) {
          onComplete(true, outputEl.textContent);
        } else if (data.startsWith('[ERROR')) {
          outputEl.classList.add('error');
          onComplete(false, outputEl.textContent);
        } else {
          outputEl.textContent += data + '\\n';
          outputEl.scrollTop = outputEl.scrollHeight;
        }
      }
    }
  } catch(e) {
    outputEl.textContent += '\\nConnection error: ' + e.message;
    outputEl.classList.add('error');
    onComplete(false, outputEl.textContent);
  }
}
</script>
"""

SELLER_MATCH_PAGE = (
    "<!doctype html>\n<html><head>\n<title>Seller Match — Tools</title>\n"
    + TOOLS_CSS + TOOLS_JS
    + """</head><body>
<header>
  <h1>🎶 Vinyl Wishlist Tracker</h1>
</header>
<div class="tabs">
  <a href="/">Wishlist</a>
  <a href="/tools/seller-match" class="active">Tools</a>
</div>
<div class="tool-body">
  <div class="tabs" style="background:transparent;border:none;padding:0 0 16px;">
    <a href="/tools/seller-match" class="active">Seller Match</a>
    <a href="/tools/cart-analyze">Cart Analyze</a>
    <a href="/tools/store-guide">Store Guide</a>
    <a href="/tools/bundle-finder">Bundle Finder</a>
  </div>

  <div class="tool-card">
    <h2>Seller Match</h2>
    <p class="desc">Pull a Discogs seller's full inventory and find which records overlap your wishlist.</p>

    <label for="seller">Seller username or Discogs profile URL</label>
    <input type="text" id="seller" placeholder="e.g. carbadynamite" oninput="checkReady()" />

    <label for="min_score">Min match score: <span id="score-val">80</span></label>
    <input type="range" id="min_score" min="60" max="100" value="80"
           oninput="document.getElementById('score-val').textContent = this.value" />
    <div class="range-labels"><span>60 (loose)</span><span>100 (exact)</span></div>

    <label for="fmt">Format</label>
    <select id="fmt">
      <option value="">Vinyl (default)</option>
      <option value="LP">LP only</option>
      <option value="all">All formats</option>
    </select>

    <button class="run-btn" id="run-btn" onclick="doRun()" disabled>Run Seller Match</button>
  </div>

  <pre class="output-panel" id="output"></pre>

  <div class="results-panel" id="results">
    <div class="tool-card">
      <h3>Results</h3>
      <div id="badge-area"></div>
      <div class="bar-chart" id="chart"></div>
      <div id="csv-link-area" style="margin-top:12px;"></div>
    </div>
  </div>
</div>

<script>
function checkReady() {
  document.getElementById('run-btn').disabled = !document.getElementById('seller').value.trim();
}

function doRun() {
  const btn = document.getElementById('run-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Running…';
  document.getElementById('results').classList.remove('active');
  const fd = new FormData();
  fd.append('seller', document.getElementById('seller').value.trim());
  fd.append('min_score', document.getElementById('min_score').value);
  fd.append('fmt', document.getElementById('fmt').value);
  streamRun('/tools/seller-match/run', fd, document.getElementById('output'), onDone);
}

function onDone(success, text) {
  const btn = document.getElementById('run-btn');
  btn.disabled = false;
  btn.textContent = 'Run Seller Match';
  if (!success) return;
  renderResults(text);
}

function renderResults(text) {
  const lines = text.split('\\n');
  let matchCount = 0;
  const matchLine = lines.find(l => /wishlist match/.test(l));
  if (matchLine) {
    const m = matchLine.match(/(\\d+) wishlist match/);
    if (m) matchCount = parseInt(m[1]);
  }
  const csvLine = lines.find(l => /Wishlist match:/.test(l));
  const csvPath = csvLine ? csvLine.replace('Wishlist match:', '').trim() : null;
  const matches = [];
  for (const l of lines) {
    const m = l.match(/[\\u2b50\\u1f3b5\\xb7]\\s+(.+?)\\s+—\\s+(.+?)\\s+\\xb7\\s+\\$[\\d.]+\\s+\\S+\\s+\\xb7\\s+(\\d+)%/);
    if (m) matches.push({label: m[1] + ' — ' + m[2], score: parseInt(m[3])});
  }
  document.getElementById('badge-area').innerHTML =
    '<div class="badge">' + matchCount + ' match' + (matchCount !== 1 ? 'es' : '') + ' found</div>';
  const top = matches.slice(0, 10);
  const chartHTML = top.map(function(item) {
    const cls = item.score >= 90 ? 'green' : item.score >= 75 ? 'yellow' : 'grey';
    return '<div class="bar-row"><div class="bar-label" title="' + escHtml(item.label) + '">' + escHtml(item.label) + '</div>' +
      '<div class="bar-track"><div class="bar-fill ' + cls + '" style="width:' + item.score + '%">' + item.score + '%</div></div></div>';
  }).join('');
  document.getElementById('chart').innerHTML = chartHTML || '<p style="color:#888;font-size:12px;">No matches to chart.</p>';
  if (csvPath) {
    document.getElementById('csv-link-area').innerHTML =
      '<a class="csv-link" href="/tools/download?path=' + encodeURIComponent(csvPath) + '">⬇ Download CSV</a>';
  }
  document.getElementById('results').classList.add('active');
}
</script>
</body></html>
"""
)


CART_ANALYZE_PAGE = (
    "<!doctype html>\n<html><head>\n<title>Cart Analyze — Tools</title>\n"
    + TOOLS_CSS + TOOLS_JS
    + """</head><body>
<header>
  <h1>🎶 Vinyl Wishlist Tracker</h1>
</header>
<div class="tabs">
  <a href="/">Wishlist</a>
  <a href="/tools/seller-match" class="active">Tools</a>
</div>
<div class="tool-body">
  <div class="tabs" style="background:transparent;border:none;padding:0 0 16px;">
    <a href="/tools/seller-match">Seller Match</a>
    <a href="/tools/cart-analyze" class="active">Cart Analyze</a>
    <a href="/tools/store-guide">Store Guide</a>
    <a href="/tools/bundle-finder">Bundle Finder</a>
  </div>

  <div class="tool-card">
    <h2>Cart Analyze</h2>
    <p class="desc">Score your Discogs cart packages by how item prices compare to market medians.</p>

    <button class="sec-btn" id="load-btn" onclick="loadSellers()">Load Cart Sellers</button>
    <span id="load-status" style="font-size:12px;color:#888;"></span>

    <div id="sellers-form" style="margin-top:16px;display:none;">
      <p style="font-size:13px;color:#555;margin:0 0 12px;">
        Enter shipping for each seller (leave blank to be prompted in terminal output):
      </p>
      <div id="seller-inputs"></div>

      <label style="margin-top:8px;">
        <input type="checkbox" id="no-sales" /> Skip sales history (faster, no market scores)
      </label>

      <div style="margin-top:16px;">
        <button class="run-btn" id="run-btn" onclick="doRun()">Run Cart Analyze</button>
      </div>
    </div>
  </div>

  <pre class="output-panel" id="output"></pre>

  <div class="results-panel" id="results">
    <div class="tool-card">
      <h3>Package Scores</h3>
      <table class="score-table" id="score-table">
        <thead><tr><th>Seller</th><th>Score</th><th class="score-bar-cell"></th><th>Grand Total</th><th>Items</th></tr></thead>
        <tbody id="score-tbody"></tbody>
      </table>
      <div id="csv-link-area" style="margin-top:12px;"></div>
    </div>
  </div>
</div>

<script>
async function loadSellers() {
  const btn = document.getElementById('load-btn');
  const status = document.getElementById('load-status');
  btn.disabled = true;
  status.textContent = 'Loading cart...';
  try {
    const resp = await fetch('/tools/cart-analyze/preflight');
    if (!resp.ok) throw new Error(await resp.text());
    const data = await resp.json();
    renderSellerInputs(data.sellers);
    document.getElementById('sellers-form').style.display = 'block';
    status.textContent = data.sellers.length + ' seller(s) in cart.';
  } catch(e) {
    status.textContent = 'Error: ' + e.message;
  } finally {
    btn.disabled = false;
  }
}

function renderSellerInputs(sellers) {
  const el = document.getElementById('seller-inputs');
  el.innerHTML = sellers.map(function(s) {
    const es = escHtml(s);
    const safeId = s.replace(/[^a-zA-Z0-9_-]/g, '_');
    return '<div style="display:flex;align-items:center;margin-bottom:10px;gap:10px;">' +
      '<input type="hidden" name="sellers" value="' + es + '" />' +
      '<label style="width:200px;font-weight:normal;margin:0;">' + es + '</label>' +
      '<span style="font-size:13px;">$</span>' +
      '<input type="number" step="0.01" min="0" placeholder="e.g. 6.00"' +
      ' id="ship_' + safeId + '" style="width:120px;margin:0;"' +
      ' aria-label="Shipping for ' + es + '" />' +
      '</div>';
  }).join('');
}

function doRun() {
  const btn = document.getElementById('run-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Running...';
  document.getElementById('results').classList.remove('active');
  const fd = new FormData();
  document.querySelectorAll('[name=sellers]').forEach(function(input) {
    const seller = input.value;
    const safeId = seller.replace(/[^a-zA-Z0-9_-]/g, '_');
    const amount = document.getElementById('ship_' + safeId) ? document.getElementById('ship_' + safeId).value : '';
    fd.append('seller_' + seller + '_shipping', amount || '');
    fd.append('sellers', seller);
  });
  if (document.getElementById('no-sales').checked) fd.append('no_sales', '1');
  streamRun('/tools/cart-analyze/run', fd, document.getElementById('output'), onDone);
}

function onDone(success, text) {
  const btn = document.getElementById('run-btn');
  btn.disabled = false;
  btn.textContent = 'Run Cart Analyze';
  if (!success) return;
  renderResults(text);
}

function renderResults(text) {
  const lines = text.split('\\n');
  const packages = [];
  for (const l of lines) {
    const m = l.match(/^\\d+\\.\\s+(\\S+)\\s+\\[score:\\s+([+-][\\d.]+)%\\]\\s+(\\d+) record.+?=\\s+\\$([\\d.]+)/);
    if (m) packages.push({seller: m[1], score: parseFloat(m[2]), items: parseInt(m[3]), total: parseFloat(m[4])});
  }
  const csvLine = lines.find(function(l) { return /\\.csv/.test(l) && /Saved/.test(l); });
  if (csvLine) {
    const csvMatch = csvLine.match(/([\\w.\\/\\-]+\\.csv)/);
    if (csvMatch) document.getElementById('csv-link-area').innerHTML =
      '<a class="csv-link" href="/tools/download?path=' + encodeURIComponent(csvMatch[1]) + '">\\u2b07 Download CSV</a>';
  }
  const maxAbs = Math.max(1, Math.max.apply(null, packages.map(function(p) { return Math.abs(p.score); })));
  const tbody = packages.map(function(p) {
    const barPct = Math.abs(p.score) / maxAbs * 100;
    const cls = p.score > 0 ? 'green' : p.score < 0 ? 'red' : 'grey';
    const numCls = p.score > 0 ? 'pos' : p.score < 0 ? 'neg' : '';
    return '<tr><td>' + escHtml(p.seller) + '</td>' +
      '<td><span class="score-num ' + numCls + '">' + (p.score > 0 ? '+' : '') + p.score.toFixed(1) + '%</span></td>' +
      '<td class="score-bar-cell"><div class="inline-score-bar">' +
      '<div class="inline-score-fill ' + cls + '" style="width:' + barPct + '%;height:14px;border-radius:3px;"></div>' +
      '</div></td>' +
      '<td>$' + p.total.toFixed(2) + '</td><td>' + p.items + '</td></tr>';
  }).join('');
  document.getElementById('score-tbody').innerHTML = tbody ||
    '<tr><td colspan="5" style="color:#888;">No packages parsed.</td></tr>';
  document.getElementById('results').classList.add('active');
}
</script>
</body></html>
"""
)


STORE_GUIDE_PAGE = (
    "<!doctype html>\n<html><head>\n<title>Store Guide — Tools</title>\n"
    + TOOLS_CSS + TOOLS_JS
    + """</head><body>
<header>
  <h1>🎶 Vinyl Wishlist Tracker</h1>
</header>
<div class="tabs">
  <a href="/">Wishlist</a>
  <a href="/tools/seller-match" class="active">Tools</a>
</div>
<div class="tool-body">
  <div class="tabs" style="background:transparent;border:none;padding:0 0 16px;">
    <a href="/tools/seller-match">Seller Match</a>
    <a href="/tools/cart-analyze">Cart Analyze</a>
    <a href="/tools/store-guide" class="active">Store Guide</a>
    <a href="/tools/bundle-finder">Bundle Finder</a>
  </div>

  <div class="tool-card">
    <h2>Refresh Prices</h2>
    <p class="desc">Fetch current Discogs sales history for all records with a Discogs ID and cache locally. Run occasionally — before a store trip or when prices feel stale.</p>
    <button class="run-btn" id="refresh-btn" onclick="doRefresh()">Refresh Prices</button>
    <pre class="output-panel" id="refresh-output"></pre>
    <div class="results-panel" id="refresh-results">
      <div class="tool-card" style="background:#e6f4ea;">
        <span id="refresh-done-msg" style="font-size:13px;color:#1a7e3c;font-weight:600;"></span>
      </div>
    </div>
  </div>

  <div class="tool-card">
    <h2>Generate Store Guide</h2>
    <p class="desc">Build the offline iPhone HTML guide from your wishlist + cached prices and publish to iCloud Drive. Run before leaving for a record store.</p>
    <button class="run-btn" id="gen-btn" onclick="doGenerate()">Generate Guide</button>
    <pre class="output-panel" id="gen-output"></pre>
    <div class="results-panel" id="gen-results">
      <div class="tool-card">
        <h3>Generated</h3>
        <div id="gen-stats"></div>
        <div id="gen-path" style="margin-top:12px;"></div>
        <div id="gen-time" style="font-size:11px;color:#888;margin-top:6px;"></div>
      </div>
    </div>
  </div>
</div>

<script>
function doRefresh() {
  const btn = document.getElementById('refresh-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Refreshing...';
  document.getElementById('refresh-results').classList.remove('active');
  const fd = new FormData();
  streamRun('/tools/store-guide/refresh-prices', fd, document.getElementById('refresh-output'), function(ok, text) {
    btn.disabled = false;
    btn.textContent = 'Refresh Prices';
    if (!ok) return;
    const m = text.match(/(\\d+) (?:price|record)/i);
    const msg = m ? m[0] + ' updated.' : 'Done.';
    document.getElementById('refresh-done-msg').textContent = '\\u2705 ' + msg;
    document.getElementById('refresh-results').classList.add('active');
  });
}

function doGenerate() {
  const btn = document.getElementById('gen-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Generating...';
  document.getElementById('gen-results').classList.remove('active');
  const fd = new FormData();
  streamRun('/tools/store-guide/generate', fd, document.getElementById('gen-output'), function(ok, text) {
    btn.disabled = false;
    btn.textContent = 'Generate Guide';
    if (!ok) return;
    renderGenResults(text);
  });
}

function renderGenResults(text) {
  const lines = text.split('\\n');
  const genreCounts = [];
  for (const l of lines) {
    const m = l.match(/^\\s*(\\w[\\w\\s]+):\\s*(\\d+) record/i);
    if (m) genreCounts.push({genre: m[1].trim(), count: parseInt(m[2])});
  }
  genreCounts.sort(function(a, b) { return b.count - a.count; });
  const maxCount = genreCounts.length ? genreCounts[0].count : 1;
  const chartHTML = genreCounts.map(function(item) {
    return '<div class="bar-row">' +
      '<div class="bar-label">' + item.genre + '</div>' +
      '<div class="bar-track">' +
      '<div class="bar-fill green" style="width:' + (item.count / maxCount * 100) + '%">' + item.count + '</div>' +
      '</div></div>';
  }).join('');
  document.getElementById('gen-stats').innerHTML = chartHTML ||
    '<p style="color:#888;font-size:12px;">Guide generated.</p>';
  const pathLine = lines.find(function(l) { return /iCloud|CloudDocs|store_guide/.test(l); });
  if (pathLine) {
    document.getElementById('gen-path').innerHTML =
      '<code style="font-size:11px;background:#f0f0ec;padding:4px 8px;border-radius:4px;">' + pathLine.trim() + '</code>';
  }
  document.getElementById('gen-time').textContent = 'Generated at ' + new Date().toLocaleTimeString();
  document.getElementById('gen-results').classList.add('active');
}
</script>
</body></html>
"""
)


BUNDLE_FINDER_PAGE = (
    "<!doctype html>\n<html><head>\n<title>Bundle Finder — Tools</title>\n"
    + TOOLS_CSS + TOOLS_JS
    + """</head><body>
<header>
  <h1>🎶 Vinyl Wishlist Tracker</h1>
</header>
<div class="tabs">
  <a href="/">Wishlist</a>
  <a href="/tools/seller-match" class="active">Tools</a>
</div>
<div class="tool-body">
  <div class="tabs" style="background:transparent;border:none;padding:0 0 16px;">
    <a href="/tools/seller-match">Seller Match</a>
    <a href="/tools/cart-analyze">Cart Analyze</a>
    <a href="/tools/store-guide">Store Guide</a>
    <a href="/tools/bundle-finder" class="active">Bundle Finder</a>
  </div>

  <div class="tool-card">
    <h2>Bundle Finder</h2>
    <p class="desc">Find sellers offering 3+ records you want — ranked by priority-weighted savings vs. sales history median. Media condition VG or better; sleeve condition ignored.</p>
    <p style="font-size:11px;color:#888;margin:0 0 20px;">Results reflect data as of last refresh. Run <strong>↻ Refresh</strong> on the main page to update market data first.</p>
    <button class="run-btn" id="find-btn" onclick="doFind()">Find Bundles</button>
  </div>

  <div id="results-area"></div>
</div>

<style>
.bundle-card { background:#fff; border:1px solid #e0e0e0; border-radius:8px; padding:20px 24px; margin-bottom:16px; }
.bundle-header { display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:14px; }
.bundle-seller { font-size:16px; font-weight:700; margin:0 0 3px; }
.bundle-meta { font-size:12px; color:#666; }
.bundle-score { text-align:right; }
.bundle-score-val { font-size:22px; font-weight:700; }
.bundle-score-label { font-size:10px; color:#888; text-transform:uppercase; letter-spacing:0.4px; }
.bundle-table { width:100%; border-collapse:collapse; font-size:12px; margin-top:8px; }
.bundle-table th { color:#888; text-transform:uppercase; letter-spacing:0.4px; font-size:10px; font-weight:600;
  padding:5px 8px; border-bottom:2px solid #e0e0e0; text-align:left; }
.bundle-table td { padding:7px 8px; border-bottom:1px solid #f0f0ec; vertical-align:top; }
.bundle-table tr:last-child td { border-bottom:none; }
.bundle-total-row { font-size:11px; color:#888; margin-top:10px; text-align:right; }
.empty-state { padding:48px; text-align:center; color:#888; font-size:14px; }
.no-score { color:#aaa; font-style:italic; }
</style>

<script>
async function doFind() {
  const btn = document.getElementById('find-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Scanning…';
  document.getElementById('results-area').innerHTML = '';
  try {
    const resp = await fetch('/tools/bundle-finder/results');
    if (!resp.ok) throw new Error(await resp.text());
    const html = await resp.text();
    document.getElementById('results-area').innerHTML = html;
  } catch(e) {
    document.getElementById('results-area').innerHTML =
      '<div class="tool-card" style="color:#b03a2e;padding:16px;">Error: ' + escHtml(String(e.message)) + '</div>';
  } finally {
    btn.disabled = false;
    btn.textContent = 'Find Bundles';
  }
}
</script>
</body></html>
"""
)


BUNDLE_RESULTS_TEMPLATE = """
{% if bundles %}
  <div style="padding:0 0 8px;font-size:13px;color:#555;">
    {{ bundles|length }} seller{{ 's' if bundles|length != 1 else '' }} with 3+ qualifying records.
  </div>
  {% for b in bundles %}
  <div class="bundle-card">
    <div class="bundle-header">
      <div>
        <div class="bundle-seller">{{ b.seller }}</div>
        <div class="bundle-meta">
          {{ b.listings|length }} record{{ 's' if b.listings|length != 1 else '' }}
          {% if b.scored_count < b.listings|length %}
            · {{ b.scored_count }} scored
          {% endif %}
          · Est. ${{ "%.2f"|format(b.total_cost) }} total
        </div>
      </div>
      <div class="bundle-score">
        {% if b.score is not none %}
          <div class="bundle-score-val {{ 'delta-good' if b.score > 0 else 'delta-bad' }}">
            {{ "%+.1f"|format(b.score) }}%
          </div>
          <div class="bundle-score-label">vs median</div>
        {% else %}
          <div class="bundle-score-val no-score">—</div>
          <div class="bundle-score-label">no history</div>
        {% endif %}
      </div>
    </div>
    <table class="bundle-table">
      <thead>
        <tr><th>Album</th><th>Artist</th><th>Cond</th><th style="text-align:right;">Price</th><th style="text-align:right;">Median</th><th style="text-align:right;">Δ</th></tr>
      </thead>
      <tbody>
      {% for r in b.listings %}
        <tr>
          <td><a class="listing" href="{{ r.url }}" target="_blank">{{ r.album }}</a></td>
          <td>{{ r.artist }}</td>
          <td>{{ r.media_condition }}</td>
          <td style="text-align:right;">${{ "%.2f"|format(r.price) }}</td>
          <td style="text-align:right;">{% if r.median %}${{ "%.2f"|format(r.median) }}{% else %}<span class="no-history">—</span>{% endif %}</td>
          <td style="text-align:right;" class="{{ 'delta-good' if r.delta_pct is not none and r.delta_pct < 0 else 'delta-bad' if r.delta_pct is not none else '' }}">
            {% if r.delta_pct is not none %}{{ "%+.0f"|format(r.delta_pct) }}%{% else %}—{% endif %}
          </td>
        </tr>
      {% endfor %}
      </tbody>
    </table>
  </div>
  {% endfor %}
{% else %}
  <div class="empty-state">
    No sellers found with 3+ qualifying records (VG or better, not dismissed).<br>
    Try running <strong>↻ Refresh</strong> to update listings data.
  </div>
{% endif %}
"""


@app.route("/")
def index():
    filt = request.args.get("filter", "all")
    sort = request.args.get("sort", "delta")

    rank = {"🔥": 0, "👍": 1, "➖": 2, "⚠️": 3, "?": 4}

    sql = """
        SELECT l.*, r.title AS release_title, r.title AS album, r.artist,
               COALESCE(r.sales_median, r.sales_avg) AS median,
               r.id AS release_group_id
        FROM listings l
        JOIN releases r ON r.id = l.release_id
    """
    where = []
    params = []
    if filt == "deals":
        where.append("l.deal_tag IN ('🔥','👍')")
    if where:
        sql += " WHERE " + " AND ".join(where)

    with db.conn() as c:
        rows = [dict(r) for r in c.execute(sql, params)]
        total = c.execute("SELECT COUNT(*) FROM listings WHERE dismissed=0").fetchone()[0]
        deal_count = c.execute(
            "SELECT COUNT(*) FROM listings WHERE dismissed=0 AND deal_tag IN ('🔥','👍')"
        ).fetchone()[0]

    groups: dict[int, dict] = {}
    for r in rows:
        gid = r["release_group_id"]
        if gid not in groups:
            groups[gid] = {
                "release_id": gid,
                "album": r["album"],
                "artist": r["artist"],
                "listings": [],
            }
        groups[gid]["listings"].append(r)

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
    else:  # delta
        out.sort(key=lambda g: (rank.get(g["best_tag"], 5),
                                g["best_delta"] if g["best_delta"] is not None else 999))

    def qs_with(**kwargs):
        p = {"filter": filt, "sort": sort}
        p.update(kwargs)
        return "&".join(f"{k}={v}" for k, v in p.items() if v)

    return render_template_string(
        PAGE,
        groups=out,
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


@app.route("/tracker/refresh")
def tracker_refresh() -> Response:
    cmd = [_PYTHON, str(_PROJECT_ROOT / "tracker.py"), "refresh"]
    return _sse(cmd)


@app.route("/tracker/refresh/last-updated")
def tracker_refresh_last_updated() -> Response:
    return jsonify({"last_refreshed_at": db.get_meta("last_refreshed_at")})


def _sse(cmd: list[str]) -> Response:
    return Response(
        stream_with_context(_run_script(cmd)),
        content_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.route("/tools")
def tools_index():
    return redirect(url_for("tools_seller_match"))


@app.route("/tools/seller-match")
def tools_seller_match():
    return render_template_string(SELLER_MATCH_PAGE)


@app.route("/tools/seller-match/run", methods=["POST"])
def tools_seller_match_run():
    seller = (request.form.get("seller") or "").strip()
    if not seller:
        return {"error": "seller required"}, 400
    try:
        min_score_int = max(60, min(100, int(request.form.get("min_score", "80"))))
    except ValueError:
        return {"error": "min_score must be an integer between 60 and 100"}, 400
    fmt = request.form.get("fmt", "")
    cmd = [_PYTHON, str(_PROJECT_ROOT / "seller_match.py"), seller,
           "--min-score", str(min_score_int)]
    if fmt == "all":
        cmd.append("--all-formats")
    elif fmt:
        cmd.extend(["--format", fmt])
    return _sse(cmd)


@app.route("/tools/download")
def tools_download():
    raw = request.args.get("path", "")
    p = (_PROJECT_ROOT / raw).resolve()
    if not p.is_relative_to(_PROJECT_ROOT):
        return "Forbidden", 403
    if not p.exists() or not p.is_file():
        return "File not found", 404
    return send_file(str(p), as_attachment=True)


@app.route("/tools/cart-analyze")
def tools_cart_analyze():
    return render_template_string(CART_ANALYZE_PAGE)


@app.route("/tools/cart-analyze/preflight")
def tools_cart_analyze_preflight():
    try:
        html = fetch_cart_html()
        packages = _parse_cart(html)
        return jsonify({"sellers": [p.seller for p in packages]})
    except Exception:
        _log.exception("cart preflight failed")
        return jsonify({"error": "Failed to load cart. Check server logs."}), 500


@app.route("/tools/cart-analyze/run", methods=["POST"])
def tools_cart_analyze_run() -> Response:
    sellers = request.form.getlist("sellers")
    shipping_map: dict[str, float] = {}
    for seller in sellers:
        raw = request.form.get(f"seller_{seller}_shipping", "").strip()
        if raw:
            try:
                val = float(raw)
            except ValueError:
                return Response(f"Invalid shipping value for {seller}", status=400)
            if val < 0 or val > 500 or val != val:
                return Response(f"Shipping for {seller} must be between 0 and 500", status=400)
            shipping_map[seller] = val
    no_sales = request.form.get("no_sales") == "1"
    cmd = [_PYTHON, str(_PROJECT_ROOT / "cart_analyze.py")]
    if no_sales:
        cmd.append("--no-sales")
    tmp_path: str | None = None
    if shipping_map:
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False,
        )
        json.dump(shipping_map, tmp)
        tmp.close()
        tmp_path = tmp.name
        cmd.extend(["--shipping-json", tmp_path])

    def _stream_and_cleanup() -> Generator[str, None, None]:
        try:
            yield from _run_script(cmd)
        finally:
            if tmp_path and _Path(tmp_path).exists():
                _Path(tmp_path).unlink(missing_ok=True)

    return Response(
        stream_with_context(_stream_and_cleanup()),
        content_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.route("/tools/store-guide")
def tools_store_guide() -> Response:
    return render_template_string(STORE_GUIDE_PAGE)


@app.route("/tools/store-guide/refresh-prices", methods=["POST"])
def tools_store_guide_refresh() -> Response:
    cmd = [_PYTHON, str(_PROJECT_ROOT / "refresh_store_prices.py")]
    return _sse(cmd)


@app.route("/tools/store-guide/generate", methods=["POST"])
def tools_store_guide_generate() -> Response:
    cmd = [_PYTHON, str(_PROJECT_ROOT / "generate_store_guide.py")]
    return _sse(cmd)


@app.route("/tools/bundle-finder")
def tools_bundle_finder():
    return render_template_string(BUNDLE_FINDER_PAGE)


@app.route("/tools/bundle-finder/results")
def tools_bundle_finder_results():
    try:
        bundles = fetch_bundles(min_records=3)
    except Exception:
        _log.exception("bundle finder query failed")
        return "Error running bundle query — check server logs.", 500
    return render_template_string(BUNDLE_RESULTS_TEMPLATE, bundles=bundles)


def serve(host="127.0.0.1", port=5000):
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    serve()
