"""Cod comun pentru scripturile de date meteo."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import shape

# Consola Windows foloseste uneori cp1250: fortam UTF-8 ca sa mearga diacriticele
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[2]  # .../frontend
GEOJSON = ROOT / "public" / "romania_judete.min.geojson"
OUT = Path(__file__).resolve().parent / "out"
CACHE = OUT / "cache"
OUT.mkdir(exist_ok=True)
CACHE.mkdir(exist_ok=True)

ANM_ZARR = "https://opendata.geo.meteoromania.ro/data/grid/ro_grid_daily_ts.zarr"

# Perioada: pornim din decembrie 2018 ca ferestrele de 30 de zile sa fie valide din 1 ian 2019
START = "2018-12-01"
DRY_MM = 1.0  # o zi cu sub 1 mm de precipitatii conteaza ca "uscata"


def load_counties():
    """Lista de judete: [{'id', 'name', 'mnemonic', 'geom'}]. `id` = mnemonic (ex. 'TL')."""
    with open(GEOJSON, encoding="utf-8") as f:
        gj = json.load(f)
    out = []
    for ft in gj["features"]:
        p = ft["properties"]
        out.append({"id": p["mnemonic"], "name": p["name"], "geom": shape(ft["geometry"])})
    return out


def pick_counties(counties, only):
    if not only:
        return counties
    wanted = {x.strip().upper() for x in only.split(",")}
    sel = [c for c in counties if c["id"].upper() in wanted]
    missing = wanted - {c["id"].upper() for c in sel}
    if missing:
        raise SystemExit(f"Judete necunoscute: {sorted(missing)}. Folosește codurile (ex. TL,CT,B).")
    return sel


def read_parquet_or_none(path):
    return pd.read_parquet(path) if Path(path).exists() else None
