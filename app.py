"""Proxeat - geospatial restaurant discovery (Streamlit + BallTree + Folium)."""
from __future__ import annotations

import html
import os
import re

import numpy as np
import pandas as pd
import pyarrow as pa
import streamlit as st
import streamlit.components.v1 as components
from streamlit_folium import st_folium

_gps_btn = components.declare_component(
    "gps_button", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "gps_button")
)

import data as D
import ui_theme as T
from geo_engine import LEAF_SIZE, GeoEngine, warm_up
from haversine import haversine_km, haversine_km_np
from map_builder import build_map, get_route_data, verify_links

st.set_page_config(page_title="Proxeat", page_icon="🍜", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown(T.CSS, unsafe_allow_html=True)

# splash: shown on first load (and preserved during background auto-GPS resolution)
_splash_slot = st.empty()
_splash_js_slot = st.empty()
if not st.session_state.get("splash_done"):
    _splash_slot.markdown(T.SPLASH_HTML, unsafe_allow_html=True)
    with _splash_js_slot:
        components.html(T.SPLASH_JS, height=0)

DEFAULT_LOC = (9.9316, 76.2673, "Kochi, IN")
PRICE_OPTS = ["Any", "$ Budget", "$$ Moderate", "$$$ Upscale", "$$$$ Luxury"]

# ---------------------------------------------------------------- GPS via query params
qp = st.query_params
if "gps_lat" in qp and "gps_lon" in qp:
    try:
        st.session_state["user_lat"] = float(qp["gps_lat"])
        st.session_state["user_lon"] = float(qp["gps_lon"])
        st.session_state["loc_label"] = "My GPS location"
    except ValueError:
        pass
    st.query_params.clear()
    st.rerun()

for k, v in (("user_lat", DEFAULT_LOC[0]), ("user_lon", DEFAULT_LOC[1]),
             ("loc_label", DEFAULT_LOC[2]), ("sel_idx", None), ("last_gps", None),
             ("auto_gps_done", False)):
    st.session_state.setdefault(k, v)


# ---------------------------------------------------------------- cached resources
@st.cache_resource(show_spinner=False)
def _warm() -> bool:
    warm_up()
    return True


@st.cache_resource(show_spinner=False)
def get_restaurants() -> D.Store:
    url = None
    try:
        url = st.secrets.get("PROXEAT_DATA_URL")
    except Exception:
        pass
    return D.load_store(D.ensure_data_file(url=url))


@st.cache_resource(show_spinner=False)
def get_tree(_store: D.Store) -> GeoEngine:
    return GeoEngine(_store, leaf_size=LEAF_SIZE)


_warm()
try:
    with st.spinner("Loading restaurants and building the BallTree (first start only)…"):
        STORE = get_restaurants()
        ENG = get_tree(STORE)
except FileNotFoundError as e:
    st.markdown('<div class="logo">Proxeat</div>', unsafe_allow_html=True)
    st.error(str(e))
    st.markdown("**Real data:** run `python fetch_data.py` (see README), then reload.")
    if st.button("Generate SYNTHETIC demo data (testing only, not real restaurants)"):
        import make_demo_data
        make_demo_data.generate(200_000, D.DEFAULT_PATH)
        st.rerun()
    st.stop()

META = ENG.metadata()


# ---------------------------------------------------------------- cached query wrappers
@st.cache_data(show_spinner=False, max_entries=512)
def geo_query_nn(_eng, lat, lon):
    return _eng.nn(lat, lon)


@st.cache_data(show_spinner=False, max_entries=512)
def geo_query_knn(_eng, lat, lon, k_val, max_price):
    return _eng.knn(lat, lon, k_val, max_price)


@st.cache_data(show_spinner=False, max_entries=256)
def geo_query_range(_eng, lat, lon, radius_km, max_price):
    return _eng.range_search(lat, lon, radius_km, max_price)


@st.cache_data(show_spinner=False, max_entries=256)
def cached_search(_eng, q, lat, lon):
    return _eng.search(q, lat, lon)


@st.cache_data(show_spinner=False, max_entries=16)
def bulk_payload(_eng, lat, lon):
    """Layer B: 36x72 global grid sample + 3000 nearest around the user, as [lat,lon,name,km]."""
    s = _eng.store
    idx = np.unique(np.concatenate([_eng.geographic_sample(), _eng.local_pool(lat, lon, 3000)]))
    d = haversine_km_np(lat, lon, s.lat[idx], s.lon[idx])
    names = s.name.take(pa.array(idx)).to_pylist()
    return [[round(float(s.lat[i]), 5), round(float(s.lon[i]), 5), html.escape(n), round(float(dd), 2)]
            for i, n, dd in zip(idx, names, d)]


@st.cache_data(show_spinner=False)
def get_city_centers(_eng):
    """(sorted option labels, {label: (lat, lon)}) - thresholded so the dropdown stays responsive."""
    t = _eng.city_table()
    big = _eng.store.n >= 500_000
    thr_world, thr_india = (500, 30) if big else (5, 2)
    t = t[((t.country == "IN") & (t.n >= thr_india)) | (t.n >= thr_world)].copy()
    t["label"] = np.where(t.country.isin(["--", ""]), t.city, t.city + ", " + t.country)
    t["india"] = t.country == "IN"
    t = t.sort_values(["india", "n"], ascending=[False, False]).drop_duplicates("label")
    return t.label.tolist(), {r.label: (float(r.lat), float(r.lon)) for r in t.itertuples()}


@st.cache_data(show_spinner=False)
def get_all_cities(_eng):
    """Full city index (all cities/towns in dataset) for sidebar city search."""
    t = _eng.city_table().copy()
    t["label"] = np.where(t.country.isin(["--", ""]), t.city, t.city + ", " + t.country)
    t["lc"] = t["label"].str.lower()
    t = t.sort_values("n", ascending=False).drop_duplicates("lc").reset_index(drop=True)
    return t[["label", "lc", "lat", "lon", "n"]]


def search_cities(cities_df, q: str, limit: int = 8):
    toks = [tok for tok in q.lower().split() if tok]
    if not toks:
        return cities_df.iloc[0:0]
    mask = np.ones(len(cities_df), dtype=bool)
    lc = cities_df["lc"]
    for tok in toks:
        mask &= lc.str.contains(tok, regex=False, na=False).to_numpy()
    hits = cities_df[mask]
    if hits.empty:
        return hits
    q_low = " ".join(toks)
    starts = hits["lc"].str.startswith(q_low, na=False).to_numpy()
    return hits.assign(_s=starts).sort_values(["_s", "n"], ascending=[False, False]).head(limit)


@st.cache_data(show_spinner=False, ttl=3600)
def get_route(lat1, lon1, lat2, lon2):
    return get_route_data(lat1, lon1, lat2, lon2)


# ---------------------------------------------------------------- callbacks / helpers
def esc_md(s: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!$~|<>:&])", r"\\\1", s)


def select_idx(i: int):
    st.session_state["sel_idx"] = int(i)


def clear_sel():
    st.session_state["sel_idx"] = None


def set_location_to(lat, lon, label):
    st.session_state.update(user_lat=float(lat), user_lon=float(lon), loc_label=label, sel_idx=None)


def jump_to_searched_city(lat, lon, label):
    set_location_to(lat, lon, label)
    st.session_state["city_q"] = ""


def on_city_change():
    label = st.session_state["city_sel"]
    _, centers = get_city_centers(ENG)
    if label in centers:
        lat, lon = centers[label]
        st.session_state.update(user_lat=lat, user_lon=lon, loc_label=label, sel_idx=None)


def fmt_count(n: int) -> str:
    return f"{n:,}"


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    badge = ('<span class="badge demo">Demo data · synthetic</span>' if STORE.is_demo else
             f'<span class="badge">Global Real Dataset · {fmt_count(STORE.n)} restaurants</span>')
    st.markdown(f'{T.SIDEBAR_DOODLE_HTML}<div class="logo">Proxeat</div>{badge}', unsafe_allow_html=True)

    st.markdown('<div class="sb-h">Your Location</div>', unsafe_allow_html=True)
    _auto_loc = not st.session_state["auto_gps_done"]
    st.session_state["auto_gps_done"] = True
    g = _gps_btn(auto_locate=_auto_loc, key="gps_btn")
    _is_auto_gps = False
    if isinstance(g, dict) and g.get("latitude") is not None and g.get("longitude") is not None:
        ts = g.get("ts")
        pair = (round(float(g["latitude"]), 6), round(float(g["longitude"]), 6))
        if ts != st.session_state["last_gps"]:
            st.session_state["last_gps"] = ts
            _is_auto_gps = bool(g.get("auto"))
            set_location_to(pair[0], pair[1], "My GPS location")
    if not _is_auto_gps and st.session_state.get("_splash_shown_once"):
        _splash_slot.empty()
        _splash_js_slot.empty()
        st.session_state["splash_done"] = True
    st.session_state["_splash_shown_once"] = True

    options, centers = get_city_centers(ENG)
    cur = st.session_state["loc_label"]
    if cur not in options:
        options = [cur] + options
    st.session_state["city_sel"] = cur
    st.selectbox("Jump to City", options, key="city_sel", on_change=on_city_change)
    city_q = st.text_input("Search any city", placeholder="Search any city or town…", key="city_q").strip()
    if city_q:
        city_hits = search_cities(get_all_cities(ENG), city_q)
        if city_hits.empty:
            st.caption("No matching city found.")
        else:
            for idx_c, r in enumerate(city_hits.itertuples()):
                st.button(
                    f"{r.label}  ·  {fmt_count(int(r.n))}",
                    key=f"city_hit_{idx_c}_{r.label}",
                    use_container_width=True,
                    on_click=jump_to_searched_city,
                    args=(float(r.lat), float(r.lon), r.label),
                )
    st.markdown(
        f'<div class="loc-chip"><b>{html.escape(cur)}</b><br>'
        f'<span>{st.session_state["user_lat"]:.5f}, {st.session_state["user_lon"]:.5f}</span></div>',
        unsafe_allow_html=True)

    st.markdown('<div class="sb-h">Filters</div>', unsafe_allow_html=True)
    k_val = st.slider("No. of nearest restaurants", 3, 20, 5)
    range_km = st.slider("Range radius (km)", 1, 300, 30)
    price_choice = st.selectbox("Max price", PRICE_OPTS)
    max_price = PRICE_OPTS.index(price_choice)
    show_clusters = st.toggle("Clustering", value=False)

    st.markdown('<div class="sb-h">Map Legend</div>', unsafe_allow_html=True)
    legend = [("#ef4444", "Nearest Restaurant"), ("#10b981", "Top K Nearest"), ("#3b82f6", "Range Circle"),
              ("#f59e0b", "Selected"), ("#8b5cf6", "Search Result"), ("#4285F4", "You are here")]
    st.markdown("".join(f'<div class="legend-row"><span class="legend-dot" style="background:{c};color:{c}"></span>{n}</div>'
                        for c, n in legend), unsafe_allow_html=True)

# ---------------------------------------------------------------- queries
ulat, ulon = st.session_state["user_lat"], st.session_state["user_lon"]
nn_i, nn_km, nn_ms = geo_query_nn(ENG, ulat, ulon)
knn_i, knn_d, knn_ms, knn_fallback = geo_query_knn(ENG, ulat, ulon, k_val, max_price)
rng_i, rng_d, rng_total, rng_ms = geo_query_range(ENG, ulat, ulon, range_km, max_price)

st.markdown(T.DOODLE_HTML, unsafe_allow_html=True)
st.markdown(
    f'<div class="topbar"><span class="brand">Proxeat {T.TITLE_DOODLE}</span>'
    f'<span class="chip">Restaurants <b>{fmt_count(STORE.n)}</b></span>'
    f'<span class="chip">You <b>{ulat:.4f}, {ulon:.4f}</b></span>'
    f'<span class="chip">Build <b>{META["build_ms"]/1000:.1f} s</b></span>'
    f'<span class="chip">NN <b>{nn_ms:.2f} ms</b></span>'
    f'<span class="chip">KNN <b>{knn_ms:.2f} ms</b></span></div>',
    unsafe_allow_html=True)

query = st.text_input("search", placeholder="Search restaurants, cuisines, cities…",
                      label_visibility="collapsed", key="q").strip()
if query:
    srch_i, srch_d, srch_total = cached_search(ENG, query, ulat, ulon)
else:
    srch_i, srch_d, srch_total = np.array([], np.int64), np.array([]), 0


def rows_with_dist(idx, dist):
    df = STORE.rows(np.asarray(idx, dtype=np.int64))
    df["dist"] = np.asarray(dist, dtype=float) if len(df) else []
    return df


nn_df = rows_with_dist([nn_i], [nn_km])
knn_df = rows_with_dist(knn_i, knn_d)
rng_df = rows_with_dist(rng_i, rng_d)
srch_df = rows_with_dist(srch_i, srch_d)

sel_df = None
sel_idx = st.session_state["sel_idx"]
if sel_idx is not None and 0 <= sel_idx < STORE.n:
    sel_df = rows_with_dist([sel_idx], [haversine_km(ulat, ulon, STORE.lat[sel_idx], STORE.lon[sel_idx])])

# ---------------------------------------------------------------- layout
map_col, list_col = st.columns([3, 2], gap="medium")

with map_col:
    route = None
    center, zoom = (ulat, ulon), int(np.clip(14 - np.log2(max(range_km, 1)), 5, 14))
    if sel_df is not None:
        s = sel_df.iloc[0]
        center, zoom = (s.lat, s.lon), 14
        route = get_route(round(ulat, 5), round(ulon, 5), round(float(s.lat), 5), round(float(s.lon), 5))
        if route is None:  # OSRM unreachable -> straight line, ~30 km/h rough estimate
            km = float(s.dist)
            route = {"coords": [(ulat, ulon), (float(s.lat), float(s.lon))], "km": km, "min": km / 30 * 60}
        center = ((ulat + float(s.lat)) / 2, (ulon + float(s.lon)) / 2)
        zoom = int(np.clip(14 - np.log2(max(float(s.dist), 0.5)) - 0.3, 4, 15))
    vip = {"nn": nn_df.to_dict("records"), "knn": knn_df.to_dict("records"),
           "search": srch_df.to_dict("records"),
           "selected": sel_df.to_dict("records") if sel_df is not None else []}
    bulk = bulk_payload(ENG, ulat, ulon) if show_clusters else []
    fmap = build_map(center, zoom, (ulat, ulon), range_km, vip, bulk, route, show_clusters=show_clusters)
    st_folium(fmap, height=530, use_container_width=True, returned_objects=[], key="proxeat_map")
    if show_clusters:
        st.caption(f"Range query {rng_ms:.1f} ms over {fmt_count(STORE.n)} points · purple dots are a sampled "
                   f"overview (grid sample + 3,000 nearest); hover a cluster to see its outline.")
    else:
        st.caption(f"Range query {rng_ms:.1f} ms over {fmt_count(STORE.n)} points · clustering hidden.")
    if knn_fallback:
        st.caption("No venue in the 1,000 nearest passed your filters - showing the nearest instead.")
    with st.expander("About & BallTree Metadata"):
        st.markdown(
            '<div class="about-note">'
            '<div><b>Disclaimer:</b> This project is to study about BallTree and spatial indexing.</div>'
            '<div class="dev">Developed by <span>Devanand Sajeev</span></div>'
            '</div>',
            unsafe_allow_html=True)
        st.markdown(
            "Proxeat indexes every restaurant's coordinates in a **BallTree** with the **haversine** metric. "
            "Nearest-neighbour, top-K and radius queries touch only a few tree nodes instead of scanning "
            "all rows, so they stay in the millisecond range as the dataset grows. Names and details are "
            "kept in compact arrays and only materialised for the ~20-300 venues shown.")
        cells = [("Total Records", fmt_count(META["n"])), ("Dimensions", META["dims"]),
                 ("Leaf Size", META["leaf_size"]), ("Tree Depth", META["tree_depth"]),
                 ("Leaf Nodes", fmt_count(META["leaf_nodes"])), ("Internal Nodes", fmt_count(META["internal_nodes"])),
                 ("Distance Metric", META["metric"]), ("Data Memory", f'{META["mem_mb"]:.1f} MB'),
                 ("Build Time", f'{META["build_ms"]:.0f} ms')]
        st.markdown('<div class="meta-grid">' + "".join(f"<div>{k}<b>{v}</b></div>" for k, v in cells) + "</div>",
                    unsafe_allow_html=True)
        if STORE.dropped:
            st.caption(f"{fmt_count(STORE.dropped)} rows removed by the coordinate sanity filter.")

with list_col:
    st.markdown(
        f'<div class="stat-bar"><div class="stat-pill"><div class="v">{fmt_count(STORE.n)}</div><div class="l">Restaurants</div></div>'
        f'<div class="stat-pill"><div class="v">{fmt_count(rng_total)}</div><div class="l">Within {range_km}km</div></div>'
        f'<div class="stat-pill"><div class="v">{nn_km:.2f}</div><div class="l">Nearest km</div></div></div>',
        unsafe_allow_html=True)

    if sel_df is not None:
        s = sel_df.iloc[0]
        meta_bits = " · ".join(html.escape(b) for b in (str(s.cuisine).title(), str(s.city)) if b)
        st.markdown(
            f'<div class="sel-panel"><div class="t">Selected Restaurant</div>'
            f'<div style="font-weight:600">{html.escape(str(s["name"]))}</div>'
            f'<div class="m">{meta_bits}</div>'
            f'<div class="m">{s.dist:.2f} km away · Verify: {verify_links(str(s["name"]), s.lat, s.lon)}</div></div>',
            unsafe_allow_html=True)
        b1, b2 = st.columns(2)
        b1.button("Set as My Location", use_container_width=True,
                  on_click=set_location_to, args=(s.lat, s.lon, str(s["name"])[:40]))
        b2.button("Clear Selection", use_container_width=True, on_click=clear_sel)

    def card(section: str, r) -> None:
        cuisine = str(r.cuisine).title() or "Restaurant"
        label = esc_md(f"{r['name']}  ·  {cuisine}  ·  {r.dist:.2f} km")
        st.button(label, key=f"{section}_{int(r.idx)}", use_container_width=True,
                  on_click=select_idx, args=(int(r.idx),))

    shown = set()
    with st.container(height=530, key="results_scroll"):
        if query:
            st.markdown(f'<div class="sec-h" style="color:#8b5cf6">Search Results ({fmt_count(srch_total)})</div>',
                        unsafe_allow_html=True)
            with st.container(key="sec_search"):
                if srch_df.empty:
                    st.caption("No matches.")
                for _, r in srch_df.head(20).iterrows():
                    card("search", r)
            if srch_total > 20:
                st.caption(f"+{fmt_count(srch_total - 20)} more matches (nearest 20 shown, 300 plotted).")

        st.markdown(f'<div class="sec-h" style="color:#ef4444">Nearest Restaurant {T.TITLE_DOODLE}</div>',
                    unsafe_allow_html=True)
        with st.container(key="sec_nn"):
            for _, r in nn_df.iterrows():
                card("nn", r)
                shown.add(int(r.idx))

        st.markdown(f'<div class="sec-h" style="color:#10b981">Top {k_val} Nearest (KNN)</div>', unsafe_allow_html=True)
        with st.container(key="sec_knn"):
            for _, r in knn_df.iterrows():
                if int(r.idx) in shown:
                    continue
                card("knn", r)
                shown.add(int(r.idx))

        st.markdown(f'<div class="sec-h" style="color:#3b82f6">Within {range_km} km</div>', unsafe_allow_html=True)
        with st.container(key="sec_range"):
            rest = rng_df[~rng_df.idx.isin(shown)].head(20)
            if rest.empty:
                st.caption("Nothing else in range for these filters.")
            for _, r in rest.iterrows():
                card("range", r)
        if rng_total > 20:
            st.caption(f"+{fmt_count(max(rng_total - 20 - len(shown), 0))} more within range.")

st.markdown(
    '<div class="footer-note">'
    '<span><b>Disclaimer:</b> This project is to study about BallTree and spatial indexing.</span>'
    '<span class="dev">Developed by Devanand Sajeev</span>'
    '</div>',
    unsafe_allow_html=True)
