import { useMemo } from 'react'
import { computeStats, formatArea, withAllLabels, CAUSE_LABELS, DAMAGE_LABELS } from '../utils/stats'

const MONTHS = ['ian', 'feb', 'mar', 'apr', 'mai', 'iun', 'iul', 'aug', 'sep', 'oct', 'nov', 'dec']
const MONTHS_LONG = [
    'ianuarie', 'februarie', 'martie', 'aprilie', 'mai', 'iunie',
    'iulie', 'august', 'septembrie', 'octombrie', 'noiembrie', 'decembrie',
]

const pct = (n, of) => (of ? Math.round((n / of) * 100) : 0)
const fmt = (n, d = 1) => n.toLocaleString('ro-RO', { maximumFractionDigits: d })

// Lista de bare orizontale: eticheta, bara (lungimea = valoarea), valoarea ca text.
// Cu `onToggle`, fiecare rand e un filtru care se poate bifa (selectie multipla).
// Categoriile selectate raman mereu in lista, chiar daca au 0 evenimente sau sunt sub `limit`.
function BarList({ items, denominator, limit = 6, selected = [], onToggle }) {
    const all = [
        ...items,
        ...selected.filter((l) => !items.some((i) => i.label === l)).map((label) => ({ label, count: 0 })),
    ]
    const shown = [...all.slice(0, limit), ...all.slice(limit).filter((i) => selected.includes(i.label))]
    const max = Math.max(...shown.map((i) => i.count), 1)
    const top = shown[0]?.count
    const Row = onToggle ? 'button' : 'div'

    return (
        <ul className={`bars${onToggle ? ' selectable' : ''}`}>
            {shown.map((it) => {
                const muted = it.label.startsWith('Neprecizat')
                const isSel = selected.includes(it.label)
                const accent = selected.length ? isSel : it.count === top && !muted
                const title = `${it.label}: ${it.count} (${pct(it.count, denominator)}%)`
                return (
                    <li key={it.label} title={title}>
                        <Row
                            className={`bar-row${isSel ? ' sel' : ''}`}
                            {...(onToggle ? { type: 'button', 'aria-pressed': isSel, onClick: () => onToggle(it.label) } : {})}
                        >
                            {onToggle && (
                                <span className="bar-check" aria-hidden="true">
                                    {isSel ? '✓' : ''}
                                </span>
                            )}
                            <span className="bar-label">{it.label}</span>
                            <span className="bar-track">
                                <span
                                    className={`bar-fill${accent ? ' top' : ''}${muted ? ' muted' : ''}`}
                                    style={{ width: `${(it.count / max) * 100}%` }}
                                />
                            </span>
                            <span className="bar-value">
                                {it.count} <small>{pct(it.count, denominator)}%</small>
                            </span>
                        </Row>
                    </li>
                )
            })}
        </ul>
    )
}

function MonthChart({ counts }) {
    const max = Math.max(...counts, 1)
    const peak = counts.indexOf(Math.max(...counts))
    const summary = counts.map((c, i) => `${MONTHS_LONG[i]}: ${c}`).join(', ')
    return (
        <div className="months" role="img" aria-label={`Incendii pe luni. ${summary}`}>
            {counts.map((c, i) => (
                <div key={i} className="month" title={`${MONTHS_LONG[i]}: ${c}`} aria-hidden="true">
                    <span className="month-count">{i === peak && c > 0 ? c : ''}</span>
                    <span className="month-col">
                        <span
                            className={`month-fill${i === peak && c > 0 ? ' top' : ''}`}
                            style={{ height: c ? `${Math.max((c / max) * 100, 4)}%` : 0 }}
                        />
                    </span>
                    <span className="month-label">{MONTHS[i]}</span>
                </div>
            ))}
        </div>
    )
}

function Section({ title, note, children }) {
    return (
        <section className="stat-section">
            <h3>{title}</h3>
            {children}
            {note && <p className="stat-note">{note}</p>}
        </section>
    )
}

/*
 * `events`: evenimentele afisate (dupa toate filtrele) - pentru cifre si grafice.
 * `facets`: filtrele pe cauze si pagube. Fiecare are `source` = evenimentele filtrate cu TOATE
 *   celelalte filtre, MAI PUTIN cel propriu. Asa, dupa ce bifezi o pagube, celelalte pagube
 *   raman in lista (cu numarul lor) si poti bifa si altele.
 */
export function StatsPanel({ events, title, facets }) {
    const s = useMemo(() => computeStats(events), [events])
    const cause = facets?.cause
    const damage = facets?.damage
    const causeStats = useMemo(() => {
        const c = computeStats(cause?.source ?? events).causes
        return { ...c, items: withAllLabels(c.items, CAUSE_LABELS) }
    }, [cause?.source, events])
    const damageStats = useMemo(() => {
        const d = computeStats(damage?.source ?? events).damages
        return { ...d, items: withAllLabels(d.items, DAMAGE_LABELS) }
    }, [damage?.source, events])
    const causeTotal = (cause?.source ?? events).length
    const damageTotal = (damage?.source ?? events).length

    const causeSel = cause?.selected ?? []
    const damageSel = damage?.selected ?? []
    const filtered = causeSel.length > 0 || damageSel.length > 0

    if (events.length === 0 && !filtered) {
        return (
            <section className="stats empty">
                <p>{title ? `${title}: niciun eveniment.` : 'Niciun eveniment.'}</p>
                <p>Alege alt județ sau pune o altă întrebare în chat.</p>
            </section>
        )
    }

    return (
        <section className="stats">
            <div className="kpis">
                <div className="kpi">
                    <span className="kpi-value">{s.total}</span>
                    <span className="kpi-label">{s.total === 1 ? 'incendiu' : 'incendii'}</span>
                </div>
                <div className="kpi">
                    <span className="kpi-value">{s.area.known ? formatArea(s.area.sum) : '–'}</span>
                    <span className="kpi-label">suprafață arsă · {s.area.known} din {s.total} cu date</span>
                </div>
                <div className="kpi">
                    <span className="kpi-value">{s.area.biggest ? formatArea(s.area.biggest.area_mp) : '–'}</span>
                    <span className="kpi-label">
                        cel mai mare{s.area.biggest ? `: ${s.area.biggest.localitate ?? s.area.biggest.judet ?? ''}` : ''}
                    </span>
                </div>
                <div className="kpi">
                    <span className="kpi-value">{s.casualties}</span>
                    <span className="kpi-label">cu victime sau răniți</span>
                </div>
            </div>

            {filtered && events.length === 0 && (
                <p className="stat-note filter-empty">
                    Niciun eveniment nu se potrivește cu filtrele. Debifează o categorie sau șterge filtrele din bara de sus.
                </p>
            )}

            <Section
                title="Cele mai frecvente cauze"
                note={
                    `Cauza e menționată în ${causeStats.known} din ${causeTotal} articole. Apasă pe o cauză ca să filtrezi (poți alege mai multe).` +
                    (causeSel.length ? ' Evenimentele fără cauză menționată sunt excluse.' : '')
                }
            >
                <BarList
                    items={causeStats.items}
                    denominator={causeStats.known}
                    limit={causeStats.items.length}
                    selected={causeSel}
                    onToggle={cause?.toggle}
                />
                {causeStats.known === 0 && <p className="stat-note">Nicio cauză menționată în articole.</p>}
            </Section>

            <Section
                title="Pagube"
                note={
                    `Pagubele sunt descrise în ${damageStats.known} din ${damageTotal} articole. Un incendiu poate avea mai multe tipuri de pagube. Apasă ca să filtrezi.` +
                    (damageSel.length ? ' Evenimentele fără pagube descrise sunt excluse.' : '')
                }
            >
                <BarList
                    items={damageStats.items}
                    denominator={damageStats.known}
                    limit={damageStats.items.length}
                    selected={damageSel}
                    onToggle={damage?.toggle}
                />
                {damageSel.length > 1 && (
                    <div className="mode-toggle" role="group" aria-label="Potrivire pagube">
                        <span>Evenimente cu</span>
                        <button
                            type="button"
                            aria-pressed={damage.mode === 'any'}
                            onClick={() => damage.setMode('any')}
                        >
                            oricare dintre ele
                        </button>
                        <button
                            type="button"
                            aria-pressed={damage.mode === 'all'}
                            onClick={() => damage.setMode('all')}
                        >
                            toate
                        </button>
                    </div>
                )}
            </Section>

            <Section title="Pe luni (sezonalitate)" note="Toate anii din rezultat, însumați pe luna calendaristică.">
                <MonthChart counts={s.byMonth} />
            </Section>

            {s.byYear.length > 1 && (
                <Section title="Pe ani">
                    <BarList items={s.byYear} denominator={s.total} limit={10} />
                </Section>
            )}

            {s.byJudet.length > 1 && (
                <Section
                    title="Pe județe"
                    note={
                        s.byJudet[0].count / s.total > 0.5
                            ? `${pct(s.byJudet[0].count, s.total)}% din evenimente sunt într-un singur județ (${s.byJudet[0].label}), probabil din cauza surselor disponibile.`
                            : null
                    }
                >
                    <BarList items={s.byJudet} denominator={s.total} limit={5} />
                </Section>
            )}

            {s.weather.known > 0 && (
                <Section
                    title="Vremea în zilele cu incendii"
                    note={`Medii pe ${s.weather.known} incendii cu date meteo. Nu e comparată cu media normală a zilelor fără incendii.`}
                >
                    <dl className="weather">
                        <div><dt>Temperatură medie</dt><dd>{fmt(s.weather.tmean)} °C</dd></div>
                        <div><dt>Temperatură maximă</dt><dd>{fmt(s.weather.tmax)} °C</dd></div>
                        <div><dt>Umiditate medie</dt><dd>{fmt(s.weather.humidity, 0)} %</dd></div>
                        <div><dt>Vânt maxim</dt><dd>{fmt(s.weather.wind)} km/h</dd></div>
                    </dl>
                </Section>
            )}
        </section>
    )
}
