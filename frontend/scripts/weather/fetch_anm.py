"""
Extrage din grila ANM (1 km, zilnic) tmax / tmin / precip si le agrega pe judet.
Pentru fiecare judet si zi calculeaza media, maximul si procentul de celule uscate (dry_fraction),
ca sa nu se piarda situatiile in care nu a plouat peste tot in judet.

Rezultat: out/anm_county_daily.parquet (+ cache pe judet in out/cache/).

Exemple:
  python fetch_anm.py                      # toate judetele, toata perioada
  python fetch_anm.py --counties TL,CT     # doar cateva
  python fetch_anm.py --start 2024-01-01 --end 2024-12-31 --counties B   # test rapid
Zilele pe care Zarr-ul de serii temporale le are goale (ANM il actualizeaza cu intarziere sau sare zile) se
completeaza automat din GeoTIFF-ul zilnic al ANM (/data/grid/cog/<var>/<zi>.tif), care are aceeasi grila si aceleasi
valori. Licenta datelor ANM: CC BY 4.0 (cu mentionarea sursei ANM).
"""
import argparse
import os
import time

import numpy as np
import pandas as pd
import shapely
import xarray as xr

from common import ANM_ZARR, CACHE, DRY_MM, OUT, START, load_counties, pick_counties

VARS = ["tmax", "tmin", "precip"]
COG_URL = "https://opendata.geo.meteoromania.ro/data/grid/cog/{var}/{date}.tif"
_COG_MEM = {}  # (var, data) -> matrice 2D (lat, lon) sau None; evita citirea repetata pentru fiecare judet


def read_cog(var, date):
    """Matricea nationala (483 x 972) a unei zile din GeoTIFF-ul ANM; NaN unde nu sunt date. None daca ziua nu exista."""
    key = (var, date)
    if key in _COG_MEM:
        return _COG_MEM[key]
    path = CACHE / f"cog_{var}_{date}.npy"
    arr = None
    if path.exists():
        arr = np.load(path)
    else:
        try:
            # rasterio aduce propriul PROJ; fara asta, un PROJ de la alt program (ex. PostgreSQL) poate umple consola de erori
            import rasterio

            os.environ.setdefault("PROJ_DATA", os.path.join(os.path.dirname(rasterio.__file__), "proj_data"))
            with rasterio.open(COG_URL.format(var=var, date=date)) as src:
                arr = src.read(1).astype("float32")
                if src.nodata is not None:
                    arr[arr == src.nodata] = np.nan
            np.save(path, arr)
        except Exception as e:  # fisier lipsa (404) sau retea
            print(f"   GeoTIFF indisponibil {var} {date}: {str(e)[:80]}")
    if arr is not None and not np.isfinite(arr).any():
        arr = None  # fisier gol (ANM nu are inca valori pentru ziua aceea)
    _COG_MEM[key] = arr
    return arr


def open_grid():
    return xr.open_zarr(ANM_ZARR, consolidated=None)


def last_common_date(ds):
    """Cea mai recenta zi pentru care ANM a publicat cel putin o variabila (Zarr-ul si GeoTIFF-urile)."""
    last = ds.attrs.get("anm:last_valid_date", {})
    dates = [pd.Timestamp(last[v]) for v in VARS if v in last]
    return max(dates) if dates else pd.Timestamp(ds.time.values[-1])


def county_mask(geom, lat, lon):
    """Masca (lat, lon) cu celulele al caror centru e in poligonul judetului."""
    lon2d, lat2d = np.meshgrid(lon, lat)
    shapely.prepare(geom)
    return shapely.contains_xy(geom, lon2d, lat2d)


def aggregate(ds, county, start, end):
    minx, miny, maxx, maxy = county["geom"].bounds
    pad = 0.011
    sub = ds[VARS].sel(
        lat=slice(maxy + pad, miny - pad), lon=slice(minx - pad, maxx + pad), time=slice(start, end)
    )
    sub = sub.load()
    mask = county_mask(county["geom"], sub.lat.values, sub.lon.values)
    n = int(mask.sum())
    if n == 0:
        raise RuntimeError(f"{county['id']}: nicio celula in interior (verifica poligonul)")
    cols = {}
    lat0 = int(ds.get_index("lat").get_loc(sub.lat.values[0]))
    lon0 = int(ds.get_index("lon").get_loc(sub.lon.values[0]))
    nlat, nlon = len(sub.lat), len(sub.lon)
    filled = {v: [] for v in VARS}
    for v in VARS:
        a = sub[v].values.astype("float32")[:, mask]  # (timp, celule)
        # zile fara nicio valoare in Zarr: incercam GeoTIFF-ul zilnic
        for k in np.where(~np.isfinite(a).any(axis=1))[0]:
            day = str(sub.time.values[k])[:10]
            full = read_cog(v, day)
            if full is not None:
                a[k] = full[lat0 : lat0 + nlat, lon0 : lon0 + nlon][mask]
                filled[v].append(day)
        cols[v] = a
    note = ", ".join(f"{v}: {len(d)} zile" for v, d in filled.items() if d)
    if note:
        print(f"   {county['id']}: completat din GeoTIFF ({note})")
    valid = np.isfinite(cols["precip"])
    nvalid = valid.sum(axis=1)
    with np.errstate(all="ignore"):
        df = pd.DataFrame(
            {
                "date": sub.time.values,
                "judet": county["id"],
                "cells": nvalid,
                "tmax_mean": np.nanmean(cols["tmax"], axis=1),
                "tmax_max": np.nanmax(cols["tmax"], axis=1),
                "tmin_mean": np.nanmean(cols["tmin"], axis=1),
                "precip_mean": np.nanmean(cols["precip"], axis=1),
                "precip_max": np.nanmax(cols["precip"], axis=1),
                "dry_fraction": np.nansum(cols["precip"] < DRY_MM, axis=1) / np.where(nvalid > 0, nvalid, np.nan),
            }
        )
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    return df, n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=START)
    ap.add_argument("--end", default=None, help="implicit: ultima zi disponibila in ANM")
    ap.add_argument("--counties", default=None, help="coduri separate prin virgula, ex. TL,CT,B")
    ap.add_argument("--refresh", action="store_true", help="ignora cache-ul")
    args = ap.parse_args()

    ds = open_grid()
    end = args.end or last_common_date(ds).strftime("%Y-%m-%d")
    print(f"ANM: {args.start} -> {end}")
    counties = pick_counties(load_counties(), args.counties)

    parts = []
    for i, c in enumerate(counties, 1):
        cache = CACHE / f"anm_{c['id']}_{args.start}_{end}.parquet"
        if cache.exists() and not args.refresh:
            df = pd.read_parquet(cache)
            print(f"[{i}/{len(counties)}] {c['id']} {c['name']}: din cache ({len(df)} zile)")
        else:
            t = time.time()
            df, n = aggregate(ds, c, args.start, end)
            df.to_parquet(cache)
            print(f"[{i}/{len(counties)}] {c['id']} {c['name']}: {n} celule, {len(df)} zile, {time.time()-t:.0f}s")
        parts.append(df)

    out = pd.concat(parts, ignore_index=True)
    out.to_parquet(OUT / "anm_county_daily.parquet")
    print(f"Scris out/anm_county_daily.parquet: {len(out)} randuri")


if __name__ == "__main__":
    main()
