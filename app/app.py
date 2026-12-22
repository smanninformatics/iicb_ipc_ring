# app.py — Facility Proximity Mapper
# Runs on shinylive.io (Pyodide) AND server-hosted Shiny from the same file.
#
# Requires: shiny >= 1.0 (DataGrid selection + data_view), folium
#   OSM data comes straight from the Overpass / Nominatim HTTP APIs — no osmnx
#   (osmnx pulls in geopandas/shapely/pyproj/networkx, which made the shinylive
#   bundle very slow to load and blocked the browser while fetching).
#
# NOTE (Shiny Express): any bare module-level expression that returns a
# non-None, non-tag value gets collected into the page UI and crashes
# rendering. Assign throwaway returns to `_`.
#
# UI convention: `ui.` (Express) for static top-level page structure;
# `core_ui.` for anything built and RETURNED inside a @render.* function.

import re
import sys
import html
import traceback
import math
import json
import asyncio
import urllib.parse
import urllib.request

import folium
import numpy as np
import pandas as pd
from folium.plugins import MarkerCluster
from shiny import reactive
from shiny.session import get_current_session
from shiny import ui as core_ui                       # returns HTML (for renders)
from shiny.express import input, render, ui           # context managers (page)

import cdc_branding                                   # CDC TP5 header/footer

# ---------------------------------------------------------------- environment
IS_PYODIDE = sys.platform == "emscripten"             # True inside shinylive

if not IS_PYODIDE:
    import atexit
    from concurrent.futures import ThreadPoolExecutor
    executor = ThreadPoolExecutor(max_workers=4)   # geocoding only
    _ = atexit.register(executor.shutdown, wait=False)  # assign — Express collects
else:
    executor = None   # no OS threads in WASM; geocoding uses async browser fetch

# ---------------------------------------------------------------- config
CLUSTER_THRESHOLD = 400       # above this many markers, wrap in MarkerCluster
OSM_FETCH_RADIUS_KM = 20      # max slider radius
# Fetch in coarse radius buckets: a small query first, re-fetch only when the
# slider grows past what was already fetched (at most 3 fetches per location).
OSM_RADIUS_BUCKETS_KM = (5, 10, 20)
OSM_AMENITIES = ("hospital", "clinic", "doctors", "pharmacy")

# Public Overpass endpoints. OSM queries run IN THE USER'S BROWSER (see
# OSM_FETCH_JS) on both GitHub Pages and Posit Connect: Overpass rate-limits per
# IP and deprioritises server/automated traffic, so querying from one shared
# Connect server IP was much slower than each user's own browser.
# Hedge: start the first mirror; if no answer after OVERPASS_HEDGE_S, also start
# the next. Each mirror retries busy/timeout replies with exponential backoff
# until OVERPASS_DEADLINE_S. First good response wins.
OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
OVERPASS_HEDGE_S = 5
OVERPASS_TIMEOUT_S = 40        # per attempt
OVERPASS_DEADLINE_S = 90       # overall, across retries and mirrors
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "iicb-ipc-ring-map/1.0"   # used server-side; browsers set their own
PREVIEW_ROWS = 200
MAX_CATEGORY_LEVELS = 30      # text col with more uniques than this isn't "categorical"

# ---------------------------------------------------------------- helpers
def haversine(lat1, lon1, lat2, lon2):
    """Vectorized haversine (km). Supports numpy broadcasting."""
    R = 6371
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return R * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def osm_bucket_km(radius_km):
    """Smallest fetch bucket covering the requested radius."""
    for b in OSM_RADIUS_BUCKETS_KM:
        if radius_km <= b:
            return b
    return OSM_RADIUS_BUCKETS_KM[-1]


def _guess(cols, *keywords):
    """Best-guess default for a column select by name substring."""
    for kw in keywords:
        for c in cols:
            if kw in c.lower():
                return c
    return cols[0] if cols else None


def _slug(name: str) -> str:
    """Stable input-id fragment for an arbitrary column name."""
    return re.sub(r"\W+", "_", str(name)).strip("_").lower()


def slider_with_box(sid, label, lo, hi, value, step=None):
    """Visual slider paired with labelled number box(es) (Section 508).

    ion.rangeSlider has no ARIA, so the number box is the accessible control
    and A11Y_JS hides the slider from assistive tech. The slider (id=`sid`)
    stays the source of truth the server reads; boxes are `sid__from` and,
    for range sliders, `sid__to`. Sync happens client-side in A11Y_JS.
    """
    slider = core_ui.input_slider(sid, None, lo, hi, value, step=step,
                                  width="100%")
    if not isinstance(value, (tuple, list)):
        box = core_ui.input_numeric(f"{sid}__from", label, value,
                                    min=lo, max=hi, step=step, width="160px")
        return core_ui.div(box, slider, class_="a11y-slider-pair")
    boxes = core_ui.div(
        core_ui.input_numeric(f"{sid}__from", "Minimum", value[0],
                              min=lo, max=hi, step=step, width="120px"),
        core_ui.input_numeric(f"{sid}__to", "Maximum", value[1],
                              min=lo, max=hi, step=step, width="120px"),
        class_="d-flex gap-2")
    return core_ui.tags.fieldset(core_ui.tags.legend(label), boxes, slider,
                                 class_="a11y-slider-pair")


# ---------------------------------------------------------------- HTTP
async def _http_text(url, data=None, timeout=OVERPASS_TIMEOUT_S):
    """GET (or form-POST when `data` is given) returning the body as text.
    Pyodide: non-blocking browser fetch. Server: urllib in a worker thread."""
    body = urllib.parse.urlencode(data) if data is not None else None
    if IS_PYODIDE:
        from pyodide.http import pyfetch
        kw = {"method": "GET"}
        if body is not None:
            kw = {"method": "POST", "body": body,
                  "headers": {"Content-Type": "application/x-www-form-urlencoded"}}

        async def _go():
            r = await pyfetch(url, **kw)
            if not r.ok:
                raise IOError(f"HTTP {r.status} from {url}")
            return await r.string()
        return await asyncio.wait_for(_go(), timeout)

    def _go_sync():
        req = urllib.request.Request(
            url, data=body.encode() if body is not None else None,
            headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode()
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(executor, _go_sync)


_osm_raw_cache = {}   # (lat_r, lon_r, radius_m) -> parsed arrays or None (this session)


def overpass_query(lat_rounded, lon_rounded, radius_m):
    amen = "|".join(OSM_AMENITIES)
    return (f'[out:json][timeout:{OVERPASS_TIMEOUT_S - 5}];'
            f'nwr["amenity"~"^({amen})$"]'
            f'(around:{radius_m},{lat_rounded},{lon_rounded});'
            f'out center tags;')


def parse_osm_rows(rows):
    """Browser-compacted Overpass elements [[lat, lon, name, amenity], ...] ->
    arrays used by process_osm_result (None when there are no facilities)."""
    lats, lons, names, amens = [], [], [], []
    for row in rows or []:
        try:
            la, lo = float(row[0]), float(row[1])
        except (TypeError, ValueError, IndexError):
            continue
        lats.append(la); lons.append(lo)
        names.append(str(row[2]) if len(row) > 2 and row[2] else "Facility")
        amens.append(str(row[3]) if len(row) > 3 and row[3] else "healthcare")
    if not lats:
        return None
    return {"lats": np.array(lats), "lons": np.array(lons),
            "names": np.array(names, dtype=object),
            "amenities": np.array(amens, dtype=object)}


def process_osm_result(osm_result, lat, lon, max_radius):
    if osm_result is None:
        return pd.DataFrame()
    distances = haversine(lat, lon, osm_result["lats"], osm_result["lons"])
    mask = distances <= max_radius
    return pd.DataFrame({
        "name": osm_result["names"][mask],
        "lat": osm_result["lats"][mask],
        "lon": osm_result["lons"][mask],
        "distance": distances[mask],
        "amenity": osm_result["amenities"][mask],
    })

# Score bands. Each band has a distinct marker SHAPE as well as a colour, so
# the map never relies on colour alone (WCAG 1.4.1).
BAND_HIGH, BAND_MID, BAND_LOW, BAND_NONE = (
    "Score ≥ 80", "Score 50–79", "Score < 50", "Unscored")
BAND_STYLE = {                  # band -> (fill colour, shape)
    BAND_HIGH: ("#2e7d32", "circle"),
    BAND_MID: ("orange", "square"),
    BAND_LOW: ("red", "triangle"),
    BAND_NONE: ("gray", "diamond"),
}
NO_SCORE_STYLE = ("cadetblue", "circle")   # facilities when no score column


def score_band(score):
    if pd.isna(score):
        return BAND_NONE
    return BAND_HIGH if score >= 80 else BAND_MID if score >= 50 else BAND_LOW


def shape_svg(shape, color, size=14):
    """Small inline SVG marker; decorative (the text label carries meaning)."""
    c, e = size / 2, size - 1.5
    body = {
        "circle": f'<circle cx="{c}" cy="{c}" r="{c - 1.5}"/>',
        "square": f'<rect x="2" y="2" width="{size - 4}" height="{size - 4}"/>',
        "triangle": f'<polygon points="{c},1.5 {e},{e} 1.5,{e}"/>',
        "diamond": f'<polygon points="{c},1 {size - 1},{c} {c},{size - 1} 1,{c}"/>',
    }[shape]
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" '
            f'aria-hidden="true" focusable="false" style="display:block">'
            f'<g fill="{color}" stroke="#222" stroke-width="1.2">{body}</g></svg>')


def accessible_map_html(m, title):
    """folium's standalone page fails axe: no <title>, no lang, zoom disabled
    via the viewport meta, and no landmark (the map div becomes the page's
    main region). Patch the rendered HTML."""
    doc = m.get_root().render()
    doc = re.sub(r"<html>", '<html lang="en">', doc, count=1)
    # Solid attribution background keeps its links >= 4.5:1 over any tile.
    doc = re.sub(r"<head>", f"<head><title>{html.escape(title)}</title>"
                 "<style>.leaflet-control-attribution{background:#fff!important}"
                 "</style>", doc, count=1)
    doc = re.sub(r",\s*maximum-scale=1\.0,\s*user-scalable=no", "", doc, count=1)
    doc = re.sub(r'<div class="folium-map"',
                 f'<div role="main" aria-label="{html.escape(title, quote=True)}" '
                 'class="folium-map"', doc, count=1)
    return doc


def _swatch(color, label, shape="circle"):
    return (f'<span style="display:inline-flex;align-items:center;margin-right:14px;'
            f'white-space:nowrap;gap:5px;">{shape_svg(shape, color, 13)}'
            f'{label}</span>')

# ---------------------------------------------------------------- a11y assets
# Section 508 / WCAG 2.0 AA support code injected into <head>.
A11Y_CSS = """
/* Section headings are real <h2>s (WCAG 1.3.1) but keep the card-header look. */
.card-header h2 { font-size: 1rem; font-weight: 500; margin: 0; }
/* Slider + number box pairs: the box is the labelled, accessible control. */
.a11y-slider-pair .form-group { margin-bottom: 0.25rem; }
.a11y-slider-pair legend { font-size: 1rem; margin-bottom: 0.25rem; }
"""

A11Y_JS = """
document.addEventListener('DOMContentLoaded', function () {
  // Shiny's toast notifications are not live regions, and Shiny removes the
  // notification panel whenever it empties, so mirror each toast's text into
  // persistent screen-reader-only live regions (errors/warnings: assertive).
  function region(id, role, live) {
    var el = document.createElement('div');
    el.id = id; el.className = 'visually-hidden';
    el.setAttribute('role', role); el.setAttribute('aria-live', live);
    el.setAttribute('aria-atomic', 'true');
    document.body.appendChild(el);
    return el;
  }
  var politeRegion = region('sr-status', 'status', 'polite');
  var alertRegion = region('sr-alert', 'alert', 'assertive');
  function announce(el, msg) {
    el.textContent = '';
    setTimeout(function () { el.textContent = msg; }, 50);
  }
  // ion.rangeSlider exposes no ARIA (WCAG 4.1.2), so each slider is paired
  // with a labelled number box and the slider itself is hidden from assistive
  // tech and removed from the Tab order. It re-renders on every update, so
  // this is re-applied whenever new slider markup appears.
  function hideSlider(irs) {
    irs.setAttribute('aria-hidden', 'true');
    irs.querySelectorAll('[tabindex]').forEach(function (e) {
      e.setAttribute('tabindex', '-1');
    });
  }
  // The slider's own (visually hidden) <input> has no visible label; the
  // paired number box is the labelled control, so hide this one too.
  function hideSliderInput(el) { el.setAttribute('aria-hidden', 'true'); }
  document.querySelectorAll('.irs').forEach(hideSlider);
  document.querySelectorAll('input.js-range-slider').forEach(hideSliderInput);

  // Shiny's data grid puts aria-multiselectable on a plain <table>, where it
  // is not allowed (WCAG 4.1.2). Strip it whenever the grid (re)renders.
  function fixGrids() {
    document.querySelectorAll('table[aria-multiselectable]:not([role="grid"])')
      .forEach(function (t) { t.removeAttribute('aria-multiselectable'); });
  }
  fixGrids();

  // bslib's sidebar resize handle is a focusable role="separator" without the
  // required aria-valuenow (WCAG 4.1.2): report the sidebar width in pixels.
  function syncResizeHandles() {
    document.querySelectorAll('.bslib-sidebar-resize-handle').forEach(function (h) {
      var layout = h.closest('.bslib-sidebar-layout');
      var sb = layout && layout.querySelector(':scope > .sidebar');
      if (!sb) return;
      var w = Math.round(sb.getBoundingClientRect().width);
      h.setAttribute('aria-valuenow', String(w));
      h.setAttribute('aria-valuetext', 'Sidebar width ' + w + ' pixels');
    });
  }
  syncResizeHandles();
  window.addEventListener('resize', syncResizeHandles);
  ['keyup', 'pointerup', 'transitionend'].forEach(function (ev) {
    document.addEventListener(ev, syncResizeHandles, true);
  });

  new MutationObserver(function (mutations) {
    fixGrids();
    mutations.forEach(function (m) {
      m.addedNodes.forEach(function (n) {
        if (n.nodeType !== 1) return;
        if (n.matches('.irs')) hideSlider(n);
        n.querySelectorAll('.irs').forEach(hideSlider);
        if (n.matches('input.js-range-slider')) hideSliderInput(n);
        n.querySelectorAll('input.js-range-slider').forEach(hideSliderInput);
        var note = n.matches('.shiny-notification') ? n
                   : n.querySelector('.shiny-notification');
        if (!note) return;
        // Shiny fills in the text and type class just after inserting the
        // element, so read it on the next tick (and never the "×" button).
        setTimeout(function () {
          var text = note.querySelector('.shiny-notification-content-text');
          var msg = text ? text.textContent.trim() : '';
          if (!msg) return;
          var urgent = /shiny-notification-(error|warning)/.test(note.className);
          announce(urgent ? alertRegion : politeRegion, msg);
        }, 100);
      });
    });
  }).observe(document.body, { childList: true, subtree: true, attributes: true,
                              attributeFilter: ['aria-multiselectable'] });

  // ---- Slider <-> number box sync. Box ids are <sliderId>__from / __to. ----
  // The slider stays the value the server reads; boxes push into it.
  function setBoxError(box, msg) {
    var errId = box.id + '__err', err = document.getElementById(errId);
    if (msg) {
      if (!err) {
        err = document.createElement('div');
        err.id = errId;
        err.className = 'text-danger small mt-1';
        err.setAttribute('role', 'alert');
        (box.closest('.form-group') || box.parentNode).appendChild(err);
      }
      err.textContent = msg;
      box.setAttribute('aria-invalid', 'true');
      box.setAttribute('aria-describedby', errId);
    } else {
      if (err) err.remove();
      box.removeAttribute('aria-invalid');
      box.removeAttribute('aria-describedby');
    }
  }
  function boxName(box) {
    var label = document.querySelector('label[for="' + box.id + '"]');
    var text = label ? label.textContent.trim() : box.id;
    var fs = box.closest('fieldset'), legend = fs && fs.querySelector('legend');
    return legend ? legend.textContent.trim() + ' ' + text.toLowerCase() : text;
  }
  var $ = window.jQuery;
  $(document).on('change', 'input[type=number][id$="__from"], input[type=number][id$="__to"]',
    function () {
      var box = this, m = box.id.match(/^(.*)__(from|to)$/);
      var sid = m[1], part = m[2];
      var slider = $(document.getElementById(sid)).data('ionRangeSlider');
      if (!slider) return;
      var v = parseFloat(box.value), lo = parseFloat(box.min), hi = parseFloat(box.max);
      var name = boxName(box);
      if (box.value.trim() === '' || isNaN(v)) {
        return setBoxError(box, name + ' is required: enter a number from ' + lo + ' to ' + hi + '.');
      }
      if (v < lo || v > hi) {
        return setBoxError(box, name + ' must be from ' + lo + ' to ' + hi + '.');
      }
      if (slider.options.type === 'double') {
        var other = document.getElementById(sid + '__' + (part === 'from' ? 'to' : 'from'));
        var ov = parseFloat(other.value);
        if (!isNaN(ov) && (part === 'from' ? v > ov : v < ov)) {
          return setBoxError(box, part === 'from'
            ? 'Minimum cannot be greater than maximum.'
            : 'Maximum cannot be less than minimum.');
        }
        setBoxError(other, null);
      }
      setBoxError(box, null);
      var upd = {}; upd[part] = v;
      slider.update(upd);   // fires 'change' on the slider -> Shiny gets the value
    });
  // Slider moved (drag, or after a box update snapped to the step): mirror it.
  $(document).on('change', 'input.js-range-slider', function () {
    var slider = $(this).data('ionRangeSlider');
    if (!slider) return;
    var f = document.getElementById(this.id + '__from');
    var t = document.getElementById(this.id + '__to');
    if (f) { f.value = slider.result.from; setBoxError(f, null); }
    if (t) { t.value = slider.result.to; setBoxError(t, null); }
  });

  // Server-driven aria-invalid / aria-describedby for form fields (WCAG 3.3.1).
  if (window.Shiny && Shiny.addCustomMessageHandler) {
    Shiny.addCustomMessageHandler('set_aria_invalid', function (msg) {
      Object.keys(msg.fields).forEach(function (id) {
        var el = document.getElementById(id);
        if (!el) return;
        if (msg.fields[id]) {
          el.setAttribute('aria-invalid', 'true');
          el.setAttribute('aria-describedby', msg.describedby);
        } else {
          el.removeAttribute('aria-invalid');
          el.removeAttribute('aria-describedby');
        }
      });
    });
  }
});
"""

OSM_FETCH_JS = """
document.addEventListener('DOMContentLoaded', function () {
  if (!(window.Shiny && Shiny.addCustomMessageHandler)) return;
  var TRANSIENT = [429, 502, 503, 504];
  var current = null;   // AbortController for the in-flight request

  function sleep(ms, signal) {
    return new Promise(function (resolve, reject) {
      var t = setTimeout(resolve, ms);
      signal.addEventListener('abort', function () {
        clearTimeout(t); reject(new Error('aborted'));
      }, { once: true });
    });
  }

  // One HTTP attempt. Returns {data} on success, else {retry, error}.
  async function attempt(url, body, timeoutMs, signal) {
    var ctl = new AbortController();
    var onAbort = function () { ctl.abort(); };
    signal.addEventListener('abort', onAbort, { once: true });
    var timer = setTimeout(function () { ctl.abort(); }, timeoutMs);
    try {
      var r = await fetch(url, {
        method: 'POST', body: body, signal: ctl.signal,
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' } });
      var text = await r.text();
      if (!r.ok) {
        return { retry: TRANSIENT.indexOf(r.status) >= 0, error: 'HTTP ' + r.status };
      }
      var data;
      try { data = JSON.parse(text); }
      catch (e) { return { retry: true, error: 'server returned an error page' }; }
      // Overpass reports query timeouts / overload in "remark" with partial
      // data. Never treat that as a complete answer.
      if (data.remark && /error|timed out/i.test(data.remark)) {
        return { retry: true, error: data.remark };
      }
      return { data: data };
    } catch (e) {
      if (signal.aborted) throw e;
      return { retry: true, error: 'no response' };
    } finally {
      clearTimeout(timer);
      signal.removeEventListener('abort', onAbort);
    }
  }

  // Retry one mirror with exponential backoff (+ jitter) until the deadline.
  async function mirror(url, msg, signal, deadline) {
    var body = 'data=' + encodeURIComponent(msg.query), wait = 2000, last = '';
    while (Date.now() < deadline) {
      var left = deadline - Date.now();
      var res = await attempt(url, body, Math.min(msg.attempt_timeout_s * 1000, left), signal);
      if (res.data) return res.data;
      last = res.error;
      if (!res.retry) break;
      left = deadline - Date.now();
      if (left <= 0) break;
      await sleep(Math.min(wait + Math.random() * 500, left), signal);
      wait = Math.min(wait * 2, 16000);
    }
    throw new Error(url + ': ' + last);
  }

  // Staggered mirrors; a mirror that gives up early brings in the next now.
  function hedged(msg, signal) {
    var deadline = Date.now() + msg.deadline_s * 1000;
    return new Promise(function (resolve, reject) {
      var n = msg.urls.length, started = 0, failed = 0, done = false, errors = [];
      function start() {
        if (done || started >= n) return;
        var url = msg.urls[started++];
        mirror(url, msg, signal, deadline).then(function (d) {
          if (!done) { done = true; resolve(d); }
        }, function (e) {
          errors.push(String(e.message || e));
          if (signal.aborted) { done = true; reject(e); return; }
          if (++failed === n) { done = true; reject(new Error(errors.join('; '))); }
          else start();
        });
      }
      start();
      for (var i = 1; i < n; i++) setTimeout(start, i * msg.hedge_s * 1000);
    });
  }

  Shiny.addCustomMessageHandler('osm_fetch', function (msg) {
    if (current) current.abort();          // newest request supersedes
    var ctl = current = new AbortController();
    hedged(msg, ctl.signal).then(function (data) {
      if (ctl.signal.aborted) return;
      var rows = [];
      (data.elements || []).forEach(function (el) {
        var c = (el.lat !== undefined) ? el : el.center;
        if (!c) return;
        var t = el.tags || {};
        rows.push([c.lat, c.lon, t.name || 'Facility', t.amenity || 'healthcare']);
      });
      Shiny.setInputValue('osm_result', { id: msg.id, ok: true, rows: rows },
                          { priority: 'event' });
    }, function (err) {
      if (ctl.signal.aborted) return;
      Shiny.setInputValue('osm_result',
        { id: msg.id, ok: false, error: String(err.message || err) },
        { priority: 'event' });
    });
  });
});
"""

LEGEND_HTML = (
    '<div style="display:flex;flex-wrap:wrap;row-gap:4px;font-size:0.85em;'
    'margin-top:8px;border-top:1px solid #eee;padding-top:6px;">'
    + "".join(_swatch(col, band, shp) for band, (col, shp) in BAND_STYLE.items())
    + _swatch(NO_SCORE_STYLE[0], "No score column", NO_SCORE_STYLE[1])
    + _swatch("blue", "Case location")
    + _swatch("purple", "OSM facility")
    + "</div>"
)

# ---------------------------------------------------------------- state
facdf = reactive.value(pd.DataFrame())
case_location = reactive.value(None)   # {"lat","lon","id"} — set by button only
coord_errors = reactive.value([])      # inline validation messages (WCAG 3.3.1)
osm_cache = reactive.value({"lat": None, "lon": None, "radius": 0,
                            "data": pd.DataFrame(), "loading": False})

# ---------------------------------------------------------------- calcs
@reactive.calc
def column_map():
    try:
        lat_col, lon_col = input.lat_col(), input.long_col()
    except Exception:                       # dynamic inputs not rendered yet
        return None
    if not lat_col or not lon_col:
        return None
    try:
        id_col = input.id_col()
    except Exception:
        id_col = None
    try:
        score_col = input.score_col()
    except Exception:
        score_col = None
    if score_col == "(none)":
        score_col = None
    try:
        date_col = input.date_col()
    except Exception:
        date_col = None
    if date_col == "(none)":
        date_col = None
    return {"id": id_col, "lat": lat_col, "lon": lon_col,
            "score": score_col, "date": date_col}


@reactive.calc
def cleaned_facility_data():
    """Valid-coordinate rows with distance. Returns (df, n_invalid_rows)."""
    df, loc, cols = facdf.get(), case_location.get(), column_map()
    if df.empty or loc is None or cols is None:
        return pd.DataFrame(), 0
    out = df.copy()
    out[cols["lat"]] = pd.to_numeric(out[cols["lat"]], errors="coerce")
    out[cols["lon"]] = pd.to_numeric(out[cols["lon"]], errors="coerce")
    valid = out[cols["lat"]].notna() & out[cols["lon"]].notna()
    n_invalid = int((~valid).sum())
    out = out[valid]
    if out.empty:
        return out, n_invalid
    out["distance"] = haversine(loc["lat"], loc["lon"],
                                out[cols["lat"]].values,
                                out[cols["lon"]].values)
    return out, n_invalid


@reactive.calc
def deduplicated_data():
    """One row per facility (by ID). When a date column is mapped, the most
    recent assessment wins; otherwise the first occurrence is kept.
    Returns (df, n_duplicate_rows_collapsed)."""
    df, _ = cleaned_facility_data()
    if df.empty:
        return df, 0
    cols = column_map() or {}
    id_col = cols.get("id")
    if not id_col or id_col not in df.columns:
        return df, 0                       # no ID → nothing to dedup on
    work = df.copy()
    date_col = cols.get("date")
    if date_col and date_col in work.columns:
        work["_asmt_date"] = pd.to_datetime(work[date_col], errors="coerce")
        # most-recent first; NaT sorts last so a dated row beats an undated one
        work = work.sort_values("_asmt_date", ascending=False, na_position="last")
    n_before = len(work)
    work = work.drop_duplicates(subset=[id_col], keep="first")
    n_dupes = n_before - len(work)
    return work.drop(columns=["_asmt_date"], errors="ignore"), n_dupes


@reactive.calc
def get_ring_data():
    """Deduped facilities within radius, under max score (parent constraints).
    Unscored facilities are kept or dropped per the 'include_unscored' toggle;
    a missing score is treated as unknown, never as 'above the max'."""
    df, _ = deduplicated_data()
    if df.empty:
        return df
    cols = column_map()
    mask = df["distance"] <= input.radius()
    if cols and cols["score"] and cols["score"] in df.columns:
        s = pd.to_numeric(df[cols["score"]], errors="coerce")
        keep = s <= float(input.score_max())
        if input.include_unscored():
            keep |= s.isna()
        mask &= keep
    out = df[mask]
    return out.assign(distance=out["distance"].round(2))


@reactive.calc
def available_numeric_cols():
    """Numeric columns offered in the numeric-filter picker (deduped bounds)."""
    df, _ = deduplicated_data()
    if df.empty:
        return []
    cols = column_map() or {}
    skip = {cols.get("lat"), cols.get("lon"), cols.get("id"),
            cols.get("date"), "distance"}
    out = []
    for c in df.select_dtypes(include=[np.number]).columns:
        if c in skip:
            continue
        if pd.to_numeric(df[c], errors="coerce").dropna().nunique() > 1:
            out.append(c)
    return out


@reactive.calc
def available_categorical_cols():
    """Low-cardinality text columns offered in the category-filter picker."""
    df, _ = deduplicated_data()
    if df.empty:
        return []
    cols = column_map() or {}
    skip = {cols.get("lat"), cols.get("lon"), cols.get("id"),
            cols.get("date"), "distance"}
    out = []
    for c in df.select_dtypes(include=["object", "string", "category"]).columns:
        if c in skip:
            continue
        if 1 < df[c].nunique(dropna=True) <= MAX_CATEGORY_LEVELS:
            out.append(c)
    return out


@reactive.calc
def display_data():
    """Ring data after the picked column filters. Drives map/stats/download."""
    df = get_ring_data()
    if df.empty:
        return df

    # categorical multi-selects
    for c in (input.cat_picker() or ()):
        try:
            sel = input[f"cat_{_slug(c)}"]()
        except Exception:
            continue
        if sel:
            df = df[df[c].astype(str).isin(list(sel))]

    # numeric range sliders (keep NaN so an untouched filter never drops rows
    # for missing values in an unrelated column)
    for c in (input.num_picker() or ()):
        try:
            lo, hi = input[f"num_{_slug(c)}"]()
        except Exception:
            continue
        v = pd.to_numeric(df[c], errors="coerce")
        df = df[v.between(lo, hi) | v.isna()]

    return df

@reactive.calc
def unscored_in_radius():
    """Number of deduped, in-radius facilities with no usable score.
    Independent of the include_unscored toggle (so we can report hidden ones)."""
    df, _ = deduplicated_data()
    cols = column_map()
    if (df.empty or not cols or not cols["score"]
            or cols["score"] not in df.columns):
        return 0
    s = pd.to_numeric(df[cols["score"]], errors="coerce")
    return int(((df["distance"] <= input.radius()) & s.isna()).sum())

@reactive.calc
def plotted_osm_data():
    """OSM rows actually drawn: within radius AND not co-located (<100m) with a
    displayed facility. Both the map and the stats read this, so counts match."""
    osm = get_osm_data()
    if osm.empty:
        return osm
    ring = display_data()
    cols = column_map() or {}
    if ring.empty or not cols.get("lat") or cols["lat"] not in ring.columns:
        return osm
    lats = ring[cols["lat"]].values
    lons = ring[cols["lon"]].values
    if len(lats) == 0:
        return osm
    olats, olons = osm["lat"].values, osm["lon"].values
    d = haversine(olats[:, None], olons[:, None], lats[None, :], lons[None, :])
    return osm[d.min(axis=1) >= 0.1]


@reactive.calc
def selected_rows():
    try:
        return results.data_view(selected=True)
    except Exception:
        return pd.DataFrame()


@reactive.calc
def get_osm_data():
    if not input.osm():
        return pd.DataFrame()
    df = osm_cache.get()["data"]
    if df.empty:
        return df
    return df[df["distance"] <= input.radius()]


@reactive.calc
def osm_loading():
    return osm_cache.get()["loading"]

# ---------------------------------------------------------------- OSM fetch
# The browser performs the Overpass request (OSM_FETCH_JS) and reports back via
# input.osm_result. Only the latest request id is accepted; older ones are stale.
_osm_req = {"id": 0, "pending": None}   # per session (Express runs per session)


def _apply_osm(lat, lon, radius, result):
    osm_cache.set({"lat": lat, "lon": lon, "radius": radius,
                   "data": process_osm_result(result, lat, lon, radius),
                   "loading": False})


async def _start_osm_fetch(loc, radius_km):
    bucket = osm_bucket_km(radius_km)
    lat_r, lon_r = round(loc["lat"], 2), round(loc["lon"], 2)
    # +1.5 km pad covers the ≤~0.8 km offset introduced by rounding.
    radius_m = int(bucket * 1000 + 1500)
    key = (lat_r, lon_r, radius_m)
    if key in _osm_raw_cache:                      # already fetched this session
        _osm_req["pending"] = None
        _apply_osm(loc["lat"], loc["lon"], bucket, _osm_raw_cache[key])
        return
    with reactive.isolate():
        prev = osm_cache.get()
    same_place = (prev["lat"], prev["lon"]) == (loc["lat"], loc["lon"])
    # Keep the current markers on screen while a larger radius loads.
    osm_cache.set({"lat": loc["lat"], "lon": loc["lon"],
                   "radius": prev["radius"] if same_place else 0,
                   "data": prev["data"] if same_place else pd.DataFrame(),
                   "loading": True})
    _osm_req["id"] += 1
    _osm_req["pending"] = {"id": _osm_req["id"], "lat": loc["lat"],
                           "lon": loc["lon"], "radius": bucket, "key": key}
    await get_current_session().send_custom_message("osm_fetch", {
        "id": _osm_req["id"], "query": overpass_query(lat_r, lon_r, radius_m),
        "urls": list(OVERPASS_URLS), "hedge_s": OVERPASS_HEDGE_S,
        "attempt_timeout_s": OVERPASS_TIMEOUT_S,
        "deadline_s": OVERPASS_DEADLINE_S})


@reactive.effect
@reactive.event(input.osm_result)
async def receive_osm_result():
    msg = input.osm_result() or {}
    pend = _osm_req["pending"]
    if pend is None or msg.get("id") != pend["id"]:
        return                                     # superseded request
    _osm_req["pending"] = None
    loc = case_location.get()
    if loc is None or (loc["lat"], loc["lon"]) != (pend["lat"], pend["lon"]):
        return                                     # location changed meanwhile
    if not msg.get("ok"):
        ui.notification_show(
            "OpenStreetMap servers are busy or unreachable — try "
            "'Refresh OSM' in a moment.", type="warning", duration=6)
        osm_cache.set({**osm_cache.get(), "loading": False})
        return
    result = parse_osm_rows(msg.get("rows"))
    _osm_raw_cache[pend["key"]] = result
    _apply_osm(pend["lat"], pend["lon"], pend["radius"], result)
    if input.osm() and input.radius() > pend["radius"]:
        await _start_osm_fetch(loc, input.radius())   # slider moved past bucket


@reactive.effect
@reactive.event(case_location, input.osm, input.radius)
async def trigger_osm_fetch():
    if not input.osm():
        return
    loc = case_location.get()
    if loc is None:
        return
    cache = osm_cache.get()
    if (cache["lat"] == loc["lat"] and cache["lon"] == loc["lon"]
            and (cache["loading"] or cache["radius"] >= input.radius())):
        return   # already fetched (or fetching) enough for this radius
    await _start_osm_fetch(loc, input.radius())


@reactive.effect
@reactive.event(input.refresh_osm)
async def manual_osm_refresh():
    loc = case_location.get()
    if loc is None:
        ui.notification_show("Set a case location first.", type="warning")
        return
    if not input.osm():
        ui.update_checkbox("osm", value=True)   # refreshing implies wanting OSM
    ui.notification_show("Refreshing OpenStreetMap facilities…", duration=3)
    _osm_raw_cache.clear()
    osm_cache.set({"lat": None, "lon": None, "radius": 0,
                   "data": pd.DataFrame(), "loading": False})
    await _start_osm_fetch(loc, input.radius())

@reactive.extended_task
async def geocode_async(query):
    """Resolve a place/address to coordinates via OSM Nominatim."""
    try:
        url = NOMINATIM_URL + "?" + urllib.parse.urlencode(
            {"q": query, "format": "json", "limit": 1})
        hits = json.loads(await _http_text(url, timeout=15))
        if not hits:
            return None
        return {"lat": float(hits[0]["lat"]), "lon": float(hits[0]["lon"]),
                "query": query}
    except Exception:
        return None

@reactive.effect
@reactive.event(input.geo_go)
def _run_geocode():
    q = (input.geo_search() or "").strip()
    if not q:
        return
    ui.notification_show("Searching…", duration=2)
    geocode_async(q)


@reactive.effect
def _apply_geocode():
    res = geocode_async.result()             # SilentException before first run
    if res is None:
        ui.notification_show("Location not found — try a more specific search.",
                             type="warning")
        return
    # populate the manual fields (nice for verification) and commit the location
    ui.update_text("lat", value=f"{res['lat']:.6f}")
    ui.update_text("long", value=f"{res['lon']:.6f}")
    cid = (input.case_id() or "").strip() or res["query"]
    if not (input.case_id() or "").strip():
        ui.update_text("case_id", value=res["query"])
    case_location.set({"lat": res["lat"], "lon": res["lon"], "id": cid})
    ui.notification_show(
        f"Centered on {res['lat']:.5f}, {res['lon']:.5f} — verify on the map.",
        duration=5)

# ---------------------------------------------------------------- workflow
@reactive.effect
@reactive.event(input.process)
def load_data():
    fi = input.csv()
    if not fi:
        ui.notification_show("Choose a CSV file first.", type="warning")
        return
    try:
        df = pd.read_csv(fi[0]["datapath"])
    except Exception as e:
        ui.notification_show(f"Could not read CSV: {e}", type="error")
        return
    facdf.set(df)
    ui.notification_show(
        f"Loaded {len(df):,} rows × {df.shape[1]} columns. "
        "Now set the case location above the map.", duration=6)


@reactive.effect
@reactive.event(input.save_case_headers)
async def save_location():
    errors, bad = [], {"lat": False, "long": False}
    coords = {}
    for fid, name, lim, eg in (("lat", "Latitude", 90, "39.7392"),
                               ("long", "Longitude", 180, "-104.9903")):
        raw = (input[fid]() or "").strip()
        try:
            val = float(raw)
        except ValueError:
            errors.append(f"{name} must be a number, for example {eg}."
                          if raw else f"{name} is required.")
            bad[fid] = True
            continue
        if not -lim <= val <= lim:
            errors.append(f"{name} must be between -{lim} and {lim}.")
            bad[fid] = True
            continue
        coords[fid] = val
    coord_errors.set(errors)
    await get_current_session().send_custom_message(
        "set_aria_invalid", {"fields": bad, "describedby": "coord_error"})
    if errors:
        return
    case_location.set({"lat": coords["lat"], "lon": coords["long"],
                       "id": (input.case_id() or "Case")})


@reactive.effect
def _populate_pickers():
    """Refill filter-column pickers whenever the underlying data changes."""
    ui.update_selectize("num_picker", choices=available_numeric_cols())
    ui.update_selectize("cat_picker", choices=available_categorical_cols())


@reactive.effect
@reactive.event(input.clear_filters)
def clear_all_filters():
    ui.update_selectize("num_picker", selected=[])
    ui.update_selectize("cat_picker", selected=[])

# ---------------------------------------------------------------- UI
# CDC branding: page_fn wraps Shiny's sidebar page in the TP5 header/footer;
# the header carries the app title as the page's <h1>.
ui.page_opts(title="IPC Ring Mapper", fillable=False, lang="en",
             page_fn=cdc_branding.page_fn)
ui.head_content(*cdc_branding.head_tags(),
                ui.tags.style(A11Y_CSS), ui.tags.script(A11Y_JS),
                ui.tags.script(OSM_FETCH_JS))

# ---- sidebar: facility data only ----
with ui.sidebar(width=340):
    ui.h2("Facility Data", class_="h5")
    ui.input_file("csv", "Facility CSV file", accept=".csv")
    ui.input_action_button("process", "Process", class_="btn-primary w-100")

    @render.ui
    @reactive.event(input.process)
    def controls_mapping():
        df = facdf.get()
        if df.empty:
            return None
        cols = df.columns.tolist()
        nums = df.select_dtypes(include=[np.number]).columns.tolist()
        return core_ui.TagList(
            core_ui.hr(),
            core_ui.input_select("id_col", "ID column", cols,
                                 selected=_guess(cols, "id", "name")),
            core_ui.input_select("lat_col", "Latitude", nums,
                                 selected=_guess(nums, "lat")),
            core_ui.input_select("long_col", "Longitude", nums,
                                 selected=_guess(nums, "lon", "lng")),
            core_ui.input_select("score_col", "Score (optional)",
                                 ["(none)"] + nums),
            core_ui.input_select("date_col", "Assessment date (optional)",
                                 ["(none)"] + cols,
                                 selected=_guess(["(none)"] + cols,
                                                 "date", "assess")),
        )

    @render.text
    def file_summary():
        df = facdf.get()
        if df.empty:
            return "No file loaded."
        return f"{len(df):,} rows × {df.shape[1]} columns loaded."

# ---- case location + map options, visible above the map ----
with ui.card(fill=False, class_="mb-3"):
    ui.card_header(ui.h2("Case Location"))

    ui.input_text("geo_search", "Search by address or place name",
                  placeholder="e.g. Denver Health, Denver CO",
                  width="100%")
    ui.input_action_button("geo_go", "🔍 Search & center",
                           class_="btn-secondary mb-2")
    ui.tags.small("— or enter coordinates manually —", class_="text-muted")

    with ui.layout_column_wrap(width="240px", fill=False):
        ui.input_text("case_id", "Case ID", placeholder="e.g. C-1042")
        ui.input_text("lat", "Latitude", placeholder="39.7392")
        ui.input_text("long", "Longitude", placeholder="-104.9903")
    ui.input_action_button("save_case_headers", "Set Location",
                           class_="btn-primary", width="220px")

    @render.ui
    def coord_error():
        errs = coord_errors.get()
        if not errs:
            return None
        return core_ui.div(
            core_ui.tags.strong("Location not set: "), " ".join(errs),
            role="alert", class_="text-danger mt-2")

with ui.card(fill=False, class_="mb-3"):
    ui.card_header(ui.h2("Map Options"))
    with ui.layout_column_wrap(width="280px", fill=False):
        slider_with_box("radius", "Radius (km)", 0.5, OSM_FETCH_RADIUS_KM, 1,
                        step=0.5)

        with ui.div():
            slider_with_box("score_max", "Max facility score", 0, 100, 100,
                            step=1)
            # Only shown when a real score column is mapped. The JS condition
            # is evaluated client-side, so it works identically in shinylive.
            with ui.panel_conditional(
                "input.score_col && input.score_col !== '(none)'"
            ):
                ui.input_checkbox("include_unscored",
                                  "Include unscored facilities", True)

        with ui.div(class_="d-flex flex-column justify-content-center h-100"):
            ui.input_checkbox("osm", "Include OSM facilities", True)
            ui.input_action_button("refresh_osm", "Refresh OSM",
                                   class_="btn-sm btn-secondary mt-2")

# ---- summary + legend (own card so map re-renders don't flash it) ----
with ui.card(fill=False, class_="mb-3"):
    ui.card_header(ui.h2("Summary"))

    @render.text
    def mapping_stats():
        loc = case_location.get()
        if loc is None:
            return ("Set a case location above to draw the ring and show nearby "
                    "OSM facilities. Uploading facility data is optional.")
        osm_status = ("loading…" if osm_loading()
                      else str(len(plotted_osm_data())))
        cols = column_map()
        if cols is None or facdf.get().empty:      # OSM-only mode
            return (f"No facility file loaded — showing OSM facilities only. | "
                    f"OSM on map: {osm_status}")
        try:
            _, n_invalid = cleaned_facility_data()
            deduped, n_dupes = deduplicated_data()
            notes = []
            if n_invalid:
                notes.append(f"{n_invalid} invalid-coordinate rows dropped")
            if n_dupes:
                notes.append(f"{n_dupes} duplicate facility rows collapsed")
            note = f" ({'; '.join(notes)})" if notes else ""

            n_unscored = unscored_in_radius()
            unscored_txt = ""
            if n_unscored:
                state = "shown" if input.include_unscored() else "HIDDEN"
                unscored_txt = f" | Unscored in radius: {n_unscored} ({state})"

            return (f"Facilities: {len(deduped)}{note} | "
                    f"In radius: {len(get_ring_data())}{unscored_txt} | "
                    f"On map (after filters): {len(display_data())} | "
                    f"OSM on map: {osm_status}")
        except Exception:
            return "Updating…"
            
    ui.HTML(LEGEND_HTML)

# ---- map ----
with ui.card(full_screen=True, height="560px"):
    ui.card_header(ui.h2("Map"))

    # Explicit container so the map is NOT a live region: Shiny marks outputs
    # aria-live="polite" by default, which would re-announce on every redraw.
    with ui.hold():
        @render.ui
        def map_display():
            loc = case_location.get()
            if loc is None:
                return core_ui.div(
                    "The map will appear once a case location is set.",
                    class_="text-muted p-3")
            cols = column_map()   # may be None when no facility file is loaded — that's fine
            try:
                m = folium.Map(location=[loc["lat"], loc["lon"]], zoom_start=12)
                # title= gives the focusable case pin an accessible name.
                folium.Marker([loc["lat"], loc["lon"]], tooltip=loc["id"],
                              title=f"Case location {loc['id']}",
                              icon=folium.Icon(color="blue", icon="user")).add_to(m)
                folium.Circle([loc["lat"], loc["lon"]],
                              radius=input.radius() * 1000,
                              color="red", fill=False).add_to(m)

                # ---- uploaded facilities (only when a file is mapped) ----
                ring = display_data()
                if (cols is not None and not ring.empty
                        and cols["lat"] in ring.columns and "distance" in ring.columns):
                    lats = ring[cols["lat"]].values
                    lons_arr = ring[cols["lon"]].values
                    dists = ring["distance"].values
                    ids = (ring[cols["id"]].values
                           if cols["id"] and cols["id"] in ring.columns
                           else np.arange(len(ring)))

                    if cols["score"] and cols["score"] in ring.columns:
                        scores = pd.to_numeric(ring[cols["score"]],
                                               errors="coerce").values
                        bands = [score_band(sc) for sc in scores]
                        styles = [BAND_STYLE[bd] for bd in bands]
                        labels = [
                            (f"{ids[i]}: {scores[i]:.1f}, {bands[i]} ({dists[i]:.2f} km)"
                             if not pd.isna(scores[i])
                             else f"{ids[i]}: unscored ({dists[i]:.2f} km)")
                            for i in range(len(ring))]
                    else:
                        styles = [NO_SCORE_STYLE] * len(ring)
                        labels = [f"{ids[i]} ({dists[i]:.2f} km)"
                                  for i in range(len(ring))]

                    container = (MarkerCluster().add_to(m)
                                 if len(ring) > CLUSTER_THRESHOLD else m)
                    for i in range(len(ring)):
                        color, shape = styles[i]
                        # keyboard=False: hundreds of tab stops inside the map would
                        # be a trap; the Facilities table is the keyboard equivalent.
                        folium.Marker(
                            [lats[i], lons_arr[i]], tooltip=labels[i], keyboard=False,
                            icon=folium.DivIcon(html=shape_svg(shape, color),
                                                icon_size=(14, 14),
                                                icon_anchor=(7, 7)),
                        ).add_to(container)

                    # table row selection -> bold highlight ring
                    sel = selected_rows()
                    if not sel.empty and cols["lat"] in sel.columns:
                        for _, row in sel.iterrows():
                            folium.CircleMarker(
                                [row[cols["lat"]], row[cols["lon"]]],
                                radius=11, color="#000", weight=3, fill=False,
                                tooltip="Selected in table",
                            ).add_to(m)

                # ---- OSM facilities (always drawn when a location is set) ----
                for _, row in plotted_osm_data().iterrows():
                    folium.CircleMarker(
                        [row["lat"], row["lon"]], radius=5, color="purple",
                        fill=True, fill_opacity=0.7,
                        tooltip=f"OSM: {row['name']} ({row['amenity']})",
                    ).add_to(m)

                # Own iframe (not folium's _repr_html_) so it has an accessible
                # name (WCAG 2.4.1/4.1.2) and no hidden "Trust Notebook" text.
                n_fac = len(ring) if cols is not None else 0
                title = (f"Map of {n_fac} uploaded facilities and "
                         f"{len(plotted_osm_data())} OpenStreetMap facilities "
                         f"within {input.radius():g} km of case {loc['id']}")
                return core_ui.TagList(
                    core_ui.tags.iframe(
                        srcdoc=accessible_map_html(m, title), title=title,
                        style="width:100%;height:440px;border:0;",
                        **{"aria-describedby": "map_text_note"}),
                    core_ui.tags.p(
                        "Every point on this map is also listed in the "
                        "Facilities and OpenStreetMap facilities tables below.",
                        id="map_text_note", class_="small text-muted mt-2 mb-0"))
            except Exception:
                traceback.print_exc()          # full detail goes to the server log
                return core_ui.div(
                    core_ui.tags.strong("The map could not be drawn. "),
                    "Check that the latitude and longitude columns contain "
                    "valid decimal-degree values, then try again.",
                    role="alert", class_="text-danger p-3")

    core_ui.output_ui("map_display", **{"aria-live": "off"})

# ---- filters + table ----
with ui.card(full_screen=True):                 # no fixed height → no overlap
    ui.card_header(ui.h2("Facilities"))

    with ui.accordion(id="filter_panel", open="filters"):
        with ui.accordion_panel("🔍 Filters", value="filters"):
            with ui.layout_columns(col_widths=[6, 6]):
                ui.input_selectize("num_picker", "Numeric filters (max 3)",
                                   choices=[], multiple=True,
                                   options={"maxItems": 3,
                                            "placeholder": "select columns…"})

                ui.input_selectize("cat_picker", "Category filters (max 3)",
                                   choices=[], multiple=True,
                                   options={"maxItems": 3,
                                            "placeholder": "select columns…"})
    
                @render.ui
                def numeric_filters():
                    picks = input.num_picker() or ()
                    if not picks:
                        return None
                    df, _ = deduplicated_data()
                    items = []
                    with reactive.isolate():
                        for c in picks:
                            s = pd.to_numeric(df[c], errors="coerce").dropna()
                            if s.empty:
                                continue
                            lo = math.floor(float(s.min()))
                            hi = math.ceil(float(s.max()))
                            if hi <= lo:
                                hi = lo + 1
                            try:
                                cur = input[f"num_{_slug(c)}"]()
                                val = (max(lo, min(cur[0], hi)),
                                       min(hi, max(cur[1], lo)))
                            except Exception:
                                val = (lo, hi)
                            items.append(core_ui.div(
                                slider_with_box(f"num_{_slug(c)}", c,
                                                lo, hi, val),
                                style="flex:1 1 260px; min-width:260px;"))
                    return core_ui.div(*items, class_="d-flex flex-wrap gap-3")
            
                @render.ui
                def category_filters():
                    picks = input.cat_picker() or ()
                    if not picks:
                        return None
                    df, _ = deduplicated_data()
                    items = []
                    with reactive.isolate():
                        for c in picks:
                            choices = sorted(df[c].dropna().astype(str)
                                             .unique().tolist())
                            try:
                                prior = list(input[f"cat_{_slug(c)}"]())
                            except Exception:
                                prior = []
                            items.append(core_ui.div(
                                core_ui.input_selectize(
                                    f"cat_{_slug(c)}", c, choices=choices,
                                    multiple=True, selected=prior,
                                    options={"placeholder": "All values"}),
                                style="flex:1 1 240px; min-width:240px;"))
                    return core_ui.div(*items, class_="d-flex flex-wrap gap-3")
    
                ui.input_action_button("clear_filters", "Clear all filters",
                                       class_="btn-warning btn-sm mt-2")

            @render.text
            def filter_summary():
                n_ring, n_show = len(get_ring_data()), len(display_data())
                bits = []
                for c in (input.cat_picker() or ()):
                    try:
                        sel = input[f"cat_{_slug(c)}"]()
                    except Exception:
                        continue
                    if sel:
                        bits.append(f"{c}: {len(sel)} selected")
                for c in (input.num_picker() or ()):
                    try:
                        lo, hi = input[f"num_{_slug(c)}"]()
                    except Exception:
                        continue
                    bits.append(f"{c}: {lo:g}–{hi:g}")
                if unscored_in_radius() and not input.include_unscored():
                    bits.append("unscored hidden")
                active = " · ".join(bits) if bits else "no column filters active"
                return (f"Showing {n_show} of {n_ring} in-radius facilities "
                        f"— {active}")

    # Download button in its own right-aligned row ABOVE the table (normal
    # document flow, so it can't overlap the grid rows).
    with ui.div(class_="d-flex justify-content-end mb-2"):
        @render.download(label="⬇ Download filtered CSV",
                         filename="facilities_filtered.csv")
        def dl():
            yield display_data().to_csv(index=False)

    @render.data_frame
    def results():
        if case_location.get() is None:
            df = facdf.get()
            return render.DataGrid(df.head(PREVIEW_ROWS), height="360px",
                                   width="100%")
        df = display_data()
        if df.empty:
            return render.DataGrid(pd.DataFrame())
        cols = column_map()
        if cols["score"] and cols["score"] in df.columns:
            df = df.copy()
            df["Score band"] = [score_band(v) for v in
                                pd.to_numeric(df[cols["score"]], errors="coerce")]
        front = [c for c in [cols["id"], cols["score"], "Score band",
                             cols["date"], "distance"]
                 if c and c in df.columns]
        df = df[front + [c for c in df.columns if c not in front]]
        return render.DataGrid(df, filters=False, height="360px",
                               width="100%", selection_mode="rows")


# ---- OSM facilities as text (Section 508: map points must exist as text) ----
with ui.card(full_screen=True):
    ui.card_header(ui.h2("OpenStreetMap facilities"))

    @render.text
    def osm_table_note():
        if case_location.get() is None:
            return "Set a case location to list nearby OpenStreetMap facilities."
        if not input.osm():
            return "OpenStreetMap facilities are turned off in Map Options."
        if osm_loading():
            return "Loading OpenStreetMap facilities…"
        n = len(plotted_osm_data())
        return (f"{n} OpenStreetMap facilities within {input.radius():g} km "
                "(excluding any at the same location as an uploaded facility).")

    @render.data_frame
    def osm_results():
        osm = plotted_osm_data()
        if osm.empty:
            return render.DataGrid(pd.DataFrame())
        out = pd.DataFrame({
            "Name": osm["name"].values,
            "Type": osm["amenity"].values,
            "Distance (km)": osm["distance"].round(2).values,
        }).sort_values("Distance (km)", ignore_index=True)
        return render.DataGrid(out, height="300px", width="100%")
