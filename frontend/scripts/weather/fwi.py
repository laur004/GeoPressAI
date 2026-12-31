"""
Fire Weather Index (Van Wagner & Pickett 1985, sistemul canadian FWI).
Intrari zilnice, la ora locala 12: temperatura (C), umiditate relativa (%), vant (km/h)
si precipitatii pe 24 h (mm). Rezulta FFMC, DMC, DC, ISI, BUI, FWI.

Observatii de metoda (le poti schimba mai jos):
- Implicit seria ruleaza CONTINUU, tot anul, pornind o singura data (prima zi din date) cu valorile standard
  (FFMC 85, DMC 6, DC 15); primele saptamani de la inceputul datelor sunt doar incalzire. Iarna factorii lunari
  din formule sunt mici, deci codurile nu "se usuca" artificial. Atentie: precipitatia din ANM include zapada
  (echivalent in apa), iar sub 0 C metoda nu are sens fizic deplin, deci valorile de iarna sunt orientative.
- Daca vrei sezon clasic (pauza iarna, repornire in fiecare an cu valorile standard), seteaza SEASON_START si
  SEASON_END (ex. (3, 1) si (11, 30)); in afara sezonului FWI = NaN.
- Factorii de lungime a zilei (DMC) si de evapotranspiratie (DC) sunt cei standard canadieni
  pentru emisfera nordica, nu corectati pentru latitudinea Romaniei.
- Precipitatiile vin din ANM (ziua 06-06 UTC), nu din fereastra 12-12 cerută de metoda originala.
Rulat direct (`python fwi.py`) face un test pe exemplul de referinta.
"""
import math

import numpy as np
import pandas as pd

SEASON_START = None  # ex. (3, 1) pentru sezon clasic; None = tot anul
SEASON_END = None    # ex. (11, 30)
FFMC0, DMC0, DC0 = 85.0, 6.0, 15.0

DMC_LE = [6.5, 7.5, 9.0, 12.8, 13.9, 13.9, 12.4, 10.9, 9.2, 8.0, 7.0, 6.0]
DC_LF = [-1.6, -1.6, -1.6, 0.9, 3.8, 5.8, 6.4, 5.0, 2.4, 0.4, -1.6, -1.6]

# Clase EFFIS (European Forest Fire Information System); verifica pragurile in documentatia EFFIS
FWI_BREAKS = [5.2, 11.2, 21.3, 38.0, 50.0]
FWI_LABELS = ["foarte scăzut", "scăzut", "moderat", "ridicat", "foarte ridicat", "extrem"]


def fwi_class(v):
    """0..5 (foarte scazut..extrem) sau NaN."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return np.nan
    return sum(v >= b for b in FWI_BREAKS)


def _ffmc(F, T, H, W, rain):
    mo = 147.2 * (101.0 - F) / (59.5 + F)
    if rain > 0.5:
        rf = rain - 0.5
        mr = mo + 42.5 * rf * math.exp(-100.0 / (251.0 - mo)) * (1.0 - math.exp(-6.93 / rf))
        if mo > 150.0:
            mr += 0.0015 * (mo - 150.0) ** 2 * math.sqrt(rf)
        mo = min(mr, 250.0)
    Ed = 0.942 * H ** 0.679 + 11.0 * math.exp((H - 100.0) / 10.0) + 0.18 * (21.1 - T) * (1.0 - math.exp(-0.115 * H))
    if mo > Ed:
        ko = 0.424 * (1.0 - (H / 100.0) ** 1.7) + 0.0694 * math.sqrt(W) * (1.0 - (H / 100.0) ** 8)
        kd = ko * 0.581 * math.exp(0.0365 * T)
        m = Ed + (mo - Ed) * 10.0 ** (-kd)
    else:
        Ew = 0.618 * H ** 0.753 + 10.0 * math.exp((H - 100.0) / 10.0) + 0.18 * (21.1 - T) * (1.0 - math.exp(-0.115 * H))
        if mo < Ew:
            k1 = 0.424 * (1.0 - ((100.0 - H) / 100.0) ** 1.7) + 0.0694 * math.sqrt(W) * (1.0 - ((100.0 - H) / 100.0) ** 8)
            kw = k1 * 0.581 * math.exp(0.0365 * T)
            m = Ew - (Ew - mo) * 10.0 ** (-kw)
        else:
            m = mo
    return 59.5 * (250.0 - m) / (147.2 + m)


def _dmc(P, T, H, rain, month):
    T = max(T, -1.1)
    rk = 1.894 * (T + 1.1) * (100.0 - H) * DMC_LE[month - 1] * 1e-4
    if rain > 1.5:
        re = 0.92 * rain - 1.27
        mo = 20.0 + math.exp(5.6348 - P / 43.43)
        if P <= 33.0:
            b = 100.0 / (0.5 + 0.3 * P)
        elif P <= 65.0:
            b = 14.0 - 1.3 * math.log(P)
        else:
            b = 6.2 * math.log(P) - 17.2
        mr = mo + 1000.0 * re / (48.77 + b * re)
        pr = 244.72 - 43.43 * math.log(mr - 20.0)
        P = max(pr, 0.0)
    return P + rk


def _dc(D, T, rain, month):
    T = max(T, -2.8)
    pe = max((0.36 * (T + 2.8) + DC_LF[month - 1]) / 2.0, 0.0)
    if rain > 2.8:
        rd = 0.83 * rain - 1.27
        qo = 800.0 * math.exp(-D / 400.0)
        qr = qo + 3.937 * rd
        D = max(400.0 * math.log(800.0 / qr), 0.0)
    return D + pe


def _isi(F, W):
    fm = 147.2 * (101.0 - F) / (59.5 + F)
    fw = math.exp(0.05039 * W)
    ff = 91.9 * math.exp(-0.1386 * fm) * (1.0 + fm ** 5.31 / 4.93e7)
    return 0.208 * fw * ff


def _bui(P, D):
    if P <= 0.4 * D:
        U = 0.8 * P * D / (P + 0.4 * D) if (P + 0.4 * D) > 0 else 0.0
    else:
        U = P - (1.0 - 0.8 * D / (P + 0.4 * D)) * (0.92 + (0.0114 * P) ** 1.7)
    return max(U, 0.0)


def _fwi(R, U):
    fd = 0.626 * U ** 0.809 + 2.0 if U <= 80.0 else 1000.0 / (25.0 + 108.64 * math.exp(-0.023 * U))
    B = 0.1 * R * fd
    return math.exp(2.72 * (0.434 * math.log(B)) ** 0.647) if B > 1.0 else B


def fwi_day(state, T, H, W, rain, month):
    """Un pas zilnic. state = (FFMC, DMC, DC). Intoarce (state_nou, dict cu indici)."""
    F0, P0, D0 = state
    H = min(max(H, 0.0), 100.0)
    W = max(W, 0.0)
    rain = max(rain, 0.0)
    F = _ffmc(F0, T, H, W, rain)
    P = _dmc(P0, T, H, rain, month)
    D = _dc(D0, T, rain, month)
    R = _isi(F, W)
    U = _bui(P, D)
    S = _fwi(R, U)
    return (F, P, D), {"ffmc": F, "dmc": P, "dc": D, "isi": R, "bui": U, "fwi": S}


def fwi_series(dates, temp, rh, wind, rain):
    """
    dates: DatetimeIndex (zilnic, crescator). Restul: array-uri de aceeasi lungime.
    Intoarce DataFrame (index = dates) cu ffmc, dmc, dc, isi, bui, fwi (NaN in afara sezonului
    si in zilele cu date lipsa; in zilele lipsa, starea ramane neschimbata). NaN in afara sezonului
    doar daca SEASON_START/SEASON_END sunt setate.
    """
    dates = pd.DatetimeIndex(dates)
    cols = ["ffmc", "dmc", "dc", "isi", "bui", "fwi"]
    out = np.full((len(dates), len(cols)), np.nan)
    temp, rh, wind, rain = (np.asarray(x, dtype=float) for x in (temp, rh, wind, rain))
    state = None
    for i, d in enumerate(dates):
        if SEASON_START is not None and SEASON_END is not None:
            md = (d.month, d.day)
            if md < SEASON_START or md > SEASON_END:
                state = None
                continue
        if state is None:
            state = (FFMC0, DMC0, DC0)
        if np.isnan([temp[i], rh[i], wind[i], rain[i]]).any():
            continue
        state, res = fwi_day(state, temp[i], rh[i], wind[i], rain[i], d.month)
        out[i] = [res[c] for c in cols]
    return pd.DataFrame(out, index=dates, columns=cols)


if __name__ == "__main__":
    # Exemplu de referinta (Van Wagner & Pickett; set de test cffdrs): aprilie, T=17, H=42, W=25, ploaie=0
    st, r = fwi_day((85.0, 6.0, 15.0), 17.0, 42.0, 25.0, 0.0, 4)
    ref = {"ffmc": 87.692, "dmc": 8.545, "dc": 19.013, "isi": 10.853, "bui": 8.491, "fwi": 10.096}  # BUI = 8.545 - 0.0583*0.9236 (calcul manual); FWI final se potriveste cu referinta
    ok = True
    for k, v in ref.items():
        good = abs(r[k] - v) < 0.02
        ok &= good
        print(f"{k:5s} calculat={r[k]:8.3f}  referinta={v:8.3f}  {'OK' if good else 'DIFERA'}")
    print("TEST", "TRECUT" if ok else "ESUAT")
