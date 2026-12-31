import { useMemo, useState } from 'react'
import { addDays, daysBetween, formatDate } from '../utils/dates'
import { windowSeries } from '../utils/weatherSeries'
import { FWI_CLASSES, fwiClassOf } from '../utils/weatherMetrics'

// Geometrie comuna: toate panourile au aceeasi axa X (o zi = o banda), ca sa se alinieze vertical
const W = 372
const PAD_L = 34
const PAD_R = 52
const PLOT_W = W - PAD_L - PAD_R
const PT = 6 // marginea de sus a panoului
const WINDOWS = [14, 30, 60]
const MAX_BAR = 24 // grosimea maxima a unei bare

const fmt = (v, d = 0) =>
    v == null ? '—' : Number(v).toLocaleString('ro-RO', { minimumFractionDigits: d, maximumFractionDigits: d })
const shortDate = (iso) =>
    new Date(iso + 'T00:00:00Z').toLocaleDateString('ro-RO', { day: 'numeric', month: 'short', timeZone: 'UTC' })

// Valori "rotunde" pentru axa Y
function niceTicks(lo, hi, target = 4) {
    const raw = (hi - lo || 1) / target
    const mag = 10 ** Math.floor(Math.log10(raw))
    const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw)
    const ticks = []
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) ticks.push(Math.round(v * 1e6) / 1e6)
    return ticks
}

// Linie care se intrerupe unde lipsesc valori (fara a uni zilele de o parte si de alta a golului)
function linePath(series, key, x, y) {
    let d = ''
    let pen = false
    series.forEach((p, i) => {
        if (p[key] == null) {
            pen = false
            return
        }
        d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`
        pen = true
    })
    return d
}

// Bara cu capatul de sus rotunjit (4px) si baza dreapta, pe linia de baza y0
function barPath(cx, w, y0, y1) {
    const h = y0 - y1
    const r = Math.min(4, h, w / 2)
    const x0 = cx - w / 2
    return `M${x0},${y0}V${y1 + r}Q${x0},${y1} ${x0 + r},${y1}H${x0 + w - r}Q${x0 + w},${y1} ${x0 + w},${y1 + r}V${y0}Z`
}

/*
 * Un panou al graficului: titlu + legenda (HTML), apoi SVG cu axa Y, grila si marcajele.
 * Fiecare panou are propria unitate de masura (nu exista axa dubla); toate impart axa de timp.
 */
function Panel({ title, legend, height, lo, hi, tickFmt, axisDates, side, grid = true, series, sel, hover, setHover, onPick, x, band, children }) {
    const ticks = niceTicks(lo, hi)
    const y = (v) => PT + (1 - (v - lo) / (hi - lo)) * height
    const total = PT + height + (axisDates ? 22 : 4)

    const idxAt = (e) => {
        const r = e.currentTarget.getBoundingClientRect()
        const px = ((e.clientX - r.left) * W) / r.width
        return Math.min(Math.max(Math.floor((px - PAD_L) / band), 0), series.length - 1)
    }

    // pasul etichetelor de pe axa timpului: cel mult ~7
    const tickStep = series.length > 45 ? 10 : series.length > 20 ? 5 : 2
    const dateTicks = axisDates ? series.map((p, i) => [p.date, i]).filter(([, i]) => i % tickStep === 0) : []

    return (
        <section className="wc-panel">
            <div className="wc-legend">
                <h3>{title}</h3>
                {legend}
            </div>
            <svg
                viewBox={`0 0 ${W} ${total}`}
                role="img"
                aria-label={title}
                onPointerMove={(e) => setHover(idxAt(e))}
                onPointerLeave={() => setHover(null)}
                onClick={(e) => onPick(idxAt(e))}
            >
                {ticks.map((t) => (
                    <g key={t}>
                        {(grid || t === 0) && (
                            <line x1={PAD_L} x2={W - PAD_R} y1={y(t)} y2={y(t)} className={t === 0 ? 'wc-base' : 'wc-grid'} />
                        )}
                        <text x={PAD_L - 6} y={y(t) + 3.5} textAnchor="end" className="wc-tick">
                            {tickFmt(t)}
                        </text>
                    </g>
                ))}
                {side?.(y)}
                {children(y)}
                {sel >= 0 && <line x1={x(sel)} x2={x(sel)} y1={PT} y2={PT + height} className="wc-sel" />}
                {hover != null && hover !== sel && <line x1={x(hover)} x2={x(hover)} y1={PT} y2={PT + height} className="wc-hover" />}
                {dateTicks.map(([d, i]) => (
                    <text key={d} x={x(i)} y={PT + height + 15} textAnchor="middle" className="wc-tick">
                        {shortDate(d)}
                    </text>
                ))}
            </svg>
        </section>
    )
}

// Punct cu inel de culoarea suprafetei (ramane vizibil peste linii)
const Dot = ({ cx, cy, color }) => (
    <g>
        <circle cx={cx} cy={cy} r={6} className="wc-ring" />
        <circle cx={cx} cy={cy} r={4} style={{ fill: color }} />
    </g>
)

/*
 * Vremea in jurul unei zile, pentru un judet: temperatura, precipitatiile si FWI zi cu zi, plus incendiile raportate.
 * Click pe grafic = alegi acea zi (harta si panoul se muta pe ea); sagetile stanga/dreapta merg zi cu zi.
 * Date: acelasi tabel ca harta (ANM + Open-Meteo); cheia judetului = numele din GeoJSON.
 */
export function WeatherChart({ county, date, weatherYears, range, events, onDate, onSelectEvent }) {
    const [span, setSpan] = useState(30)
    const [hover, setHover] = useState(null)

    // fereastra, taiata la zilele pentru care exista date
    const from = useMemo(() => (addDays(date, -span) < range.first ? range.first : addDays(date, -span)), [date, span, range])
    const to = useMemo(() => (addDays(date, span) > range.last ? range.last : addDays(date, span)), [date, span, range])
    const series = useMemo(() => windowSeries(weatherYears, county, from, to), [weatherYears, county, from, to])
    const n = series.length
    const band = PLOT_W / n
    const x = (i) => PAD_L + (i + 0.5) * band
    const sel = series.findIndex((p) => p.date === date)
    const loaded = series.some((p) => p.tmax_mean != null || p.fwi != null || p.precip_mean != null)

    // incendiile judetului din fereastra, grupate pe zi
    const byDay = useMemo(() => {
        const m = {}
        for (const e of events) {
            if (e.date >= from && e.date <= to) (m[e.date] ??= []).push(e)
        }
        return m
    }, [events, from, to])
    const eventCount = Object.values(byDay).reduce((s, l) => s + l.length, 0)

    const vals = (key) => series.map((p) => p[key]).filter((v) => v != null)
    const tMax = vals('tmax_mean')
    const tMin = vals('tmin_mean')
    const tLo = tMin.length ? Math.floor(Math.min(...tMin) - 1) : 0
    const tHi = tMax.length ? Math.ceil(Math.max(...tMax) + 1) : 10
    const rain = vals('precip_mean')
    const rHi = Math.max(5, ...rain)
    const fwiVals = vals('fwi')
    const fHi = Math.max(25, Math.ceil((fwiVals.length ? Math.max(...fwiVals) : 0) / 5) * 5 + 5)

    const pick = (i) => i != null && series[i] && onDate(series[i].date)
    const onKey = (e) => {
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
        e.preventDefault()
        const next = addDays(date, e.key === 'ArrowLeft' ? -1 : 1)
        if (next >= range.first && next <= range.last) onDate(next)
    }

    const cur = sel >= 0 ? series[sel] : null
    const curClass = cur?.fwi != null ? fwiClassOf(cur.fwi) : null
    const h = hover != null ? series[hover] : null
    const hClass = h?.fwi != null ? fwiClassOf(h.fwi) : null

    const shared = { series, sel, hover, setHover, onPick: pick, x, band }

    if (!loaded) {
        return <div className="wchart empty">Se încarcă datele meteo pentru {county}…</div>
    }

    return (
        <div className="wchart" tabIndex={0} onKeyDown={onKey} aria-label={`Vremea în ${county}, în jurul zilei alese. Săgețile stânga și dreapta schimbă ziua.`}>
            <div className="wc-top">
                <h2>{county}</h2>
                <label>
                    <span className="visually-hidden">Fereastra de timp</span>
                    <select value={span} onChange={(e) => setSpan(Number(e.target.value))}>
                        {WINDOWS.map((w) => (
                            <option key={w} value={w}>
                                ± {w} zile
                            </option>
                        ))}
                    </select>
                </label>
            </div>

            {cur && (
                <p className="wc-summary">
                    <strong>{formatDate(date)}</strong>
                    {' · '}FWI {cur.fwi == null ? '—' : `${fmt(cur.fwi)} (${curClass.label})`}
                    {' · '}max {fmt(cur.tmax_mean)}° / min {fmt(cur.tmin_mean)}°
                    {' · '}ploaie {fmt(cur.precip_mean, 1)} mm
                    {' · '}
                    {fmt(cur.dry_days)} zile fără ploaie la rând
                </p>
            )}

            {/* incendiile raportate in judet, pe axa timpului */}
            <section className="wc-panel">
                <div className="wc-legend">
                    <h3>Incendii raportate</h3>
                    <span className="wc-note">{eventCount === 0 ? 'niciunul în această perioadă' : `${eventCount} în această perioadă`}</span>
                </div>
                <svg viewBox={`0 0 ${W} 30`} role="img" aria-label="Incendii raportate în județ" onPointerLeave={() => setHover(null)}>
                    <line x1={PAD_L} x2={W - PAD_R} y1={15} y2={15} className="wc-base" />
                    {sel >= 0 && <line x1={x(sel)} x2={x(sel)} y1={2} y2={28} className="wc-sel" />}
                    {Object.entries(byDay).map(([d, list]) => {
                        const i = daysBetween(from, d)
                        return (
                            <g
                                key={d}
                                className="wc-event"
                                tabIndex={0}
                                role="button"
                                aria-label={`${list.length} ${list.length === 1 ? 'incendiu' : 'incendii'}, ${formatDate(d)}: ${list[0].title}`}
                                onPointerEnter={() => setHover(i)}
                                onClick={() => onSelectEvent(list[0])}
                                onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onSelectEvent(list[0])}
                            >
                                {/* zona de click e mai mare decat punctul; punctul are inel in culoarea suprafetei ca vecinii sa ramana distincti */}
                                <circle cx={x(i)} cy={15} r={11} fill="transparent" />
                                <circle cx={x(i)} cy={15} r={list.length > 1 ? 8 : 6} className="wc-ring" />
                                <circle cx={x(i)} cy={15} r={list.length > 1 ? 6 : 4} className="wc-fire" />
                                {list.length > 1 && (
                                    <text x={x(i)} y={18.2} textAnchor="middle" className="wc-count">
                                        {list.length}
                                    </text>
                                )}
                            </g>
                        )
                    })}
                </svg>
            </section>

            <div className="wc-plots">
                <Panel
                    {...shared}
                    title="Temperatură (°C)"
                    legend={
                        <span className="wc-keys">
                            <i className="wc-key tmax" />
                            maximă {cur ? `${fmt(cur.tmax_mean)}°` : ''}
                            <i className="wc-key tmin" />
                            minimă {cur ? `${fmt(cur.tmin_mean)}°` : ''}
                        </span>
                    }
                    height={104}
                    lo={tLo}
                    hi={tHi}
                    tickFmt={(t) => `${t}°`}
                >
                    {(y) => (
                        <>
                            <path d={linePath(series, 'tmax_mean', x, y)} className="wc-line tmax" />
                            <path d={linePath(series, 'tmin_mean', x, y)} className="wc-line tmin" />
                            {cur?.tmax_mean != null && <Dot cx={x(sel)} cy={y(cur.tmax_mean)} color="var(--wc-tmax)" />}
                            {cur?.tmin_mean != null && <Dot cx={x(sel)} cy={y(cur.tmin_mean)} color="var(--wc-tmin)" />}
                        </>
                    )}
                </Panel>

                <Panel
                    {...shared}
                    title="Precipitații (mm/zi)"
                    legend={
                        <span className="wc-keys">
                            <i className="wc-key rain" />
                            media pe județ {cur ? `${fmt(cur.precip_mean, 1)} mm` : ''}
                        </span>
                    }
                    height={76}
                    lo={0}
                    hi={rHi}
                    tickFmt={(t) => fmt(t)}
                >
                    {(y) => (
                        <>
                            {series.map(
                                (p, i) =>
                                    p.precip_mean != null &&
                                    p.precip_mean > 0.05 && (
                                        <path
                                            key={p.date}
                                            d={barPath(x(i), Math.max(1.5, Math.min(MAX_BAR, band - 2)), y(0), y(p.precip_mean))}
                                            className={`wc-bar${i === sel ? ' on' : ''}`}
                                        />
                                    )
                            )}
                        </>
                    )}
                </Panel>

                <Panel
                    {...shared}
                    title="Risc de incendiu (FWI)"
                    legend={
                        <span className="wc-keys">
                            <i className="wc-key fwi" />
                            {cur?.fwi != null ? `${fmt(cur.fwi)} · ${curClass.label}` : 'indisponibil'}
                        </span>
                    }
                    height={110}
                    lo={0}
                    hi={fHi}
                    tickFmt={(t) => fmt(t)}
                    axisDates
                    grid={false}
                    side={(y) => {
                        // limitele claselor FWI (linii), cu numele clasei de deasupra in marginea din dreapta.
                        // Etichetele prea apropiate nu se mai scriu (liniile raman): pornim de sus si sarim peste cele care s-ar suprapune.
                        let lastY = -Infinity
                        return FWI_CLASSES.slice(0, -1)
                            .map((c, k) => ({ c, label: FWI_CLASSES[k + 1].label.replace('foarte ', 'f. ') }))
                            .filter(({ c }) => c.max < fHi)
                            .reverse()
                            .map(({ c, label }) => {
                                const show = Math.abs(lastY - y(c.max)) >= 11
                                if (show) lastY = y(c.max)
                                return (
                                    <g key={c.max}>
                                        <line x1={PAD_L} x2={W - PAD_R} y1={y(c.max)} y2={y(c.max)} className="wc-grid" />
                                        {show && (
                                            <text x={W - PAD_R + 4} y={y(c.max) - 3} className="wc-tick">
                                                {label}
                                            </text>
                                        )}
                                    </g>
                                )
                            })
                    }}
                >
                    {(y) => (
                        <>
                            <path d={linePath(series, 'fwi', x, y)} className="wc-line fwi" />
                            {cur?.fwi != null && <Dot cx={x(sel)} cy={y(cur.fwi)} color="var(--wc-ink)" />}
                        </>
                    )}
                </Panel>

                {/* un singur tooltip pentru toate panourile, la ziua de sub cursor */}
                {h && (
                    <div className={`wc-tip${hover > n / 2 ? ' left' : ''}`} style={{ left: `${(x(hover) / W) * 100}%` }} role="status">
                        <strong>{formatDate(h.date)}</strong>
                        <dl>
                            <dt>
                                <i className="wc-key tmax" />
                                Temp. max
                            </dt>
                            <dd>{fmt(h.tmax_mean, 1)}°</dd>
                            <dt>
                                <i className="wc-key tmin" />
                                Temp. min
                            </dt>
                            <dd>{fmt(h.tmin_mean, 1)}°</dd>
                            <dt>
                                <i className="wc-key rain" />
                                Precipitații
                            </dt>
                            <dd>{fmt(h.precip_mean, 1)} mm</dd>
                            <dt>7 / 30 zile</dt>
                            <dd>
                                {fmt(h.precip_7d)} / {fmt(h.precip_30d)} mm
                            </dd>
                            <dt>Zile fără ploaie</dt>
                            <dd>{fmt(h.dry_days)}</dd>
                            <dt>
                                <i className="wc-key fwi" />
                                FWI
                            </dt>
                            <dd>{h.fwi == null ? '—' : `${fmt(h.fwi)} · ${hClass.label}`}</dd>
                            <dt>Umiditate / vânt</dt>
                            <dd>
                                {fmt(h.rh12)}% / {fmt(h.wind12)} km/h
                            </dd>
                        </dl>
                        {(byDay[h.date] ?? []).map((e) => (
                            <p key={e.id} className="wc-tip-event">
                                🔥 {e.title}
                            </p>
                        ))}
                    </div>
                )}
            </div>

            <p className="wc-source">
                Media pe județ. Temperatură și precipitații: ANM (grilă 1 km). FWI, umiditate și vânt: Open-Meteo + calcul. Click pe grafic alege ziua.
            </p>

            <details className="wc-table">
                <summary>Tabel cu valorile</summary>
                <div className="wc-table-scroll">
                    <table>
                        <thead>
                            <tr>
                                <th>Zi</th>
                                <th>Max °C</th>
                                <th>Min °C</th>
                                <th>Ploaie mm</th>
                                <th>7 z</th>
                                <th>30 z</th>
                                <th>Fără ploaie</th>
                                <th>FWI</th>
                            </tr>
                        </thead>
                        <tbody>
                            {series.map((p) => (
                                <tr key={p.date} className={p.date === date ? 'on' : undefined}>
                                    <td>{shortDate(p.date)}</td>
                                    <td>{fmt(p.tmax_mean, 1)}</td>
                                    <td>{fmt(p.tmin_mean, 1)}</td>
                                    <td>{fmt(p.precip_mean, 1)}</td>
                                    <td>{fmt(p.precip_7d)}</td>
                                    <td>{fmt(p.precip_30d)}</td>
                                    <td>{fmt(p.dry_days)}</td>
                                    <td>{fmt(p.fwi)}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </details>
        </div>
    )
}
