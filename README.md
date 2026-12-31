# GeoPressAI

### Echipa:
- [Andruță Andra-Mihaela](https://github.com/andra2602)
- [Ungureanu Matei](https://github.com/mateiungureanu)
- [Fugulin Victor](https://github.com/JubyJubson)
- [Sarighioleanu Sebastian-Laurențiu](https://github.com/laur004)


## Instalare dependinte folosind uv Package Manager
1) Deschide un terminal in folderul proiectului si ruleaza:
```bash
uv venv
```

```bash
.venv\Scripts\activate
```

Daca comanda anterioara nu a functionat incearca:

```bash
.\venv\Scripts\Activate.ps1
```

2) Instaleaza pachetele necesare:
```bash
uv pip install playwright parsel beautifulsoup4
playwright install chromium
uv pip install pandas
uv pip install streamlit
uv pip install python-dotenv
uv pip install groq
uv pip install folium
uv pip install geopy
uv pip install requests fwi-chain
```

## Colectarea datelor - Web Scrapper

### Presa locală (`LocalNewsScraper.py`)

`Scripts/LocalNewsScraper.py` colectează articolele despre incendii de vegetație de pe site-urile
din [surse_articole.yaml](surse_articole.yaml), câte unul sau mai multe pe județ. Nu există câte un
scraper pentru fiecare site: o sursă nouă este doar o intrare în YAML.

Pași: găsește URL-urile (sitemap, RSS sau pagini de listare), le filtrează după adresă, descarcă
articolele (respectă `robots.txt`, cu 2 secunde pauză între cereri), extrage textul cu `trafilatura`
și păstrează doar articolele care vorbesc despre incendiu și vegetație.

```powershell
uv pip install trafilatura requests pyyaml lxml pandas

# probă pe o sursă
python .\Scripts\LocalNewsScraper.py run --source radiodelta --since 2025-01-01 --limit 50
# toate sursele active
python .\Scripts\LocalNewsScraper.py run --all --since 2019-01-01
# sursă nouă: verifică sitemap/RSS și afișează fragmentul YAML
python .\Scripts\LocalNewsScraper.py probe https://www.site-local.ro
# câte articole relevante are un site, pe ani
python .\Scripts\LocalNewsScraper.py years radiodelta
```

Fără `--since` se iau ultimele 90 de zile. Rulările sunt incrementale: adresele deja verificate nu se
descarcă din nou. După schimbarea filtrelor, folosește `--ignore-visited`.

Rezultatele ajung în `articole_colectate/` (nu este în git): `<id>_incendii.csv`, în formatul de 10
coloane folosit mai departe de pipeline, `<id>_visited.tsv` (adresele verificate) și `run_log.csv`.
Înainte de pipeline, articolele trebuie verificate și grupate pe județ în `articole_curate/per_judet/`,
după regulile din [CLEANING_RULES.md](CLEANING_RULES.md).

Teste offline: `cd Scripts`, apoi `python -m unittest test_local_news_scraper`.

### Radio România (`RadioRomaniaScrapper.py`)

Prima versiune, cu Playwright, pentru site-urile regionale Radio România.

### Date colectate:
1) link-ul
2) titlu
3) text
4) data
5) tip eveniment


### Fenomene de interes si metoda de cautare pe site-uri
1) incendii de vegetatie: in search bar caut "incendiu vegetatie"
2) inundatii/viituri: in search bar caut "inundatii"
3) alunecari de terene: in search bar caut "alunecari teren"


## Model AI pentru extragerea entitatilor - Groq (workflow vechi)

`Scripts/LLMInference.py` folosește API-ul Groq și structured outputs cu JSON Schema.
Acesta este workflow-ul vechi, la nivel de articol. Pipeline-ul nou pentru evenimente
curățate pe județe folosește Ollama local și nu are nevoie de cheia Groq.

1. Intră pe https://console.groq.com/ și creează un cont.
2. Deschide secțiunea **API Keys**, apasă **Create API Key**, copiază cheia și
   păstreaz-o; nu o publica și nu o pune în Git.
3. Creează sau modifică fișierul `.env` în folderul proiectului:

```env
GROQ_API_KEY=cheia_ta_api
GROQ_MODEL=openai/gpt-oss-20b
GROQ_MAX_RETRIES=4
GROQ_TIMEOUT_SECONDS=120
```

4. Instalează dependența și rulează:

```bash
uv pip install groq
python .\Scripts\LLMInference.py
```

Dacă terminalul nu folosește interpreterul `.venv`, rulează explicit:

```powershell
.\.venv\Scripts\python.exe .\Scripts\LLMInference.py
```

Modelul trebuie sa extraga:
- locatia producerii evenimentului(pentru localizare precisa vom folosi )
- momentul producerii/detectarii (data+ora)
- cauzele (daca sunt mentionate in articol)
- pagube / numarul de vieti omenesti pierdute

### Extragerea pe evenimentele curățate pe județe

Pentru fiecare județ, pipeline-ul acceptă:

- `articole_curate/per_judet/<judet>_incendii.csv`: articole verificate ca
  raportând un singur incendiu, în formatul original de 10 coloane.
- Opțional, `articole_curate/per_judet/<judet>_incendii_multi.csv`: articolele
  care descriu mai multe incendii, în formatul original de 10 coloane plus
  următoarele 7 câmpuri de eveniment:

```text
id_eveniment,judet_eveniment,localitate_eveniment,data_eveniment,precizie_data,nota_data,rezumat_eveniment
```

Headerul CSV trebuie să fie o singură linie; lista de mai sus este împărțită doar
pentru lizibilitate. Fiecare rând din fișierul principal trebuie să fie un singur
articol despre un singur incendiu; pipeline-ul creează automat un ID stabil din
`sursa` și `link`. Același articol nu poate apărea în ambele fișiere.

Pentru un articol cu mai multe incendii distincte, include un rând per incendiu în
fișierul `_multi.csv`, copiază aceleași 10 valori ale articolului pe fiecare rând
și folosește un ID și context de eveniment distinct pentru fiecare foc. De exemplu:
`obiectiv-99-01`, `obiectiv-99-02`. `id_eveniment` trebuie să fie unic și stabil.
Pipeline-ul nu deduplică automat aceeași flacără descrisă în articole diferite;
acele mențiuni trebuie să aibă un singur ID canonic înainte de procesare.

`data_eveniment` poate fi goală dacă nu e cunoscută; atunci `precizie_data` și
`nota_data` explică incertitudinea. `localitate_eveniment` și `rezumat_eveniment`
trebuie să distingă incendiul vizat.

`Scripts/enrich_county_events.py` folosește rândurile cu articolul inline sau
rezolvă articolul din `articole_colectate` pentru formatul vechi de 16 coloane.
Checkpoint-ul și rezultatul final păstrează cele 10 coloane originale lângă
câmpurile de eveniment și de îmbogățire. Rulează întâi un test restrâns:

```powershell
.\.venv\Scripts\python.exe .\Scripts\enrich_county_events.py tulcea --limit 3
```

Instalează Ollama pentru Windows, pornește serviciul local și descarcă modelul:

```powershell
ollama pull gpt-oss:20b
```

Implicit, pipeline-ul folosește `http://127.0.0.1:11434`, modelul `gpt-oss:20b`,
context 8192 și buget 4096 tokeni de output. Poți configura
`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_NUM_CTX`, `OLLAMA_NUM_PREDICT` și
`OLLAMA_THINK` ca variabile de mediu locale. Endpoint-ul este validat să fie
loopback, iar textul articolelor nu este trimis unui serviciu LLM extern.
Geocodarea Nominatim și meteo Open-Meteo folosesc în continuare internetul.

`incredere` este o enumerare (`ridicata`, `medie`, `scazuta`). `cauza_categorie`
folosește categoriile observate în câmpurile curatoriate `cauza_probabila`; cauza
absentă sau necunoscută se reprezintă ca `necunoscuta`, niciodată ca `null`.
Coloana `continut` este păstrată în output, așa că fișierele finale pot fi mari și
pot conține informații personale care trebuie tratate cu grijă.

### Pipeline complet pe județ

Rulează toți pașii pentru un județ; `--limit` permite o probă mică:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py iasi --limit 2
```

Pentru toate fișierele județene `*_incendii.csv` din `articole_curate/per_judet`,
rulează secvențial. Pipeline-ul descoperă fișierele din folder, fără o listă fixă:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py all
```

Fiecare fișier principal este combinat cu `_incendii_multi.csv` dacă există.
Pipeline-ul sare peste un rezultat final valid cu aceleași ID-uri găsit în
`data/enriched_ollama/` sau `data/enriched_ollama_v2/`. Dacă ID-urile se schimbă,
fișierele sunt procesate în directorul cerut:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py all `
  --output-dir .\data\enriched_ollama_v2
```

La o întrerupere de rețea sau de cotă, relansează aceeași comandă; checkpoint-urile
din directorul de output cerut evită repetarea extracțiilor, geocodărilor și
îmbogățirilor deja finalizate. La `all --limit N`, limita se aplică separat
fiecărui județ. Rezultatele Groq anterioare rămân separat în
`data/enriched/` și nu se amestecă cu cele locale.
Pentru un județ, pipeline-ul concatenează automat rândurile din fișierul principal
și din `_incendii_multi.csv` în același checkpoint și același rezultat final.

Ordinea este LLM (`enrich_county_events.py`) → Nominatim (`getCoordinates.py`) →
vreme (`getMeteoData.py`). Fișierele intermediare cu sufixele `_enriched.csv` și
`_geocoded.csv` sunt checkpoint-uri; rezultatul complet este
`data/enriched_ollama/<judet>_final.csv`.
Fișierele finale încep cu cele 10 coloane ale articolului, apoi au câmpurile
standard de eveniment, geocodare și meteo.
Schema finală are exact 48 de coloane, indiferent dacă inputul include sau nu
fișierul multi-fire. Câmpurile de adnotare folosite numai pentru a individualiza
evenimentele multi-fire rămân în input, nu sunt adăugate ca coloane suplimentare
în rezultatul final.

Pentru rezultate finale create de versiunea anterioară, restaurează coloanele
originale folosind sursa și rândul sursă:

```powershell
.\.venv\Scripts\python.exe .\Scripts\restore_source_columns.py .\data\enriched_ollama --in-place
```

Asigură-te că fișierele originale `articole_colectate\*_incendii.csv` sunt
prezente la calea implicită sau indică folderul cu `--source-dir`. Pentru
rezultatele Groq vechi, rulează separat aceeași comandă cu
`.\data\enriched`.

Implicit se selectează `*_final.csv`; fiecare fișier este verificat față de
`articole_colectate`, iar un backup `.bak` (sau `.bak.N` la repetare) se păstrează
înainte de modificare. Fișierele care au deja valorile originale și coloanele în
ordinea corectă sunt lăsate neschimbate.
Fără `--in-place`, scriptul creează copii cu sufixul
`_with_source_columns.csv`.

Vremea este pentru D0. `precip_7d` și `precip_30d` însumează zilele anterioare,
fără D0; `dry_days` numără zile consecutive anterioare cu precipitații sub 1 mm,
cu o fereastră maximă de 30 zile. `temp12`, `rh12` și `wind12` sunt preluate la
12:00 Europe/Bucharest la nivel de județ. Când coordonatele evenimentului lipsesc
dar data și județul există, centroidul județului este folosit și precizia meteo
este `county`; fără dată sau județ, precizia este `none` și câmpurile meteo rămân
goale.

FWI este calculat cu lanțul Canadian FWI folosit de EFFIS, din vremea zilnică
Open-Meteo, folosind ziua solară la ora 12:00. `fwi_class` folosește pragurile
EFFIS (low <11.2, moderate <21.3, high <38, very_high <50, extreme ≤70,
very_extreme >70). Implementarea `fwi-chain` folosește tabelele standard pentru
46°N, apropiate de latitudinea României. Pentru fiecare an, lanțul începe la
1 ianuarie cu starea standard FFMC/DMC/DC 85/6/15 și procesează vremea până la
D0. Această inițializare este o presupunere reproductibilă, nu o valoare istorică
FWI preluată de la EFFIS. Statisticile de risc includ doar evenimente cu
`data_sigura=true` și `weather_precision=cell`.

## Localizarea evenimentului - geocodare folosind Nominatim

Folosim acest API pentru a localiza cat mai precis evenimentul utilizand informatia furnizata de LLM la pasul anterior(locatia producerii evenimentului).

### Evenimentele negeocodate - GeoNames

Pentru evenimentele la care Nominatim nu a găsit nimic (`precizie_geocodare = eroare`),
`Scripts/geocode_missing.py` caută localitatea sau comuna în GeoNames, doar în județul
evenimentului și doar când numele este neambiguu. Rezultatul este centrul localității,
salvat în `data/coordonate_completate.csv`; fișierele `*_final.csv` nu se modifică.

1. Descarcă <https://download.geonames.org/export/dump/RO.zip> și dezarhivează `RO.txt` în `data/geonames/`.
2. Rulează, după pipeline:

```powershell
.\.venv\Scripts\python.exe .\Scripts\geocode_missing.py --input-dir .\data\enriched_ollama
```

În aplicație, aceste evenimente au `geo = "geonames"`. Vremea lor rămâne cea calculată
de pipeline la nivel de județ.

## Corectarea datei publicării

Unele surse (ex. monitorulsv) au fost salvate cu data colectării în locul datei articolului.
`Scripts/fix_publication_dates.py` citește data corectă din pagina articolului și scrie un CSV
nou; fișierul original nu se modifică. Vezi exemplele cu `--help`.

## Date meteorologice - Open Meteo

Folosim acest API pentru a extrage urmatoarele date de interes:
- temp_min
- temp_max
- temp_medie
- umiditate_medie
- vant_max

## Vizualizare harta Romaniei pe judete(Choropleth Map)
- Folium (foloseste Leaflet.js Maps Library, dar permite generarea hartii direct din codul Python)
- Leaflet.js pentru aplicatia web completa

## Aplicația web

Aplicația React este în `frontend/`; instrucțiunile sunt în [frontend/README.md](frontend/README.md).

```bash
cd frontend
npm install
npm start
```
