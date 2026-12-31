import { useState } from 'react'
import { addDays, daysAgo, daysBetween, formatDate, inDays, shortDate } from '../utils/dates'
import { DayCalendar } from './DayCalendar'
import { IconBack, IconCalendar, IconChevron, IconForward } from './Icons'

/*
 * Navigarea in timp, aceeasi in toate modurile hartii (numere pe judete, evenimente separat, vreme pe zi):
 *   [controale specifice modului]            <- `controls`
 *   [Incendiul anterior] [Urmatorul incendiu]
 *   slider pe zile (min .. max)
 *   ziua aleasa + informatii                 <- `info`
 *   calendar cu zilele lunii (se deschide / se inchide)
 * Sliderul, calendarul si butoanele sunt legate intre ele prin `date`: oricare dintre ele o schimba (`onPick`),
 * iar celelalte o urmaresc.
 *
 *  (calendarul se deschide cu butonul "Calendar", iar alegerea se pastreaza)
 *  date        ziua aleasa (YYYY-MM-DD) sau null daca nu e nimic ales (ex. niciun eveniment selectat)
 *  min, max    limitele sliderului si ale calendarului
 *  eventDays   { 'YYYY-MM-DD': nr. evenimente } pentru colorarea zilelor din calendar
 *  period      filtrul de perioada { from, to, months }: zilele din afara lui apar mai palide in calendar
 *  prev, next  { date } al evenimentului anterior / urmator sau null; onPrev / onNext le deschid
 *  viewDate    luna pe care se deschide calendarul cand nu e nicio zi aleasa (implicit `max`)
 *  onPick(d)   s-a ales o zi (slider sau calendar)
 */
export function TimeNav({
    date,
    min,
    max,
    eventDays,
    onPick,
    prev,
    next,
    onPrev,
    onNext,
    controls,
    info,
    hint,
    period,
    viewDate,
    className = '',
    label,
}) {
    // Calendarul e inchis implicit; alegerea se pastreaza intre moduri (fiecare mod isi monteaza propriul panou)
    const [open, setOpen] = useState(() => {
        try {
            return localStorage.getItem('timeNavCalendar') === '1'
        } catch {
            return false
        }
    })
    const toggleCalendar = () =>
        setOpen((o) => {
            try {
                localStorage.setItem('timeNavCalendar', o ? '0' : '1')
            } catch {
                /* fara localStorage: alegerea ramane doar pe sesiune */
            }
            return !o
        })
    // Compact implicit: doar randul cu controale, ca panoul sa nu acopere harta. Se extinde cu sageata.
    const [collapsed, setCollapsed] = useState(() => {
        try {
            return localStorage.getItem('timeNavCollapsed') !== '0'
        } catch {
            return true
        }
    })
    const toggleCollapsed = () =>
        setCollapsed((c) => {
            try {
                localStorage.setItem('timeNavCollapsed', c ? '0' : '1')
            } catch {
                /* fara localStorage: alegerea ramane doar pe sesiune */
            }
            return !c
        })
    const total = Math.max(daysBetween(min, max), 1)
    const idx = date ? Math.min(Math.max(daysBetween(min, date), 0), total) : 0

    // Doua casete alaturate in panoul de jos al hartii: navigarea si (cand e deschis) calendarul
    return (
        <>
        <div className={`time-nav ${className}${collapsed ? ' collapsed' : ''}`} role="group" aria-label={label}>
            <div className="tn-row tn-controls">
                {controls}
                <button
                    type="button"
                    className="tn-collapse"
                    aria-expanded={!collapsed}
                    aria-label={collapsed ? 'Arată toate controalele' : 'Restrânge panoul'}
                    title={collapsed ? 'Mai multe controale' : 'Restrânge'}
                    onClick={toggleCollapsed}
                >
                    <IconChevron open={collapsed} />
                </button>
            </div>

            {!collapsed && (
            <>
            <div className="tn-jump">
                <button type="button" className="tn-jump-btn" disabled={!prev} onClick={onPrev}>
                    <IconBack />
                    <span>
                        Incendiul anterior
                        <small>
                            {prev ? `${shortDate(prev.date)}${date ? ` · ${daysAgo(daysBetween(prev.date, date))}` : ''}` : 'niciunul înainte'}
                        </small>
                    </span>
                </button>
                <button type="button" className="tn-jump-btn next" disabled={!next} onClick={onNext}>
                    <span>
                        Următorul incendiu
                        <small>
                            {next ? `${shortDate(next.date)}${date ? ` · ${inDays(daysBetween(date, next.date))}` : ''}` : 'niciunul după'}
                        </small>
                    </span>
                    <IconForward />
                </button>
            </div>

            <input
                type="range"
                min={0}
                max={total}
                value={idx}
                onChange={(e) => onPick(addDays(min, Number(e.target.value)))}
                aria-label="Ziua, pe toată perioada"
                className={`tn-slider${date ? '' : ' idle'}`}
            />

            <div className="tn-row tn-info">
                {/* data aleasa e si butonul care deschide calendarul */}
                <button
                    type="button"
                    className="tn-date"
                    aria-expanded={open}
                    aria-label={`${date ? formatDate(date) : 'Nicio zi aleasă'}. ${open ? 'Ascunde' : 'Arată'} calendarul`}
                    title={open ? 'Ascunde calendarul' : 'Arată calendarul'}
                    onClick={toggleCalendar}
                >
                    <IconCalendar />
                    <strong>{date ? formatDate(date) : 'Nicio zi aleasă'}</strong>
                    {/* sageata arata incotro se deschide calendarul (in lateral); vezi .tn-arrow */}
                    <span className="tn-arrow" aria-hidden="true">
                        <IconChevron />
                    </span>
                </button>
                {info}
            </div>

            {hint && <p className="tn-hint">{hint}</p>}
            </>
            )}
        </div>

        {open && !collapsed && (
            <div className="time-cal">
                <DayCalendar date={date} viewDate={viewDate ?? max} min={min} max={max} eventDays={eventDays} onPick={onPick} period={period} />
            </div>
        )}
        </>
    )
}
