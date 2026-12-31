import { useState } from 'react'
import { satelliteImage } from '../api/satelliteApi'
import { formatArea } from '../utils/stats'
import { formatDate } from '../utils/dates'

// Sub acest prag (puncte procentuale) interiorul perimetrului nu arata mai ars decat imprejurimile
const MIN_CONTRAST = 20

const km = (v) => `${Number(v).toLocaleString('ro-RO', { maximumFractionDigits: 1 })} km`

/*
 * Cele doua imagini stau una peste alta; cea de „dupa” e decupata la pozitia manerului.
 * Manerul e un <input type="range"> transparent peste imagine: merge cu mouse-ul, degetul si tastatura.
 */
function Slider({ id, perimeter }) {
    const [pos, setPos] = useState(50)
    const [severity, setSeverity] = useState(false)
    const [outline, setOutline] = useState(true)
    const [failed, setFailed] = useState(false)
    const { inainte, dupa, ars_interior, ars_exterior } = perimeter.imagini
    const unclear = ars_interior - ars_exterior < MIN_CONTRAST

    if (failed) return <p className="ed-muted">Imaginile nu au putut fi încărcate.</p>
    const image = (name, alt, style) => (
        <img src={satelliteImage(id, name)} alt={alt} style={style} draggable="false" onError={() => setFailed(true)} />
    )
    return (
        <>
            <div className="sat-frame">
                {image('inainte', `Zona înainte de incendiu, ${formatDate(inainte)}`)}
                {image(
                    severity ? 'dnbr' : 'dupa',
                    severity ? 'Severitatea arsurii: roșu înseamnă ars' : `Zona după incendiu, ${formatDate(dupa)}`,
                    { clipPath: `inset(0 0 0 ${pos}%)` }
                )}
                {outline && (
                    <svg viewBox="0 0 1000 1000" aria-hidden="true">
                        <path d={perimeter.contur} />
                    </svg>
                )}
                <span className="sat-label left">Înainte</span>
                <span className="sat-label right">{severity ? 'Severitate' : 'După'}</span>
                <div className="sat-line" style={{ left: `${pos}%` }} aria-hidden="true"><i>↔</i></div>
                <input
                    type="range"
                    min="0"
                    max="100"
                    value={pos}
                    onChange={(e) => setPos(Number(e.target.value))}
                    aria-label="Compară înainte și după"
                    aria-valuetext={`${pos}% înainte, ${100 - pos}% după`}
                />
            </div>
            <div className="sat-dates">
                <time dateTime={inainte}>{formatDate(inainte)}</time>
                <time dateTime={dupa}>{formatDate(dupa)}</time>
            </div>
            <div className="sat-tools">
                <span className="mode-toggle" role="group" aria-label="Imaginea de după">
                    <button type="button" aria-pressed={!severity} onClick={() => setSeverity(false)}>Color</button>
                    <button type="button" aria-pressed={severity} onClick={() => setSeverity(true)}>Severitate</button>
                </span>
                <label>
                    <input type="checkbox" checked={outline} onChange={(e) => setOutline(e.target.checked)} /> Contur
                </label>
            </div>
            {unclear && (
                <p className="ed-muted">
                    Arsura nu se distinge clar în aceste imagini (nori, zăpadă, vegetație în schimbare sau zonă arsă deja la prima imagine).
                </p>
            )}
            {severity && <p className="ed-muted">Roșu = scădere a vegetației (dNBR), mai închis = mai sever. Gri = nori sau zăpadă.</p>}
        </>
    )
}

// Sectiunea „Vazut din satelit” din detaliile evenimentului. `sat` vine din satelliteFor().
export function SatelliteCompare({ sat, pressArea, onShowMap }) {
    if (!sat) return null
    const { effis, firms, perimeter, perimeterId, data_aprox } = sat
    const status = effis ? (effis.sigur ? 'Confirmat · EFFIS' : 'Potrivire probabilă · EFFIS') : perimeter ? 'Arsură probabilă · Sentinel-2' : firms ? 'Focar detectat · FIRMS' : null
    const detections = firms && `${firms.n} ${firms.n === 1 ? 'detecție termică' : 'detecții termice'} (FIRMS) la ${km(firms.km)} de localitate.`

    return (
        <>
            <h4 className="sat-title">
                Văzut din satelit
                {status && <span className={`sat-badge${effis?.sigur ? ' ok' : ''}`}>{status}</span>}
            </h4>
            {perimeter && (
                <>
                    {perimeter.imagini?.dupa && <Slider key={perimeterId} id={perimeterId} perimeter={perimeter} />}
                    {perimeter.imagini?.fara_imagini && (
                        <p className="ed-muted">Nu există imagini senine suficient de aproape de data incendiului.</p>
                    )}
                    <div className="sat-areas">
                        <div><b>{pressArea != null ? formatArea(pressArea) : '–'}</b><span>în presă</span></div>
                        <div><b>{formatArea(perimeter.ha * 1e4)}</b><span>din satelit</span></div>
                    </div>
                    <p className="ed-muted">
                        {effis
                            ? `Perimetru din ${formatDate(perimeter.data)}, ${perimeter.comuna}, la ${km(effis.km)} de localitate.`
                            : 'Contur estimat automat din Sentinel-2 lângă focarul FIRMS, nu perimetru oficial. Suprafața e aproximativă și poate fi alt incendiu din zonă.'}
                        {perimeter.imagini?.incomplet && ' Arsura iese din cadrul imaginii, deci suprafața reală e mai mare.'}
                        {effis && !effis.comuna && ' Comuna nu apare în articol, deci poate fi alt incendiu din zonă.'}
                    </p>
                    <button type="button" className="sat-map" onClick={onShowMap}>Vezi perimetrul pe hartă</button>
                </>
            )}
            {detections && <p className="ed-muted">{detections}</p>}
            {data_aprox && (effis || firms) && (
                <p className="ed-muted">Articolul nu spune ziua exactă; am căutat în jurul datei publicării.</p>
            )}
            {!effis && !firms && (
                <p className="ed-muted">
                    {sat.checked
                        ? 'Neconfirmat din satelit. Nu înseamnă că articolul e greșit: focul poate fi prea mic, scurt sau acoperit de nori.'
                        : 'Nu a putut fi căutat: poziția incendiului nu e cunoscută.'}
                </p>
            )}
        </>
    )
}
