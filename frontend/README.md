# GeoPressAI - aplicația web

Aplicație React + Leaflet: harta incendiilor de vegetație din presă (2019-2026), cu filtre,
statistici, cronologie, vreme/FWI pe zi și comparație cu date satelitare.

## Pornire

Ai nevoie de Node.js. Datele aplicației sunt deja în git.

```bash
cd frontend
npm install
npm start        # http://localhost:3000
npm run build    # versiunea de producție, în build/
```

Chat-ul folosește implicit un răspuns simulat, calculat în browser. Pentru un backend real,
creează `frontend/.env.local` (contractul API este descris în `src/api/chatApi.js`):

```env
REACT_APP_USE_MOCK=false
REACT_APP_API_URL=http://localhost:8000
```

## Datele

| Fișier | Conținut | Generat de |
|---|---|---|
| `src/data/events.json` | evenimentele | `scripts/build_events.py` |
| `public/romania_judete.min.geojson` | limitele județelor | `scripts/shrink-geojson.js` |
| `public/weather/` | vreme și FWI pe județ și zi | `scripts/weather/` ([detalii](scripts/weather/README.md)) |
| `public/satelit/` | imagini Sentinel-2 înainte/după și perimetre | `scripts/match_satellite.py`, `scripts/sentinel2_before_after.py` |
| `public/precip/` | imaginile zilnice cu precipitații (nu sunt în git) | `scripts/weather/export_precip_png.py` |

Fără `public/precip/`, aplicația merge, dar stratul „ploaie 1 km” rămâne gol.

### Actualizarea evenimentelor

După ce pipeline-ul din folderul principal a produs `<judet>_final.csv`:

```bash
python Scripts/geocode_missing.py          # din folderul principal; vezi README-ul de acolo
cd frontend
npm run events                             # citește ../data/enriched_ollama
python -I scripts/build_events.py <folder> # sau alt folder cu CSV-uri
```

Folderul trebuie să conțină toate județele: `events.json` este rescris complet.

### Actualizarea datelor satelitare

Toate comenzile se rulează din `frontend/`. Datele brute se pun în `satelit/` (nu sunt în git):

- `satelit/firms/*.csv`: detecții NASA FIRMS, fișierele anuale pe țară. Pentru anul curent,
  pune `FIRMS_MAP_KEY=...` (cheie gratuită) în `.env.local` și rulează `python -I scripts/download_firms.py`.
- `satelit/effis/raw.geojson`: perimetrele arse Copernicus EFFIS (stratul `modis.ba.poly`).

```bash
pip install rasterio numpy pillow
python -I scripts/match_satellite.py
python scripts/sentinel2_before_after.py
```
