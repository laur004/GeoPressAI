import { useEffect, useMemo, useState } from 'react'
import { IconBack, IconForward } from './Icons'

const MONTHS_SHORT = ['ian', 'feb', 'mar', 'apr', 'mai', 'iun', 'iul', 'aug', 'sep', 'oct', 'nov', 'dec']
const WEEKDAYS = ['L', 'Ma', 'Mi', 'J', 'V', 'S', 'D']
const MONTHS_LONG = [
    'ianuarie', 'februarie', 'martie', 'aprilie', 'mai', 'iunie',
    'iulie', 'august', 'septembrie', 'octombrie', 'noiembrie', 'decembrie',
]

const MODES = [
    { key: 'month', label: 'Luna' },
    { key: 'year', label: 'An' },
    { key: 'all', label: 'Perioada' },
]

const pad = (n) => String(n).padStart(2, '0')
const shiftMonth = (ym, delta) => {
    const [y, m] = ym.split('-').map(Number)
    const d = new Date(Date.UTC(y, m - 1 + delta, 1))
    return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}`
}

/*
 * Calendar cu zilele unei luni, legat de ziua aleasa (si, prin ea, de slider):
 *  - luna afisata urmareste `date`: cand sliderul trece intr-o alta luna, calendarul o arata automat
 *  - click pe o zi = `onPick(zi)`, iar sliderul se muta la ea
 *  - zilele cu evenimente sunt colorate (cu atat mai intens cu cat sunt mai multe); zilele din afara [min, max] sunt inactive
 *  - sagetile schimba doar luna afisata (nu ziua aleasa); `<`/`>` de langa an schimba anul
 * Trei perspective (butoanele de sus): Luna (zilele lunii), An (cele 12 luni ale anului) si Perioada (toti anii x luni).
 *  Un click pe o luna / un an din perspectivele mari te coboara la perspectiva de dedesubt; titlul te urca.
 * `eventDays`: { 'YYYY-MM-DD': nr. evenimente }
 * `period`: filtrul de perioada { from, to, months }. Se alege DOAR in bara din dreapta; calendarul doar navigheaza
 *   in interiorul lui: zilele si lunile din afara perioadei sunt palide si nu se pot alege.
 *   Fara el (ex. in "Vreme pe zi"), toate zilele sunt active.
 */
export function DayCalendar({ date, viewDate, min, max, eventDays, onPick, period }) {
    // `date` = ziua aleasa (poate lipsi); `viewDate` = luna de afisat cand nu e nicio zi aleasa
    const shown = date ?? viewDate
    const [view, setView] = useState(shown.slice(0, 7))
    const [mode, setModeState] = useState(() => {
        try {
            const saved = localStorage.getItem('timeNavCalendarMode')
            return MODES.some((x) => x.key === saved) ? saved : 'month'
        } catch {
            return 'month'
        }
    })
    const setMode = (next) => {
        setModeState(next)
        try {
            localStorage.setItem('timeNavCalendarMode', next)
        } catch {
            /* fara localStorage: perspectiva ramane doar pe sesiune */
        }
    }

    // Ziua aleasa s-a mutat (slider, redare, butoane): calendarul trece la luna ei
    useEffect(() => {
        setView(shown.slice(0, 7))
    }, [shown])

    const [y, m] = view.split('-').map(Number)
    const firstYear = Number(min.slice(0, 4))
    const lastYear = Number(max.slice(0, 4))
    const years = useMemo(() => Array.from({ length: lastYear - firstYear + 1 }, (_, i) => firstYear + i), [firstYear, lastYear])

    // Evenimente pe luna, pentru perspectivele An si Perioada
    const monthCounts = useMemo(() => {
        const out = {}
        for (const [d, n] of Object.entries(eventDays)) out[d.slice(0, 7)] = (out[d.slice(0, 7)] ?? 0) + n
        return out
    }, [eventDays])
    const maxMonth = Math.max(...Object.values(monthCounts), 1)
    const yearTotal = (yy) => Array.from({ length: 12 }, (_, i) => monthCounts[`${yy}-${pad(i + 1)}`] ?? 0).reduce((a, b) => a + b, 0)
    const total = Object.values(monthCounts).reduce((a, b) => a + b, 0)

    const { cells, maxCount } = useMemo(() => {
        const lead = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7 // luni = prima coloana
        const days = new Date(Date.UTC(y, m, 0)).getUTCDate()
        const list = Array(lead).fill(null)
        let mx = 1
        for (let d = 1; d <= days; d++) {
            const iso = `${y}-${pad(m)}-${pad(d)}`
            const n = eventDays[iso] ?? 0
            mx = Math.max(mx, n)
            list.push({ d, iso, n })
        }
        return { cells: list, maxCount: mx }
    }, [y, m, eventDays])

    const prevView = shiftMonth(view, -1)
    const nextView = shiftMonth(view, 1)
    const canPrev = `${prevView}-31` >= min
    const canNext = `${nextView}-01` <= max
    const canPrevYear = `${shiftMonth(view, -12)}-31` >= min
    const canNextYear = `${shiftMonth(view, 12)}-01` <= max
    const monthTotal = cells.reduce((a, c) => a + (c?.n ?? 0), 0)

    // Lunile calendaristice cu cele mai multe incendii, pe tot setul (sezonul)
    const season = useMemo(() => {
        const perMonth = Array(12).fill(0)
        let sum = 0
        for (const [d, n] of Object.entries(eventDays)) {
            perMonth[Number(d.slice(5, 7)) - 1] += n
            sum += n
        }
        const top = perMonth
            .map((n, i) => ({ i, n }))
            .filter((t) => t.n > 0)
            .sort((a, b) => b.n - a.n)
            .slice(0, 3)
        return sum ? { top, share: top.reduce((a, t) => a + t.n, 0) / sum } : null
    }, [eventDays])

    const inPeriodYM = (yy, mm) =>
        !period || (yy >= period.from && yy <= period.to && (period.months.length === 0 || period.months.includes(mm)))
    const inPeriod = (iso) => inPeriodYM(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)))

    const heat = (n, mx) => (n ? { background: `color-mix(in srgb, var(--accent) ${Math.round((0.2 + 0.8 * Math.sqrt(n / mx)) * 100)}%, var(--surface-3))` } : undefined)
    const strong = (n, mx) => (n && Math.sqrt(n / mx) > 0.6 ? ' strong' : '')
    const monthOutside = (yy, mm) => `${yy}-${pad(mm)}-31` < min || `${yy}-${pad(mm)}-01` > max
    const count = (n) => `${n} ${n === 1 ? 'eveniment' : 'evenimente'}`
    const open = (yy, mm, next) => {
        setView(`${yy}-${pad(mm)}`)
        setMode(next)
    }
    const selMonth = shown.slice(0, 7)

    return (
        <div className="dcal">
            <div className="dcal-modes" role="group" aria-label="Perspectiva calendarului">
                {MODES.map((x) => (
                    <button key={x.key} type="button" aria-pressed={mode === x.key} onClick={() => setMode(x.key)}>
                        {x.label}
                    </button>
                ))}
            </div>

            {mode === 'month' && (
                <>
                    <div className="dcal-head">
                        <button type="button" onClick={() => setView(shiftMonth(view, -12))} disabled={!canPrevYear} aria-label="Anul anterior" title="Anul anterior">
                            «
                        </button>
                        <button type="button" onClick={() => setView(prevView)} disabled={!canPrev} aria-label="Luna anterioară">
                            <IconBack />
                        </button>
                        <button type="button" className="dcal-title" onClick={() => setMode('year')} title="Arată tot anul" aria-live="polite">
                            {MONTHS_LONG[m - 1]} {y}
                        </button>
                        <button type="button" onClick={() => setView(nextView)} disabled={!canNext} aria-label="Luna următoare">
                            <IconForward />
                        </button>
                        <button type="button" onClick={() => setView(shiftMonth(view, 12))} disabled={!canNextYear} aria-label="Anul următor" title="Anul următor">
                            »
                        </button>
                    </div>

                    <div className="dcal-grid" role="group" aria-label={`Zilele din ${MONTHS_LONG[m - 1]} ${y}`}>
                        {WEEKDAYS.map((w) => (
                            <span key={w} className="dcal-wd" aria-hidden="true">
                                {w}
                            </span>
                        ))}
                        {cells.map((c, i) =>
                            c === null ? (
                                <span key={`b${i}`} />
                            ) : (
                                <button
                                    key={c.iso}
                                    type="button"
                                    className={`dcal-day${c.iso === date ? ' sel' : ''}${c.n ? ' has' : ''}${inPeriod(c.iso) ? '' : ' out'}${strong(c.n, maxCount)}`}
                                    style={heat(c.n, maxCount)}
                                    disabled={c.iso < min || c.iso > max || !inPeriod(c.iso)}
                                    aria-pressed={c.iso === date}
                                    aria-label={`${c.d} ${MONTHS_LONG[m - 1]} ${y}${c.n ? `: ${count(c.n)}` : ''}`}
                                    title={c.n ? count(c.n) : undefined}
                                    onClick={() => onPick(c.iso)}
                                >
                                    {c.d}
                                </button>
                            )
                        )}
                    </div>
                </>
            )}

            {mode === 'year' && (
                <>
                    <div className="dcal-head">
                        <button type="button" onClick={() => setView(shiftMonth(view, -12))} disabled={!canPrevYear} aria-label="Anul anterior">
                            <IconBack />
                        </button>
                        <button type="button" className="dcal-title" onClick={() => setMode('all')} title="Arată toată perioada" aria-live="polite">
                            {y}
                        </button>
                        <button type="button" onClick={() => setView(shiftMonth(view, 12))} disabled={!canNextYear} aria-label="Anul următor">
                            <IconForward />
                        </button>
                    </div>
                    <div className="dcal-months" role="group" aria-label={`Lunile din ${y}`}>
                        {MONTHS_SHORT.map((label, i) => {
                            const key = `${y}-${pad(i + 1)}`
                            const n = monthCounts[key] ?? 0
                            return (
                                <button
                                    key={label}
                                    type="button"
                                    className={`dcal-month${key === selMonth ? ' sel' : ''}${n ? ' has' : ''}${inPeriodYM(y, i + 1) ? '' : ' out'}${strong(n, maxMonth)}`}
                                    style={heat(n, maxMonth)}
                                    disabled={monthOutside(y, i + 1) || !inPeriodYM(y, i + 1)}
                                    aria-label={`${MONTHS_LONG[i]} ${y}: ${count(n)}`}
                                    title={`${MONTHS_LONG[i]} ${y}: ${count(n)}`}
                                    onClick={() => open(y, i + 1, 'month')}
                                >
                                    <span>{label}</span>
                                    <b>{n || ''}</b>
                                </button>
                            )
                        })}
                    </div>
                </>
            )}

            {mode === 'all' && (
                <>
                    <div className="dcal-head">
                        <strong className="dcal-title static">
                            {firstYear}–{lastYear}
                        </strong>
                    </div>
                    <div className="dcal-all" role="group" aria-label="Toți anii și lunile">
                        <span />
                        {MONTHS_SHORT.map((label) => (
                            <span key={label} className="dcal-wd" aria-hidden="true">
                                {label}
                            </span>
                        ))}
                        {years.map((yy) => (
                            <div className="dcal-all-row" key={yy}>
                                <button type="button" className="dcal-year" onClick={() => open(yy, 1, 'year')} title={`Tot anul ${yy}: ${count(yearTotal(yy))}`}>
                                    {yy}
                                </button>
                                {MONTHS_SHORT.map((label, i) => {
                                    const key = `${yy}-${pad(i + 1)}`
                                    const n = monthCounts[key] ?? 0
                                    return (
                                        <button
                                            key={label}
                                            type="button"
                                            className={`dcal-cell${key === selMonth ? ' sel' : ''}${n ? ' has' : ''}${inPeriodYM(yy, i + 1) ? '' : ' out'}${strong(n, maxMonth)}`}
                                            style={heat(n, maxMonth)}
                                            disabled={monthOutside(yy, i + 1) || !inPeriodYM(yy, i + 1)}
                                            aria-label={`${MONTHS_LONG[i]} ${yy}: ${count(n)}`}
                                            title={`${MONTHS_LONG[i]} ${yy}: ${count(n)}`}
                                            onClick={() => open(yy, i + 1, 'month')}
                                        >
                                            {n || ''}
                                        </button>
                                    )
                                })}
                            </div>
                        ))}
                    </div>
                </>
            )}

            <p className="dcal-foot">
                {mode === 'month' && (monthTotal ? `${count(monthTotal)} în luna aceasta` : 'Niciun eveniment în luna aceasta')}
                {mode === 'year' && (yearTotal(y) ? `${count(yearTotal(y))} în ${y}` : `Niciun eveniment în ${y}`)}
                {mode === 'all' && `${count(total)} în total`}
                {season && (
                    <>
                        {' · sezonul incendiilor: '}
                        <strong>{season.top.map((t) => MONTHS_SHORT[t.i]).join(', ')}</strong>
                    </>
                )}
            </p>
        </div>
    )
}
