"""
Adauga date meteo fiecarui eveniment din CSV.

- Evenimente cu coordonate bune (precizie 'precis'/'sat'): se foloseste CELULA ANM de 1 km a evenimentului
  (precipitatii, precip_7d/30d, dry_days) si FWI calculat cu precipitatiile din celula + umiditatea/vantul/temperatura
  de la ora 12 a judetului. weather_precision = 'cell'.
- Evenimente cu coordonate nesigure (ex. 'eroare') sau fara coordonate: valorile judetului. weather_precision = 'county'
  (nu le amesteca cu cele 'cell' in analize de risc).
- Fara data exacta sau judet necunoscut: weather_precision = 'none'.

Intrari: CSV-ul de evenimente, out/openmeteo_county_noon.parquet, out/weather_county_daily.parquet
Iesire : out/events_weather.csv (cheie: `row` = pozitia in CSV, plus `link`)

  python enrich_events.py
  python enrich_events.py --csv ../../Articole/RadioConstanta_incendii_geolocalizat_meteo.csv
"""
import argparse
import unicodedata
import warnings

import numpy as np
import pandas as pd

from common import ANM_ZARR, DRY_MM, OUT, ROOT, START, load_counties
from fetch_anm import VARS, last_common_date, open_grid, read_cog
from fwi import fwi_class, fwi_series
from build_weather import dry_run_length

PRECISE = {"precis", "sat"}  # valorile din `precizie_geocodare` considerate suficient de bune pentru celula
SEARCH_RADIUS = 3  # celule: daca celula e pe mare/in afara grilei, cautam cea mai apropiata valida


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return s.replace("judetul", "").replace("-", " ").strip()


def nearest_valid_cell(valid, lat_arr, lon_arr, lat, lon):
    i = int(np.abs(lat_arr - lat).argmin())
    j = int(np.abs(lon_arr - lon).argmin())
    if valid[i, j]:
        return i, j
    best, bd = None, 1e9
    for di in range(-SEARCH_RADIUS, SEARCH_RADIUS + 1):
        for dj in range(-SEARCH_RADIUS, SEARCH_RADIUS + 1):
            ii, jj = i + di, j + dj
            if 0 <= ii < valid.shape[0] and 0 <= jj < valid.shape[1] and valid[ii, jj] and di * di + dj * dj < bd:
                best, bd = (ii, jj), di * di + dj * dj
    return best


def cell_series(ds, i, j, end, om_county):
    """Seria zilnica a unei celule + FWI. om_county: DataFrame (date, temp12, rh12, wind12) pentru judet."""
    s = ds[VARS].isel(lat=i, lon=j).sel(time=slice(START, end)).load()
    df = pd.DataFrame({"date": pd.to_datetime(s.time.values), **{v: s[v].values for v in VARS}})
    df["date"] = df["date"].dt.strftime("%Y-%m-%d")
    for v in VARS:  # zilele goale din Zarr se completeaza din GeoTIFF-ul zilnic (vezi fetch_anm.read_cog)
        for k in df.index[df[v].isna()]:
            full = read_cog(v, df.at[k, "date"])
            if full is not None and np.isfinite(full[i, j]):
                df.at[k, v] = float(full[i, j])
    df = df.merge(om_county, on="date", how="left")
    p = df["precip"]
    df["precip_7d"] = p.rolling(7, min_periods=7).sum()
    df["precip_30d"] = p.rolling(30, min_periods=30).sum()
    df["dry_days"] = dry_run_length((p < DRY_MM).fillna(False).to_numpy())
    f = fwi_series(pd.to_datetime(df["date"]), df["temp12"], df["rh12"], df["wind12"], df["precip"])
    f.index = df.index
    df = pd.concat([df, f[["fwi"]]], axis=1)
    df["fwi_class"] = df["fwi"].map(fwi_class)
    return df.set_index("date")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(ROOT / "Articole" / "RadioConstanta_incendii_geolocalizat_meteo.csv"))
    args = ap.parse_args()
    warnings.filterwarnings("ignore", category=RuntimeWarning)

    ev = pd.read_csv(args.csv, encoding="utf-8-sig")
    ev.insert(0, "row", range(len(ev)))
    ev["date_iso"] = pd.to_datetime(ev["data"], errors="coerce").dt.strftime("%Y-%m-%d")

    counties = load_counties()
    by_name = {norm(c["name"]): c["id"] for c in counties}
    ev["judet_id"] = ev["judet"].map(lambda x: by_name.get(norm(x)) if pd.notna(x) else None)

    om = pd.read_parquet(OUT / "openmeteo_county_noon.parquet")
    wc = pd.read_parquet(OUT / "weather_county_daily.parquet").set_index(["judet", "date"])

    ds = open_grid()
    end = last_common_date(ds).strftime("%Y-%m-%d")
    ref_day = (last_common_date(ds) - pd.Timedelta(days=60)).strftime("%Y-%m-%d")
    valid = np.isfinite(ds["precip"].sel(time=ref_day).load().values)
    lat_arr, lon_arr = ds.lat.values, ds.lon.values

    cache = {}
    rows = []
    for _, e in ev.iterrows():
        base = {"row": e["row"], "link": e.get("link"), "data": e["date_iso"], "judet": e["judet_id"]}
        d, jid = e["date_iso"], e["judet_id"]
        if pd.isna(d) or jid is None or (jid, d) not in wc.index:
            rows.append({**base, "weather_precision": "none"})
            continue

        cell = None
        lat, lon = e.get("latitudine"), e.get("longitudine")
        if str(e.get("precizie_geocodare")) in PRECISE and pd.notna(lat) and pd.notna(lon):
            cell = nearest_valid_cell(valid, lat_arr, lon_arr, float(lat), float(lon))

        if cell is not None:
            key = (cell, jid)
            if key not in cache:
                cache[key] = cell_series(ds, *cell, end, om[om["judet"] == jid][["date", "temp12", "rh12", "wind12"]])
            r = cache[key].loc[d] if d in cache[key].index else None
            if r is not None:
                rows.append({**base, "weather_precision": "cell",
                             "cell_lat": round(float(lat_arr[cell[0]]), 3), "cell_lon": round(float(lon_arr[cell[1]]), 3),
                             "tmax": r["tmax"], "tmin": r["tmin"], "precip": r["precip"],
                             "precip_7d": r["precip_7d"], "precip_30d": r["precip_30d"], "dry_days": r["dry_days"],
                             "temp12": r["temp12"], "rh12": r["rh12"], "wind12": r["wind12"],
                             "fwi": r["fwi"], "fwi_class": r["fwi_class"]})
                continue

        c = wc.loc[(jid, d)]
        rows.append({**base, "weather_precision": "county",
                     "tmax": c["tmax_mean"], "tmin": c["tmin_mean"], "precip": c["precip_mean"],
                     "precip_7d": c["precip_7d"], "precip_30d": c["precip_30d"], "dry_days": c["dry_days"],
                     "dry_fraction": c["dry_fraction"],
                     "temp12": c["temp12"], "rh12": c["rh12"], "wind12": c["wind12"],
                     "fwi": c["fwi"], "fwi_class": c["fwi_class"]})

    out = pd.DataFrame(rows)
    num = out.select_dtypes("number").columns.difference(["row"])
    out[num] = out[num].astype("float64").round(2)
    out.to_csv(OUT / "events_weather.csv", index=False, encoding="utf-8")
    print(f"Scris out/events_weather.csv: {len(out)} evenimente")
    print(out["weather_precision"].value_counts().to_string())
    print("Fara FWI (in afara sezonului sau date lipsa):", int(out["fwi"].isna().sum()))


if __name__ == "__main__":
    main()
