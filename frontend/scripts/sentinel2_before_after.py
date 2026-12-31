"""Exporta pentru interfata datele satelitare: imagini Sentinel-2 inainte/dupa/severitate si perimetre EFFIS.
Necesita: pip install rasterio numpy pillow, plus iesirile lui scripts/match_satellite.py
Rulare (din folderul frontend):  python scripts/sentinel2_before_after.py [id ...]
Fara argumente: toate perimetrele EFFIS potrivite si toate focarele FIRMS fara perimetru. Ce e deja descarcat nu se reia.

La focarele FIRMS nu exista perimetru, deci arsura se cauta in dNBR langa focar (vezi find_scar).

Sursa: COG-uri publice Sentinel-2 L2A (catalog Earth Search), fara cont.
Iesire: public/satelit/<effis_id>/{inainte,dupa,dnbr}.webp si public/satelit/index.json"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import shutil
import sys
import urllib.request

for _v in ('PROJ_LIB', 'PROJ_DATA', 'GDAL_DATA'):  # PostGIS le seteaza spre o versiune incompatibila cu rasterio
    os.environ.pop(_v, None)

import numpy as np
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.features import geometry_mask, rasterize, shapes
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform, transform_geom

sys.stdout.reconfigure(encoding='utf-8')
OUT, CACHE = 'public/satelit', 'satelit/sentinel2'
RES, PX, WINDOW = 20, 640, 45  # rezolutia dNBR (m), latura imaginii (px), zile cautate inainte/dupa
FIRMS_SIDE, FIRMS_SIDE_MAX = 5000, 10000  # latura imaginii (m) in jurul unui focar FIRMS; cea mare, daca arsura iese din cadru
# Extinderea arsurii gasite (vezi grow_scar). Valorile au fost alese comparand cu perimetrele EFFIS.
GROW_DNBR, GROW_GAP = 0.10, 2  # prag dNBR; distanta maxima intre pete, in pixeli de 20 m
CLOUD, SHADOW, NODATA = [8, 9, 10, 11], 3, [0, 1]  # clase SCL (11 = zapada)
ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', GDAL_HTTP_TIMEOUT='30', GDAL_HTTP_MAX_RETRY='3', GDAL_HTTP_RETRY_DELAY='1')


def polygons(g):
    if g['type'] == 'GeometryCollection':
        return [p for x in g['geometries'] for p in polygons(x)]
    return {'Polygon': lambda: [g['coordinates']], 'MultiPolygon': lambda: g['coordinates']}.get(g['type'], list)()


def simplify(pts, tol):
    """Douglas-Peucker iterativ pe un inel (primul punct = ultimul)."""
    p = np.asarray(pts, float)
    keep, stack = np.zeros(len(p), bool), [(0, len(p) - 1)]
    keep[[0, -1]] = True
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        ab, ap = p[b] - p[a], p[a + 1:b] - p[a]
        q = ab @ ab
        t = np.clip(ap @ ab / q, 0, 1)[:, None] if q else np.zeros((len(ap), 1))
        d = np.hypot(*(ap - t * ab).T)
        i = int(d.argmax())
        if d[i] > tol:
            keep[a + 1 + i] = True
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return p[keep]


def frame(f):
    """Geometria in UTM si patratul (cx, cy, latura) acoperit de imagini."""
    polys = [[[c[:2] for c in r] for r in q] for q in polygons(f['geometry'])]
    crs = 'EPSG:32634' if polys[0][0][0][0] < 24 else 'EPSG:32635'
    g = transform_geom('EPSG:4326', crs, {'type': 'MultiPolygon', 'coordinates': polys})
    xy = np.array([c for q in g['coordinates'] for r in q for c in r])
    lo, hi = xy.min(0), xy.max(0)
    return crs, g, *((lo + hi) / 2), max(3000.0, float((hi - lo).max()) * 1.6)


def outline(f):
    """Perimetrul simplificat: pentru harta (lng, lat) si pentru imagini (cale SVG intr-un patrat 0..1000)."""
    crs, g, cx, cy, side = frame(f)
    polys, path = [], []
    for q in g['coordinates']:
        rings = [r for r in (simplify(r, side / 600) for r in q) if len(r) >= 4]
        if not rings:
            continue
        polys.append([[[round(x, 5), round(y, 5)] for x, y in zip(*transform(crs, 'EPSG:4326', *r.T))] for r in rings])
        for r in rings:
            path.append('M' + 'L'.join(f'{(x - cx + side / 2) / side * 1000:.0f} {(cy + side / 2 - y) / side * 1000:.0f}' for x, y in r) + 'Z')
    return {'type': 'MultiPolygon', 'coordinates': polys}, ''.join(path)


def search(bbox, a, b):
    body = json.dumps({'collections': ['sentinel-2-l2a'], 'bbox': bbox, 'datetime': f'{a}T00:00:00Z/{b}T23:59:59Z', 'limit': 100}).encode()
    req = urllib.request.Request('https://earth-search.aws.element84.com/v1/search', body, {'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req, timeout=40))['features']


def read(item, key, grid, method=Resampling.bilinear):
    crs, tr, n = grid
    with rasterio.open(item['assets'][key]['href']) as src, WarpedVRT(
            src, crs=crs, transform=tr, width=n, height=n, resampling=method) as v:
        return v.read()


def nbr(item, grid):
    off = 0 if item['properties'].get('earthsearch:boa_offset_applied', True) else -1000
    a, b = (read(item, k, grid)[0].astype('float32') + off for k in ('nir08', 'swir22'))
    return (a - b) / np.maximum(a + b, 1)


def pick(items, grid, inside):
    """Prima scena (in ordinea data) in care perimetrul e liber de nori."""
    for it in items:
        if it['properties'].get('eo:cloud_cover', 0) > 90:
            continue
        scl = read(it, 'scl', grid, Resampling.nearest)[0]
        cloud = np.isin(scl, CLOUD)
        bad = cloud | np.isin(scl, NODATA)
        # Terenul carbonizat e des clasificat gresit ca umbra de nor: umbra conteaza doar daca exista si nori in cadru
        # (in cadru sau, daca umbra acopera mult si din afara perimetrului, chiar langa el)
        if cloud.mean() > 0.02 or (scl == SHADOW)[~inside].mean() > 0.2:
            bad |= scl == SHADOW
        if bad[inside].mean() < 0.05 and bad.mean() < 0.4:
            return it, ~bad
    return None, None


def scenes(crs, cx, cy, side, inside, tr, d, end):
    """Ultima scena senina dinainte de `d` si prima de dupa `end`, cu mastile de pixeli valizi."""
    grid = (crs, tr, inside.shape[0])
    (lng,), (lat,) = transform(crs, 'EPSG:4326', [cx], [cy])
    bbox = [lng - .005, lat - .005, lng + .005, lat + .005]
    t = lambda i: i['properties']['datetime']
    day = dt.timedelta(days=1)
    pre, ok1 = pick(sorted(search(bbox, d - WINDOW * day, d - day), key=t, reverse=True), grid, inside)
    if not pre:
        return {'fara_imagini': 'inainte'}
    post, ok2 = pick(sorted(search(bbox, end + day, end + WINDOW * day), key=t), grid, inside)
    if not post:
        return {'fara_imagini': 'dupa'}
    return pre, post, nbr(pre, grid) - nbr(post, grid), ok1 & ok2


def save(name, crs, cx, cy, side, pre, post, dn, ok):
    x = np.clip(dn / 0.6, 0, 1)[..., None]
    rgb = (np.array([245, 245, 235]) * (1 - x) + np.array([170, 20, 10]) * x).astype('uint8')
    rgb[~ok] = (150, 150, 150)
    fine = (crs, from_origin(cx - side / 2, cy + side / 2, side / PX, side / PX), PX)
    ims = {k: Image.fromarray(np.moveaxis(read(i, 'visual', fine)[:3], 0, -1).astype('uint8')) for k, i in (('inainte', pre), ('dupa', post))}
    ims['dnbr'] = Image.fromarray(rgb).resize((PX, PX), Image.NEAREST)
    os.makedirs(f'{OUT}/{name}', exist_ok=True)
    for k, im in ims.items():
        im.save(f'{OUT}/{name}/{k}.webp', quality=82)


def summary(side, pre, post, dn, ok, inside):
    pct = lambda m: round(100 * float((dn[m] > 0.1).mean()), 1) if m.any() else 0.0
    return {'inainte': pre['properties']['datetime'][:10], 'dupa': post['properties']['datetime'][:10],
            'latura_km': round(side / 1000, 2),
            'ars_interior': pct(ok & inside), 'ars_exterior': pct(ok & ~inside)}  # % din pixeli cu dNBR > 0.1


def images(f):
    p = f['properties']
    if 'focar' in p:
        return hotspot_images(p)
    crs, g, cx, cy, side = frame(f)
    n = int(side // RES)
    tr = from_origin(cx - side / 2, cy + side / 2, side / n, side / n)
    inside = geometry_mask([g], (n, n), tr, invert=True, all_touched=True)
    d = dt.date.fromisoformat(p['FIREDATE'][:10])
    end = max(d, dt.date.fromisoformat((p['FINALDATE'] or p['FIREDATE'])[:10]))
    res = scenes(crs, cx, cy, side, inside, tr, d, end)
    if isinstance(res, dict):
        return res
    save(p['id'], crs, cx, cy, side, *res)
    return summary(side, *res, inside)


def find_scar(dn, ok):
    """Pata arsa de langa focar (centrul imaginii), sau motivul pentru care nu e acceptata.
    Control: aceeasi cautare in 8 puncte din jur, in aceeasi imagine. Daca si acolo se gasesc usor pete,
    schimbarea e generala (arat, recoltat, zapada topita) si nu putem spune ca e arsura."""
    n = dn.shape[0]
    burnt = ok & (dn > max(0.15, float(np.median(dn[ok])) + 0.15))
    geoms = [g for g, v in shapes(burnt.astype('uint8'), mask=burnt, connectivity=4) if v]
    if not geoms:
        return None, 'fara pata'
    lab = rasterize([(g, i + 1) for i, g in enumerate(geoms)], (n, n), dtype='int32')
    size = np.bincount(lab.ravel())
    big = np.isin(lab, np.nonzero(size * RES * RES >= 1e4)[0]) & (lab > 0)  # pete de cel putin 1 ha
    yy, xx = np.mgrid[:n, :n]
    disk = lambda x, y: np.hypot(xx - x, yy - y) * RES <= 500
    c, o = n / 2, 1700 / RES
    near = lab[disk(c, c) & big]
    if not near.size:
        return None, 'fara pata'
    best = max(set(near.tolist()), key=lambda i: size[i])
    others = big & (lab != best)
    hits = sum(bool((disk(c + dx * o, c + dy * o) & others).any()) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)
    if hits > 1:
        return None, f'control {hits}/8'
    return lab == best, None


def touches_edge(m):
    return bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any())


def dilate(m, r):
    out = np.zeros_like(m)
    padded = np.pad(m, r)
    n, k = m.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                out |= padded[r + dy:r + dy + n, r + dx:r + dx + k]
    return out


def grow_scar(dn, ok, seed):
    """Arsura intreaga, pornind de la pata sigura: adauga zonele mai slab arse si petele despartite de un drum,
    un parau sau o fasie nearsa ingusta. Doar pata sigura ar subestima suprafata."""
    weak = ok & (dn > max(GROW_DNBR, float(np.median(dn[ok])) + GROW_DNBR))
    geoms = [g for g, v in shapes(weak.astype('uint8'), mask=weak) if v]
    if not geoms:
        return seed
    lab = rasterize([(g, i + 1) for i, g in enumerate(geoms)], weak.shape, dtype='int32')
    lab = np.where(np.bincount(lab.ravel())[lab] >= 5, lab, 0)  # fara pete sub 0,2 ha
    cur = seed
    while True:
        ids = np.unique(lab[dilate(cur, GROW_GAP)])
        new = cur | np.isin(lab, ids[ids > 0])
        if new.sum() == cur.sum():
            return cur
        cur = new


def hotspot_images(p, side=FIRMS_SIDE):
    lat, lng = p['focar']
    crs = 'EPSG:32634' if lng < 24 else 'EPSG:32635'
    (cx,), (cy,) = transform('EPSG:4326', crs, [lng], [lat])
    n = side // RES
    tr = from_origin(cx - side / 2, cy + side / 2, RES, RES)
    yy, xx = np.mgrid[:n, :n]
    core = np.hypot(xx - n / 2, yy - n / 2) * RES <= 750
    res = scenes(crs, cx, cy, side, core, tr, dt.date.fromisoformat(p['start']), dt.date.fromisoformat(p['end']))
    if isinstance(res, dict):
        return res
    seed, why = find_scar(res[2], res[3])
    if seed is None:
        return {'fara_arsura': why}
    m = grow_scar(res[2], res[3], seed)
    if touches_edge(m) and side < FIRMS_SIDE_MAX:
        larger = hotspot_images(p, FIRMS_SIDE_MAX)
        if 'geom' in larger:
            return larger
    if touches_edge(seed):
        return {'fara_arsura': 'iese din cadru'}
    save(p['id'], crs, cx, cy, side, *res)
    polys, path = [], []
    for g, v in shapes(m.astype('uint8'), mask=m):
        # pixeli -> metri fata de coltul din stanga sus; inelele de dupa primul sunt goluri nearse
        rings = [q * RES for q in (simplify(q, 0.8) for q in g['coordinates']) if len(q) >= 4]
        if not rings:
            continue
        polys.append([[[round(x, 5), round(y, 5)] for x, y in zip(*transform(
            crs, 'EPSG:4326', (cx - side / 2 + q[:, 0]).tolist(), (cy + side / 2 - q[:, 1]).tolist()))] for q in rings])
        path += ['M' + 'L'.join(f'{x / side * 1000:.0f} {y / side * 1000:.0f}' for x, y in q) + 'Z' for q in rings]
    out = summary(side, *res, m) | {'ha': round(float(m.sum()) * RES * RES / 1e4, 1),
                                    'geom': {'type': 'MultiPolygon', 'coordinates': polys}, 'contur': ''.join(path)}
    return out | {'incomplet': True} if touches_edge(m) else out


def cached(f):
    path = f"{CACHE}/{f['properties']['id']}.json"
    if os.path.exists(path):
        return json.load(open(path, encoding='utf-8'))
    try:
        with rasterio.Env(**ENV):
            res = images(f)
    except Exception as e:  # eroare de retea: nu se salveaza, se reincearca la urmatoarea rulare
        print('EROARE', f['properties']['id'], repr(e)[:200], flush=True)
        return None
    json.dump(res, open(path, 'w', encoding='utf-8'))
    print(f['properties']['id'], {k: v for k, v in res.items() if k not in ('geom', 'contur')}, flush=True)
    return res


def main():
    os.makedirs(CACHE, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    rows = json.load(open('satelit/potriviri.json', encoding='utf-8'))
    used = {r['effis']['id'] for r in rows if r['effis']}
    feats = {str(f['properties']['id']): f for f in json.load(open('satelit/effis/raw.geojson', encoding='utf-8'))['features']
             if str(f['properties']['id']) in used}
    # Focarele FIRMS fara perimetru EFFIS; articolele despre acelasi focar impart acelasi id
    spots = {}
    for r in rows:
        if r['firms'] and not r['effis']:
            q = r['firms']
            r['focar'] = f"f{q['start'].replace('-', '')}_{q['lat'] * 1000:.0f}_{q['lng'] * 1000:.0f}"
            spots[r['focar']] = {'properties': {'id': r['focar'], 'focar': (q['lat'], q['lng']), 'start': q['start'], 'end': q['end']}}
    todo = feats | spots
    wanted = [i for i in sys.argv[1:] if i in todo] or sorted(todo)
    with cf.ThreadPoolExecutor(12) as ex:
        list(ex.map(cached, [todo[i] for i in wanted]))

    # Indexul pentru interfata: un eveniment cautat fara rezultat are {}; unul care nu a putut fi cautat lipseste.
    perims = {}
    for i in sorted(used):
        p, (geom, path) = feats[i]['properties'], outline(feats[i])
        meta = f'{CACHE}/{i}.json'
        perims[i] = {'data': p['FIREDATE'][:10], 'comuna': p['COMMUNE'], 'ha': float(p['AREA_HA']), 'geom': geom, 'contur': path,
                     'imagini': json.load(open(meta, encoding='utf-8')) if os.path.exists(meta) else None}
    for i, f in spots.items():
        meta = f'{CACHE}/{i}.json'
        m = json.load(open(meta, encoding='utf-8')) if os.path.exists(meta) else {}
        if 'geom' in m:  # arsura gasita de noi in Sentinel-2, nu perimetru oficial
            perims[i] = {'data': f['properties']['start'], 'ha': m.pop('ha'), 'geom': m.pop('geom'), 'contur': m.pop('contur'), 'imagini': m}
    evs = {}
    for r in rows:
        e = evs[r['id']] = {}
        if not r['data_exacta']:
            e['data_aprox'] = True
        if r['effis']:
            x = r['effis']
            e['effis'] = {'id': x['id'], 'km': x['km'], 'comuna': x['comuna_ok'], 'sigur': x['comuna_ok'] and r['data_exacta']}
        if r['firms']:
            e['firms'] = {k: r['firms'][k] for k in ('n', 'km')}
        if r.get('focar') in perims:
            e['zona'] = r['focar']
    json.dump({'perimetre': perims, 'evenimente': evs}, open(f'{OUT}/index.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # Folderele de imagini ramase de la potriviri vechi (focarul s-a mutat putin cand au aparut detectii noi)
    for name in os.listdir(OUT):
        if name not in perims and os.path.isdir(f'{OUT}/{name}'):
            shutil.rmtree(f'{OUT}/{name}')
    res = {i: json.load(open(f'{CACHE}/{i}.json', encoding='utf-8')) for i in todo if os.path.exists(f'{CACHE}/{i}.json')}
    for name, ids in (('perimetre EFFIS', feats), ('focare FIRMS', spots)):
        got = [res[i] for i in ids if i in res]
        print(name, len(ids), '| cu imagini:', sum('dupa' in g for g in got), '| fara scena senina:', sum('fara_imagini' in g for g in got),
              '| fara arsura clara:', sum('fara_arsura' in g for g in got), '| nerezolvate:', len(ids) - len(got))
    print('evenimente cu imagini:', sum('dupa' in (perims.get(e.get('zona') or e.get('effis', {}).get('id'), {}).get('imagini') or {}) for e in evs.values()))


main()
