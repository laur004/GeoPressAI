"""
Combina ANM (temperatura, precipitatii) cu Open-Meteo (umiditate, vant, temperatura la ora 12) intr-un tabel
zilnic pe judet si calculeaza: precip_7d, precip_30d, dry_days, FWI (+ componente) si clasa FWI.

Intrari: out/anm_county_daily.parquet, out/openmeteo_county_noon.parquet
Iesiri : out/weather_county_daily.parquet si .csv  (doar de la 2019-01-01)

  python build_weather.py
"""
import numpy as np
import pandas as pd

from common import DRY_MM, OUT
from fwi import fwi_class, fwi_series

FIRST_DAY = "2019-01-01"  # inainte de asta datele sunt doar pentru ferestrele mobile


def dry_run_length(is_dry):
    """Numarul de zile uscate consecutive pana la ziua curenta inclusiv (0 daca ziua nu e uscata)."""
    out = np.zeros(len(is_dry), dtype=int)
    run = 0
    for i, v in enumerate(is_dry):
        run = run + 1 if v else 0
        out[i] = run
    return out


def process_county(g):
    g = g.sort_values("date").reset_index(drop=True)
    p = g["precip_mean"]
    g["precip_7d"] = p.rolling(7, min_periods=7).sum()
    g["precip_30d"] = p.rolling(30, min_periods=30).sum()
    g["dry_days"] = dry_run_length((p < DRY_MM).fillna(False).to_numpy())
    f = fwi_series(pd.to_datetime(g["date"]), g["temp12"], g["rh12"], g["wind12"], g["precip_mean"])
    f.index = g.index
    g = pd.concat([g, f], axis=1)
    g["fwi_class"] = g["fwi"].map(fwi_class)
    return g


def main():
    anm = pd.read_parquet(OUT / "anm_county_daily.parquet")
    om = pd.read_parquet(OUT / "openmeteo_county_noon.parquet")
    df = anm.merge(om, on=["date", "judet"], how="inner")
    lost = len(anm) - len(df)
    if lost:
        print(f"Atentie: {lost} randuri ANM fara pereche in Open-Meteo (ignorate)")

    parts = [process_county(g) for _, g in df.groupby("judet")]
    out = pd.concat(parts, ignore_index=True)
    out = out[out["date"] >= FIRST_DAY].sort_values(["date", "judet"]).reset_index(drop=True)

    num = out.select_dtypes("number").columns
    out[num] = out[num].astype("float64").round(2)
    out.to_parquet(OUT / "weather_county_daily.parquet")
    out.to_csv(OUT / "weather_county_daily.csv", index=False, encoding="utf-8")

    # Verificari rapide de calitate
    print(f"Scris out/weather_county_daily.(parquet|csv): {len(out)} randuri, {out['judet'].nunique()} judete, "
          f"{out['date'].min()} .. {out['date'].max()}")
    print("Valori lipsa pe coloana:", {k: int(v) for k, v in out.isna().sum().items() if v})
    corr = out[["tmax_mean", "temp12"]].dropna().corr().iloc[0, 1]
    bias = (out["temp12"] - out["tmax_mean"]).mean()
    print(f"ANM tmax vs Open-Meteo temp la 12: corelatie {corr:.3f}, diferenta medie {bias:+.2f} C "
          f"(temperatura la 12 e de obicei mai mica decat maxima zilei)")


if __name__ == "__main__":
    main()
