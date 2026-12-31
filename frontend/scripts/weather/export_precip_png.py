"""
Imagini cu precipitatiile zilnice pe grila ANM de 1 km, pentru suprapunerea pe harta (public/precip/<zi>.png).
Sursa: GeoTIFF-urile zilnice ANM (/data/grid/cog/precip/<zi>.tif), acelasi produs ca pe site-ul ANM.

Imaginea e PNG cu paleta, transparenta unde nu a plouat (sub 0,1 mm) si in afara Romaniei. Randurile sunt
reproiectate in Web Mercator (ca harta Leaflet), deci imaginea se intinde liniar intre colturile BOUNDS.
Pragurile si culorile de mai jos trebuie sa coincida cu legenda din src/utils/weatherMetrics.js (PRECIP_BINS).

  python export_precip_png.py                       # toata perioada, sare peste zilele deja facute
  python export_precip_png.py --start 2024-07-01 --end 2024-07-31
  python export_precip_png.py --force               # reface si imaginile existente
Licenta datelor ANM: CC BY 4.0 (cu mentionarea sursei ANM).
"""
import argparse
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
from PIL import Image

from common import ROOT, START
from fetch_anm import COG_URL, last_common_date, open_grid

DEST = ROOT / "public" / "precip"

# Grila ANM: 0,01 grade, centre de celula; limitele de mai jos sunt marginile grilei
LON_W, LON_E, LAT_S, LAT_N, RES = 20.13, 29.85, 43.53, 48.36, 0.01
OUT_H = 640  # randuri in imaginea Mercator (grila are 483; supraesantionam ca sa nu se piarda detaliu)

# Praguri (mm/zi) si culori; sub primul prag = transparent. Pastreaza sincron cu PRECIP_BINS din weatherMetrics.js
EDGES = [0.1, 1, 5, 10, 20, 30, 50]
COLORS = ["#b9e3ff", "#6fc0f2", "#3a8fe0", "#1f5fc4", "#6a3fb8", "#b3199b", "#7b0d5e"]
ALPHA = 215


def mercator_rows():
    """Pentru fiecare rand al imaginii, randul corespunzator din grila (pe latitudine)."""
    y = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    yn, ys = y(LAT_N), y(LAT_S)
    rows = []
    for j in range(OUT_H):
        ym = yn - (j + 0.5) / OUT_H * (yn - ys)
        lat = math.degrees(2 * math.atan(math.exp(ym)) - math.pi / 2)
        rows.append(min(max(int((LAT_N - lat) / RES), 0), round((LAT_N - LAT_S) / RES) - 1))
    return np.array(rows)


ROWS = mercator_rows()
PALETTE = [0, 0, 0] + [c for h in COLORS for c in (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))]
PALETTE += [0] * (768 - len(PALETTE))
TRANSPARENCY = bytes([0] + [ALPHA] * len(COLORS))


def read_day(day, tries=3):
    import rasterio

    os.environ.setdefault("PROJ_DATA", os.path.join(os.path.dirname(rasterio.__file__), "proj_data"))
    for k in range(tries):
        try:
            with rasterio.open(COG_URL.format(var="precip", date=day)) as src:
                a = src.read(1).astype("float32")
                if src.nodata is not None:
                    a[a == src.nodata] = np.nan
                return a
        except Exception as e:
            if "404" in str(e) or "not recognized" in str(e) or "No such file" in str(e):
                return None  # ziua nu exista
            time.sleep(2 * (k + 1))
    return None


def to_png(a, path):
    a = np.where(np.isfinite(a), a, 0.0)
    idx = np.digitize(a, EDGES).astype("uint8")  # 0 = sub primul prag (transparent)
    img = Image.fromarray(idx[ROWS], mode="P")
    img.putpalette(PALETTE)
    img.save(path, optimize=True, transparency=TRANSPARENCY)


def work(day, force):
    path = DEST / f"{day}.png"
    if path.exists() and not force:
        return day, "exista"
    a = read_day(day)
    if a is None or not np.isfinite(a).any():
        return day, "lipsa"
    to_png(a, path)
    return day, "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2019-01-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    end = args.end or last_common_date(open_grid()).strftime("%Y-%m-%d")
    days = [d.strftime("%Y-%m-%d") for d in pd.date_range(args.start, end)]
    print(f"{len(days)} zile ({days[0]} .. {days[-1]}) -> {DEST}")

    t0, counts, missing = time.time(), {"ok": 0, "exista": 0, "lipsa": 0}, []
    with ThreadPoolExecutor(args.workers) as ex:
        for i, (day, status) in enumerate(ex.map(lambda d: work(d, args.force), days), 1):
            counts[status] += 1
            if status == "lipsa":
                missing.append(day)
            if i % 200 == 0:
                print(f"  {i}/{len(days)}  {counts}  ({time.time() - t0:.0f}s)")
    size = sum(p.stat().st_size for p in DEST.glob("*.png")) / 1e6
    print(f"Gata: {counts}, {size:.0f} MB in total, {time.time() - t0:.0f}s")
    if missing:
        print("Zile fara imagine:", missing[:20], "..." if len(missing) > 20 else "")


if __name__ == "__main__":
    main()
