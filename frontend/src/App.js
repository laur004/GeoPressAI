import { useCallback, useEffect, useMemo, useState } from 'react'
import './App.css'
import { Map } from './components/Map'
import { ChatPanel } from './components/ChatPanel'
import { Timeline } from './components/Timeline'
import { EventDetail } from './components/EventDetail'
import { StatsPanel } from './components/StatsPanel'
import { EventPlayer } from './components/EventPlayer'
import { WeatherDay } from './components/WeatherDay'
import { WeatherChart } from './components/WeatherChart'
import { FwiRanking } from './components/FwiRanking'
import { PeriodFilter } from './components/PeriodFilter'
import { CountySearch } from './components/CountySearch'
import { SatelliteFilter } from './components/SatelliteFilter'
import { MapLegend } from './components/MapLegend'
import { loadWeatherMeta, loadWeatherYear, dayValues } from './api/weatherApi'
import { metricByKey } from './utils/weatherMetrics'
import { playbackOrder, playbackVisible } from './utils/playback'
import { getAllEvents } from './api/chatApi'
import { loadSatellite, matchSatellite, satelliteFor, SATELLITE_FILTERS } from './api/satelliteApi'
import { YEAR_MIN, YEAR_MAX } from './config'
import { IconChevron, IconMoon, IconSun } from './components/Icons'

const MONTHS_SHORT = ['ian', 'feb', 'mar', 'apr', 'mai', 'iun', 'iul', 'aug', 'sep', 'oct', 'nov', 'dec']

const toggleIn = (list, value) => (list.includes(value) ? list.filter((x) => x !== value) : [...list, value])

function App() {
  const [allEvents, setAllEvents] = useState([]) // toate evenimentele (2019-2026), incarcate la pornire
  const [results, setResults] = useState(null) // rezultatele ultimei intrebari; null = nicio intrebare
  const [county, setCounty] = useState(null) // judetul ales pe harta
  const [years, setYears] = useState({ from: YEAR_MIN, to: YEAR_MAX }) // intervalul de ani ales
  const [months, setMonths] = useState([]) // lunile bifate (1-12); gol = toate lunile
  const [causeSel, setCauseSel] = useState([]) // cauze bifate (selectie multipla)
  const [damageSel, setDamageSel] = useState([]) // pagube bifate (selectie multipla)
  const [damageMode, setDamageMode] = useState('any') // 'any' = oricare dintre pagubele bifate, 'all' = toate
  const [displayMode, setDisplayMode] = useState('counties') // 'counties' = numere pe judete, 'events' = pin-uri
  const [fitSignal, setFitSignal] = useState(0) // creste la fiecare rezultat nou din chat: harta se reincadreaza
  const [satelliteIndex, setSatelliteIndex] = useState(null) // perimetre si imagini satelitare
  const [satelliteSel, setSatelliteSel] = useState(null) // null = toate; altfel o cheie din SATELLITE_FILTERS
  const [perimeterFit, setPerimeterFit] = useState(0) // creste cand se cere zoom pe perimetru
  const [selectedId, setSelectedId] = useState(null)
  const [playerOn, setPlayerOn] = useState(false) // true cat timp e activa redarea automata
  const [trail, setTrail] = useState('current') // in redare: 'current' = doar evenimentul curent, 'cumulative' = pana la el
  const [tab, setTab] = useState('stats')
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')
  const [sheetOpen, setSheetOpen] = useState(true) // doar pe ecrane mici: panoul lateral devine un panou glisant
  const [loadError, setLoadError] = useState(false)
  const [countyNames, setCountyNames] = useState([]) // numele judetelor, pentru cautare
  // "Vreme pe zi": harta coloreaza judetele dupa vremea / riscul unei zile alese
  const [weatherOn, setWeatherOn] = useState(false)
  const [weatherDate, setWeatherDate] = useState(null) // YYYY-MM-DD
  const [weatherMetric, setWeatherMetric] = useState('fwi')
  const [weatherLayer, setWeatherLayer] = useState('counties') // 'counties' = judete colorate, 'grid' = ploaie pe grila de 1 km
  const [weatherMeta, setWeatherMeta] = useState(null) // { first, last, years }
  const [weatherYears, setWeatherYears] = useState({}) // an -> continutul fisierului public/weather/<an>.json
  const [weatherError, setWeatherError] = useState(false)

  // Tema: se aplica pe <html> si se tine minte (alegerea initiala vine din scriptul din index.html)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('theme', theme)
    } catch {
      /* fara localStorage: tema ramane doar pe sesiune */
    }
  }, [theme])

  useEffect(() => {
    getAllEvents()
      .then(setAllEvents)
      .catch((err) => {
        console.error(err)
        setLoadError(true)
      })
  }, [])

  // Datele meteo se incarca la prima deschidere a modului "Vreme pe zi": mai intai lista anilor, apoi fiecare an
  useEffect(() => {
    if (!weatherOn || weatherMeta) return
    loadWeatherMeta()
      .then(setWeatherMeta)
      .catch((err) => {
        console.error(err)
        setWeatherError(true)
      })
  }, [weatherOn, weatherMeta])

  useEffect(() => {
    if (!weatherMeta) return
    for (const y of weatherMeta.years) {
      loadWeatherYear(y)
        .then((data) => setWeatherYears((all) => ({ ...all, [y]: data })))
        .catch((err) => {
          console.error(err)
          setWeatherError(true)
        })
    }
  }, [weatherMeta])

  // Ziua implicita: ultima zi cu evenimente din intervalul meteo (altfel, ultima zi disponibila)
  useEffect(() => {
    if (!weatherOn || !weatherMeta || weatherDate) return
    const inRange = allEvents.map((e) => e.date).filter((d) => d >= weatherMeta.first && d <= weatherMeta.last).sort()
    setWeatherDate(inRange.length ? inRange[inRange.length - 1] : weatherMeta.last)
  }, [weatherOn, weatherMeta, weatherDate, allEvents])

  // Setul curent: rezultatele chatului, sau toate evenimentele daca nu s-a pus nicio intrebare
  const base = results ?? allEvents

  // Filtrele pe cauze si pagube. Un eveniment la care cauza / pagubele nu sunt mentionate (null)
  // nu se potriveste cu un filtru activ.
  const matchCause = (e) => causeSel.length === 0 || (e.cause != null && causeSel.includes(e.cause))
  const matchDamage = (e) => {
    if (damageSel.length === 0) return true
    if (!Array.isArray(e.damage)) return false
    return damageMode === 'all'
      ? damageSel.every((d) => e.damage.includes(d))
      : damageSel.some((d) => e.damage.includes(d))
  }

  // Filtrele de perioada: intervalul de ani si lunile bifate (nicio luna bifata = toate lunile)
  const inYearRange = (e) => {
    const y = Number(e.date.slice(0, 4))
    return y >= years.from && y <= years.to
  }
  const matchMonth = (e) => months.length === 0 || months.includes(Number(e.date.slice(5, 7)))

  // Setul curent, restrans la perioada aleasa (ani + luni) si la filtrul de satelit
  const inPeriod = useMemo(
    () => base.filter((e) => inYearRange(e) && matchMonth(e) && matchSatellite(satelliteIndex, e.id, satelliteSel)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [base, years, months, satelliteIndex, satelliteSel]
  )
  // Numerele de langa optiunile filtrului de satelit: toate celelalte filtre, mai putin cel propriu
  const satelliteCounts = useMemo(() => {
    const pool = base.filter(
      (e) => inYearRange(e) && matchMonth(e) && (!county || e.judet === county) && matchCause(e) && matchDamage(e)
    )
    return Object.fromEntries(
      SATELLITE_FILTERS.map((f) => [f.key, pool.filter((e) => matchSatellite(satelliteIndex, e.id, f.key)).length])
    )
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base, years, months, county, causeSel, damageSel, damageMode, satelliteIndex])
  // Pe judetul ales (daca exista). De aici pornesc si listele de cauze / pagube din statistici.
  const scoped = useMemo(() => (county ? inPeriod.filter((e) => e.judet === county) : inPeriod), [inPeriod, county])

  // Evenimentele afisate in cronologie si statistici: dupa TOATE filtrele
  const visible = useMemo(
    () => scoped.filter((e) => matchCause(e) && matchDamage(e)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [scoped, causeSel, damageSel, damageMode]
  )
  // Pentru lista de cauze: tot, in afara de filtrul pe cauze (ca sa poti bifa si alte cauze). Analog la pagube.
  const causeSource = useMemo(
    () => scoped.filter(matchDamage),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [scoped, damageSel, damageMode]
  )
  const damageSource = useMemo(
    () => scoped.filter(matchCause),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [scoped, causeSel]
  )

  // Numarul de evenimente pe judet, afisat pe harta: ani + cauze + pagube (fara filtrul de judet)
  const counts = useMemo(() => {
    const c = {}
    for (const e of inPeriod) {
      if (e.judet && matchCause(e) && matchDamage(e)) c[e.judet] = (c[e.judet] ?? 0) + 1
    }
    return c
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inPeriod, causeSel, damageSel, damageMode])

  // Zilele cu evenimente din calendar: exact evenimentele din selectia curenta (perioada, judet, cauze, pagube).
  // Perioada se alege doar din bara din dreapta; calendarul si sliderul navigheaza in interiorul ei.
  const calendarDays = useMemo(() => {
    const c = {}
    for (const e of visible) c[e.date] = (c[e.date] ?? 0) + 1
    return c
  }, [visible])

  // Limitele sliderului de timp din modul obisnuit: perioada aleasa (anii), pana cel mult la ultimul eveniment
  const eventRange = useMemo(() => {
    const dates = allEvents.map((e) => e.date).sort()
    const last = dates.length ? dates[dates.length - 1] : `${YEAR_MAX}-12-31`
    const end = `${years.to}-12-31`
    return { min: `${years.from}-01-01`, max: end < last ? end : last }
  }, [allEvents, years])

  const yearsRestricted = years.from !== YEAR_MIN || years.to !== YEAR_MAX
  const yearsLabel = years.from === years.to ? `${years.from}` : `${years.from}–${years.to}`
  const monthsRestricted = months.length > 0
  const monthsLabel = [...months]
    .sort((a, b) => a - b)
    .map((m) => MONTHS_SHORT[m - 1])
    .join(', ')
  const tagFiltered = causeSel.length > 0 || damageSel.length > 0

  // Ceva restrange evenimentele (intrebare, judet sau filtru pe cauze / pagube): atunci le listam in cronologie.
  const hasSelection = results !== null || county !== null || tagFiltered || satelliteSel !== null || displayMode === 'events'
  // Harta: in modul "judete" arata doar numarul de evenimente pe judet; in modul "evenimente" le arata
  // pe fiecare separat. Cand e ales un judet, evenimentele lui apar mereu separat (iar numerele celorlalte raman).
  const showPins = county !== null || displayMode === 'events'
  const showLabels = county !== null || displayMode === 'counties'

  const clearTags = () => {
    setCauseSel([])
    setDamageSel([])
    setSatelliteSel(null)
  }

  // `focus` vine de la backend: "stats" = intrebarea a fost statistica, deschidem tab-ul Statistici
  const handleResults = (newEvents, focus) => {
    setResults(newEvents)
    setWeatherOn(false) // o intrebare cauta evenimente anume: iesim din "Vreme pe zi"
    setFitSignal((n) => n + 1) // doar rezultatele noi din chat reincadreaza harta
    setCounty(null)
    setDisplayMode('events') // o intrebare cauta evenimente anume, deci le aratam separat (poti comuta inapoi)
    clearTags() // o intrebare noua schimba setul de evenimente, deci filtrele vechi nu mai au sens
    setSelectedId(null)
    if (focus === 'stats') setTab('stats')
    else if (focus === 'timeline') setTab('timeline')
  }

  // Un filtru de satelit cauta evenimente anume: le aratam ca pin-uri si in lista
  const handleSatellite = (key) => {
    setSatelliteSel(key)
    setSelectedId(null)
    if (key) {
      setDisplayMode('events')
      setTab('timeline')
    }
  }

  const handleCounty = (name) => {
    setCounty(name)
    setSelectedId(null)
    if (name) setTab(weatherOn ? 'weather' : 'timeline') // in "Vreme pe zi", un judet ales deschide graficul meteo
  }

  // Pornirea redarii: evenimentele trec pe harta separat (nu doar numere) si se deschide cronologia
  const startPlayer = useCallback(() => {
    setPlayerOn(true)
    setDisplayMode('events')
    setTab('timeline')
  }, [])
  const stopPlayer = useCallback(() => setPlayerOn(false), [])

  // "Vreme pe zi": evenimentele din ziua aleasa (respecta intrebarea din chat si judetul ales, daca exista)
  const dayEvents = useMemo(
    () => (weatherOn && weatherDate ? base.filter((e) => e.date === weatherDate && (!county || e.judet === county)) : []),
    [weatherOn, weatherDate, base, county]
  )
  // Evenimentele zilei alese, pe judet (fara filtrul de judet), pentru clasamentul FWI
  const eventsByCounty = useMemo(() => {
    const c = {}
    if (weatherOn && weatherDate) {
      for (const e of base) if (e.date === weatherDate && e.judet) c[e.judet] = (c[e.judet] ?? 0) + 1
    }
    return c
  }, [weatherOn, weatherDate, base])
  // Zilele cu incendii (data -> numar), pentru salturile "urmatorul incendiu" si banda de deasupra sliderului.
  // Tine cont de intrebarea din chat si de judetul ales.
  const eventDays = useMemo(() => {
    const c = {}
    if (weatherOn) {
      for (const e of base) if (!county || e.judet === county) c[e.date] = (c[e.date] ?? 0) + 1
    }
    return c
  }, [weatherOn, base, county])
  const weatherYear = weatherDate?.slice(0, 4)
  const weatherValues = useMemo(
    () => (weatherOn && weatherDate ? dayValues(weatherYears[weatherYear], weatherDate) : null),
    [weatherOn, weatherDate, weatherYear, weatherYears]
  )
  // Cat timp datele nu sunt incarcate (sau ziua nu are date), judetele raman necolorate, nu revin la numere
  const weather = useMemo(
    () =>
      weatherOn
        ? { metric: metricByKey(weatherMetric), values: weatherValues ?? {}, grid: weatherLayer === 'grid', date: weatherDate }
        : null,
    [weatherOn, weatherMetric, weatherValues, weatherLayer, weatherDate]
  )
  const weatherStatus = weatherError ? 'error' : !weatherDate || !weatherYears[weatherYear] ? 'loading' : weatherValues ? 'ok' : 'missing'

  // Pe harta: in redare, doar evenimentele care "s-au intamplat deja" (nu cele viitoare)
  const mapEvents = useMemo(
    () =>
      weatherOn
        ? dayEvents
        : playerOn
          ? playbackVisible(playbackOrder(visible), selectedId, trail)
          : showPins
            ? visible
            : [],
    [weatherOn, dayEvents, playerOn, visible, selectedId, trail, showPins]
  )
  // Evenimentul selectat, evidentiat pe harta (chiar daca pin-ul lui obisnuit e intr-un cluster sau ascuns)
  const shown = weatherOn ? dayEvents : visible
  const focusEvent = useMemo(() => shown.find((e) => e.id === selectedId) ?? null, [shown, selectedId])
  // Evenimentul ale carui detalii se arata in panou (poate fi si unul din afara listei afisate, ex. ales de pe harta)
  const detailEvent = useMemo(() => allEvents.find((e) => e.id === selectedId) ?? null, [allEvents, selectedId])

  useEffect(() => {
    loadSatellite().then(setSatelliteIndex).catch(console.error)
  }, [])
  const satellite = useMemo(() => satelliteFor(satelliteIndex, selectedId), [satelliteIndex, selectedId])
  const perimeter = useMemo(
    () => (satellite?.perimeter ? { id: satellite.perimeterId, geom: satellite.perimeter.geom } : null),
    [satellite]
  )
  // Un eveniment ales (pin pe harta, click in lista) deschide tab-ul "Detalii". In timpul redarii automate
  // ramane lista, ca sa nu se schimbe tab-ul la fiecare eveniment; "Detalii" se deschide manual.
  useEffect(() => {
    if (selectedId && !playerOn) setTab('detail')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId])

  const setDay = useCallback((d) => {
    setWeatherDate(d)
    setSelectedId(null)
  }, [])
  const openWeather = () => {
    setWeatherOn(true)
    setPlayerOn(false)
    setSelectedId(null)
    setTab(county ? 'weather' : 'timeline')
  }
  // fila "Vreme" exista doar in "Vreme pe zi"; iesind din el, revenim la cronologie
  const activeTab = (tab === 'weather' && !weatherOn) || (tab === 'detail' && !detailEvent) ? 'timeline' : tab

  // Lista din care se alege evenimentul (aceeasi ca in Cronologie), pentru "anterior / urmator" din Detalii
  const listEvents = useMemo(
    () => [...(weatherOn ? dayEvents : hasSelection ? visible : [])].sort((x, y) => x.date.localeCompare(y.date)),
    [weatherOn, dayEvents, hasSelection, visible]
  )
  const detailIdx = listEvents.findIndex((e) => e.id === selectedId)

  const what = county ? `Județul ${county}` : results !== null ? 'Rezultatele întrebării' : 'Toată țara'
  const periodLabel = yearsRestricted ? yearsLabel : `${YEAR_MIN}–${YEAR_MAX}`
  const scope = `${what}, ${periodLabel}${monthsRestricted ? ` · ${monthsLabel}` : ''}`

  const facets = {
    cause: {
      selected: causeSel,
      source: causeSource,
      toggle: (label) => {
        setCauseSel((l) => toggleIn(l, label))
        setSelectedId(null)
      },
    },
    damage: {
      selected: damageSel,
      source: damageSource,
      mode: damageMode,
      setMode: setDamageMode,
      toggle: (label) => {
        setDamageSel((l) => toggleIn(l, label))
        setSelectedId(null)
      },
    },
  }

  return (
    <div className="App">
      <main className="map-area">
        <Map
          perimeter={perimeter}
          perimeterFit={perimeterFit}
          events={mapEvents}
          focusEvent={focusEvent}
          onSelect={setSelectedId}
          counts={counts}
          selectedCounty={county}
          onSelectCounty={handleCounty}
          showLabels={weatherOn || showLabels}
          fitSignal={fitSignal}
          weather={weather}
          onCountiesLoaded={setCountyNames}
        />
        <ChatPanel onResults={handleResults} />
        <MapLegend weather={weather} maxCount={Math.max(...Object.values(counts), 0)} />
        {/* Bara de sus a hartii: ce arata harta (stanga) si cautarea unui judet (dreapta), pe acelasi rand */}
        <div className="map-toolbar">
        <div className="display-toggle" role="group" aria-label="Mod de afișare pe hartă">
          {/* Cu un județ ales, evenimentele lui apar mereu separat; „Numere pe județe” renunță la județ */}
          <button type="button" title="Numărul de incendii din fiecare județ" aria-pressed={!weatherOn && county === null && displayMode === 'counties'} onClick={() => {
              setWeatherOn(false)
              setDisplayMode('counties')
              setPlayerOn(false)
              if (county !== null) handleCounty(null)
            }}>
            Pe județe
          </button>
          <button type="button" title="Fiecare incendiu ca pin pe hartă" aria-pressed={!weatherOn && (county !== null || displayMode === 'events')} onClick={() => {
              setWeatherOn(false)
              setDisplayMode('events')
            }}>
            Evenimente
          </button>
          <button type="button" title="Riscul de incendiu și vremea, zi cu zi" aria-pressed={weatherOn} onClick={openWeather}>
            Vreme pe zi
          </button>
        </div>
        <CountySearch counties={countyNames} counts={counts} selected={county} onSelect={handleCounty} />
        </div>
        <div className="map-dock">
        {weatherOn && weatherMeta && weatherDate && (
          <WeatherDay
            date={weatherDate}
            min={weatherMeta.first}
            max={weatherMeta.last}
            onDate={setDay}
            metricKey={weatherMetric}
            onMetric={setWeatherMetric}
            layer={weatherLayer}
            onLayer={setWeatherLayer}
            status={weatherStatus}
            eventCount={dayEvents.length}
            eventDays={eventDays}
          />
        )}
        {weatherOn && weatherError && !weatherMeta && (
          <div className="weather-error">
            Nu am găsit datele meteo. Rulează <code>scripts/weather/export_frontend.py</code>.
          </div>
        )}
        {!weatherOn && (
          <EventPlayer
            events={visible}
            calendarDays={calendarDays}
            range={eventRange}
            period={{ from: years.from, to: years.to, months }}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onStart={startPlayer}
            onStop={stopPlayer}
            active={playerOn}
            trail={trail}
            onTrailChange={setTrail}
          />
        )}
        </div>
      </main>
      <aside className={`sidebar${sheetOpen ? '' : ' closed'}`}>
        <header className="brand">
          <img src="/flame-icon.svg" alt="" className="brand-logo" />
          <div className="brand-text">
            <h1>GeoPressAI</h1>
            <p>Incendii din România, din presă</p>
          </div>
          <button
            type="button"
            className="theme-toggle"
            aria-label={theme === 'dark' ? 'Trece la tema luminoasă' : 'Trece la tema întunecată'}
            title={theme === 'dark' ? 'Temă luminoasă' : 'Temă întunecată'}
            onClick={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
          >
            {theme === 'dark' ? <IconSun /> : <IconMoon />}
          </button>
          <button
            type="button"
            className="sheet-toggle"
            aria-expanded={sheetOpen}
            aria-label={sheetOpen ? 'Ascunde panoul' : 'Arată panoul'}
            onClick={() => setSheetOpen((o) => !o)}
          >
            <IconChevron open={!sheetOpen} />
          </button>
        </header>

        <div className="scope-bar">
          <span className="scope-label">{scope}</span>
          {!weatherOn && (
            <PeriodFilter
              from={years.from}
              to={years.to}
              months={months}
              onChange={(p) => {
                setYears({ from: p.from, to: p.to })
                setMonths(p.months)
                setSelectedId(null)
              }}
            />
          )}
          {!weatherOn && satelliteIndex && (
            <SatelliteFilter value={satelliteSel} counts={satelliteCounts} onChange={handleSatellite} />
          )}
          {county && (
            <button type="button" onClick={() => handleCounty(null)}>
              ✕ județ
            </button>
          )}
          {causeSel.map((c) => (
            <button key={`c-${c}`} type="button" className="tag" onClick={() => facets.cause.toggle(c)}>
              ✕ {c}
            </button>
          ))}
          {damageSel.map((d) => (
            <button key={`d-${d}`} type="button" className="tag" onClick={() => facets.damage.toggle(d)}>
              ✕ {d}
            </button>
          ))}
          {results !== null && (
            <button
              type="button"
              onClick={() => {
                setResults(null)
                setCounty(null)
                setSelectedId(null)
                setDisplayMode('counties')
                clearTags()
              }}
            >
              ✕ întrebare
            </button>
          )}
        </div>
        {loadError && <p className="load-error">Nu am putut încărca evenimentele.</p>}

        <div className="tabs" role="tablist">
          <button role="tab" aria-selected={activeTab === 'timeline'} onClick={() => setTab('timeline')}>
            Cronologie{hasSelection ? ` (${visible.length})` : ''}
          </button>
          {detailEvent && (
            <button role="tab" className="tab-detail" aria-selected={activeTab === 'detail'} onClick={() => setTab('detail')}>
              Detalii
            </button>
          )}
          {weatherOn && (
            <button role="tab" aria-selected={activeTab === 'weather'} onClick={() => setTab('weather')}>
              Vreme
            </button>
          )}
          <button role="tab" aria-selected={activeTab === 'stats'} onClick={() => setTab('stats')}>
            Statistici
          </button>
        </div>
        {activeTab === 'weather' ? (
          county && weatherMeta && weatherDate ? (
            <WeatherChart
              county={county}
              date={weatherDate}
              weatherYears={weatherYears}
              range={weatherMeta}
              events={base.filter((e) => e.judet === county)}
              onDate={setDay}
              onSelectEvent={(e) => {
                setDay(e.date)
                setSelectedId(e.id)
              }}
            />
          ) : (
            <FwiRanking
              values={weatherValues}
              date={weatherDate}
              status={weatherStatus}
              eventsByCounty={eventsByCounty}
              onSelectCounty={handleCounty}
            />
          )
        ) : activeTab === 'timeline' ? (
          <Timeline
            satelliteIndex={satelliteIndex}
            events={weatherOn ? dayEvents : hasSelection ? visible : []}
            selectedId={selectedId}
            onSelect={setSelectedId}
            emptyText={
              weatherOn
                ? 'Niciun eveniment în această zi' + (county ? ` în județul ${county}.` : '.')
                : !hasSelection
                ? 'Apasă pe un județ de pe hartă, alege o categorie din Statistici sau pune o întrebare în chat, ca să vezi evenimentele.'
                : 'Niciun eveniment pentru selecția curentă.'
            }
          />
        ) : activeTab === 'detail' ? (
          <EventDetail
            event={detailEvent}
            satellite={satellite}
            onShowPerimeter={() => setPerimeterFit((n) => n + 1)}
            onBack={() => setTab('timeline')}
            onPrev={detailIdx > 0 ? () => setSelectedId(listEvents[detailIdx - 1].id) : null}
            onNext={detailIdx >= 0 && detailIdx < listEvents.length - 1 ? () => setSelectedId(listEvents[detailIdx + 1].id) : null}
            position={detailIdx >= 0 ? `${detailIdx + 1} din ${listEvents.length}` : null}
          />
        ) : (
          <StatsPanel events={visible} title={scope} facets={facets} />
        )}
      </aside>
    </div>
  )
}

export default App
