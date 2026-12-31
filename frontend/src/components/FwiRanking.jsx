import { useMemo, useState } from 'react'
import { FWI_CLASSES, fwiClassOf, fwiRangeText } from '../utils/weatherMetrics'
import { formatDate } from '../utils/dates'

const TOP = 10
const MAX_BAR = 50 // sub "foarte ridicat" bara e plina; valorile mai mari sunt taiate la capat

/*
 * Clasamentul judetelor dupa riscul de incendiu (FWI) in ziua aleasa.
 * `values`: { judet: { fwi, ... } } (dayValues); `eventsByCounty`: { judet: nr. evenimente in ziua aleasa }.
 * Click pe un judet = il alege pe harta (si deschide graficul meteo al lui).
 */
export function FwiRanking({ values, date, status, eventsByCounty, onSelectCounty }) {
    const [all, setAll] = useState(false)

    const rows = useMemo(() => {
        if (!values) return []
        return Object.entries(values)
            .filter(([, v]) => v.fwi != null)
            .map(([name, v]) => ({ name, fwi: v.fwi }))
            .sort((a, b) => b.fwi - a.fwi || a.name.localeCompare(b.name, 'ro'))
    }, [values])

    // Cate judete sunt in fiecare clasa de risc (rezumat deasupra listei)
    const perClass = useMemo(
        () => FWI_CLASSES.map((c) => ({ ...c, n: rows.filter((r) => fwiClassOf(r.fwi) === c).length })).filter((c) => c.n > 0),
        [rows]
    )

    if (status === 'loading') return <div className="timeline empty">Se încarcă datele meteo…</div>
    if (status === 'error') return <div className="timeline empty">Datele meteo nu s-au putut încărca.</div>
    if (rows.length === 0) return <div className="timeline empty">Nu există date FWI pentru această zi.</div>

    const shown = all ? rows : rows.slice(0, TOP)

    return (
        <section className="fwi-rank" aria-label="Clasament FWI pe județe">
            <h2>Risc de incendiu, {formatDate(date)}</h2>
            <p className="fwi-sub">Județele ordonate după indicele FWI. Apasă pe un județ ca să-i vezi vremea zi cu zi.</p>

            <ul className="fwi-summary" aria-label="Județe pe clase de risc">
                {perClass.map((c) => (
                    <li key={c.label} title={`FWI ${fwiRangeText(c)}`}>
                        <i style={{ background: c.color }} />
                        {c.n} {c.label}
                        <small>{fwiRangeText(c)}</small>
                    </li>
                ))}
            </ul>

            <ol className="fwi-list">
                {shown.map((r, i) => {
                    const cls = fwiClassOf(r.fwi)
                    const fires = eventsByCounty[r.name] ?? 0
                    return (
                        <li key={r.name}>
                            <button type="button" onClick={() => onSelectCounty(r.name)}>
                                <span className="fwi-pos">{i + 1}</span>
                                <span className="fwi-name">
                                    {r.name}
                                    {fires > 0 && (
                                        <span className="fwi-fires" title={`${fires} ${fires === 1 ? 'eveniment' : 'evenimente'} în această zi`}>
                                            🔥 {fires}
                                        </span>
                                    )}
                                </span>
                                <span className="fwi-track" aria-hidden="true">
                                    <span style={{ width: `${Math.min(r.fwi / MAX_BAR, 1) * 100}%`, background: cls.color }} />
                                </span>
                                <span className="fwi-val" title={cls.label}>
                                    {r.fwi.toFixed(1)}
                                </span>
                            </button>
                        </li>
                    )
                })}
            </ol>

            {rows.length > TOP && (
                <button type="button" className="fwi-more" onClick={() => setAll((a) => !a)}>
                    {all ? 'Arată doar primele 10' : `Arată toate cele ${rows.length} județe`}
                </button>
            )}
        </section>
    )
}
