"""
Corecteaza data publicarii articolelor accesand fiecare link si citind data din pagina.

Folosit pentru surse la care scraper-ul a salvat data crawl-ului in loc de data articolului
(ex. monitorulsv: toate articolele au 15 noiembrie 2026).

Ordinea in care se cauta data in pagina articolului:
  1. primul <time itemprop="datePublished" datetime="..."> (articolul principal; articolele inrudite vin dupa)
  2. <meta property="article:published_time" content="...">
  3. <meta itemprop="datePublished" content="...">
  4. JSON-LD ("datePublished") din primul bloc application/ld+json

Fisierul de intrare nu se modifica. In iesire:
  - data_publicare, data_publicare_iso = data corectata
  - data_publicare_originala = valoarea veche (pentru verificare)
  - sursa_data_publicare = metoda folosita sau 'negasita' / 'eroare: ...'
Randurile pentru care data nu se gaseste isi pastreaza valorile vechi.

Exemple:
  python Scripts/fix_publication_dates.py articole_colectate/monitorulsv_incendii.csv --out articole_colectate/monitorulsv_incendii_data_corecta.csv
  python Scripts/fix_publication_dates.py data/enriched_ollama/suceava_final.csv --out data/enriched_ollama/suceava_final_data_corecta.csv --limit 5
Rezultatele intermediare se salveaza intr-un cache JSON (--cache), deci un script oprit se poate relua.
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime
from pathlib import Path

USER_AGENT = 'GeoPressAIResearchBot/0.1 (proiect academic)'
MONTHS = ['ianuarie', 'februarie', 'martie', 'aprilie', 'mai', 'iunie', 'iulie',
          'august', 'septembrie', 'octombrie', 'noiembrie', 'decembrie']

RE_TIME = re.compile(r'<time\b[^>]*\bitemprop=["\']datePublished["\'][^>]*>', re.I)
RE_DATETIME_ATTR = re.compile(r'\bdatetime=["\']([^"\']+)["\']', re.I)
RE_META_ARTICLE = re.compile(
    r'<meta\b[^>]*\bproperty=["\']article:published_time["\'][^>]*\bcontent=["\']([^"\']+)["\']', re.I)
RE_META_ITEMPROP = re.compile(
    r'<meta\b[^>]*\bitemprop=["\']datePublished["\'][^>]*\bcontent=["\']([^"\']+)["\']', re.I)
RE_JSONLD = re.compile(r'<script\b[^>]*application/ld\+json[^>]*>(.*?)</script>', re.I | re.S)
RE_JSONLD_DATE = re.compile(r'"datePublished"\s*:\s*"([^"]+)"')
RE_ISO = re.compile(r'(\d{4})-(\d{2})-(\d{2})')


def fetch(url, timeout):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept-Language': 'ro,en;q=0.5'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or 'utf-8'
        return resp.read().decode(charset, errors='replace')


def to_date(raw):
    m = RE_ISO.search(raw or '')
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def extract_date(html):
    """Returneaza (data, metoda) sau (None, None)."""
    for tag in RE_TIME.findall(html):
        m = RE_DATETIME_ATTR.search(tag)
        d = to_date(m.group(1)) if m else None
        if d:
            return d, 'time[itemprop=datePublished]'
    for rx, name in ((RE_META_ARTICLE, 'meta article:published_time'),
                     (RE_META_ITEMPROP, 'meta itemprop=datePublished')):
        m = rx.search(html)
        d = to_date(m.group(1)) if m else None
        if d:
            return d, name
    for block in RE_JSONLD.findall(html):
        m = RE_JSONLD_DATE.search(block)
        d = to_date(m.group(1)) if m else None
        if d:
            return d, 'json-ld'
    return None, None


def ro_date(d):
    return f'{d.day} {MONTHS[d.month - 1]} {d.year}'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('input', help='CSV cu coloanele link, data_publicare, data_publicare_iso')
    ap.add_argument('--out', required=True, help='CSV de iesire (nu poate fi acelasi cu intrarea)')
    ap.add_argument('--cache', help='cache JSON link -> data (implicit: <out>.cache.json)')
    ap.add_argument('--delay', type=float, default=2.0, help='secunde intre cereri (implicit 2)')
    ap.add_argument('--timeout', type=float, default=25)
    ap.add_argument('--limit', type=int, help='proceseaza doar primele N linkuri (test)')
    args = ap.parse_args()

    src, out = Path(args.input), Path(args.out)
    if src.resolve() == out.resolve():
        sys.exit('Fisierul de iesire trebuie sa fie diferit de cel de intrare.')
    cache_path = Path(args.cache) if args.cache else out.with_name(out.name + '.cache.json')
    cache = json.loads(cache_path.read_text(encoding='utf-8')) if cache_path.exists() else {}

    with open(src, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames)
        rows = list(reader)
    for col in ('data_publicare_originala', 'sursa_data_publicare'):
        if col not in fields:
            fields.append(col)

    links = list(dict.fromkeys(r['link'] for r in rows if r.get('link')))
    if args.limit:
        links = links[:args.limit]
    todo = [l for l in links if l not in cache or cache[l].get('metoda', '').startswith('eroare')]
    print(f'{len(links)} linkuri unice, {len(todo)} de accesat ({len(links) - len(todo)} din cache)')

    for i, link in enumerate(todo, 1):
        try:
            d, method = extract_date(fetch(link, args.timeout))
            cache[link] = {'data': d.isoformat() if d else None, 'metoda': method or 'negasita'}
        except Exception as e:  # retea, 404, timeout
            cache[link] = {'data': None, 'metoda': f'eroare: {type(e).__name__} {e}'[:120]}
        print(f'[{i}/{len(todo)}] {cache[link]["data"]}  {cache[link]["metoda"]}  {link[:90]}')
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding='utf-8')
        time.sleep(args.delay)

    fixed = kept = 0
    today = date.today()
    for r in rows:
        r['data_publicare_originala'] = r.get('data_publicare', '')
        info = cache.get(r.get('link'))
        d = to_date(info['data']) if info and info.get('data') else None
        if d and d <= today:
            r['data_publicare_iso'] = d.isoformat()
            r['data_publicare'] = ro_date(d)
            r['sursa_data_publicare'] = info['metoda']
            fixed += 1
        else:
            r['sursa_data_publicare'] = info['metoda'] if info else 'neprocesat'
            kept += 1

    with open(out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    distinct = len({r['data_publicare_iso'] for r in rows})
    print(f'\nCorectate: {fixed} | pastrate vechi: {kept} | date distincte in iesire: {distinct}')
    print(f'Scris: {out}')


if __name__ == '__main__':
    main()
