"""Generate SYNTHETIC restaurant data for testing the app / engine.

Every row is tagged source='demo' and the app shows a banner. These are NOT
real restaurants - use fetch_data.py for the real Overture dataset.

    python make_demo_data.py --n 200000
"""
import argparse
import os

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

# (city, country, lat, lon, weight)  - real city centres, used only to place synthetic points
CITIES = [
    ("Kochi", "IN", 9.9312, 76.2673, 9), ("Thiruvananthapuram", "IN", 8.5241, 76.9366, 6),
    ("Kozhikode", "IN", 11.2588, 75.7804, 5), ("Bengaluru", "IN", 12.9716, 77.5946, 12),
    ("Mumbai", "IN", 19.0760, 72.8777, 12), ("Delhi", "IN", 28.6139, 77.2090, 12),
    ("Chennai", "IN", 13.0827, 80.2707, 9), ("Hyderabad", "IN", 17.3850, 78.4867, 9),
    ("Kolkata", "IN", 22.5726, 88.3639, 8), ("Pune", "IN", 18.5204, 73.8567, 7),
    ("Ahmedabad", "IN", 23.0225, 72.5714, 6), ("Jaipur", "IN", 26.9124, 75.7873, 5),
    ("London", "GB", 51.5072, -0.1276, 6), ("Paris", "FR", 48.8566, 2.3522, 6),
    ("New York", "US", 40.7128, -74.0060, 8), ("Los Angeles", "US", 34.0522, -118.2437, 6),
    ("Tokyo", "JP", 35.6762, 139.6503, 8), ("Singapore", "SG", 1.3521, 103.8198, 5),
    ("Dubai", "AE", 25.2048, 55.2708, 4), ("Sydney", "AU", -33.8688, 151.2093, 4),
    ("Sao Paulo", "BR", -23.5505, -46.6333, 5), ("Berlin", "DE", 52.5200, 13.4050, 4),
    ("Istanbul", "TR", 41.0082, 28.9784, 4), ("Bangkok", "TH", 13.7563, 100.5018, 5),
]
CUISINES = ["indian", "south indian", "kerala", "chinese", "italian", "cafe", "pizza", "burger",
            "bakery", "seafood", "biryani", "fast food", "japanese", "thai", "mexican", "coffee shop"]
FIRST = ["Spice", "Royal", "Green", "Golden", "Blue", "Urban", "Village", "Coastal", "Little", "Grand"]
SECOND = ["Garden", "Kitchen", "Table", "Bistro", "House", "Corner", "Palace", "Diner", "Cafe", "Grill"]


def generate(n: int, out: str, seed: int = 7) -> str:
    rng = np.random.default_rng(seed)
    w = np.array([c[4] for c in CITIES], dtype=float)
    w /= w.sum()
    ci = rng.choice(len(CITIES), size=n, p=w)
    clat = np.array([c[2] for c in CITIES])[ci]
    clon = np.array([c[3] for c in CITIES])[ci]
    spread = rng.gamma(2.0, 0.035, size=n)            # heavier core, long tail
    ang = rng.uniform(0, 2 * np.pi, size=n)
    lat = clat + spread * np.sin(ang)
    lon = clon + spread * np.cos(ang) / np.maximum(np.cos(np.radians(clat)), 0.2)

    pool = np.array([f"{a} {b} {i}" for i in range(1, 8) for a in FIRST for b in SECOND], dtype=object)
    name = pool[rng.integers(0, len(pool), size=n)]
    cuisine = np.array(CUISINES, dtype=object)[rng.integers(0, len(CUISINES), size=n)]
    city = np.array([c[0] for c in CITIES], dtype=object)[ci]
    country = np.array([c[1] for c in CITIES], dtype=object)[ci]
    rated = rng.random(n) < 0.3
    rating = np.where(rated, np.clip(rng.normal(4.0, 0.5, n), 2.5, 5.0), np.nan).astype(np.float32)
    reviews = np.where(rated, rng.integers(5, 3000, n), 0).astype(np.int32)
    price = np.where(rated, rng.integers(1, 5, n), 0).astype(np.int8)

    table = pa.table({
        "name": pa.array(name, pa.string()), "lat": lat, "lon": lon,
        "city": pa.array(city, pa.string()), "country": pa.array(country, pa.string()),
        "cuisine": pa.array(cuisine, pa.string()), "rating": rating, "reviews": reviews,
        "price_range": price, "source": pa.array(["demo"] * n, pa.string()),
    })
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    pq.write_table(table, out, compression="zstd", row_group_size=200_000)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200_000)
    ap.add_argument("--out", default=os.path.join("data", "restaurants.parquet"))
    a = ap.parse_args()
    print("wrote", generate(a.n, a.out), f"({a.n:,} SYNTHETIC rows)")
