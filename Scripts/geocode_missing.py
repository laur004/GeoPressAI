"""Gaseste coordonate pentru evenimentele la care geocodarea Nominatim a esuat (precizie_geocodare = eroare).

Ruleaza dupa run_county_pipeline.py, pe fisierele *_final.csv:
  python Scripts/geocode_missing.py [--input-dir data/enriched_ollama]
apoi, din folderul frontend, scripts/build_events.py.

Sursa:  data/geonames/RO.txt din https://download.geonames.org/export/dump/RO.zip (GeoNames, CC BY 4.0)
Iesire: data/coordonate_completate.csv (centrul localitatii sau al comunei), citit de frontend/scripts/build_events.py.
CSV-urile *_final.csv nu se modifica."""
import argparse
import collections
import csv
import math
import re
import sys
import unicodedata
from pathlib import Path

csv.field_size_limit(10 ** 9)
DATA = Path(__file__).resolve().parents[1] / 'data'


def norm(s):
    s = unicodedata.normalize('NFD', (s or '').lower())
    return re.sub(r'[^a-z]+', ' ', ''.join(c for c in s if unicodedata.category(c) != 'Mn')).strip()


def km(la1, lo1, la2, lo2):
    return math.hypot((la1 - la2) * 111.2, (lo1 - lo2) * 111.32 * math.cos(math.radians((la1 + la2) / 2)))


def place_name(s):
    return re.sub(r'^(in |din )?(satele|satul|sat|comuna|com|orasul|oras|municipiul|localitatea|statiunea) ', '', norm(s))


def load_places(path):
    """(judet, nume) -> [(lat, lng)] din GeoNames: localitati (P) si unitati administrative (ADM2/ADM3)."""
    rows = [l.rstrip('\n').split('\t') for l in open(path, encoding='utf-8')]
    clean = lambda s: re.sub(r'^(judetul|municipiul) ', '', norm(s))
    county = {r[10]: clean(r[1]) for r in rows if r[7] == 'ADM1'}
    out = collections.defaultdict(set)
    for r in rows:
        if (r[6] == 'P' and r[7] not in ('PPLX', 'PPLH', 'PPLQ')) or r[7] in ('ADM2', 'ADM3'):
            for n in {r[1], r[2]}:
                out[county.get(r[10]), place_name(n)].add((float(r[4]), float(r[5])))
    return out


def geocode(places, judet, localitate, comuna):
    """Coordonate doar cand numele e neambiguu in judet (sau comuna alege intre satele cu acelasi nume)."""
    spread = lambda v: max(km(*a, *b) for a in v for b in v)
    mean = lambda v: tuple(sum(x) / len(v) for x in zip(*v))
    com = list(places.get((norm(judet), place_name(comuna)), ())) if comuna else []
    com = com if com and spread(com) <= 6 else []
    for name in [localitate] + re.split(r',| și | si | - ', localitate or ''):
        v = list(places.get((norm(judet), place_name(name)), ())) if name and place_name(name) else []
        if com:
            v = [p for p in v if km(*p, *mean(com)) <= 12]
        if v and spread(v) <= 6:
            return mean(v)
    return mean(com) if com else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--input-dir', type=Path, default=DATA / 'enriched_ollama')
    ap.add_argument('--geonames', type=Path, default=DATA / 'geonames' / 'RO.txt')
    ap.add_argument('--output', type=Path, default=DATA / 'coordonate_completate.csv')
    args = ap.parse_args()
    paths = sorted(args.input_dir.glob('*_final.csv'))
    if not paths:
        sys.exit(f'Niciun fisier *_final.csv in {args.input_dir}')
    if not args.geonames.is_file():
        sys.exit(f'Lipseste {args.geonames}: descarca si dezarhiveaza https://download.geonames.org/export/dump/RO.zip')

    places, seen, out = load_places(args.geonames), set(), []
    for path in paths:
        with open(path, encoding='utf-8-sig', newline='') as fh:
            for r in csv.DictReader(fh):
                if r['id_eveniment'] in seen:
                    continue
                seen.add(r['id_eveniment'])
                if r['precizie_geocodare'] != 'eroare' and r['latitudine'] and r['longitudine']:
                    continue
                found = geocode(places, r['judet'], r['localitate'], r['comuna'])
                if found:
                    out.append([r['id_eveniment'], r['judet'], r['localitate'], r['comuna'], *(round(c, 5) for c in found)])
    with open(args.output, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['id_eveniment', 'judet', 'localitate', 'comuna', 'latitudine', 'longitudine'])
        w.writerows(out)
    print('coordonate gasite:', len(out))


if __name__ == '__main__':
    main()
