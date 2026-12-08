#!/usr/bin/env python
"""Build the Proxeat dataset from REAL data (run once, on your laptop).

Step 1  Overture Maps Places (public S3, streamed through DuckDB httpfs):
        food places worldwide, confidence >= --min-conf.
Step 2  (optional) Enrich India rows with ratings from a Kaggle Zomato CSV
        that has latitude/longitude columns (matched by <=150 m + name similarity).

    pip install -r requirements-dev.txt
    python fetch_data.py                       # latest Overture release, worldwide
    python fetch_data.py --release 2025-xx-xx.0 --min-conf 0.75
    python fetch_data.py --kaggle zomato.csv   # add ratings where a venue matches
    python fetch_data.py --counts-only         # just print counts, write nothing

Output: data/restaurants.parquet  (upload to Hugging Face, see README.md)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request

S3_BUCKET = "s3://overturemaps-us-west-2/release"
STAC_CATALOG = "https://stac.overturemaps.org/catalog.json"

# Overture `categories.primary` values look like restaurant, indian_restaurant,
# cafe, coffee_shop, fast_food_restaurant, bakery, pizza_restaurant ...
FOOD_REGEX = (r"(restaurant|cafe|coffee|bakery|fast_food|diner|food_court|bistro|canteen|"
              r"pizza|burger|sandwich|tea_room|juice|ice_cream|dessert|sweet_shop|snack|dhaba|biryani|hotel)")
EXCLUDE_REGEX = r"(supply|equipment|consult|school|training|wholesale|machinery|store_supply|pet_hotel|dog_hotel|cat_hotel)"
STRICT_REGEX = r"restaurant"
INDIA_BBOX = (68.0, 6.0, 98.0, 38.0)  # lon_min, lat_min, lon_max, lat_max


def latest_release() -> str:
    """Ask Overture's STAC catalog for the newest release id."""
    req = urllib.request.Request(STAC_CATALOG, headers={"User-Agent": "proxeat/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        cat = json.load(r)
    if isinstance(cat.get("latest"), str):
        return cat["latest"]
    rels = []
    for link in cat.get("links", []):
        m = re.search(r"(\d{4}-\d{2}-\d{2}\.\d+)", str(link.get("href", "")))
        if m:
            rels.append(m.group(1))
    if not rels:
        raise RuntimeError("Could not detect latest Overture release; pass --release explicitly.")
    return sorted(set(rels))[-1]


def detect_schema(con, src: str) -> dict:
    """Overture schema v2.0.0 (release 2026-09-23.0) replaced `categories` with `taxonomy`
    and added `operating_status`. Detect which columns this release has."""
    cols = {r[0].lower() for r in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{src}', hive_partitioning=1)").fetchall()}
    if "taxonomy" in cols:
        cat_expr = "taxonomy.primary"
    elif "categories" in cols:
        cat_expr = "categories.primary"
    else:
        raise RuntimeError(f"Neither 'taxonomy' nor 'categories' found. Columns: {sorted(cols)}")
    return {"cat_expr": cat_expr, "has_status": "operating_status" in cols}


def build_select(src: str, min_conf: float, strict: bool, dedup: bool, bbox=None,
                 cat_expr: str = "taxonomy.primary", has_status: bool = False,
                 include_closed: bool = False) -> str:
    cat = STRICT_REGEX if strict else FOOD_REGEX
    status_sql = ""
    if has_status and not include_closed:
        # keep venues Overture marks open (or doesn't know about); drop closed ones
        status_sql = " AND (operating_status IS NULL OR operating_status = 'open')"
    bbox_sql = ""
    if bbox:
        x0, y0, x1, y1 = bbox
        bbox_sql = (f" AND bbox.xmin >= {x0} AND bbox.xmax <= {x1}"
                    f" AND bbox.ymin >= {y0} AND bbox.ymax <= {y1}")
    qualify = ("QUALIFY row_number() OVER (PARTITION BY lower(names.primary), "
               "round((bbox.ymin + bbox.ymax)/2.0, 4), round((bbox.xmin + bbox.xmax)/2.0, 4) "
               "ORDER BY confidence DESC) = 1") if dedup else ""
    return f"""
    SELECT
      names.primary                                                       AS name,
      (bbox.ymin + bbox.ymax) / 2.0                                       AS lat,
      (bbox.xmin + bbox.xmax) / 2.0                                       AS lon,
      COALESCE(NULLIF(TRIM(addresses[1].locality), ''), 'Unknown')        AS city,
      COALESCE(NULLIF(UPPER(addresses[1].country), ''), '--')             AS country,
      replace(replace({cat_expr}, '_restaurant', ''), '_', ' ')   AS cuisine,
      CAST(NULL AS FLOAT)                                                 AS rating,
      CAST(0 AS INTEGER)                                                  AS reviews,
      CAST(0 AS TINYINT)                                                  AS price_range,
      'overture'                                                          AS source
    FROM read_parquet('{src}', hive_partitioning=1)
    WHERE regexp_matches({cat_expr}, '{cat}')
      AND NOT regexp_matches({cat_expr}, '{EXCLUDE_REGEX}')
      AND confidence >= {min_conf}
      AND names.primary IS NOT NULL
      {status_sql}
      {bbox_sql}
    {qualify}
    """


def run_overture(out: str, release: str | None, source_glob: str | None, min_conf: float,
                 strict: bool, dedup: bool, india_only: bool, counts_only: bool, threads: int,
                 include_closed: bool = False):
    import duckdb

    if source_glob:
        src = source_glob
    else:
        release = release or os.environ.get("OVERTURE_RELEASE") or latest_release()
        src = f"{S3_BUCKET}/{release}/theme=places/type=place/*"
        print(f"Overture release: {release}")
    con = duckdb.connect()
    con.execute(f"PRAGMA threads={threads}")
    con.execute("PRAGMA enable_progress_bar")
    if src.startswith("s3://"):
        con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    sch = detect_schema(con, src)
    print(f"Schema: category column = {sch['cat_expr']}, operating_status present = {sch['has_status']}")
    sel = build_select(src, min_conf, strict, dedup and not counts_only,
                       INDIA_BBOX if india_only else None,
                       sch["cat_expr"], sch["has_status"], include_closed)

    t = time.time()
    if counts_only:
        print("Counting in ONE pass over the needed columns (a few GB; 5-30 min depending on your "
              "internet speed - a progress bar should appear). Tip: add --india-only for a much faster check.")
        total, india = con.execute(
            f"SELECT count(*), count(*) FILTER (WHERE country = 'IN') FROM ({sel})").fetchone()
        print(f"food places @ confidence>={min_conf}: {total:,}   (India: {india:,})   [{time.time()-t:.0f}s]")
        return None

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    print("Streaming from Overture and writing parquet (several minutes for a world pull)...")
    con.execute(f"COPY ({sel}) TO '{out}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)")
    print(f"Wrote {out}  [{time.time()-t:.0f}s]")
    return out


# --------------------------------------------------------------------------- #
# Optional: Kaggle Zomato ratings
# --------------------------------------------------------------------------- #
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _num_lead(x):
    m = re.search(r"\d+(\.\d+)?", str(x).replace(",", ""))
    return float(m.group()) if m else float("nan")


def enrich_with_kaggle(parquet_path: str, csv_path: str, keep_unmatched: bool = False,
                       radius_m: float = 150.0, min_sim: float = 0.55) -> None:
    import numpy as np
    import pandas as pd
    from difflib import SequenceMatcher
    from sklearn.neighbors import BallTree

    kg = pd.read_csv(csv_path, encoding_errors="ignore", low_memory=False)
    cols = {c.lower().strip(): c for c in kg.columns}

    def pick(*names):
        return next((cols[n] for n in names if n in cols), None)

    c_name = pick("name", "restaurant name", "restaurant_name")
    c_lat = pick("latitude", "lat")
    c_lon = pick("longitude", "lon", "lng", "long")
    c_rate = pick("aggregate rating", "aggregate_rating", "rating", "rate")
    c_votes = pick("votes", "reviews", "rating_count", "votes_count")
    c_cost = pick("average cost for two", "average_cost_for_two", "cost_for_two",
                  "approx_cost(for two people)", "cost")
    if not (c_name and c_lat and c_lon and c_rate):
        print("[kaggle] CSV needs name + latitude + longitude + rating columns; found:",
              list(kg.columns)[:15], "-> skipping enrichment (can't match spatially).")
        return

    kg = kg.assign(_lat=pd.to_numeric(kg[c_lat], errors="coerce"),
                   _lon=pd.to_numeric(kg[c_lon], errors="coerce"),
                   _rate=kg[c_rate].map(_num_lead)).dropna(subset=["_lat", "_lon", "_rate"])
    kg = kg[(kg._rate > 0) & (kg._rate <= 5)]
    print(f"[kaggle] usable rows with coords + rating: {len(kg):,}")

    df = pd.read_parquet(parquet_path)
    india = np.flatnonzero((df["country"] == "IN").to_numpy())
    if len(india) == 0:
        print("[kaggle] no India rows in dataset; skipping.")
        return
    pts = np.deg2rad(df.loc[india, ["lat", "lon"]].to_numpy())
    tree = BallTree(pts, metric="haversine")
    names_in = df["name"].to_numpy()[india]
    nn_cache = {}

    def norm_cached(i):
        v = nn_cache.get(i)
        if v is None:
            v = nn_cache[i] = _norm(names_in[i])
        return v

    kq = np.deg2rad(kg[["_lat", "_lon"]].to_numpy())
    cand = tree.query_radius(kq, r=radius_m / 1000.0 / 6371.0)
    matched, unmatched_rows = 0, []
    rating = df["rating"].to_numpy(dtype="float32", copy=True)
    reviews = df["reviews"].to_numpy(dtype="int32", copy=True)
    price = df["price_range"].to_numpy(dtype="int8", copy=True)
    src = df["source"].to_numpy(dtype=object, copy=True)

    for k, (row, hits) in enumerate(zip(kg.itertuples(index=False), cand)):
        kn = _norm(getattr(row, c_name) if hasattr(row, c_name) else kg.iloc[k][c_name])
        best, best_s = None, 0.0
        for h in hits:
            nm = norm_cached(h)
            s = SequenceMatcher(None, kn, nm).ratio()
            if kn and nm and (kn in nm or nm in kn):
                s = max(s, 0.85)
            if s > best_s:
                best, best_s = h, s
        if best is not None and best_s >= min_sim:
            gi = india[best]
            rating[gi] = kg.iloc[k]["_rate"]
            if c_votes:
                reviews[gi] = int(_num_lead(kg.iloc[k][c_votes]) or 0) if pd.notna(kg.iloc[k][c_votes]) else 0
            if c_cost:
                cost = _num_lead(kg.iloc[k][c_cost])
                if cost == cost:  # not NaN
                    price[gi] = 1 if cost <= 300 else 2 if cost <= 700 else 3 if cost <= 1500 else 4
            src[gi] = "overture+zomato"
            matched += 1
        else:
            unmatched_rows.append(k)

    df["rating"], df["reviews"], df["price_range"], df["source"] = rating, reviews, price, src
    print(f"[kaggle] matched {matched:,} / {len(kg):,} Kaggle venues to open-data venues")
    if keep_unmatched and unmatched_rows:
        extra = kg.iloc[unmatched_rows]
        add = pd.DataFrame({
            "name": extra[c_name].astype(str), "lat": extra["_lat"], "lon": extra["_lon"],
            "city": extra[pick("city", "location", "locality")].astype(str) if pick("city", "location", "locality") else "Unknown",
            "country": "IN", "cuisine": "", "rating": extra["_rate"].astype("float32"),
            "reviews": 0, "price_range": 0, "source": "zomato_kaggle",
        })
        df = pd.concat([df, add], ignore_index=True)
        print(f"[kaggle] appended {len(add):,} unmatched venues (source=zomato_kaggle; may be closed)")
    df = df.astype({"rating": "float32", "reviews": "int32", "price_range": "int8"})
    df.to_parquet(parquet_path, index=False, compression="zstd", row_group_size=100_000)


def summarize(path: str) -> None:
    import pandas as pd
    df = pd.read_parquet(path, columns=["country", "source", "rating"])
    print(f"\nTOTAL rows: {len(df):,}")
    print("India rows :", f"{int((df.country == 'IN').sum()):,}")
    print("With rating:", f"{int(df.rating.notna().sum()):,}")
    print("By source  :", df.source.value_counts().to_dict())
    print("Top countries:", df.country.value_counts().head(10).to_dict())
    print(f"File size  : {os.path.getsize(path)/1e6:.0f} MB")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join("data", "restaurants.parquet"))
    ap.add_argument("--release", help="Overture release id (default: latest via STAC)")
    ap.add_argument("--source-glob", help="Override the parquet source (local path/glob, for testing)")
    ap.add_argument("--min-conf", type=float, default=0.7)
    ap.add_argument("--strict", action="store_true", help="only categories containing 'restaurant'")
    ap.add_argument("--dedup", action="store_true", help="drop exact duplicates (same name + ~10 m); slow/heavy on a world pull, Overture is already conflated")
    ap.add_argument("--india-only", action="store_true")
    ap.add_argument("--counts-only", action="store_true")
    ap.add_argument("--include-closed", action="store_true", help="keep venues Overture marks as not open")
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--kaggle", help="Kaggle Zomato CSV (needs lat/lon + rating) to add ratings")
    ap.add_argument("--keep-unmatched", action="store_true")
    a = ap.parse_args(argv)

    out = run_overture(a.out, a.release, a.source_glob, a.min_conf, a.strict,
                       a.dedup, a.india_only, a.counts_only, a.threads, a.include_closed)
    if a.counts_only or not out:
        return
    if a.kaggle:
        enrich_with_kaggle(out, a.kaggle, a.keep_unmatched)
    summarize(out)


if __name__ == "__main__":
    sys.exit(main())
