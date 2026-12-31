import { useState } from 'react'
import { IconChevron } from './Icons'
import { FWI_CLASSES, PRECIP_BINS, colorFor, fwiRangeText } from '../utils/weatherMetrics'

// Culoarea judetelor in modurile cu numere / evenimente (vezi HOT_COLOR in Map.jsx): cu atat mai intensa cu cat sunt mai multe evenimente
const COUNT_COLOR = '228, 87, 46'

/*
 * Legenda hartii: spune ce inseamna culorile de pe judete, in modul in care e harta acum.
 *  - "Vreme pe zi" + risc de incendiu: clasele FWI cu pragurile lor
 *  - "Vreme pe zi" + o alta metrica: scara ei de culori
 *  - "Vreme pe zi" + ploaie 1 km: pragurile precipitatiilor
 *  - altfel: numarul de evenimente pe judet
 * `weather`: { metric, grid } sau null; `maxCount`: cel mai mare numar de evenimente pe un judet
 */
export function MapLegend({ weather, maxCount }) {
    const [open, setOpen] = useState(true)

    let title
    let body
    let note = null

    if (weather?.grid) {
        title = 'Precipitații, mm/zi'
        body = (
            <ul className="ml-list">
                {PRECIP_BINS.map((b) => (
                    <li key={b.label}>
                        <i style={{ background: b.color }} />
                        {b.label}
                    </li>
                ))}
            </ul>
        )
        note = 'Fără culoare = sub 0,1 mm'
    } else if (weather?.metric.kind === 'classes') {
        title = 'Risc de incendiu (FWI)'
        body = (
            <ul className="ml-list">
                {FWI_CLASSES.map((c) => (
                    <li key={c.label}>
                        <i style={{ background: c.color }} />
                        <span>{c.label}</span>
                        <small>{fwiRangeText(c)}</small>
                    </li>
                ))}
            </ul>
        )
        note = 'Indice de pericol meteo, nu o probabilitate. Praguri EFFIS.'
    } else if (weather) {
        const { metric } = weather
        const [lo, hi] = metric.domain
        const stops = Array.from({ length: 13 }, (_, i) => colorFor(metric, lo + ((hi - lo) * i) / 12)).join(', ')
        title = `${metric.label}${metric.unit ? `, ${metric.unit}` : ''}`
        body = (
            <>
                <i className="ml-ramp" style={{ background: `linear-gradient(to right, ${stops})` }} />
                <div className="ml-ends">
                    <span>{lo}</span>
                    <span>{hi}+</span>
                </div>
            </>
        )
    } else {
        title = 'Evenimente pe județ'
        body = (
            <>
                <i
                    className="ml-ramp"
                    style={{ background: `linear-gradient(to right, rgba(${COUNT_COLOR}, 0.06), rgba(${COUNT_COLOR}, 0.46))` }}
                />
                <div className="ml-ends">
                    <span>0</span>
                    <span>{maxCount}</span>
                </div>
            </>
        )
        note = 'În perioada și cu filtrele alese'
    }

    return (
        <aside className="map-legend" aria-label="Legenda hărții">
            <button type="button" className="ml-head" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
                <strong>{title}</strong>
                <IconChevron open={open} />
            </button>
            {open && (
                <div className="ml-body">
                    {body}
                    {note && <p>{note}</p>}
                </div>
            )}
        </aside>
    )
}
