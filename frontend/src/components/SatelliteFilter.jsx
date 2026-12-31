import { SATELLITE_FILTERS } from '../api/satelliteApi'

// Filtrul „Satelit” din bara de sus. `counts` = cate evenimente din selectia curenta ar ramane la fiecare optiune.
export function SatelliteFilter({ value, counts, onChange }) {
    return (
        <select
            className={`sat-filter${value ? ' on' : ''}`}
            aria-label="Filtru după date din satelit"
            value={value ?? ''}
            onChange={(e) => onChange(e.target.value || null)}
        >
            <option value="">Satelit: toate evenimentele</option>
            {SATELLITE_FILTERS.map((f) => (
                <option key={f.key} value={f.key}>
                    {f.label} ({counts[f.key]})
                </option>
            ))}
        </select>
    )
}
