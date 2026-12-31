"""Leaga evenimentele din presa (src/data/events.json) de date satelitare.
Rulare (din folderul frontend):  python -I scripts/match_satellite.py

Surse:  satelit/firms/*.csv         detectii active VIIRS/MODIS (NASA FIRMS, fisiere anuale pe tara)
        satelit/effis/raw.geojson   perimetre arse (Copernicus EFFIS, strat modis.ba.poly)
Iesire: satelit/potriviri.csv, satelit/potriviri.json"""
import bisect
import collections
import csv
import datetime as dt
import glob
import json
import math
import re
import sys
import unicodedata

sys.stdout.reconfigure(encoding='utf-8')

FIRMS_KM, EFFIS_KM = 5, 7            # distanta fata de localitate
# Mai departe de FIRMS_KM potrivirile sunt in mare parte coincidente, cu o exceptie: focare puternice la incendii mari
FAR_KM, FAR_MIN_DETECTIONS, FAR_MIN_HA = 10, 10, 5
# Zile fata de data evenimentului. Fara zi exacta avem doar data publicarii, care vine de obicei la 0-3 zile
# dupa incendiu, deci fereastra se muta inapoi.
FIRMS_DAYS = {True: (-1, 2), False: (-3, 1)}
EFFIS_DAYS = {True: (-2, 5), False: (-4, 3)}
CLUSTER_KM = 1.0                     # detectiile mai apropiate de atat apartin aceluiasi foc
PLACEBO = (-28, -21, -14, 14, 21, 28)  # decalaje (zile) pentru rata de potrivire intamplatoare


def day(s):
    return dt.date.fromisoformat(s[:10]).toordinal()


def norm(s):
    s = unicodedata.normalize('NFD', (s or '').lower())
    return re.sub(r'[^a-z]+', ' ', ''.join(c for c in s if unicodedata.category(c) != 'Mn')).strip()


def km(la1, lo1, la2, lo2):
    return math.hypot((la1 - la2) * 111.2, (lo1 - lo2) * 111.32 * math.cos(math.radians((la1 + la2) / 2)))


def rings(geom):
    if geom['type'] == 'GeometryCollection':
        return [r for g in geom['geometries'] for r in rings(g)]
    if geom['type'] not in ('Polygon', 'MultiPolygon'):  # linii/puncte ramase din repararea geometriei
        return []
    polys = [geom['coordinates']] if geom['type'] == 'Polygon' else geom['coordinates']
    return [r for p in polys for r in p]


def poly_km(lat, lng, rs):
    """Distanta punct -> perimetru (0 daca punctul e inauntru), pe segmente."""
    k, best, inside = 111.32 * math.cos(math.radians(lat)), 1e9, False
    for r in rs:
        pts = [((p[0] - lng) * k, (p[1] - lat) * 111.2) for p in r]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            if (y1 > 0) != (y2 > 0) and x1 - y1 * (x2 - x1) / (y2 - y1) > 0:
                inside = not inside
            dx, dy = x2 - x1, y2 - y1
            q = dx * dx + dy * dy
            t = max(0, min(1, -(x1 * dx + y1 * dy) / q)) if q else 0
            best = min(best, math.hypot(x1 + t * dx, y1 + t * dy))
    return 0.0 if inside else best


def load_firms():
    by_day = collections.defaultdict(list)
    for path in sorted(glob.glob('satelit/firms/*.csv')):
        with open(path, encoding='utf-8') as fh:
            for r in csv.DictReader(fh):
                if r['type'] != '0':  # 0 = foc de vegetatie; restul: vulcan, sursa industriala, larg
                    continue
                if r['confidence'] == 'l' or (r['confidence'].isdigit() and int(r['confidence']) < 30):
                    continue
                by_day[day(r['acq_date'])].append((float(r['latitude']), float(r['longitude']), float(r['frp'])))
    for v in by_day.values():
        v.sort()
    return by_day


def load_effis():
    out = []
    for f in json.load(open('satelit/effis/raw.geojson', encoding='utf-8'))['features']:
        p = f['properties']
        if p['COUNTRY'] != 'RO' or not f['geometry']:
            continue
        rs = rings(f['geometry'])
        if not rs:
            continue
        xs, ys = [c[0] for r in rs for c in r], [c[1] for r in rs for c in r]
        out.append({'id': str(p['id']), 'day': day(p['FIREDATE']), 'date': p['FIREDATE'][:10], 'judet': p['PROVINCE'],
                    'comuna': p['COMMUNE'], 'ha': float(p['AREA_HA']), 'rings': rs,
                    'lat': (min(ys) + max(ys)) / 2, 'lng': (min(xs) + max(xs)) / 2,
                    'r': km(min(ys), min(xs), max(ys), max(xs)) / 2})
    return out


def place_name(s):
    return re.sub(r'^(in |din )?(satele|satul|sat|comuna|com|orasul|oras|municipiul|localitatea|statiunea) ', '', norm(s))


def match_firms(firms, lat, lng, d, days, radius=FIRMS_KM):
    pts = []
    for dd in range(d + days[0], d + days[1] + 1):
        v = firms.get(dd, [])
        for la, lo, frp in v[bisect.bisect_left(v, (lat - radius / 111.2,)):]:
            if la > lat + radius / 111.2:
                break
            if km(lat, lng, la, lo) <= radius:
                pts.append((la, lo, frp, dd))
    best = None
    while pts:  # grupare single-link; pastram grupul cu cele mai multe detectii
        group, queue = [], [pts.pop()]
        while queue:
            a = queue.pop()
            group.append(a)
            near = [b for b in pts if km(a[0], a[1], b[0], b[1]) <= CLUSTER_KM]
            pts = [b for b in pts if b not in near]
            queue += near
        if best is None or (len(group), sum(g[2] for g in group)) > (len(best), sum(g[2] for g in best)):
            best = group
    if not best:
        return None
    la, lo = (sum(g[i] for g in best) / len(best) for i in (0, 1))
    return {'n': len(best), 'frp_max': max(g[2] for g in best), 'lat': round(la, 5), 'lng': round(lo, 5),
            'km': round(km(lat, lng, la, lo), 2),
            'start': dt.date.fromordinal(min(g[3] for g in best)).isoformat(),
            'end': dt.date.fromordinal(max(g[3] for g in best)).isoformat()}


def find_firms(firms, lat, lng, d, days, ha):
    f = match_firms(firms, lat, lng, d, days)
    if not f and (ha or 0) >= FAR_MIN_HA:
        f = match_firms(firms, lat, lng, d, days, FAR_KM)
        if f and f['n'] < FAR_MIN_DETECTIONS:
            f = None
    return f


def match_effis(effis, lat, lng, d, place, days):
    cands = []
    for p in effis:
        if not days[0] <= p['day'] - d <= days[1] or km(lat, lng, p['lat'], p['lng']) > EFFIS_KM + p['r']:
            continue
        k = poly_km(lat, lng, p['rings'])
        if k <= EFFIS_KM:
            cands.append((k + 1.5 * abs(p['day'] - d), k, p))
    if not cands:
        return None
    _, k, p = min(cands, key=lambda c: c[0])
    return {'id': p['id'], 'date': p['date'], 'judet': p['judet'], 'comuna': p['comuna'], 'ha': p['ha'], 'km': round(k, 2),
            'lat': round(p['lat'], 5), 'lng': round(p['lng'], 5), 'candidati': len(cands),
            'comuna_ok': bool(place_name(p['comuna'])) and f" {place_name(p['comuna'])} " in f' {norm(place)} '}


def main():
    firms, effis = load_firms(), load_effis()
    firms_years = {dt.date.fromordinal(d).year for d in firms}
    print('FIRMS:', sum(map(len, firms.values())), 'detectii', sorted(firms_years))
    print('EFFIS RO:', len(effis), 'perimetre', sorted(collections.Counter(p['date'][:4] for p in effis).items()))
    events, by_group = [], collections.defaultdict(collections.Counter)
    for e in json.load(open('src/data/events.json', encoding='utf-8')):
        if e['lat'] is not None:
            e['pozitie'] = 'geonames' if e['geo'] == 'geonames' else 'articol'
            events.append(e)
    rows, stats = [], collections.defaultdict(lambda: collections.Counter())
    bins = [(None, 'necunoscuta'), (1, '<1 ha'), (10, '1-10 ha'), (30, '10-30 ha'), (100, '30-100 ha'), (1e9, '>=100 ha')]
    for e in events:
        d, year = day(e['date']), int(e['date'][:4])
        ha = e['area_mp'] / 1e4 if e['area_mp'] is not None else None
        b = 'necunoscuta' if ha is None else next(l for m, l in bins[1:] if ha < m)
        place = ' '.join([e['localitate'] or '', e['title'], e['snippet']])
        exact = e['date_exact']
        fd, ed = FIRMS_DAYS[exact], EFFIS_DAYS[exact]
        f = find_firms(firms, e['lat'], e['lng'], d, fd, ha) if year in firms_years else None
        x = match_effis(effis, e['lat'], e['lng'], d, place, ed)
        s = collections.Counter()
        s['n'] += 1
        s['firms_n'] += year in firms_years
        s['firms'] += bool(f)
        s['effis'] += bool(x)
        s['any'] += bool(f or x)
        for sh in PLACEBO:
            if dt.date.fromordinal(d + sh).year in firms_years:
                s['pf_n'] += 1
                s['pf'] += bool(find_firms(firms, e['lat'], e['lng'], d + sh, fd, ha))
            s['pe'] += bool(match_effis(effis, e['lat'], e['lng'], d + sh, place, ed))
        stats[b] += s
        by_group[f"{e['pozitie']}, {'zi exacta' if exact else 'data publicarii'}"] += s
        rows.append({'id': e['id'], 'date': e['date'], 'judet': e['judet'], 'localitate': e['localitate'], 'ha_presa': ha,
                     'geo': e['geo'], 'title': e['title'], 'url': e['url'],
                     'data_exacta': exact, 'pozitie': e['pozitie'], 'firms': f, 'effis': x})
    pct = lambda a, n: '%5.1f%%' % (100 * a / n) if n else '   -  '
    print('\n%-26s %5s | %-15s %-8s | %-15s %-8s | oricare' % ('suprafata', 'n', 'FIRMS', 'control', 'EFFIS', 'control'))
    total = sum(stats.values(), collections.Counter())
    for l, s in [(l, stats[l]) for _, l in bins] + sorted(by_group.items()) + [('TOTAL', total)]:
        print('%-26s %5d | %4d %s    %s  | %4d %s    %s  | %4d %s' % (
            l, s['n'], s['firms'], pct(s['firms'], s['firms_n']), pct(s['pf'], s['pf_n']),
            s['effis'], pct(s['effis'], s['n']), pct(s['pe'], s['n'] * len(PLACEBO)), s['any'], pct(s['any'], s['n'])))
    m = [r for r in rows if r['effis']]
    print('\nambele surse:', sum(bool(r['firms']) for r in m), '| comuna EFFIS apare in articol:', sum(r['effis']['comuna_ok'] for r in m),
          '| perimetre distincte:', len({r['effis']['id'] for r in m}))
    json.dump(rows, open('satelit/potriviri.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    with open('satelit/potriviri.csv', 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh)
        fk, ek = ['n', 'frp_max', 'lat', 'lng', 'km', 'start', 'end'], ['id', 'date', 'judet', 'comuna', 'ha', 'km', 'lat', 'lng', 'candidati', 'comuna_ok']
        base = ['id', 'date', 'judet', 'localitate', 'ha_presa', 'geo', 'data_exacta', 'pozitie', 'title', 'url']
        w.writerow(base + ['firms_' + k for k in fk] + ['effis_' + k for k in ek])
        for r in rows:
            if r['firms'] or r['effis']:
                w.writerow([r[k] for k in base] + [(r['firms'] or {}).get(k) for k in fk] + [(r['effis'] or {}).get(k) for k in ek])


main()
