// Datele satelitare, generate de scripts/match_satellite.py si scripts/sentinel2_before_after.py.
// Se incarca o singura data; daca lipsesc, aplicatia merge mai departe fara sectiunea de satelit.
export const loadSatellite = () =>
    fetch('/satelit/index.json').then((r) => {
        if (!r.ok) throw new Error(`satelit/index.json: ${r.status}`)
        return r.json()
    })

export const satelliteImage = (id, name) => `/satelit/${id}/${name}.webp`

// Id-ul perimetrului unui eveniment: cel oficial (EFFIS) sau, in lipsa lui, arsura gasita in Sentinel-2 langa un focar FIRMS
const perimeterId = (found) => found.effis?.id ?? found.zona ?? null

// Ce se stie despre un eveniment: { checked, firms, effis, zona, perimeterId, perimeter }.
// checked = false: evenimentul nu a putut fi cautat (fara coordonate sau fara ziua exacta).
export function satelliteFor(index, eventId) {
    if (!index || !eventId) return null
    const found = index.evenimente[eventId]
    if (!found) return { checked: false }
    const id = perimeterId(found)
    return { checked: true, ...found, perimeterId: id, perimeter: id ? index.perimetre[id] : null }
}

// Ce tipuri de date satelitare are un eveniment. O lista goala = nu s-a gasit nimic.
export function satelliteKinds(index, eventId) {
    const found = index?.evenimente[eventId]
    if (!found) return []
    const kinds = []
    if (index.perimetre[perimeterId(found)]?.imagini?.dupa) kinds.push('images')
    if (found.effis) kinds.push('effis')
    if (found.firms) kinds.push('firms')
    return kinds
}

export const SATELLITE_FILTERS = [
    { key: 'any', label: 'Orice corespondent din satelit' },
    { key: 'images', label: 'Imagini înainte/după (Copernicus)' },
    { key: 'effis', label: 'Perimetru ars (EFFIS)' },
    { key: 'firms', label: 'Focar detectat (NASA FIRMS)' },
]

export const matchSatellite = (index, eventId, filter) => {
    if (!filter) return true
    const kinds = satelliteKinds(index, eventId)
    return filter === 'any' ? kinds.length > 0 : kinds.includes(filter)
}
