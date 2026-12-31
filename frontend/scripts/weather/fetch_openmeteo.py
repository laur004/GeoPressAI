"""
Descarca din Open-Meteo (arhiva) ce NU exista in grila ANM: temperatura, umiditatea relativa si
vantul de la ora 12 (ora Romaniei), pentru un punct reprezentativ (in interiorul poligonului) per judet.
Cererile sunt pe judet si pe an, cu cache pe disc, pauze intre cereri si reincercari la 429/5xx.

Rezultat: out/openmeteo_county_noon.parquet  (date, judet, lat, lon, temp12, rh12, wind12 [km/h])

  python fetch_openmeteo.py
  python fetch_openmeteo.py --counties TL,CT --start 2024-01-01 --end 2024-12-31
Datele sunt reanaliza (ERA5/ERA5-Land, alese de Open-Meteo), nu masuratori de la statie.
"""
import argparse
import time
from datetime import date, timedelta

import pandas as pd
import requests

from common import CACHE, OUT, START, load_counties, pick_counties

URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m"]
ARCHIVE_LAG_DAYS = 7  # arhiva are intarziere de cateva zile


def get_json(params, tries=6):
    wait = 5
    for k in range(tries):
        r = requests.get(URL, params=params, timeout=60)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504):
            # la limita pe minut/ora asteptam; la limita zilnica reincercarea nu ajuta
            msg = r.text[:200]
            print(f"   HTTP {r.status_code}: {msg} -> astept {wait}s (incercarea {k+1}/{tries})")
            if "Daily" in msg:
                raise SystemExit("Limita zilnica Open-Meteo atinsa. Reia scriptul mai tarziu (cache-ul pastreaza ce s-a descarcat).")
            time.sleep(wait)
            wait = min(wait * 3, 120)
            continue
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    raise RuntimeError("Prea multe reincercari")


def fetch_year(lat, lon, start, end):
    data = get_json(
        {
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "start_date": start,
            "end_date": end,
            "hourly": ",".join(HOURLY),
            "timezone": "Europe/Bucharest",
        }
    )
    h = pd.DataFrame(data["hourly"])
    h["time"] = pd.to_datetime(h["time"])
    noon = h[h["time"].dt.hour == 12].copy()
    noon["date"] = noon["time"].dt.strftime("%Y-%m-%d")
    return noon.rename(
        columns={"temperature_2m": "temp12", "relative_humidity_2m": "rh12", "wind_speed_10m": "wind12"}
    )[["date", "temp12", "rh12", "wind12"]]


def year_ranges(start, end):
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    for y in range(s.year, e.year + 1):
        a = max(s, pd.Timestamp(y, 1, 1))
        b = min(e, pd.Timestamp(y, 12, 31))
        yield a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=START)
    ap.add_argument("--end", default=None, help=f"implicit: azi - {ARCHIVE_LAG_DAYS} zile")
    ap.add_argument("--counties", default=None)
    ap.add_argument("--sleep", type=float, default=1.5, help="pauza intre cereri (s)")
    args = ap.parse_args()
    end = args.end or (date.today() - timedelta(days=ARCHIVE_LAG_DAYS)).isoformat()
    print(f"Open-Meteo: {args.start} -> {end}")

    counties = pick_counties(load_counties(), args.counties)
    parts = []
    for i, c in enumerate(counties, 1):
        pt = c["geom"].representative_point()  # garantat in interiorul poligonului
        lat, lon = pt.y, pt.x
        frames = []
        for a, b in year_ranges(args.start, end):
            cache = CACHE / f"om_{c['id']}_{a}_{b}.parquet"
            if cache.exists():
                frames.append(pd.read_parquet(cache))
                continue
            df = fetch_year(lat, lon, a, b)
            df.to_parquet(cache)
            frames.append(df)
            time.sleep(args.sleep)
        df = pd.concat(frames, ignore_index=True)
        df.insert(1, "judet", c["id"])
        df["lat"], df["lon"] = round(lat, 4), round(lon, 4)
        parts.append(df)
        print(f"[{i}/{len(counties)}] {c['id']} {c['name']} ({lat:.3f}, {lon:.3f}): {len(df)} zile")

    out = pd.concat(parts, ignore_index=True)
    out.to_parquet(OUT / "openmeteo_county_noon.parquet")
    print(f"Scris out/openmeteo_county_noon.parquet: {len(out)} randuri")


if __name__ == "__main__":
    main()
