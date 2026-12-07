# Proxeat

Geospatial restaurant discovery: Streamlit + scikit-learn BallTree (haversine) + Folium.
Data = real places from Overture Maps (Places theme), optionally enriched with Zomato ratings from a Kaggle CSV.

## 1. Build the real dataset (once, on your laptop)

```bash
pip install -r requirements-dev.txt
python fetch_data.py --counts-only          # see how many rows you'd get first
python fetch_data.py                        # latest Overture release, worldwide, confidence >= 0.7
# optional ratings (CSV needs name + latitude + longitude + rating columns):
python fetch_data.py --kaggle zomato.csv
```

Output: `data/restaurants.parquet`. Useful flags: `--min-conf 0.8` (smaller, cleaner), `--strict`
(only categories containing "restaurant"), `--india-only`, `--release <id>`.

> The Overture S3 query was tested here only against an Overture-shaped local file, not the live bucket.
> If Overture changed a column name in a new release, `build_select()` in `fetch_data.py` is the one place to fix.

## 2. Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```
No data file yet? The app offers a button that generates SYNTHETIC demo data (clearly badged, not real).

## 3. Deploy

1. Create a free Hugging Face **Dataset** repo and upload `restaurants.parquet`.
2. Push the code (without `data/`) to GitHub.
3. Streamlit Cloud -> New app -> add this secret:
   `PROXEAT_DATA_URL = "https://huggingface.co/datasets/<user>/<repo>/resolve/main/restaurants.parquet"`
4. First boot downloads the file and builds the tree (cached until the app restarts).

**Memory:** measured on 5M synthetic rows: ~1.15 GB peak and ~0.8 GB steady after load (synthetic names are short; real names are longer, so expect somewhat more). Streamlit Community
Cloud's limit is around 1 GB (check current docs), so a full world pull may not fit. Options: raise `--min-conf`
to 0.8+, keep fewer rows, or deploy on a Hugging Face Space (Streamlit SDK, more RAM on the free tier).

## 4. Benchmark leaf sizes

```bash
python leaf_size_analysis.py --leaf-sizes 2 5 10 20 50 100 200 500 --n 1000000
```

## Notes
- Overture has no ratings/reviews/prices, so those are blank unless you enrich from Kaggle. Unrated venues pass the rating filter.
- "Verify" links on every card/popup open Google Maps / OpenStreetMap for a quick cross-check (plain links, no API).
- GPS uses `streamlit-geolocation`; the `?gps_lat=&gps_lon=` URL parameters also work.
- OSRM's public demo server is rate-limited; routes fall back to a straight line if it is unreachable.
