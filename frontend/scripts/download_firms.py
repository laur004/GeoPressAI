"""Descarca detectiile FIRMS pentru un an fara fisier public pe tara (anul curent), prin API-ul FIRMS.
Cheia gratuita se pune in .env.local: FIRMS_MAP_KEY=...   (nu se afiseaza si nu ajunge in git)
Rulare (din folderul frontend):  python -I scripts/download_firms.py [an] [sursa ...]
NOAA-21 (din 2024) nu are fisiere publice pe tara, deci se ia mereu de aici: download_firms.py 2024 VIIRS_NOAA21
Iesire: satelit/firms/api_<sursa>_<an>.csv, in acelasi format ca fisierele anuale, doar cu puncte din Romania."""
import concurrent.futures as cf
import csv
import datetime as dt
import io
import json
import re
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
BASE, BBOX, STEP = 'https://firms.modaps.eosdis.nasa.gov/api', '20.2,43.6,29.8,48.3', 5
SOURCES = ['VIIRS_SNPP', 'VIIRS_NOAA20', 'VIIRS_NOAA21', 'MODIS']


def key():
    m = re.search(r'^\s*FIRMS_MAP_KEY\s*=\s*["\']?(\w+)', open('.env.local', encoding='utf-8-sig').read(), re.M)
    if not m:
        sys.exit('Lipseste FIRMS_MAP_KEY in .env.local')
    return m[1]


def get(path, k):
    err = None
    for i in range(4):
        try:
            return urllib.request.urlopen(f'{BASE}/{path}', timeout=60).read().decode('utf-8')
        except urllib.error.HTTPError as e:
            err = f'HTTP {e.code}: {e.read()[:200].decode("utf-8", "replace")}'
        except Exception as e:
            err = str(e)
        time.sleep(3 * (i + 1))
    sys.exit(f"Eroare FIRMS: {err}".replace(k, '***'))


def main():
    k, year = key(), int(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().year
    avail = {r['data_id']: (dt.date.fromisoformat(r['min_date']), dt.date.fromisoformat(r['max_date']))
             for r in csv.DictReader(io.StringIO(get(f'data_availability/csv/{k}/ALL', k)))}
    polys = [p for f in json.load(open('public/romania_judete.min.geojson', encoding='utf-8'))['features']
             for p in ([f['geometry']['coordinates']] if f['geometry']['type'] == 'Polygon' else f['geometry']['coordinates'])]
    boxes = [(min(x for x, _ in p[0]), min(y for _, y in p[0]), max(x for x, _ in p[0]), max(y for _, y in p[0]), p[0]) for p in polys]

    def in_romania(x, y):
        for x0, y0, x1, y1, r in boxes:
            if x0 <= x <= x1 and y0 <= y <= y1:
                c = False
                for (ax, ay), (bx, by) in zip(r, r[1:] + r[:1]):
                    if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                        c = not c
                if c:
                    return True
        return False

    for src in sys.argv[2:] or SOURCES:
        jobs, start = [], dt.date(year, 1, 1)
        for kind in ('SP', 'NRT'):  # SP = varianta finala; NRT = aproape in timp real, pentru zilele de dupa
            if f'{src}_{kind}' not in avail:
                continue
            lo, hi = avail[f'{src}_{kind}']
            d, hi = max(start, lo), min(hi, dt.date(year, 12, 31))
            print(f'{src}_{kind}: {d} .. {hi}' if d <= hi else f'{src}_{kind}: nimic pentru {year}')
            while d <= hi:
                n = min(STEP, (hi - d).days + 1)
                jobs.append(f'area/csv/{k}/{src}_{kind}/{BBOX}/{n}/{d}')
                d += dt.timedelta(days=n)
            start = max(start, d)
        if not jobs:
            continue
        rows = []
        with cf.ThreadPoolExecutor(6) as ex:
            for text in ex.map(lambda j: get(j, k), jobs):
                if not text.startswith('latitude'):
                    sys.exit(f'Raspuns neasteptat: {text[:200]}'.replace(k, '***'))
                rows += csv.DictReader(io.StringIO(text))
        kept = [r for r in rows if in_romania(float(r['longitude']), float(r['latitude']))]
        # NRT nu are `type`: il punem 2 (sursa fixa, ex. industriala) langa sursele fixe stiute din datele SP, altfel 0
        cell = lambda r: (round(float(r['latitude']) * 100), round(float(r['longitude']) * 100))
        fixed = {cell(r) for r in kept if r.get('type') == '2'}
        for r in kept:
            if not r.get('type'):
                y, x = cell(r)
                r['type'] = '2' if any((y + i, x + j) in fixed for i in (-1, 0, 1) for j in (-1, 0, 1)) else '0'
        cols = ['latitude', 'longitude', 'acq_date', 'acq_time', 'satellite', 'confidence', 'version', 'frp', 'daynight', 'type']
        with open(f'satelit/firms/api_{src}_{year}.csv', 'w', encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, cols, extrasaction='ignore')
            w.writeheader()
            w.writerows(kept)
        print(f'{src}: {len(rows)} in dreptunghi, {len(kept)} in Romania,', len({r["acq_date"] for r in kept}), 'zile')


main()
