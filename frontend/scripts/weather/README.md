# Date meteo pentru GeoPressAI

Pipeline care produce tabelul zilnic de vreme și FWI pe județ, și îmbogățește evenimentele cu vreme.

## Surse
| Ce | De unde | Rezoluție |
|---|---|---|
| `tmax`, `tmin`, `precip` | ANM, grilă zilnică interpolată din stații, `ro_grid_daily_ts.zarr` (CC BY 4.0, citează ANM) | 1 km |
| temperatură, umiditate, vânt la ora 12 | Open-Meteo Historical Weather API (reanaliză) | un punct reprezentativ/județ |
| `precip_7d`, `precip_30d`, `dry_days`, `FWI` | calculate aici | județ sau celulă |

Perioada: 2018-12-01 (pentru ferestrele de 30 de zile) → ultima zi disponibilă. Tabelul final începe la 2019-01-01.

## Rulare
```
pip install -r requirements.txt
python fwi.py               # test: compară FWI cu exemplul de referință
python fetch_anm.py         # ~10 min; cache în out/cache
python fetch_openmeteo.py   # ~15-20 min; cache, pauze, reîncercări
python build_weather.py     # out/weather_county_daily.{parquet,csv}
python enrich_events.py     # out/events_weather.csv (după ce există tabelul de mai sus)
```
Toate scripturile acceptă `--counties TL,CT` (coduri din GeoJSON) pentru teste rapide.

## Ce să știi
- Pe județ avem `precip_mean`, `precip_max` și `dry_fraction` (ca să nu ascundem zonele unde nu a plouat).
- Evenimentele cu coordonate bune iau valorile **celulei lor** (`weather_precision = cell`), cele fără doar pe cele ale județului (`county`). Nu le amesteca în analize de risc.
- FWI: calculat continuu tot anul (o singură pornire cu FFMC 85, DMC 6, DC 15 la începutul datelor; iarna e orientativ, ninsoarea intră în precipitații); poți reveni la sezon clasic din `SEASON_START/END` în `fwi.py`; precipitațiile sunt ziua ANM 06–06 UTC; clasele EFFIS ar trebui verificate în documentația EFFIS.
- Reanaliza Open-Meteo nu e măsurătoare de stație; ANM e interpolare din stații, nu măsurătoare în fiecare celulă.
