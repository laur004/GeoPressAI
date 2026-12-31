import { addDays, daysBetween } from './dates'

// Seria zilnica a unui judet intre doua zile (inclusiv), din fisierele anuale incarcate (weatherYears: an -> continut).
// Fiecare element: { date, fwi, tmax_mean, tmin_mean, precip_mean, precip_7d, precip_30d, dry_days, dry_fraction, rh12, wind12 };
// zilele fara date au doar `date` (valorile lipsesc = undefined).
export function windowSeries(weatherYears, county, from, to) {
    const out = []
    const n = daysBetween(from, to)
    for (let i = 0; i <= n; i++) {
        const date = addDays(from, i)
        const year = weatherYears[date.slice(0, 4)]
        const row = year?.days?.[date]?.[county]
        const point = { date }
        if (row) year.fields.forEach((f, k) => (point[f] = row[k]))
        out.push(point)
    }
    return out
}
