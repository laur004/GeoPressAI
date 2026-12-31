import { formatArea } from '../utils/stats'
import { formatDate } from '../utils/dates'
import { fwiClassOf } from '../utils/weatherMetrics'
import { IconBack, IconForward } from './Icons'
import { SatelliteCompare } from './SatelliteCompare'

const GEO = {
    precis: 'Poziție exactă pe hartă',
    sat: 'Poziție aproximativă (centrul localității)',
    geonames: 'Poziție aproximativă (centrul localității)',
    eroare: 'Poziție necunoscută',
}
const CONFIDENCE = { ridicata: 'ridicată', medie: 'medie', scazuta: 'scăzută' }

const num = (v, digits = 1) =>
    v == null ? '–' : Number(v).toLocaleString('ro-RO', { maximumFractionDigits: digits })

// Un rand "eticheta: valoare". `null` = informatia nu apare in articol (nu inseamna zero).
function Fact({ label, children, missing }) {
    return (
        <div className={`ed-fact${missing ? ' missing' : ''}`}>
            <dt>{label}</dt>
            <dd>{children}</dd>
        </div>
    )
}

/*
 * Detaliile evenimentului selectat: tot ce stim din articol (cauza, suprafata, victime, pagube),
 * unde e pe harta si vremea din ziua lui. O valoare lipsa se arata ca „nemenționat” / „–”, nu ca zero.
 */
export function EventDetail({ event: e, onBack, onPrev, onNext, position, satellite, onShowPerimeter }) {
    const w = e.weather
    const fwiClass = w?.fwi != null ? fwiClassOf(w.fwi) : null
    const place = [e.localitate, e.judet].filter(Boolean).join(', ') || 'Locație necunoscută'
    const hasPeople = e.deaths != null || e.injured != null || e.evacuated != null

    return (
        <section className="event-detail" aria-label="Detaliile evenimentului">
            <nav className="ed-nav">
                <button type="button" className="ed-back" onClick={onBack}>
                    <IconBack /> Înapoi la listă
                </button>
                <span className="ed-step">
                    <button type="button" onClick={onPrev} disabled={!onPrev} aria-label="Evenimentul anterior" title="Anterior">
                        <IconBack />
                    </button>
                    {position && <small>{position}</small>}
                    <button type="button" onClick={onNext} disabled={!onNext} aria-label="Evenimentul următor" title="Următor">
                        <IconForward />
                    </button>
                </span>
            </nav>
            <header className="ed-head">
                <div>
                    <time dateTime={e.date}>{formatDate(e.date)}</time>
                    {!e.date_exact && <span className="ed-note" title="Articolul nu spune ziua incendiului; folosim data publicării.">data publicării</span>}
                    <div className="ed-place">
                        {place}
                        <em> · {GEO[e.geo] ?? (e.lat == null ? GEO.eroare : GEO.sat)}</em>
                    </div>
                </div>
            </header>
            <h3>{e.title}</h3>

            <dl className="ed-facts">
                <Fact label="Cauza" missing={!e.cause}>{e.cause ?? 'nemenționată'}</Fact>
                <Fact label="Suprafața" missing={e.area_mp == null}>{e.area_mp != null ? formatArea(e.area_mp) : 'nemenționată'}</Fact>
                <Fact label="Tip">{e.forest ? 'Pădure / fond forestier' : 'Vegetație'}</Fact>
            </dl>

            <h4>Victime</h4>
            <div className="ed-people">
                <div className={e.deaths > 0 ? 'bad' : ''}><b>{num(e.deaths, 0)}</b><span>decese</span></div>
                <div className={e.injured > 0 ? 'bad' : ''}><b>{num(e.injured, 0)}</b><span>răniți</span></div>
                <div><b>{num(e.evacuated, 0)}</b><span>evacuați</span></div>
            </div>
            {!hasPeople && <p className="ed-muted">Articolul nu menționează victime sau evacuări.</p>}

            <h4>Pagube</h4>
            {e.damage?.length ? (
                <div className="ed-chips">
                    {e.damage.map((d) => (
                        <span key={d} className={`chip${d.startsWith('Victime') ? ' warn' : ''}`}>{d}</span>
                    ))}
                </div>
            ) : (
                <p className="ed-muted">Nu sunt menționate pagube concrete.</p>
            )}

            <SatelliteCompare sat={satellite} pressArea={e.area_mp} onShowMap={onShowPerimeter} />

            <h4>Vremea în ziua incendiului</h4>
            {w ? (
                <>
                    <dl className="ed-weather">
                        <Fact label="Temp. maximă">{num(w.tmax)} °C</Fact>
                        <Fact label="Temp. medie">{num(w.tmean)} °C</Fact>
                        <Fact label="Umiditate (ora 12)">{num(w.humidity, 0)} %</Fact>
                        <Fact label="Vânt (ora 12)">{num(w.wind)} km/h</Fact>
                        <Fact label="Ploaie, 7 zile">{num(w.precip_7d)} mm</Fact>
                        <Fact label="Zile fără ploaie">{num(w.dry_days, 0)}</Fact>
                    </dl>
                    {fwiClass && (
                        <p className="ed-fwi">
                            <i style={{ background: fwiClass.color }} />
                            Risc de incendiu (FWI): <strong>{num(w.fwi)}</strong> · {fwiClass.label}
                        </p>
                    )}
                    {w.precision === 'county' && (
                        <p className="ed-muted">Valori la nivel de județ: poziția exactă a incendiului nu e cunoscută.</p>
                    )}
                </>
            ) : (
                <p className="ed-muted">
                    {e.date_exact ? 'Nu avem date meteo pentru acest eveniment.' : 'Fără vreme: ziua exactă a incendiului nu e cunoscută.'}
                </p>
            )}

            <footer className="ed-foot">
                <span>
                    Sursă: {e.source}
                    {e.confidence && ` · încredere extragere: ${CONFIDENCE[e.confidence] ?? e.confidence}`}
                </span>
                {e.url && (
                    <a href={e.url} target="_blank" rel="noopener noreferrer">
                        Citește articolul →
                    </a>
                )}
            </footer>
        </section>
    )
}
