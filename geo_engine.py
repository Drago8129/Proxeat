"""BallTree (haversine) geospatial engine: NN / KNN / range / search + metadata."""
from __future__ import annotations

import time

import numpy as np
import pyarrow.compute as pc
from sklearn.neighbors import BallTree

from data import Store
from haversine import haversine_km_np

EARTH_R = 6371.0
LEAF_SIZE = 20
KNN_POOL = 1000


def warm_up() -> None:
    """Touch the BallTree Cython paths once so later timings aren't skewed."""
    pts = np.deg2rad(np.array([[0.1, 0.1], [10.0, 10.0], [20.0, 20.0], [30.0, 30.0]]))
    t = BallTree(pts, leaf_size=2, metric="haversine")
    t.query(pts[:1], k=2)
    t.query_radius(pts[:1], r=0.5)


class GeoEngine:
    def __init__(self, store: Store, leaf_size: int = LEAF_SIZE):
        self.store = store
        self.leaf_size = leaf_size
        pts = np.deg2rad(np.column_stack([store.lat, store.lon]))
        t0 = time.perf_counter()
        self.tree = BallTree(pts, leaf_size=leaf_size, metric="haversine")
        self.build_ms = (time.perf_counter() - t0) * 1000.0
        del pts
        self._lc = {c: [s.lower() for s in store.cats[c]] for c in ("city", "cuisine")}
        self._sample = None

    # ------------------------------------------------------------------ filters
    def filt_vec(self, idx: np.ndarray, max_price: int) -> np.ndarray:
        """Vectorised price filter."""
        if max_price and max_price > 0:
            p = self.store.price[idx]
            return (p == 0) | (p <= max_price)
        return np.ones(len(idx), dtype=bool)

    # ------------------------------------------------------------------ queries
    def _q(self, lat: float, lon: float) -> np.ndarray:
        return np.deg2rad(np.array([[lat, lon]], dtype=np.float64))

    def nn(self, lat: float, lon: float):
        t0 = time.perf_counter()
        d, i = self.tree.query(self._q(lat, lon), k=1)
        ms = (time.perf_counter() - t0) * 1000.0
        return int(i[0, 0]), float(d[0, 0] * EARTH_R), ms

    def knn(self, lat: float, lon: float, k_val: int, max_price: int = 0):
        """Top-k among a candidate pool of the 1000 nearest, after filtering."""
        t0 = time.perf_counter()
        pool = min(KNN_POOL, self.store.n)
        d, i = self.tree.query(self._q(lat, lon), k=pool)
        d, i = d[0] * EARTH_R, i[0]
        keep = self.filt_vec(i, max_price)
        fallback = False
        if keep.any():
            i, d = i[keep][:k_val], d[keep][:k_val]
        else:                       # everything filtered out -> raw nearest
            i, d = i[:k_val], d[:k_val]
            fallback = True
        ms = (time.perf_counter() - t0) * 1000.0
        return i.astype(np.int64), d, ms, fallback

    def range_search(self, lat: float, lon: float, radius_km: float,
                     max_price: int = 0, cap: int = 300):
        """All venues within radius (exact vectorised haversine), nearest first."""
        t0 = time.perf_counter()
        ind = self.tree.query_radius(self._q(lat, lon), r=radius_km / EARTH_R)[0]
        if len(ind) == 0:
            return np.array([], np.int64), np.array([]), 0, (time.perf_counter() - t0) * 1000.0
        if max_price and max_price > 0:
            ind = ind[self.filt_vec(ind, max_price)]
        total = int(len(ind))
        d = haversine_km_np(lat, lon, self.store.lat[ind], self.store.lon[ind])
        order = np.argsort(d)[:cap]
        ms = (time.perf_counter() - t0) * 1000.0
        return ind[order].astype(np.int64), d[order], total, ms

    def search(self, query: str, lat: float, lon: float, limit: int = 300):
        """Case-insensitive full-text search over name + cuisine + city
        (every whitespace-separated token must match somewhere), sorted by distance."""
        toks = [t for t in query.lower().split() if t]
        if not toks:
            return np.array([], np.int64), np.array([]), 0
        s = self.store
        mask = None
        for tok in toks:
            m = pc.match_substring(s.name, tok, ignore_case=True).to_numpy(zero_copy_only=False)
            m = np.asarray(m, dtype=bool)
            for col in ("city", "cuisine"):
                hit = [j for j, c in enumerate(self._lc[col]) if tok in c]
                if hit:
                    m |= np.isin(s.codes[col], hit)
            mask = m if mask is None else (mask & m)
        ind = np.flatnonzero(mask)
        total = int(len(ind))
        if total == 0:
            return ind.astype(np.int64), np.array([]), 0
        d = haversine_km_np(lat, lon, s.lat[ind], s.lon[ind])
        order = np.argsort(d)[:limit]
        return ind[order].astype(np.int64), d[order], total

    # ------------------------------------------------------------------ bulk layer
    def geographic_sample(self, rows: int = 36, cols: int = 72, per_cell: int = 3) -> np.ndarray:
        """Up to `per_cell` random points per cell of a 36x72 lat/lon grid (5 deg cells)."""
        if self._sample is not None:
            return self._sample
        s = self.store
        rng = np.random.default_rng(42)
        order = rng.permutation(s.n)
        r = np.clip(((s.lat[order] + 90.0) / 180.0 * rows).astype(np.int32), 0, rows - 1)
        c = np.clip(((s.lon[order] + 180.0) / 360.0 * cols).astype(np.int32), 0, cols - 1)
        cell = r * cols + c
        srt = np.argsort(cell, kind="stable")
        cs = cell[srt]
        starts = np.r_[0, np.flatnonzero(np.diff(cs)) + 1]
        group_start = np.repeat(starts, np.diff(np.r_[starts, len(cs)]))
        rank = np.arange(len(cs)) - group_start
        self._sample = order[srt[rank < per_cell]].astype(np.int64)
        return self._sample

    def local_pool(self, lat: float, lon: float, n: int = 3000) -> np.ndarray:
        n = min(n, self.store.n)
        _, i = self.tree.query(self._q(lat, lon), k=n)
        return i[0].astype(np.int64)

    # ------------------------------------------------------------------ metadata
    def metadata(self) -> dict:
        data, idx_arr, node_data, node_bounds = [np.asarray(a) for a in self.tree.get_arrays()]
        total_nodes = int(len(node_data))
        leaves = int(node_data["is_leaf"].sum())
        mem = (data.nbytes + idx_arr.nbytes + node_data.nbytes + node_bounds.nbytes) / 1e6
        return {
            "n": self.store.n,
            "dims": int(data.shape[1]),
            "leaf_size": self.leaf_size,
            "tree_depth": int(np.ceil(np.log2(total_nodes + 1))),
            "leaf_nodes": leaves,
            "internal_nodes": total_nodes - leaves,
            "metric": "haversine",
            "mem_mb": mem,
            "build_ms": self.build_ms,
        }

    # ------------------------------------------------------------------ cities
    def city_table(self):
        """One row per (city, country): count + mean centre. Used by 'Jump to City'."""
        import pandas as pd
        s = self.store
        df = pd.DataFrame({"c": s.codes["city"], "k": s.codes["country"], "lat": s.lat, "lon": s.lon})
        g = df.groupby(["c", "k"], sort=False).agg(n=("lat", "size"), lat=("lat", "mean"), lon=("lon", "mean"))
        g = g.reset_index()
        g["city"] = np.array(s.cats["city"], dtype=object)[g["c"].to_numpy()]
        g["country"] = np.array(s.cats["country"], dtype=object)[g["k"].to_numpy()]
        g = g[~g["city"].isin(["", "Unknown"])]
        return g[["city", "country", "n", "lat", "lon"]]
