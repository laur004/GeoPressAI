// Date ca text ISO (YYYY-MM-DD); calculele merg in UTC ca sa nu intervina ora de vara.
const DAY_MS = 86400000

const toMs = (iso) => Date.parse(iso + 'T00:00:00Z')

export const addDays = (iso, n) => new Date(toMs(iso) + n * DAY_MS).toISOString().slice(0, 10)

export const daysBetween = (a, b) => Math.round((toMs(b) - toMs(a)) / DAY_MS)

export const formatDate = (iso) =>
    new Date(toMs(iso)).toLocaleDateString('ro-RO', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })

// Texte pentru distanta pana la o zi: "peste 9 zile", "acum 12 zile"
export const shortDate = formatDate
export const inDays = (n) => (n === 0 ? 'în aceeași zi' : n === 1 ? 'a doua zi' : `peste ${n} zile`)
export const daysAgo = (n) => (n === 0 ? 'în aceeași zi' : n === 1 ? 'ziua precedentă' : `acum ${n} zile`)
