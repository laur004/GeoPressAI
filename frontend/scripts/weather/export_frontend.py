"""
Exporta tabelul zilnic in fisiere JSON compacte pentru frontend: public/weather/<an>.json + meta.json.
Fiecare fisier: {"fields": [...], "days": {"2024-07-12": {"Tulcea": [valori in ordinea `fields`]}}}
(null = lipsa). Cheile sunt numele judetelor, ca in GeoJSON si in evenimente.

  python export_frontend.py     (dupa build_weather.py)
"""
import json

import pandas as pd

from common import OUT, ROOT, load_counties

FIELDS = {  # coloana -> zecimale
    "fwi": 1,
    "tmax_mean": 1,
    "tmin_mean": 1,
    "precip_mean": 1,
    "precip_7d": 1,
    "precip_30d": 1,
    "dry_days": 0,
    "dry_fraction": 2,
    "rh12": 0,
    "wind12": 0,
}


def clean(v, nd):
    if pd.isna(v):
        return None
    return int(round(v)) if nd == 0 else round(float(v), nd)


def main():
    d = pd.read_parquet(OUT / "weather_county_daily.parquet")
    names = {c["id"]: c["name"] for c in load_counties()}
    d["name"] = d["judet"].map(names)
    dest = ROOT / "public" / "weather"
    dest.mkdir(exist_ok=True)

    for year, g in d.groupby(d["date"].str[:4]):
        days = {}
        for row in g.itertuples(index=False):
            vals = [clean(getattr(row, col), nd) for col, nd in FIELDS.items()]
            days.setdefault(row.date, {})[row.name] = vals
        path = dest / f"{year}.json"
        path.write_text(json.dumps({"fields": list(FIELDS), "days": days}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{path.name}: {len(days)} zile, {path.stat().st_size/1024:.0f} KB")

    meta = {"first": d["date"].min(), "last": d["date"].max(), "years": sorted(d["date"].str[:4].unique().tolist()), "fields": list(FIELDS)}
    (dest / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    print("meta.json:", meta["first"], "->", meta["last"])


if __name__ == "__main__":
    main()
