import realEvents from '../data/events.json'
import { computeStats, formatArea } from '../utils/stats'
import { YEAR_MIN, YEAR_MAX } from '../config'

// realEvents: articolele reale, procesate de colegi (<judet>_final.csv), aduse la schema
// aplicatiei de scripts/build_events.py. Pastram doar anii acoperiti de aplicatie (YEAR_MIN - YEAR_MAX).
const allEvents = realEvents
    .filter((e) => Number(e.date.slice(0, 4)) >= YEAR_MIN && Number(e.date.slice(0, 4)) <= YEAR_MAX)
    .sort((a, b) => a.date.localeCompare(b.date))

// Mock pentru GET /events: toate evenimentele, afisate implicit pe harta (numar pe judet).
export async function mockAllEvents() {
    await new Promise((r) => setTimeout(r, 300))
    return allEvents
}

const MONTHS = [
    'ianuarie', 'februarie', 'martie', 'aprilie', 'mai', 'iunie',
    'iulie', 'august', 'septembrie', 'octombrie', 'noiembrie', 'decembrie',
]

const normalize = (s) =>
    s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')

const pad = (n) => String(n).padStart(2, '0')

// Simuleaza ce va face backend-ul: extrage luna, anul si judetul din intrebare si filtreaza.
function parseQuestion(question) {
    const q = normalize(question)
    const monthIdx = MONTHS.findIndex((m) => q.includes(m))
    const year = q.match(/\b(20\d{2})\b/)?.[1] ?? null
    const judete = [...new Set(allEvents.map((e) => e.judet).filter(Boolean))]
    // cuvant intreg, ca "Olt" sa nu se potriveasca in "voltaj"
    const judet = judete.find((j) => new RegExp(`\\b${normalize(j)}\\b`).test(q)) ?? null
    const wantsStats = /statistic|frecvent|cauz|pagub|suprafat|cate incendii|cat de|total|media/.test(q)
    return { month: monthIdx >= 0 ? pad(monthIdx + 1) : null, year, judet, wantsStats }
}

function describe({ month, year, judet }) {
    const parts = []
    if (month) parts.push(`luna ${MONTHS[Number(month) - 1]}`)
    if (year) parts.push(`anul ${year}`)
    if (judet) parts.push(`județul ${judet}`)
    return parts.join(', ')
}

function statsAnswer(events, scope) {
    const s = computeStats(events)
    const lines = [`Pe ${scope} am găsit ${s.total} incendii.`]
    const topCause = s.causes.items.find((c) => !c.label.startsWith('Neprecizat'))
    if (topCause) {
        lines.push(`Cea mai frecventă cauză menționată: ${topCause.label} (${topCause.count} din ${s.causes.known} articole cu cauză).`)
    }
    if (s.damages.items[0]) {
        lines.push(`Cea mai des întâlnită pagubă: ${s.damages.items[0].label.toLowerCase()}.`)
    }
    if (s.area.known) lines.push(`Suprafață arsă (din ${s.area.known} articole cu date): ${formatArea(s.area.sum)}.`)
    if (s.casualties) lines.push(`${s.casualties} incendii au avut victime sau răniți.`)
    lines.push('Detaliile sunt în tab-ul Statistici.')
    return lines.join(' ')
}

export async function mockChat(question) {
    await new Promise((r) => setTimeout(r, 700)) // latenta simulata

    const filters = parseQuestion(question)
    const { month, year, judet, wantsStats } = filters
    const hasFilter = month || year || judet

    if (year && (Number(year) < YEAR_MIN || Number(year) > YEAR_MAX)) {
        return {
            answer: `Am date doar pentru anii ${YEAR_MIN}–${YEAR_MAX}, deci nu pot răspunde pentru ${year}.`,
            events: [],
        }
    }

    // Intrebare statistica fara filtre = toate incendiile; fara filtre si nestatistica = ultimele 5
    const events = hasFilter
        ? allEvents.filter(
              (e) =>
                  (!year || e.date.startsWith(year)) &&
                  (!month || e.date.slice(5, 7) === month) &&
                  (!judet || e.judet === judet)
          )
        : wantsStats
          ? allEvents
          : allEvents.slice(-5)

    if (events.length === 0) {
        return {
            answer: `Nu am găsit incendii pentru ${describe(filters)} în articolele disponibile.`,
            events: [],
        }
    }

    if (wantsStats) {
        const scope = hasFilter ? describe(filters) : 'toate articolele disponibile'
        return { answer: statsAnswer(events, scope), events, focus: 'stats' }
    }

    const intro = hasFilter
        ? `Am găsit ${events.length} ${events.length === 1 ? 'incendiu' : 'incendii'} pentru ${describe(filters)}.`
        : 'Nu am recunoscut o perioadă sau un județ în întrebare, așa că ți-l arăt pe cele mai recente 5 incendii.'
    const unlocated = events.filter((e) => e.lat == null).length
    const note = unlocated ? ` ${unlocated} nu au putut fi plasate pe hartă.` : ''

    return { answer: intro + note, events, focus: 'timeline' }
}
