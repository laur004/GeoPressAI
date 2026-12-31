import { YEAR_MAX, YEAR_MIN } from '../config'

const YEARS = Array.from({ length: YEAR_MAX - YEAR_MIN + 1 }, (_, i) => YEAR_MIN + i)
const MONTHS_LONG = [
    'ianuarie', 'februarie', 'martie', 'aprilie', 'mai', 'iunie',
    'iulie', 'august', 'septembrie', 'octombrie', 'noiembrie', 'decembrie',
]

/*
 * Filtrul de perioada, in bara de selectie din dreapta, langa celelalte filtre active:
 * un interval de ani ("De la ... pana la ...") si, optional, o luna (din toti anii alesi).
 * `from`, `to`: anii; `months`: lunile alese (1-12); gol = toate lunile.
 */
export function PeriodFilter({ from, to, months, onChange }) {
    const full = from === YEAR_MIN && to === YEAR_MAX && months.length === 0
    const month = months.length === 1 ? months[0] : months.length > 1 ? 'multi' : ''

    return (
        <div className="period-filter" role="group" aria-label="Perioada">
            <label>
                <span className="visually-hidden">De la anul</span>
                <select value={from} onChange={(e) => onChange({ from: Number(e.target.value), to, months })}>
                    {YEARS.filter((y) => y <= to).map((y) => (
                        <option key={y} value={y}>
                            {y}
                        </option>
                    ))}
                </select>
            </label>
            <span aria-hidden="true">–</span>
            <label>
                <span className="visually-hidden">Până la anul</span>
                <select value={to} onChange={(e) => onChange({ from, to: Number(e.target.value), months })}>
                    {YEARS.filter((y) => y >= from).map((y) => (
                        <option key={y} value={y}>
                            {y}
                        </option>
                    ))}
                </select>
            </label>
            <label>
                <span className="visually-hidden">Luna</span>
                <select value={month} onChange={(e) => onChange({ from, to, months: e.target.value ? [Number(e.target.value)] : [] })}>
                    <option value="">Toate lunile</option>
                    {month === 'multi' && <option value="multi">{months.length} luni</option>}
                    {MONTHS_LONG.map((name, i) => (
                        <option key={name} value={i + 1}>
                            {name}
                        </option>
                    ))}
                </select>
            </label>
            <button type="button" disabled={full} onClick={() => onChange({ from: YEAR_MIN, to: YEAR_MAX, months: [] })}>
                Resetează
            </button>
        </div>
    )
}
