"""Genereaza src/data/events.json din CSV-urile finale ale pipeline-ului (<judet>_final.csv).
Rulare (din folderul frontend):  python -I scripts/build_events.py [folder_csv]
Folderul implicit este ../data/enriched_ollama. CSV-urile nu sunt in git; daca lipsesc, events.json ramane neschimbat.

CSV-urile vin de la colegi: extragerea (LLM) si vremea (ANM/Open-Meteo + FWI) sunt deja facute.
Aici doar le aducem la schema pe care o foloseste interfata."""
import collections
import csv
import glob
import json
import os
import re
import sys
import unicodedata

sys.stdout.reconfigure(encoding='utf-8')
csv.field_size_limit(10 ** 9)

SRC = (sys.argv[1] if len(sys.argv) > 1 else '../data/enriched_ollama') + '/*_final.csv'
DST = 'src/data/events.json'
COORDS = '../data/coordonate_completate.csv'

CAUSES = {
    'foc_nesupravegheat': 'Foc deschis / arderi',
    'mucuri_tigara': 'Fumat / țigară',
    'trasnet': 'Fulger / vânt',
    'scurtcircuit_electric': 'Scânteie / electric / feroviar',
    'scantei_mecanice': 'Scânteie / electric / feroviar',
    'cos_fum_instalatie': 'Coș de fum / instalație',
    'accident_vehicul': 'Accident de vehicul',
    'incendiere_intentionata': 'Incendiere intenționată',
    'alta': 'Altă cauză',
}  # 'necunoscuta' -> null

DAMAGE_RULES = [
    ('Fond forestier', ['forestier', 'padure', 'litiera']),
    ('Culturi / teren agricol', ['agricol', 'cultur', 'grau', 'orz', 'lucerna', 'porumb', 'miriste', 'izlaz', 'vie ', 'baloti', ' fan']),
    ('Locuințe', ['locuinta', 'locuinte', 'casa ', 'casei', 'gospodari']),
    ('Anexe / construcții', ['anex', 'baraci', 'adapost', 'ferma', 'savan', 'stana', 'cladir', 'cocina', 'depozit']),
    ('Vehicule / infrastructură', ['autoturism', 'tren', 'vagon', 'feroviar', 'stalp', 'utilaj', 'barca']),
    ('Animale', ['animale', 'capre', 'porci', 'oi ']),
]
NEGATIVE = re.compile(r'\b(fara|niciun|nicio|nu au fost|nu a fost|n/a)\b')


def norm(s):
    s = unicodedata.normalize('NFD', (s or '').lower())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')


# Categoria data de LLM nu e de incredere (ex. "fumatul in locuri nepermise" -> foc deschis, "ATV" -> cos de fum).
# Citatul din articol (citat_cauza) e sursa de adevar: categoria se deduce din el, in ordinea de mai jos.
# Daca nicio regula nu se potriveste, pastram categoria LLM, cu exceptia celor din UNSUPPORTED_IF_NO_QUOTE
# cand citatul nu le sustine deloc (atunci cauza = necunoscuta).
CAUSE_RULES = [
    ('mucuri_tigara', r'fumat|tigar|mucuri'),
    ('trasnet', r'fulger|trasnet'),
    ('scurtcircuit_electric', r'scantei de la linia|scantei electrice|scurtcircuit|cablu electric|conductor|motor electric|generator'),
    ('scantei_mecanice', r'motofierastrau|drujba'),
    ('accident_vehicul', r'\b(atv|utilaj|autoturism|autovehicul|vehicul|masina|camion|tractor|combina)\b|toba de esapament'),
    ('cos_fum_instalatie', r'\bcos\w*|\bsoba\b|\bhorn|semineu|centrala termica'),
    ('foc_nesupravegheat', r'foc\w* deschis|foc\w* (in aer liber|de igienizare)|nesupraveghe|supravegher|ardere|igieniz|resturi vegetale|gunoaie|dat foc'),
    ('incendiere_intentionata', r'(actiune|actiunea|crearea|creat|cauzat|provocat)\w* intentionat'),
    ('alta', r'pirotehnic'),
]
UNSUPPORTED_IF_NO_QUOTE = {
    'cos_fum_instalatie': r'cos|soba|horn|semineu|centrala|instalat|cazan',
    'incendiere_intentionata': r'intentio|incendier|dolos|criminal|dat foc|provoc',
    'trasnet': r'fulger|trasnet',
    'foc_nesupravegheat': r'foc|ard|igieniz|resturi|gunoaie|neglij|supraveghe|sursei de aprindere',
    'alta': r'cauz|pirotehn|neglij|inconstient|culp',
}


def cause_category(r):
    cat = r.get('cauza_categorie')
    if not cat or cat == 'necunoscuta':
        return None
    text = norm((r.get('citat_cauza') or '') + ' ' + (r.get('cauza_declarata') or ''))
    for rule_cat, pattern in CAUSE_RULES:
        if re.search(pattern, text):
            return rule_cat
    if cat in UNSUPPORTED_IF_NO_QUOTE and not re.search(UNSUPPORTED_IF_NO_QUOTE[cat], text):
        return None
    return cat


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def count(v):
    n = num(v)
    return int(n) if n is not None else None


def snippet(r):
    text = re.sub(r'\s+', ' ', (r.get('full_description') or r.get('continut') or r.get('descriere') or '')).strip()
    return text[:260].rstrip() + ('…' if len(text) > 260 else '')


def damage(r, casualties):
    """Lista de categorii de pagube, sau null daca articolul nu spune nimic concret."""
    try:
        items = json.loads(r.get('pagube') or '[]')
    except ValueError:
        items = []
    tags = []
    for it in items:
        t = norm(it) + ' '
        if NEGATIVE.search(t):
            continue
        tags += [label for label, keys in DAMAGE_RULES if any(k in t for k in keys)]
    if casualties:
        tags.append('Victime / răniți')
    if (count(r.get('evacuati')) or 0) > 0:
        tags.append('Evacuări')
    return sorted(set(tags)) or None


def weather(r):
    tmax, tmin = num(r.get('tmax')), num(r.get('tmin'))
    if tmax is None or tmin is None:
        return None
    return {
        'tmax': tmax,
        'tmean': round((tmax + tmin) / 2, 1),
        'humidity': num(r.get('rh12')),
        'wind': num(r.get('wind12')),
        'fwi': num(r.get('fwi')),
        'fwi_class': r.get('fwi_class') or None,
        'precip_7d': num(r.get('precip_7d')),
        'dry_days': count(r.get('dry_days')),
        'precision': r.get('weather_precision'),  # cell | county
    }


# Coordonate gasite ulterior de Scripts/geocode_missing.py, pentru evenimentele cu geocodare esuata (optional)
found_later = {}
if os.path.exists(COORDS):
    with open(COORDS, encoding='utf-8', newline='') as fh:
        found_later = {r['id_eveniment']: (num(r['latitudine']), num(r['longitudine'])) for r in csv.DictReader(fh)}

paths = sorted(glob.glob(SRC))
if not paths:
    print(f'Niciun CSV in {SRC}: se foloseste {DST} existent.')
    sys.exit(0 if os.path.exists(DST) else 1)

events, seen = [], set()
for path in paths:
    with open(path, encoding='utf-8-sig', newline='') as fh:
        for r in csv.DictReader(fh):
            if r['id_eveniment'] in seen:
                continue
            seen.add(r['id_eveniment'])
            exact = bool(r.get('data_eveniment'))
            date = r.get('data_eveniment') or r.get('data_publicare_iso')
            if not re.match(r'^\d{4}-\d{2}-\d{2}$', date or ''):
                continue
            lat, lng = num(r.get('latitudine')), num(r.get('longitudine'))
            if r.get('precizie_geocodare') == 'eroare':
                lat = lng = None
            geo = r.get('precizie_geocodare')
            if (lat is None or lng is None) and r['id_eveniment'] in found_later:
                (lat, lng), geo = found_later[r['id_eveniment']], 'geonames'
            mp = num(r.get('suprafata_mp'))
            casualties = (count(r.get('raniti')) or 0) > 0 or (count(r.get('decese')) or 0) > 0
            events.append({
                'id': r['id_eveniment'],
                'date': date,
                'date_exact': exact,  # fals = data publicarii articolului (fara vreme asociata)
                'judet': r.get('judet') or None,
                'localitate': r.get('localitate') or None,
                'lat': lat,
                'lng': lng,
                'geo': geo,  # precis | sat | geonames (centrul localitatii, gasit ulterior) | eroare
                'title': r['titlu'].strip(),
                'snippet': snippet(r),
                'url': r['link'],
                'source': r.get('sursa'),
                'cause': CAUSES.get(cause_category(r)),
                'area_mp': round(mp) if mp is not None else None,
                'damage': damage(r, casualties),
                'casualties': casualties,
                'deaths': count(r.get('decese')),
                'injured': count(r.get('raniti')),
                'evacuated': count(r.get('evacuati')),
                'forest': r.get('tip_eveniment') == 'padure',
                'confidence': r.get('incredere'),
                'weather': weather(r),
            })

# Data publicarii nu e de incredere la toate site-urile: monitorulsv are aceeasi data (cea a scraping-ului)
# la sute de articole. Daca o sursa are prea multe evenimente fara data pe aceeasi zi, nu folosim acea zi.
FALLBACK_MAX = 40
per_day = collections.Counter((e['source'], e['date']) for e in events if not e['date_exact'])
bad = {k for k, c in per_day.items() if c > FALLBACK_MAX}
dropped = [e for e in events if not e['date_exact'] and (e['source'], e['date']) in bad]
events = [e for e in events if e not in dropped]
if dropped:
    print('excluse (data publicarii nesigura):', collections.Counter((e['source'], e['date']) for e in dropped))

events.sort(key=lambda e: (e['date'], e['id']))
with open(DST, 'w', encoding='utf-8') as f:
    json.dump(events, f, ensure_ascii=False, separators=(',', ':'))

n = len(events)
print('events:', n, '| cu coordonate:', sum(e['lat'] is not None for e in events),
      '| data exacta:', sum(e['date_exact'] for e in events))
print('cauza:', sum(e['cause'] is not None for e in events), '| suprafata:', sum(e['area_mp'] is not None for e in events),
      '| pagube:', sum(e['damage'] is not None for e in events), '| vreme:', sum(e['weather'] is not None for e in events),
      '| victime:', sum(e['casualties'] for e in events))
print('cauze:', collections.Counter(e['cause'] for e in events).most_common())
print('pagube:', collections.Counter(t for e in events for t in (e['damage'] or [])).most_common())
print('ani:', sorted(collections.Counter(e['date'][:4] for e in events).items()))
areas = sorted(e['area_mp'] for e in events if e['area_mp'] is not None)
print('suprafata: total %d mp, max %d mp, mediana %d mp' % (sum(areas), areas[-1], areas[len(areas) // 2]))
