import { useEffect, useRef } from 'react'
import { formatArea } from '../utils/stats'
import { satelliteKinds } from '../api/satelliteApi'

// In lista se arata doar cea mai bogata informatie satelitara (ordinea din satelliteKinds)
const SATELLITE_CHIP = { images: 'Satelit: înainte/după', effis: 'Satelit: perimetru', firms: 'Satelit: focar' }

const formatDate = (iso) =>
    new Date(iso + 'T00:00:00').toLocaleDateString('ro-RO', {
        day: 'numeric',
        month: 'long',
        year: 'numeric',
    })

export function Timeline({ events, selectedId, onSelect, satelliteIndex, emptyText = 'Niciun eveniment.' }) {
    const itemRefs = useRef({})

    // Cand se selecteaza un pin pe harta, derulam cronologia la evenimentul respectiv. La prima afisare
    // (ex. intoarcerea din "Detalii") sarim direct la el, la mijloc, fara animatie.
    const mounted = useRef(false)
    useEffect(() => {
        const el = itemRefs.current[selectedId]
        if (!mounted.current) {
            mounted.current = true
            el?.scrollIntoView({ block: 'center' })
        } else {
            el?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
        }
    }, [selectedId])

    if (events.length === 0) {
        return (
            <section className="timeline empty">
                <p>{emptyText}</p>
            </section>
        )
    }

    const satelliteChip = (e) => SATELLITE_CHIP[satelliteKinds(satelliteIndex, e.id)[0]]
    const sorted = [...events].sort((a, b) => a.date.localeCompare(b.date))

    return (
        <section className="timeline">
            <h2>{sorted.length} {sorted.length === 1 ? 'eveniment' : 'evenimente'}</h2>
            <ol>
                {sorted.map((e) => (
                    <li
                        key={e.id}
                        ref={(el) => (itemRefs.current[e.id] = el)}
                        className={e.id === selectedId ? 'selected' : ''}
                    >
                        <button type="button" onClick={() => onSelect(e.id)}>
                            <time dateTime={e.date}>{formatDate(e.date)}</time>
                            <span className="place">
                                {[e.localitate, e.judet].filter(Boolean).join(', ') || 'Locație necunoscută'}
                                {e.lat == null && <em> · fără poziție pe hartă</em>}
                            </span>
                            <strong>{e.title}</strong>
                            {(e.cause || e.area_mp != null || e.casualties || satelliteChip(e)) && (
                                <span className="chips">
                                    {satelliteChip(e) && <span className="chip sat">{satelliteChip(e)}</span>}
                                    {e.cause && <span className="chip">{e.cause}</span>}
                                    {e.area_mp != null && <span className="chip">{formatArea(e.area_mp)}</span>}
                                    {e.casualties && <span className="chip warn">victime / răniți</span>}
                                </span>
                            )}
                            <span className="snippet">{e.snippet}</span>
                        </button>
                        {e.url && (
                            <a href={e.url} target="_blank" rel="noopener noreferrer">
                                Citește articolul →
                            </a>
                        )}
                    </li>
                ))}
            </ol>
        </section>
    )
}
