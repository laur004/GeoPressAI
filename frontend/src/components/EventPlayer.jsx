import { useEffect, useMemo, useState } from 'react'
import { playbackOrder } from '../utils/playback'
import { daysBetween, shortDate } from '../utils/dates'
import { IconNext, IconPause, IconPlay, IconPrev, IconStop } from './Icons'
import { TimeNav } from './TimeNav'

const BASE_DELAY = 2200 // ms intre evenimente la viteza 1x
const SPEEDS = [0.5, 1, 2, 3]

/*
 * Redare automata: parcurge evenimentele in ordine cronologica. Fiecare pas selecteaza evenimentul
 * (selectedId), deci pe harta apare evidentiat, popup-ul se deschide si cronologia se deruleaza singura.
 * Pe harta se vad doar evenimentele "care s-au intamplat deja" (nu cele viitoare): fie doar cel curent,
 * fie cele de la inceput pana la cel curent (`trail`).
 * Pozitia in redare = pozitia evenimentului selectat, deci un click pe un eveniment (pe harta sau in
 * lista) muta redarea acolo, iar de acolo ea continua.
 */
export function EventPlayer({ events, calendarDays, range, period, selectedId, onSelect, onStart, onStop, active, trail, onTrailChange }) {
    const sorted = useMemo(() => playbackOrder(events), [events])
    const [playing, setPlaying] = useState(false)
    const [speed, setSpeed] = useState(1)
    const idx = sorted.findIndex((e) => e.id === selectedId)
    const last = sorted.length - 1

    // Daca se schimba setul de evenimente (filtre, judet, intrebare), redarea se opreste si harta revine la normal
    useEffect(() => {
        setPlaying(false)
        onStop()
    }, [sorted, onStop])

    // Daca redarea e oprita din afara (ex.: comutare pe "Numere pe judete"), se opreste si cronometrul
    useEffect(() => {
        if (!active) setPlaying(false)
    }, [active])

    // Pasul urmator: dupa o pauza, selectam evenimentul urmator. Se re-armeaza la fiecare schimbare de selectie.
    useEffect(() => {
        if (!playing) return
        if (idx >= last) {
            setPlaying(false) // am ajuns la capat
            return
        }
        const t = setTimeout(() => onSelect(sorted[idx + 1].id), BASE_DELAY / speed)
        return () => clearTimeout(t)
    }, [playing, idx, last, sorted, speed, onSelect])

    const toggle = () => {
        if (sorted.length === 0) return
        if (playing) {
            setPlaying(false)
            return
        }
        onStart() // aplicatia intra in modul de redare: cronologia se deschide, harta arata doar ce s-a intamplat pana acum
        if (idx < 0 || idx >= last) onSelect(sorted[0].id) // de la inceput (sau reluare dupa final)
        setPlaying(true)
    }

    const go = (i) => {
        onStart()
        onSelect(sorted[Math.min(Math.max(i, 0), last)].id)
    }

    const stop = () => {
        setPlaying(false)
        onSelect(null)
        onStop()
    }

    const current = idx >= 0 ? sorted[idx] : null
    const prev = idx > 0 ? sorted[idx - 1] : null
    const next = idx < last ? sorted[idx + 1] : null // fara selectie (idx = -1), urmatorul = primul eveniment

    // O zi aleasa (slider sau calendar) = evenimentul cel mai apropiat de ea, dintre cele din perioada aleasa.
    // Perioada se schimba doar din bara din dreapta, nu de aici.
    const pickDay = (d) => {
        if (sorted.length === 0) return
        let best = sorted[0]
        for (const e of sorted) {
            if (Math.abs(daysBetween(e.date, d)) < Math.abs(daysBetween(best.date, d))) best = e
        }
        setPlaying(false)
        onStart()
        onSelect(best.id)
    }

    return (
        <TimeNav
            className="event-nav"
            label="Navigare în timp prin evenimente"
            date={current?.date ?? null}
            min={range.min}
            max={range.max}
            eventDays={calendarDays}
            period={period}
            viewDate={sorted[0]?.date}
            onPick={pickDay}
            prev={prev}
            next={next}
            onPrev={() => {
                setPlaying(false)
                go(idx - 1)
            }}
            onNext={() => {
                setPlaying(false)
                go(idx + 1)
            }}
            controls={
                <>
                    <div className="ep-buttons">
                        {/* anterior / urmator: se vad doar cand panoul e restrans (altfel exista butoanele mari de sub) */}
                        <button type="button" className="ep-step" onClick={() => { setPlaying(false); go(idx - 1) }} disabled={!prev} aria-label="Incendiul anterior" title="Incendiul anterior">
                            <IconPrev />
                        </button>
                        <button
                            type="button"
                            className="ep-play"
                            onClick={toggle}
                            disabled={sorted.length === 0}
                            aria-label={playing ? 'Pauză' : 'Redă evenimentele cronologic'}
                        >
                            {playing ? <IconPause /> : <IconPlay />}
                        </button>
                        <button type="button" className="ep-step" onClick={() => { setPlaying(false); go(idx + 1) }} disabled={!next} aria-label="Incendiul următor" title="Incendiul următor">
                            <IconNext />
                        </button>
                        <button type="button" onClick={stop} disabled={!active} aria-label="Oprește redarea și arată toate evenimentele">
                            <IconStop />
                        </button>
                    </div>
                    <span className="ep-label">
                        {current
                            ? `${idx + 1}/${sorted.length} · ${shortDate(current.date)} · ${[current.localitate, current.judet].filter(Boolean).join(', ') || '—'}`
                            : sorted.length === 0
                                ? 'Niciun eveniment pentru selecția curentă'
                                : sorted.length < events.length
                                    ? `${events.length} evenimente, ${sorted.length} cu poziție pe hartă · apasă ▶`
                                    : `${sorted.length} evenimente · apasă ▶ ca să le parcurgi cronologic`}
                    </span>
                    <select value={trail} onChange={(e) => onTrailChange(e.target.value)} title="Ce se vede pe hartă în timpul redării" aria-label="Ce se vede pe hartă">
                        <option value="current">Doar curentul</option>
                        <option value="cumulative">Cumulat</option>
                    </select>
                    <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} aria-label="Viteza redării">
                        {SPEEDS.map((sp) => (
                            <option key={sp} value={sp}>
                                {sp}×
                            </option>
                        ))}
                    </select>
                </>
            }
        />
    )
}
