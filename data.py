"""Memory-lean dataset loader for Proxeat.

Only what the BallTree needs (lat/lon) plus compact columns live in RAM:
  * lat / lon        -> float64 numpy arrays
  * name             -> one pyarrow string array
  * city/country/cuisine/source -> int32 codes + small category lists
  * rating/reviews/price_range  -> float32 / int32 / int8 numpy arrays

That keeps ~5M rows in roughly 0.4-0.6 GB instead of the 3+ GB a pandas
DataFrame with object-string columns would take.
"""
from __future__ import annotations

import os
import shutil
import urllib.request
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PATH = os.environ.get("PROXEAT_DATA", os.path.join(HERE, "data", "restaurants.parquet"))

SHARED_COLS = ["name", "lat", "lon", "city", "country", "cuisine",
               "rating", "reviews", "price_range", "source"]
DICT_COLS = ["city", "country", "cuisine", "source"]
PRICE_LABELS = {0: "", 1: "$", 2: "$$", 3: "$$$", 4: "$$$$"}


@dataclass
class Store:
    lat: np.ndarray
    lon: np.ndarray
    name: pa.Array
    codes: dict = field(default_factory=dict)   # col -> int32 codes
    cats: dict = field(default_factory=dict)    # col -> list[str]
    rating: np.ndarray = None                   # float32, NaN = unrated
    reviews: np.ndarray = None                  # int32
    price: np.ndarray = None                    # int8, 0 = unknown
    path: str = ""
    dropped: int = 0

    @property
    def n(self) -> int:
        return int(self.lat.shape[0])

    @property
    def is_demo(self) -> bool:
        src = self.cats.get("source", [])
        return len(src) > 0 and all(s == "demo" for s in src)

    def rows(self, idx) -> pd.DataFrame:
        """Materialise a handful of rows (card/popup details) as a DataFrame."""
        idx = np.asarray(idx, dtype=np.int64)
        out = {
            "idx": idx,
            "name": self.name.take(pa.array(idx)).to_pylist(),
            "lat": self.lat[idx],
            "lon": self.lon[idx],
        }
        for c in DICT_COLS:
            cats = np.array(self.cats[c], dtype=object)
            out[c] = cats[self.codes[c][idx]] if len(idx) else np.array([], dtype=object)
        out["rating"] = self.rating[idx]
        out["reviews"] = self.reviews[idx]
        out["price_range"] = self.price[idx]
        return pd.DataFrame(out)


# --------------------------------------------------------------------------- #
# file location / download
# --------------------------------------------------------------------------- #
def ensure_data_file(path: str = DEFAULT_PATH, url: str | None = None) -> str:
    """Return a local parquet path, downloading from `url` (or $PROXEAT_DATA_URL)."""
    if os.path.exists(path):
        return path
    url = url or os.environ.get("PROXEAT_DATA_URL")
    if not url:
        raise FileNotFoundError(
            f"Dataset not found at {path}. Build it with fetch_data.py, or set "
            "PROXEAT_DATA_URL (Streamlit secret / env var) to a public .parquet URL."
        )
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "proxeat/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, length=1 << 20)
    os.replace(tmp, path)
    return path


# --------------------------------------------------------------------------- #
# loading
# --------------------------------------------------------------------------- #
def _dict_column(path: str, col: str):
    """Read a string column as (int32 codes, list[str] categories) without ever
    building a full Python-string column."""
    ch = pq.read_table(path, columns=[col], read_dictionary=[col]).column(0)
    if ch.num_chunks == 0:
        return np.zeros(0, dtype=np.int32), [""]
    ch = ch.unify_dictionaries()
    cats = ch.chunk(0).dictionary.to_pylist()
    parts = []
    for c in ch.chunks:
        idx = c.indices
        if idx.null_count:
            idx = idx.fill_null(-1)
        parts.append(idx.to_numpy(zero_copy_only=False).astype(np.int32, copy=False))
    codes = np.concatenate(parts) if parts else np.zeros(0, dtype=np.int32)
    if (codes < 0).any():
        cats = cats + [""]
        codes = np.where(codes < 0, len(cats) - 1, codes).astype(np.int32)
    return codes, [("" if c is None else str(c)) for c in cats]


def _num(path: str, col: str, dtype, fill=None) -> np.ndarray:
    ch = pq.read_table(path, columns=[col]).column(0)
    if fill is not None:
        ch = ch.fill_null(fill)
    arr = ch.to_numpy() if ch.num_chunks else np.zeros(0)
    return np.asarray(arr).astype(dtype, copy=False)


def load_store(path: str = DEFAULT_PATH) -> Store:
    """Load the unified global dataset + apply the coordinate sanity filter."""
    lat = _num(path, "lat", np.float64)
    lon = _num(path, "lon", np.float64)
    name_ch = pq.read_table(path, columns=["name"]).column(0)
    name = name_ch.combine_chunks() if name_ch.num_chunks else pa.array([], pa.string())
    codes, cats = {}, {}
    for c in DICT_COLS:
        codes[c], cats[c] = _dict_column(path, c)
    rating = _num(path, "rating", np.float32)            # NaN where unrated
    reviews = _num(path, "reviews", np.int32, fill=0)
    price = _num(path, "price_range", np.int8, fill=0)

    # geographic sanity: finite, valid WGS-84, no Antarctica, no Null Island
    ok = (
        np.isfinite(lat) & np.isfinite(lon)
        & (lat >= -60.0) & (np.abs(lat) <= 90.0) & (np.abs(lon) <= 180.0)
        & ~((np.abs(lat) < 0.01) & (np.abs(lon) < 0.01))
    )
    dropped = int((~ok).sum())
    if dropped:
        sel = np.flatnonzero(ok)
        lat, lon, rating, reviews, price = lat[sel], lon[sel], rating[sel], reviews[sel], price[sel]
        name = name.take(pa.array(sel))
        for c in DICT_COLS:
            codes[c] = codes[c][sel]

    # normalise odd values
    price = np.clip(price, 0, 4).astype(np.int8)
    rating = np.where((rating >= 0) & (rating <= 5), rating, np.nan).astype(np.float32)
    return Store(lat=lat, lon=lon, name=name, codes=codes, cats=cats,
                 rating=rating, reviews=reviews, price=price, path=path, dropped=dropped)
