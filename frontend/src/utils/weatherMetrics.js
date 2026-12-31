// Metricile meteo care pot colora judetele pe harta si scarile lor de culori.
// `field` = numele coloanei din fisierele public/weather/<an>.json (generate de scripts/weather/export_frontend.py).

// Clasele FWI (praguri EFFIS; verifica-le in documentatia EFFIS). `max` = limita superioara a clasei.
export const FWI_CLASSES = [
    { label: 'foarte scăzut', max: 5.2, color: '#2e9e5b' },
    { label: 'scăzut', max: 11.2, color: '#9ccc3d' },
    { label: 'moderat', max: 21.3, color: '#f2d43d' },
    { label: 'ridicat', max: 38, color: '#f29a2e' },
    { label: 'foarte ridicat', max: 50, color: '#d9412b' },
    { label: 'extrem', max: Infinity, color: '#7b1313' },
]

export const fwiClassOf = (v) => FWI_CLASSES.find((c) => v < c.max)

// Intervalul unei clase, ca text: "sub 5,2", "5,2–11,2", "peste 50" (limita inferioara = limita clasei dinaintea ei)
const fmtNum = (n) => String(n).replace('.', ',')
export function fwiRangeText(cls) {
    const i = FWI_CLASSES.indexOf(cls)
    const lo = i > 0 ? FWI_CLASSES[i - 1].max : null
    if (lo == null) return `sub ${fmtNum(cls.max)}`
    if (cls.max === Infinity) return `peste ${fmtNum(lo)}`
    return `${fmtNum(lo)}–${fmtNum(cls.max)}`
}

// Scari continue: culorile se interpoleaza intre `stops` (de la valoarea `domain[0]` la `domain[1]`)
const COLD_TO_HOT = ['#3b6fb6', '#8fc1e3', '#f7f1c4', '#f2a54a', '#c1272d']
const DRY_TO_WET = ['#f2f0e6', '#cfe3f0', '#7fb5d8', '#2f6fae', '#173f78']
const DRY_DAYS = ['#f7f3e3', '#eed9a0', '#d9a24a', '#a8631d', '#5c3410']
const HUMID_TO_DRY = ['#2f6fae', '#8fc1e3', '#f7f1c4', '#f2a54a', '#c1272d'] // umiditate mica = rosu
const WIND = ['#f4f6f8', '#cfd8dc', '#90a4ae', '#546e7a', '#263238']

export const METRICS = [
    { key: 'fwi', label: 'Risc de incendiu (FWI)', field: 'fwi', kind: 'classes', unit: '', digits: 0,
      hint: 'Indice canadian de pericol meteo de incendiu. Nu e o probabilitate.' },
    { key: 'tmax', label: 'Temperatura maximă', field: 'tmax_mean', kind: 'scale', unit: '°C', digits: 0,
      domain: [-5, 40], colors: COLD_TO_HOT, hint: 'Media pe județ a maximei zilei (ANM, grilă 1 km).' },
    { key: 'precip_7d', label: 'Precipitații, 7 zile', field: 'precip_7d', kind: 'scale', unit: 'mm', digits: 0,
      domain: [0, 50], colors: DRY_TO_WET, hint: 'Suma mediilor pe județ, ultimele 7 zile (ANM).' },
    { key: 'precip_30d', label: 'Precipitații, 30 de zile', field: 'precip_30d', kind: 'scale', unit: 'mm', digits: 0,
      domain: [0, 120], colors: DRY_TO_WET, hint: 'Suma mediilor pe județ, ultimele 30 de zile (ANM).' },
    { key: 'dry_days', label: 'Zile fără ploaie la rând', field: 'dry_days', kind: 'scale', unit: 'zile', digits: 0,
      domain: [0, 30], colors: DRY_DAYS, hint: 'Zile consecutive cu media pe județ sub 1 mm.' },
    { key: 'rh12', label: 'Umiditate la prânz', field: 'rh12', kind: 'scale', unit: '%', digits: 0,
      domain: [20, 90], colors: HUMID_TO_DRY, hint: 'Umiditate relativă la ora 12 (Open-Meteo, un punct/județ).' },
    { key: 'wind12', label: 'Vânt la prânz', field: 'wind12', kind: 'scale', unit: 'km/h', digits: 0,
      domain: [0, 40], colors: WIND, hint: 'Viteza vântului la 10 m, ora 12 (Open-Meteo, un punct/județ).' },
]

// Legenda imaginilor cu precipitatii (1 km). Pragurile si culorile trebuie sa coincida cu EDGES / COLORS
// din scripts/weather/export_precip_png.py. Sub 0,1 mm imaginea e transparenta.
export const PRECIP_BINS = [
    { label: '0,1–1', color: '#b9e3ff' },
    { label: '1–5', color: '#6fc0f2' },
    { label: '5–10', color: '#3a8fe0' },
    { label: '10–20', color: '#1f5fc4' },
    { label: '20–30', color: '#6a3fb8' },
    { label: '30–50', color: '#b3199b' },
    { label: '>50', color: '#7b0d5e' },
]

export const metricByKey = (key) => METRICS.find((m) => m.key === key) ?? METRICS[0]

const hexToRgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16))
const toHex = (rgb) => '#' + rgb.map((x) => Math.round(x).toString(16).padStart(2, '0')).join('')

// Culoarea scarii continue pentru valoarea v
function rampColor(colors, t) {
    const x = Math.min(Math.max(t, 0), 1) * (colors.length - 1)
    const i = Math.min(Math.floor(x), colors.length - 2)
    const f = x - i
    const a = hexToRgb(colors[i])
    const b = hexToRgb(colors[i + 1])
    return toHex(a.map((v, k) => v + (b[k] - v) * f))
}

// Culoarea unui judet pentru valoarea v a metricii (null daca nu avem valoare)
export function colorFor(metric, v) {
    if (v == null) return null
    if (metric.kind === 'classes') return fwiClassOf(v).color
    const [lo, hi] = metric.domain
    return rampColor(metric.colors, (v - lo) / (hi - lo))
}

export const formatValue = (metric, v) => (v == null ? '—' : Number(v).toFixed(metric.digits))
