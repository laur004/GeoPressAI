const countBy = (items, keyFn) => {
    const map = new Map()
    for (const it of items) {
        for (const k of [].concat(keyFn(it))) map.set(k, (map.get(k) ?? 0) + 1)
    }
    return [...map.entries()]
        .map(([label, count]) => ({ label, count }))
        .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'ro'))
}

// Toate categoriile posibile (aceleasi etichete ca in scripts/build_events.py), ca filtrele sa le arate mereu pe toate
export const CAUSE_LABELS = [
    'Foc deschis / arderi',
    'Fumat / țigară',
    'Fulger / vânt',
    'Scânteie / electric / feroviar',
    'Coș de fum / instalație',
    'Accident de vehicul',
    'Incendiere intenționată',
    'Altă cauză',
]
export const DAMAGE_LABELS = [
    'Fond forestier',
    'Culturi / teren agricol',
    'Locuințe',
    'Anexe / construcții',
    'Vehicule / infrastructură',
    'Animale',
    'Victime / răniți',
    'Evacuări',
]

// Completeaza cu 0 categoriile fara evenimente; ordinea: dupa numar, apoi ordinea din lista
export const withAllLabels = (items, labels) => {
    const counts = new Map(items.map((i) => [i.label, i.count]))
    const extra = items.filter((i) => !labels.includes(i.label))
    return [...labels.map((label) => ({ label, count: counts.get(label) ?? 0 })), ...extra].sort(
        (a, b) => b.count - a.count
    )
}

const avg = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null)

/*
 * Statistici pe un set de evenimente (cele din ultimul raspuns al chatului).
 * Campurile lipsa (cause, area_mp, damage, weather = null) nu sunt numarate ca "zero":
 * fiecare statistica spune pe cate evenimente se bazeaza (`known` din `total`).
 */
export function computeStats(events) {
    const total = events.length

    const withCause = events.filter((e) => e.cause)
    const withDamage = events.filter((e) => Array.isArray(e.damage))
    const withArea = events.filter((e) => e.area_mp != null)
    const withWeather = events.filter((e) => e.weather)

    const biggest = withArea.reduce((best, e) => (!best || e.area_mp > best.area_mp ? e : best), null)

    const byMonth = Array(12).fill(0)
    for (const e of events) byMonth[Number(e.date.slice(5, 7)) - 1]++

    return {
        total,
        causes: { known: withCause.length, items: countBy(withCause, (e) => e.cause) },
        damages: { known: withDamage.length, items: countBy(withDamage, (e) => e.damage) },
        area: {
            known: withArea.length,
            sum: withArea.reduce((s, e) => s + e.area_mp, 0),
            biggest,
        },
        casualties: events.filter((e) => e.casualties).length,
        byMonth,
        byYear: countBy(events, (e) => e.date.slice(0, 4)).sort((a, b) => a.label.localeCompare(b.label)),
        byJudet: countBy(
            events.filter((e) => e.judet),
            (e) => e.judet
        ),
        weather: {
            known: withWeather.length,
            tmax: avg(withWeather.map((e) => e.weather.tmax).filter((v) => v != null)),
            tmean: avg(withWeather.map((e) => e.weather.tmean).filter((v) => v != null)),
            humidity: avg(withWeather.map((e) => e.weather.humidity).filter((v) => v != null)),
            wind: avg(withWeather.map((e) => e.weather.wind).filter((v) => v != null)),
        },
    }
}

// Suprafata se pastreaza in metri patrati; la afisare trecem in hectare de la 1 ha in sus.
export const formatArea = (mp) => {
    if (mp == null) return '–'
    if (mp < 10000) return `${Math.round(mp).toLocaleString('ro-RO')} m²`
    const ha = mp / 10000
    const digits = ha >= 100 ? 0 : 1
    return `${ha.toLocaleString('ro-RO', { maximumFractionDigits: digits })} ha`
}
