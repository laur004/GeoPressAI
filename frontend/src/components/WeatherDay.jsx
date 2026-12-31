import { useEffect, useMemo, useState } from 'react'
import { IconBack, IconFast, IconForward, IconPause, IconPlay, IconRewind } from './Icons'
import { addDays, daysBetween } from '../utils/dates'
import { TimeNav } from './TimeNav'
import { METRICS, metricByKey } from '../utils/weatherMetrics'

const BASE_DELAY = 600 // ms intre zile la viteza 1x
const SPEEDS = [1, 2, 4, 8]

/*
 * Controlul "Vreme pe zi": alegi o zi (calendar, slider, pas cu pas sau redare automata) si o metrica;
 * harta coloreaza judetele dupa ea. Datele sunt tabelul zilnic ANM + Open-Meteo (vezi scripts/weather).
 */
export function WeatherDay({ date, min, max, onDate, metricKey, onMetric, layer, onLayer, status, eventCount, eventDays }) {
    const [playing, setPlaying] = useState(false)
    const [speed, setSpeed] = useState(2)
    const metric = metricByKey(metricKey)
    const total = daysBetween(min, max)
    const idx = daysBetween(min, date)

    // Cu imaginea de ploaie, incarcam din timp urmatoarele zile, ca redarea sa nu palpaie
    useEffect(() => {
        if (layer !== 'grid') return
        for (let k = 1; k <= 3; k++) {
            const d = addDays(date, k)
            if (d <= max) new Image().src = `/precip/${d}.png`
        }
    }, [date, max, layer])

    // Redarea: o zi pe pas, pana la ultima zi disponibila
    useEffect(() => {
        if (!playing) return
        if (date >= max) {
            setPlaying(false)
            return
        }
        const t = setTimeout(() => onDate(addDays(date, 1)), BASE_DELAY / speed)
        return () => clearTimeout(t)
    }, [playing, date, max, speed, onDate])

    // O alegere manuala opreste redarea automata
    const pick = (d) => {
        if (!d) return
        setPlaying(false)
        onDate(d)
    }

    // Cea mai apropiata zi cu incendii, inainte si dupa ziua aleasa
    const { prevEvent, nextEvent } = useMemo(() => {
        const dates = Object.keys(eventDays).filter((d) => d >= min && d <= max).sort()
        const p = [...dates].reverse().find((d) => d < date)
        const n = dates.find((d) => d > date)
        return { prevEvent: p ? { date: p } : null, nextEvent: n ? { date: n } : null }
    }, [eventDays, min, max, date])

    const step = (n) => {
        setPlaying(false)
        onDate(addDays(date, n))
    }

    return (
        <TimeNav
            className="weather-nav"
            label="Vremea pe zi"
            date={date}
            min={min}
            max={max}
            eventDays={eventDays}
            onPick={pick}
            prev={prevEvent}
            next={nextEvent}
            onPrev={() => pick(prevEvent.date)}
            onNext={() => pick(nextEvent.date)}
            controls={
                <>
                    <div className="ep-buttons">
                        <button type="button" onClick={() => step(-7)} disabled={idx < 7} aria-label="Cu o săptămână înapoi" title="−7 zile">
                            <IconRewind />
                        </button>
                        <button type="button" onClick={() => step(-1)} disabled={idx <= 0} aria-label="Ziua anterioară">
                            <IconBack />
                        </button>
                        <button
                            type="button"
                            className="ep-play"
                            onClick={() => setPlaying((p) => !p)}
                            aria-label={playing ? 'Pauză' : 'Redă zi cu zi'}
                        >
                            {playing ? <IconPause /> : <IconPlay />}
                        </button>
                        <button type="button" onClick={() => step(1)} disabled={idx >= total} aria-label="Ziua următoare">
                            <IconForward />
                        </button>
                        <button type="button" onClick={() => step(7)} disabled={idx > total - 7} aria-label="Cu o săptămână înainte" title="+7 zile">
                            <IconFast />
                        </button>
                    </div>
                    <input type="date" value={date} min={min} max={max} onChange={(e) => pick(e.target.value)} aria-label="Ziua" />
                    <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} aria-label="Viteza redării">
                        {SPEEDS.map((s) => (
                            <option key={s} value={s}>
                                {s}×
                            </option>
                        ))}
                    </select>
                    <div className="wd-seg" role="group" aria-label="Ce arată harta">
                        <button type="button" aria-pressed={layer === 'counties'} onClick={() => onLayer('counties')}>
                            Județe
                        </button>
                        <button type="button" aria-pressed={layer === 'grid'} onClick={() => onLayer('grid')}>
                            Ploaie 1 km
                        </button>
                    </div>
                    {layer === 'counties' && (
                        <select value={metricKey} onChange={(e) => onMetric(e.target.value)} aria-label="Ce se colorează pe hartă" className="wd-metric">
                            {METRICS.map((m) => (
                                <option key={m.key} value={m.key}>
                                    {m.label}
                                </option>
                            ))}
                        </select>
                    )}
                </>
            }
            info={
                <>
                    <span className="tn-status">
                        {status === 'loading' && 'se încarcă…'}
                        {status === 'error' && 'datele meteo nu s-au putut încărca'}
                        {status === 'missing' && 'fără date pentru această zi'}
                        {status === 'ok' && `${eventCount} ${eventCount === 1 ? 'eveniment' : 'evenimente'} în această zi`}
                    </span>
                </>
            }
            hint={`${
                layer === 'grid'
                    ? 'Precipitațiile zilei (06–06 UTC) pe grila ANM de 1 km, deci se vede exact unde a plouat, nu media pe județ. Fără culoare = sub 0,1 mm.'
                    : metric.hint
            } Sursa: ANM (grilă interpolată din stații) și Open-Meteo (reanaliză); FWI calculat din ele, tot anul (iarna are valori orientative).`}
        />
    )
}
