// Datele meteo zilnice pe judet, din fisierele statice public/weather/<an>.json
// (generate de scripts/weather/export_frontend.py din tabelul ANM + Open-Meteo).
// Cand exista backend, schimba doar aceste doua functii (ex. GET /weather?date=...).
//
// Un fisier anual: { fields: [...], days: { "2024-07-12": { "Tulcea": [valori in ordinea `fields`] } } }

const yearCache = {} // an -> promisiune cu continutul fisierului

export function loadWeatherMeta() {
    return fetch('/weather/meta.json').then((r) => {
        if (!r.ok) throw new Error('Lipsesc datele meteo (rulează scripts/weather/export_frontend.py)')
        return r.json()
    })
}

export function loadWeatherYear(year) {
    if (!yearCache[year]) {
        yearCache[year] = fetch(`/weather/${year}.json`)
            .then((r) => {
                if (!r.ok) throw new Error(`Nu am găsit datele meteo pentru ${year}`)
                return r.json()
            })
            .catch((err) => {
                delete yearCache[year] // la o noua incercare sa se reia cererea
                throw err
            })
    }
    return yearCache[year]
}

// Valorile unei zile: { "Tulcea": { fwi, tmax_mean, ... }, ... } sau null daca ziua lipseste
export function dayValues(yearData, date) {
    const day = yearData?.days?.[date]
    if (!day) return null
    const out = {}
    for (const [county, row] of Object.entries(day)) {
        out[county] = Object.fromEntries(yearData.fields.map((f, i) => [f, row[i]]))
    }
    return out
}
