"""Standalone BallTree leaf-size benchmark (haversine).

    python leaf_size_analysis.py                          # uses data/restaurants.parquet if present
    python leaf_size_analysis.py --n 1000000 --trials 300
    python leaf_size_analysis.py --leaf-sizes 2 5 10 20 40 80 160 320 500

Reports build_ms, mem_mb, NN / KNN / Range latency (microseconds) per leaf size and ranks
them with a weighted, min-max normalised score:
    0.10*build + 0.35*NN + 0.30*KNN + 0.25*range   (lower is better)
Writes leaf_size_results.csv, leaf_size_ranked.csv and leaf_size_charts.png.
"""
import argparse
import os
import time

import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

EARTH_R = 6371.0
DEFAULT_SIZES = [2, 5, 10, 20, 30, 50, 80, 120, 200, 350, 500]
WEIGHTS = {"build_ms": 0.10, "nn_us": 0.35, "knn_us": 0.30, "range_us": 0.25}


def load_points(path, n, seed):
    if path and os.path.exists(path):
        t = pd.read_parquet(path, columns=["lat", "lon"])
        if n and len(t) > n:
            t = t.sample(n, random_state=seed)
        print(f"Using {len(t):,} real points from {path}")
        return t[["lat", "lon"]].to_numpy(dtype=np.float64)
    rng = np.random.default_rng(seed)
    n = n or 500_000
    print(f"No data file - using {n:,} random points on the sphere")
    lat = np.degrees(np.arcsin(rng.uniform(-1, 1, n)))
    lon = rng.uniform(-180, 180, n)
    return np.column_stack([lat, lon])


def bench(pts_rad, queries_rad, leaf, k, radius_km):
    t0 = time.perf_counter()
    tree = BallTree(pts_rad, leaf_size=leaf, metric="haversine")
    build_ms = (time.perf_counter() - t0) * 1000
    data, idx, node_data, node_bounds = [np.asarray(a) for a in tree.get_arrays()]
    mem_mb = (data.nbytes + idx.nbytes + node_data.nbytes + node_bounds.nbytes) / 1e6

    def per_query_us(fn):
        t = time.perf_counter()
        for q in queries_rad:
            fn(q[None, :])
        return (time.perf_counter() - t) / len(queries_rad) * 1e6

    return {
        "leaf_size": leaf, "build_ms": build_ms, "mem_mb": mem_mb,
        "nn_us": per_query_us(lambda q: tree.query(q, k=1)),
        "knn_us": per_query_us(lambda q: tree.query(q, k=k)),
        "range_us": per_query_us(lambda q: tree.query_radius(q, r=radius_km / EARTH_R, count_only=True)),
    }


def minmax(s):
    rng = s.max() - s.min()
    return (s - s.min()) / rng if rng > 0 else s * 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join("data", "restaurants.parquet"))
    ap.add_argument("--n", type=int, default=0, help="subsample size (0 = all / 500k random)")
    ap.add_argument("--leaf-sizes", type=int, nargs="+", default=DEFAULT_SIZES)
    ap.add_argument("--trials", type=int, default=200, help="random query points per leaf size")
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--radius-km", type=float, default=30.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-plot", action="store_true")
    a = ap.parse_args()

    pts = load_points(a.data, a.n, a.seed)
    rng = np.random.default_rng(a.seed)
    # queries are jittered real points -> realistic density
    q = pts[rng.integers(0, len(pts), a.trials)] + rng.normal(0, 0.05, (a.trials, 2))
    q[:, 0] = np.clip(q[:, 0], -89, 89)
    pts_rad, q_rad = np.deg2rad(pts), np.deg2rad(q)

    rows = []
    for leaf in a.leaf_sizes:
        r = bench(pts_rad, q_rad, leaf, a.k, a.radius_km)
        rows.append(r)
        print(f"leaf={leaf:>4}  build={r['build_ms']:>9.0f} ms  mem={r['mem_mb']:>7.1f} MB  "
              f"NN={r['nn_us']:>8.1f} us  KNN={r['knn_us']:>8.1f} us  Range={r['range_us']:>9.1f} us")
    df = pd.DataFrame(rows)
    df["score"] = sum(w * minmax(df[c]) for c, w in WEIGHTS.items())
    ranked = df.sort_values("score").reset_index(drop=True)
    ranked.index += 1

    print("\nRanked (lower composite score = better):")
    print(ranked.round(2).to_string())
    df.to_csv("leaf_size_results.csv", index=False)
    ranked.to_csv("leaf_size_ranked.csv", index_label="rank")
    print(f"\nBest leaf size: {int(ranked.iloc[0].leaf_size)}   (saved CSVs)")

    if not a.no_plot:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            print("matplotlib not installed - skipping charts")
            return
        fig, ax = plt.subplots(2, 3, figsize=(15, 8))
        panels = [("build_ms", "Build time (ms)"), ("mem_mb", "Tree memory (MB)"), ("nn_us", "NN query (us)"),
                  ("knn_us", f"KNN k={a.k} (us)"), ("range_us", f"Range {a.radius_km:g} km (us)"),
                  ("score", "Composite score (lower = better)")]
        for axis, (col, title) in zip(ax.ravel(), panels):
            axis.plot(df.leaf_size, df[col], marker="o")
            axis.set_xscale("log")
            axis.set_title(title)
            axis.set_xlabel("leaf_size")
            axis.grid(alpha=.3)
        fig.suptitle(f"BallTree (haversine) leaf-size benchmark - {len(pts):,} points")
        fig.tight_layout()
        fig.savefig("leaf_size_charts.png", dpi=120)
        print("Saved leaf_size_charts.png")


if __name__ == "__main__":
    main()
