"""Folium map with two-layer, viewport-aware rendering.

Layer A  ~300 'VIP' CircleMarkers added in Python (NN, Top-K, Selected, Range, Search).
Layer B  bulk sample serialised as compact JSON and managed client-side:
         marker objects are created once, then diffed against the padded viewport
         on whenReady / moveend / zoomend and added/removed in batches.
"""
from __future__ import annotations

import html
import json
import math
import urllib.request
from urllib.parse import quote

import folium
from branca.element import MacroElement
from folium.plugins import MarkerCluster
from jinja2 import Template

COLORS = {"nn": "#ef4444", "knn": "#10b981", "selected": "#f59e0b",
          "range": "#3b82f6", "search": "#8b5cf6"}

CLUSTER_ICON_JS = """
function(cluster) {
  var n = cluster.getChildCount();
  var c, s;
  if (n >= 1000000)      { c = '#7B2FFF'; s = 64; }
  else if (n >= 100000)  { c = '#9333ea'; s = 56; }
  else if (n >= 10000)   { c = '#6366f1'; s = 50; }
  else if (n >= 1000)    { c = '#3b82f6'; s = 44; }
  else if (n >= 100)     { c = '#0ea5e9'; s = 38; }
  else if (n >= 10)      { c = '#06b6d4'; s = 32; }
  else                   { c = '#10b981'; s = 28; }
  var t;
  if (n >= 1000000)      { t = (n / 1000000).toFixed(1).replace(/\\.0$/, '') + 'M'; }
  else if (n >= 1000)    { t = (n / 1000).toFixed(1).replace(/\\.0$/, '') + 'k'; }
  else                   { t = String(n); }
  return L.divIcon({
    html: '<div style="width:' + s + 'px;height:' + s + 'px;border-radius:50%;background:' + c +
          ';border:2px solid rgba(255,255,255,.85);box-shadow:0 0 10px ' + c +
          ';display:flex;align-items:center;justify-content:center;color:#fff;font:700 ' +
          (s > 40 ? 13 : 11) + 'px Inter,Arial,sans-serif;">' + t + '</div>',
    className: 'proxeat-cluster',
    iconSize: L.point(s, s)
  });
}
"""


class BulkLayer(MacroElement):
    """Viewport-diffing bulk marker layer (see module docstring)."""
    _template = Template("""
    {% macro script(this, kwargs) %}
    (function () {
      var map = {{ this._parent.get_name() }};
      var mcg = {{ this.cluster_name }};
      var data = {{ this.data_json }};
      var n = data.length, markers = new Array(n), on = new Uint8Array(n);
      for (var i = 0; i < n; i++) {
        var d = data[i];
        var m = L.circleMarker([d[0], d[1]], {radius: 4, color: '#c4b5fd', weight: 1,
                                              fillColor: '#7B2FFF', fillOpacity: 0.85});
        m.bindTooltip('<b>' + d[2] + '</b><br>' + Number(d[3]).toFixed(2) + ' km away', {sticky: true});
        markers[i] = m;
      }
      function sync() {
        var b = map.getBounds().pad(0.3), add = [], rem = [];
        for (var i = 0; i < n; i++) {
          var inside = b.contains(markers[i].getLatLng());
          if (inside && !on[i]) { add.push(markers[i]); on[i] = 1; }
          else if (!inside && on[i]) { rem.push(markers[i]); on[i] = 0; }
        }
        if (rem.length) { mcg.removeLayers(rem); }
        if (add.length) { mcg.addLayers(add); }
      }
      map.whenReady(sync);
      map.on('moveend', sync);
      map.on('zoomend', sync);

      var hull = null;
      function clearHull() { if (hull) { map.removeLayer(hull); hull = null; } }
      mcg.on('clustermouseover', function (ev) {
        clearHull();
        var pts = ev.layer.getConvexHull();
        if (pts && pts.length >= 3) {
          hull = L.polygon(pts, {color: '#a855f7', weight: 2, dashArray: '6 6',
                                 fillColor: '#7B2FFF', fillOpacity: 0.15, interactive: false}).addTo(map);
        }
      });
      mcg.on('clustermouseout', clearHull);
      mcg.on('clusterclick', clearHull);
      map.on('zoomstart', clearHull);
    })();
    {% endmacro %}
    """)

    def __init__(self, cluster_name: str, bulk_rows: list):
        super().__init__()
        self._name = "BulkLayer"
        self.cluster_name = cluster_name
        # '</' must not appear raw inside an inline <script>
        self.data_json = json.dumps(bulk_rows, separators=(",", ":")).replace("</", "<\\/")


def verify_links(name: str, lat: float, lon: float) -> str:
    g = f"https://www.google.com/maps/search/?api=1&query={quote(name)}%20{lat:.6f},{lon:.6f}"
    o = f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=19/{lat:.6f}/{lon:.6f}"
    return (f'<a href="{g}" target="_blank" rel="noopener">Google Maps</a> &middot; '
            f'<a href="{o}" target="_blank" rel="noopener">OpenStreetMap</a>')


def popup_html(r, kind_label: str, color: str) -> str:
    price = "$" * int(r["price_range"]) if r["price_range"] else ""
    bits = [b for b in (html.escape(str(r["cuisine"]).title()), price) if b]
    dist = f"{r['dist']:.2f} km away" if "dist" in r and r["dist"] == r["dist"] else ""
    return (
        f'<div style="font-family:Inter,Arial,sans-serif;min-width:200px;">'
        f'<div style="font-weight:700;font-size:14px;color:{color};">{html.escape(str(r["name"]))}</div>'
        f'<div style="font-size:12px;color:#444;">{" &middot; ".join(bits)}</div>'
        f'<div style="font-size:12px;color:#666;">{html.escape(str(r["city"]))}</div>'
        f'<div style="font-size:11px;color:#888;margin-top:2px;">{kind_label}'
        f'{" &middot; " + dist if dist else ""}</div>'
        f'<div style="font-size:11px;margin-top:4px;">Verify: {verify_links(str(r["name"]), r["lat"], r["lon"])}</div>'
        f"</div>"
    )


def get_route_data(lat1: float, lon1: float, lat2: float, lon2: float):
    """OSRM driving route (public demo server - rate limited). None on failure."""
    url = (f"http://router.project-osrm.org/route/v1/driving/{lon1},{lat1};{lon2},{lat2}"
           "?overview=full&geometries=geojson")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "proxeat/1.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            js = json.load(r)
        rt = js["routes"][0]
        coords = [(c[1], c[0]) for c in rt["geometry"]["coordinates"]]
        return {"coords": coords, "km": rt["distance"] / 1000.0, "min": rt["duration"] / 60.0}
    except Exception:
        return None


def _fmt_route_badge(km: float, minutes: float) -> str:
    return (f'<div style="background:#0D0D18;color:#BFFF00;border:1px solid #BFFF00;border-radius:12px;'
            f'padding:2px 8px;font:700 12px Inter,Arial,sans-serif;white-space:nowrap;'
            f'box-shadow:0 0 8px #BFFF00;text-align:center;">{km:.1f} km &middot; {minutes:.0f} min</div>')


def build_map(center, zoom, user, radius_km, vip, bulk_rows, route=None, show_clusters: bool = True):
    """vip: dict kind -> list[dict rows] with keys name, lat, lon, city, cuisine,
    price_range, dist, idx. Drawn bottom-to-top so higher-priority kinds stay visible."""
    m = folium.Map(location=list(center), zoom_start=zoom, tiles="OpenStreetMap",
                   control_scale=True, prefer_canvas=True)

    # --- search radius + user marker
    folium.Circle(user, radius=radius_km * 1000, color="#3b82f6", weight=2, dash_array="8 8",
                  fill=True, fill_color="#3b82f6", fill_opacity=0.04, interactive=False).add_to(m)
    folium.CircleMarker(user, radius=20, color="#4285F4", weight=0, fill=True,
                        fill_color="#4285F4", fill_opacity=0.22, interactive=False).add_to(m)
    folium.CircleMarker(user, radius=8, color="#ffffff", weight=2, fill=True, fill_color="#4285F4",
                        fill_opacity=1.0, tooltip="You are here").add_to(m)

    # --- Layer B: bulk markers via clusterer
    if show_clusters and bulk_rows:
        mc = MarkerCluster(
            name="bulk",
            icon_create_function=CLUSTER_ICON_JS,
            options={"disableClusteringAtZoom": 17, "maxClusterRadius": 120,
                     "chunkedLoading": True, "spiderfyOnMaxZoom": True},
        ).add_to(m)
        BulkLayer(mc.get_name(), bulk_rows).add_to(m)

    # --- Layer A: VIP markers (not clustered)
    seen = set()
    labels = {"selected": "Selected", "nn": "Nearest restaurant", "knn": "Top-K nearest",
              "search": "Search result"}
    for kind in ("selected", "nn", "knn", "search"):
        rows = vip.get(kind) or []
        for r in rows[:300]:
            key = r.get("idx")
            if key in seen:
                continue
            seen.add(key)
            color = COLORS[kind]
            big = kind in ("selected", "nn", "knn")
            folium.CircleMarker(
                (r["lat"], r["lon"]), radius=9 if big else 6, color="#ffffff" if big else color,
                weight=2 if big else 1, fill=True, fill_color=color, fill_opacity=0.95,
                tooltip=str(r["name"]),
                popup=folium.Popup(popup_html(r, labels[kind], color), max_width=300),
            ).add_to(m)

    # --- route
    if route and route.get("coords"):
        folium.PolyLine(route["coords"], color="#f59e0b", weight=5, opacity=0.9).add_to(m)
        mid = route["coords"][len(route["coords"]) // 2]
        folium.Marker(mid, icon=folium.DivIcon(html=_fmt_route_badge(route["km"], route["min"]),
                                               icon_size=(130, 26), icon_anchor=(65, 13))).add_to(m)
    return m
