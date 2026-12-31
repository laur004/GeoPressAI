import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import L from 'leaflet'
import { Marker, Popup, TileLayer, MapContainer, GeoJSON, ImageOverlay, useMap } from 'react-leaflet'
import MarkerClusterGroup from 'react-leaflet-cluster'
import 'react-leaflet-cluster/dist/assets/MarkerCluster.css'
import 'react-leaflet-cluster/dist/assets/MarkerCluster.Default.css'
import { fireIcon, fireIconSelected } from './FireIcon'
import { colorFor, fwiClassOf } from '../utils/weatherMetrics'

// Fundalul care acopera tot ce nu e Romania
const BG_COLOR = 'var(--map-bg)' // culoarea reala vine din tema (vezi .leaflet-mask-pane in App.css)
const WORLD = [[-90, -180], [-90, 180], [90, 180], [90, -180]]
const MASK_STYLE = { stroke: false, fillColor: BG_COLOR, fillOpacity: 1, interactive: false }

// Judetele: nuanta de portocaliu e mai intensa cu cat au mai multe evenimente
const BASE_STYLE = { color: '#7a8493', weight: 1.2, fillColor: '#ffffff', fillOpacity: 0.03 }
const HOT_COLOR = '#e4572e'
const HOVER_STYLE = { weight: 2.5 }
const SELECTED_STYLE = { weight: 3, color: '#c93f18' }

// Harta incepe pe Romania si nu poate fi mutata prea departe de ea
const ROMANIA_BOUNDS = [[43.5, 20.1], [48.4, 29.9]]
const PAN_LIMITS = [[43.0, 19.5], [49.0, 30.5]]

// Limitele grilei ANM de 1 km, la care se intinde imaginea cu precipitatiile (public/precip/<zi>.png)
const PRECIP_BOUNDS = [[43.53, 20.13], [48.36, 29.85]]

// ---------- pozitia etichetei cu numarul, pentru fiecare judet ----------
function ringCentroid(ring) {
    let a = 0, cx = 0, cy = 0
    for (let i = 0; i < ring.length; i++) {
        const [x0, y0] = ring[i]
        const [x1, y1] = ring[(i + 1) % ring.length]
        const f = x0 * y1 - x1 * y0
        a += f
        cx += (x0 + x1) * f
        cy += (y0 + y1) * f
    }
    a /= 2
    return { area: Math.abs(a), c: [cx / (6 * a), cy / (6 * a)] }
}

// Centroidul poligonului. Judetele cu gol (Ilfov inconjoara Bucurestiul) au centroidul in gol,
// deci eticheta lor se pune deasupra golului, in zona care apartine judetului.
function labelPoint(feature) {
    const g = feature.geometry
    const polys = g.type === 'Polygon' ? [g.coordinates] : g.coordinates
    const poly = polys.reduce((best, p) => (ringCentroid(p[0]).area > ringCentroid(best[0]).area ? p : best))
    let [x, y] = ringCentroid(poly[0]).c
    if (poly.length > 1) {
        const holeTop = Math.max(...poly[1].map((p) => p[1]))
        const outerTop = Math.max(...poly[0].map((p) => p[1]))
        y = holeTop + (outerTop - holeTop) / 2
    }
    return [y, x] // [lat, lng]
}

// Masca are propriul renderer cu marja mare (padding: 1 = un ecran in plus pe fiecare parte).
// Cu marja implicita (10%), cand tragi de harta sau dai zoom out se vedea harta de dedesubt
// pana se redesena masca. Sta intr-un pane propriu, sub judete.
function MaskLayer({ positions }) {
    const map = useMap()
    useEffect(() => {
        if (!map.getPane('mask')) map.createPane('mask').style.zIndex = 350
        const renderer = L.svg({ padding: 1, pane: 'mask' })
        const layer = L.polygon(positions, { ...MASK_STYLE, renderer, noClip: true }).addTo(map)
        return () => {
            layer.remove()
            renderer.remove()
        }
    }, [map, positions])
    return null
}

// Stilul unui judet: fie nuanta dupa numarul de evenimente, fie culoarea metricii meteo alese.
// Primeste starea curenta ca argument, ca sa poata fi apelat si din handlere create mai demult.
function countyStyle(name, { counts, maxCount, selectedCounty, weather }) {
    let style
    if (weather?.grid) {
        style = BASE_STYLE // judetele raman doar contur: dedesubt se vede imaginea cu ploaia
    } else if (weather) {
        const color = colorFor(weather.metric, weather.values?.[name]?.[weather.metric.field])
        style = color ? { ...BASE_STYLE, fillColor: color, fillOpacity: 0.62 } : BASE_STYLE
    } else {
        const n = counts[name] ?? 0
        style = {
            ...BASE_STYLE,
            fillColor: n ? HOT_COLOR : BASE_STYLE.fillColor,
            fillOpacity: n ? 0.06 + 0.4 * (n / maxCount) : BASE_STYLE.fillOpacity,
        }
    }
    return name === selectedCounty ? { ...style, ...SELECTED_STYLE } : style
}

// Textul din tooltip la trecerea mouse-ului peste un judet
function countyTooltip(name, { counts, weather }) {
    if (!weather) {
        const n = counts[name] ?? 0
        return `${name}: ${n} ${n === 1 ? 'eveniment' : 'evenimente'}`
    }
    const r = weather.values?.[name]
    if (!r) return `<strong>${name}</strong><br/>fără date meteo pentru această zi`
    const f = (v, unit, d = 0) => (v == null ? '—' : `${Number(v).toFixed(d)}${unit}`)
    const fwi = r.fwi == null ? 'indisponibil (date lipsă)' : `${Number(r.fwi).toFixed(0)} · ${fwiClassOf(r.fwi).label}`
    return [
        `<strong>${name}</strong>`,
        `FWI: ${fwi}`,
        `Temperatură: ${f(r.tmin_mean, '°', 0)} … ${f(r.tmax_mean, '°', 0)}`,
        `Precipitații: azi ${f(r.precip_mean, ' mm', 1)} · 7 zile ${f(r.precip_7d, ' mm')} · 30 zile ${f(r.precip_30d, ' mm')}`,
        `Zile fără ploaie la rând: ${f(r.dry_days, '')}`,
        r.dry_fraction == null ? null : `Fără ploaie azi pe ${Math.round(r.dry_fraction * 100)}% din județ`,
        `Umiditate ${f(r.rh12, '%')} · vânt ${f(r.wind12, ' km/h')} (la prânz)`,
    ]
        .filter(Boolean)
        .join('<br/>')
}

// Precipitatiile zilei pe grila de 1 km, ca imagine peste harta: deasupra tile-urilor si a mastii, sub judete.
// `date` schimba imaginea (setUrl), fara sa recreeze stratul.
function PrecipLayer({ date }) {
    const map = useMap()
    if (!map.getPane('precip')) map.createPane('precip').style.zIndex = 380
    return <ImageOverlay url={`/precip/${date}.png`} bounds={PRECIP_BOUNDS} pane="precip" opacity={0.9} />
}

// Eticheta din centrul fiecarui judet: `texts` = { nume judet: text } (numarul de evenimente sau valoarea
// metricii meteo). Judetele fara text nu au eticheta. Nu prinde clickuri (click-ul ajunge la judet).
function CountyLabels({ features, texts }) {
    const labels = useMemo(
        () =>
            features
                .filter((f) => texts[f.properties.name] != null)
                .map((f) => ({
                    name: f.properties.name,
                    position: labelPoint(f),
                    icon: L.divIcon({
                        html: `<span class="county-count">${texts[f.properties.name]}</span>`,
                        className: 'county-label',
                        iconSize: [34, 22],
                        iconAnchor: [17, 11],
                    }),
                })),
        [features, texts]
    )
    return labels.map((l) => (
        <Marker key={l.name} position={l.position} icon={l.icon} interactive={false} zIndexOffset={-1000} />
    ))
}

// Cand se alege un judet, harta se incadreaza pe el; cand alegerea dispare, revine pe toata tara.
// Pus INAINTE de EventMarkers, ca incadrarea pe rezultate (care ruleaza dupa) sa aiba prioritate.
function CountyView({ judete, selectedCounty }) {
    const map = useMap()
    const prev = useRef(null)
    useEffect(() => {
        if (!judete || prev.current === selectedCounty) return
        prev.current = selectedCounty
        if (!selectedCounty) {
            map.flyToBounds(ROMANIA_BOUNDS, { duration: 0.6 })
            return
        }
        const f = judete.features.find((x) => x.properties.name === selectedCounty)
        if (f) map.flyToBounds(L.geoJSON(f).getBounds(), { padding: [40, 40], maxZoom: 10, duration: 0.8 })
    }, [map, judete, selectedCounty])
    return null
}

// Cercul unui grup de pin-uri apropiate: marimea creste cu numarul de evenimente din grup.
function clusterIcon(cluster) {
    const n = cluster.getChildCount()
    const size = n < 10 ? 'sm' : n < 50 ? 'md' : 'lg'
    const px = { sm: 34, md: 42, lg: 52 }[size]
    return L.divIcon({
        html: `<span>${n}</span>`,
        className: `event-cluster ${size}`,
        iconSize: [px, px],
    })
}

// Pin-urile evenimentelor, grupate cand sunt apropiate (click pe grup = zoom pe el).
// Harta se incadreaza pe pin-uri DOAR cand vin rezultate noi din chat (`fitSignal` se schimba);
// comutarea modului de afisare, filtrele sau alegerea unui judet nu muta harta.
function EventMarkers({ events, onSelect, fitSignal }) {
    const map = useMap()
    const located = useMemo(() => events.filter((e) => e.lat != null && e.lng != null), [events])
    // Efectul de mai jos se declanseaza doar de `fitSignal`, dar citeste pin-urile curente
    const locatedRef = useRef(located)
    locatedRef.current = located

    useEffect(() => {
        const pins = locatedRef.current
        if (!fitSignal || pins.length === 0) return
        map.fitBounds(
            pins.map((e) => [e.lat, e.lng]),
            { padding: [60, 60], maxZoom: 9 }
        )
    }, [map, fitSignal])

    return (
        <MarkerClusterGroup showCoverageOnHover={false} maxClusterRadius={45} iconCreateFunction={clusterIcon}>
            {located.map((e) => (
                <Marker
                    key={e.id}
                    position={[e.lat, e.lng]}
                    icon={fireIcon}
                    eventHandlers={{ click: () => onSelect(e.id) }}
                >
                    <Popup>
                        <strong>{e.title}</strong>
                        <br />
                        {[e.localitate, e.judet].filter(Boolean).join(', ')} · {e.date}
                        <br />
                        <small>Poziție aproximativă</small>
                    </Popup>
                </Marker>
            ))}
        </MarkerClusterGroup>
    )
}

// Evenimentul selectat: un pin evidentiat (mai mare, rosu, pulsand), in afara grupului de clustere,
// ca sa fie mereu vizibil si usor de gasit, chiar daca pin-ul lui obisnuit e ascuns intr-un cluster.
// Harta NU face zoom: se muta lin doar daca evenimentul e in afara zonei vizibile.
// Se monteaza cate unul per eveniment (`key`), deci popup-ul se deschide la montare.
function FocusMarker({ event }) {
    const map = useMap()
    const markerRef = useRef(null)
    useEffect(() => {
        const position = L.latLng(event.lat, event.lng)
        if (!map.getBounds().pad(-0.2).contains(position)) map.panTo(position, { duration: 0.8 })
        markerRef.current?.openPopup()
    }, [map, event])
    return (
        <Marker
            ref={markerRef}
            position={[event.lat, event.lng]}
            icon={fireIconSelected}
            zIndexOffset={2000}
        >
            <Popup>
                <strong>{event.title}</strong>
                <br />
                {[event.localitate, event.judet].filter(Boolean).join(', ')} · {event.date}
                <br />
                <small>Poziție aproximativă</small>
            </Popup>
        </Marker>
    )
}

// Perimetrul ars (EFFIS) al evenimentului selectat, desenat peste judete, fara sa prinda clickuri.
// `fitSignal` creste la fiecare apasare pe „Vezi perimetrul pe harta”; abia atunci harta face zoom.
const PERIMETER_STYLE = { color: '#d11f0c', weight: 2.5, fillColor: '#ff5a1f', fillOpacity: 0.3 }

function PerimeterLayer({ geom, fitSignal }) {
    const map = useMap()
    const lastFit = useRef(fitSignal)
    if (!map.getPane('perimeter')) map.createPane('perimeter').style.zIndex = 450
    useEffect(() => {
        if (lastFit.current === fitSignal) return
        lastFit.current = fitSignal
        map.closePopup() // altfel popup-ul pin-ului poate acoperi perimetrul
        map.flyToBounds(L.geoJSON(geom).getBounds(), { padding: [60, 60], maxZoom: 14, duration: 0.8 })
    }, [map, geom, fitSignal])
    return <GeoJSON data={geom} pane="perimeter" style={PERIMETER_STYLE} interactive={false} />
}

export function Map({
    events = [],
    focusEvent = null,
    onSelect = () => {},
    counts = {},
    selectedCounty = null,
    onSelectCounty = () => {},
    showLabels = true,
    fitSignal = 0,
    onCountiesLoaded = () => {}, // primeste lista numelor judetelor, dupa ce s-au incarcat contururile
    perimeter = null, // { id, geom }: perimetrul ars al evenimentului selectat
    perimeterFit = 0,
    weather = null, // { metric, values: {judet: {...}}, grid, date }: coloreaza judetele dupa vreme sau, cu `grid`, arata imaginea cu ploaia
}) {
    const [judete, setJudete] = useState(null)
    const geoRef = useRef(null)

    // "Lumea minus Romania": dreptunghi mare cu gauri taiate dupa judete
    const mask = useMemo(() => {
        if (!judete) return null
        const polys = judete.features.flatMap((f) =>
            f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates
        )
        // Ex.: Ilfov are un gol in forma Bucurestiului. Contururile care coincid cu un gol
        // al altui judet sunt deja acoperite de acela, deci nu le mai taiem a doua oara.
        const key = (ring) => `${ring.length}|${ring[0]}`
        const innerKeys = new Set(polys.flatMap((p) => p.slice(1).map(key)))
        const holes = polys
            .filter((p) => !innerKeys.has(key(p[0])))
            .map((p) => p[0].map(([lng, lat]) => [lat, lng]))
        return [WORLD, ...holes]
    }, [judete])

    // Retinem ultima functie primita, ca incarcarea contururilor sa ruleze o singura data
    const countiesLoaded = useRef(onCountiesLoaded)
    countiesLoaded.current = onCountiesLoaded

    useEffect(() => {
        fetch('/romania_judete.min.geojson')
            .then((r) => r.json())
            .then((data) => {
                setJudete(data)
                countiesLoaded.current(data.features.map((f) => f.properties.name).filter(Boolean))
            })
            .catch(console.error)
    }, [])

    const maxCount = Math.max(...Object.values(counts), 1)
    // Starea curenta, citita de handlerele create odata cu stratul (ele raman cele vechi cat timp stratul nu e recreat)
    const live = useRef(null)
    live.current = { counts, maxCount, selectedCounty, weather }

    // GeoJSON nu isi actualizeaza stilul singur. Pentru numere il recream cand se schimba numerele sau judetul ales.
    // Pentru vreme (se schimba la fiecare zi in redare) NU il recream: ii actualizam doar stilul, mai jos.
    const geoKey = weather
        ? `w|${selectedCounty}`
        : `${selectedCounty}|${Object.entries(counts).map(([k, v]) => k + v).join()}`

    useEffect(() => {
        if (!weather || !geoRef.current) return
        geoRef.current.eachLayer((layer) => layer.setStyle(countyStyle(layer.feature.properties.name, live.current)))
    }, [weather])

    const styleFor = (feature) => countyStyle(feature.properties.name, live.current)

    const onEachFeature = (feature, layer) => {
        const name = feature.properties.name
        // functie in loc de text: tooltip-ul se reconstruieste la fiecare afisare, deci arata mereu ziua curenta
        layer.bindTooltip(() => countyTooltip(name, live.current), { sticky: true })
        layer.on({
            mouseover: () => name !== live.current.selectedCounty && layer.setStyle(HOVER_STYLE),
            mouseout: () => layer.setStyle(styleFor(feature)),
            click: () => onSelectCounty(name === live.current.selectedCounty ? null : name),
        })
    }

    // Textele din centrul judetelor: valoarea metricii meteo sau numarul de evenimente (fara 0 si fara judetul ales)
    const labelTexts = useMemo(() => {
        const out = {}
        if (weather?.grid) {
            // pe imaginea cu precipitatii nu punem etichete
        } else if (weather) {
            const { metric, values } = weather
            for (const [name, row] of Object.entries(values ?? {})) {
                const v = row[metric.field]
                if (v != null) out[name] = Number(v).toFixed(metric.digits)
            }
        } else {
            for (const [name, n] of Object.entries(counts)) {
                if (n > 0 && name !== selectedCounty) out[name] = n
            }
        }
        return out
    }, [weather, counts, selectedCounty])

    return (
        <MapContainer
            style={{ height: '100%', width: '100%', background: BG_COLOR }}
            bounds={ROMANIA_BOUNDS}
            maxBounds={PAN_LIMITS}
            maxBoundsViscosity={1.0}
            minZoom={6}
            scrollWheelZoom={true}
        >
            <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            {mask && <MaskLayer positions={mask} />}
            {judete && (
                <GeoJSON ref={geoRef} key={geoKey} data={judete} style={styleFor} onEachFeature={onEachFeature} />
            )}
            {weather?.grid && weather.date && <PrecipLayer date={weather.date} />}
            {judete && showLabels && <CountyLabels features={judete.features} texts={labelTexts} />}
            <CountyView judete={judete} selectedCounty={selectedCounty} />
            <EventMarkers events={events} onSelect={onSelect} fitSignal={fitSignal} />
            {perimeter && <PerimeterLayer key={perimeter.id} geom={perimeter.geom} fitSignal={perimeterFit} />}
            {focusEvent && focusEvent.lat != null && focusEvent.lng != null && (
                <FocusMarker key={focusEvent.id} event={focusEvent} />
            )}
        </MapContainer>
    )
}
