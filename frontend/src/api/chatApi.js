import { mockChat, mockAllEvents } from './mockChat'

/*
 * CONTRACT cu backend-ul (FastAPI)
 * --------------------------------
 * POST {API_URL}/chat
 *   body:     { "question": "Ce incendii au fost in iulie 2024?" }
 *   raspuns:  {
 *     "answer": "text generat de LLM, afisat in chat",
 *     "events": [
 *       {
 *         "id": "ev12",                 // unic, stabil
 *         "date": "2024-07-14",         // ISO YYYY-MM-DD
 *         "judet": "Tulcea",            // sau null
 *         "localitate": "Greci",        // sau null
 *         "lat": 45.1, "lng": 28.2,     // sau null daca nu a putut fi geolocalizat
 *         "title": "...",
 *         "snippet": "...",             // fragment din continut (nu exista thumbnail/descriere)
 *         "url": "https://...",         // linkul articolului (sau null: linkul nu se afiseaza)
 *
 *         // --- campuri structurate, folosite pentru statistici ---
 *         // Valoarea null = informatia NU apare in articol (nu inseamna zero / "nu exista").
 *         "cause": "Foc deschis / arderi",   // categorie normalizata, sau null
 *         "area_mp": 3.5,                    // suprafata arsa in metri patrati (numar), sau null
 *         "damage": ["Vegetație / stuf", "Anexe / construcții"],  // lista de categorii, sau null
 *         "casualties": false,               // true daca sunt victime sau raniti
 *         "weather": { "tmax": 31.2, "tmean": 24.4, "humidity": 58.0, "wind": 14.1 }  // sau null
 *       }
 *     ],
 *     "focus": "stats"                // optional: "stats" sau "timeline" = ce tab sa se deschida
 *   }
 * Categoriile pentru cause / damage trebuie sa fie un set FIX de valori (nu text liber),
 * altfel statisticile nu se pot grupa. Lista folosita acum in mock e in
 * scripts/build_events.py (CAUSE_RULES / DAMAGE_RULES).
 * Valoarea "Neprecizată (...)" la cause e afisata in gri in grafic.
 * "events" poate fi o lista goala. Coordonatele, titlurile si linkurile vin din date,
 * nu din textul generat de LLM.
 *
 * GET {API_URL}/events
 *   raspuns:  { "events": [ ...aceleasi obiecte ca mai sus... ] }
 *   Toate evenimentele (2019-2026), incarcate la pornire. Harta afiseaza din ele numarul de
 *   evenimente pe judet, iar click pe un judet le filtreaza (pe client) doar pe cele din judet.
 *   Aplicatia acopera doar anii 2019-2026 (vezi src/config.js). Daca sunt mii de evenimente,
 *   se poate adauga ulterior un endpoint de sinteza pe judet.
 *
 * Mock activ implicit. Pentru backend-ul real, intr-un fisier .env.local:
 *   REACT_APP_USE_MOCK=false
 *   REACT_APP_API_URL=http://localhost:8000
 */
const USE_MOCK = process.env.REACT_APP_USE_MOCK !== 'false'
const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000'

export async function getAllEvents() {
    if (USE_MOCK) return mockAllEvents()

    const res = await fetch(`${API_URL}/events`)
    if (!res.ok) throw new Error(`Serverul a raspuns cu ${res.status}`)
    const data = await res.json()
    return data.events ?? []
}

export async function askChat(question) {
    if (USE_MOCK) return mockChat(question)

    const res = await fetch(`${API_URL}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question }),
    })
    if (!res.ok) throw new Error(`Serverul a raspuns cu ${res.status}`)
    const data = await res.json()
    return { answer: data.answer ?? '', events: data.events ?? [], focus: data.focus }
}
