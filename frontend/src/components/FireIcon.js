import L from 'leaflet'

export const fireIcon = L.divIcon({
    html: `<div class="pin"><img src="/flame-icon.svg" alt="" style="width:14px;height:18px;flex:none;" /></div>`,    className: 'fire-icon',
    iconSize: [36, 36],
    iconAnchor: [18, 36],
    popupAnchor: [0, -36]
})

// Pin-ul evenimentului selectat (mai mare si rosu, vezi .fire-icon.selected in App.css)
export const fireIconSelected = L.divIcon({
    html: `<div class="pin"><img src="/flame-icon.svg" alt="" style="width:14px;height:18px;flex:none;" /></div>`,
    className: 'fire-icon selected',
    iconSize: [36, 36],
    iconAnchor: [18, 36],
    popupAnchor: [0, -36]
})