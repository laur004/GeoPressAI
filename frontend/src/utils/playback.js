// Evenimentele care se pot reda: doar cele cu coordonate (cele fara nu pot fi aratate pe harta),
// in ordine cronologica.
export function playbackOrder(events) {
    return events
        .filter((e) => e.lat != null && e.lng != null)
        .sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id))
}

// Ce se vede pe harta in timpul redarii, in functie de evenimentul curent:
// - 'current': doar evenimentul curent
// - 'cumulative': evenimentele de la inceput pana la cel curent (cele viitoare nu apar inca)
export function playbackVisible(order, selectedId, mode) {
    const idx = order.findIndex((e) => e.id === selectedId)
    if (idx < 0) return []
    return mode === 'cumulative' ? order.slice(0, idx + 1) : [order[idx]]
}
