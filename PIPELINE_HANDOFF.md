# County fire-enrichment handoff

## What to do

The 21 cleaned county inputs are in `articole_curate/per_judet/`. For one county,
run the combined pipeline from the repository root:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py <county>
```

Use `--limit 1` for a one-event smoke test. The county LLM extraction uses local
Ollama at `http://127.0.0.1:11434` with `gpt-oss:20b` by default. Pull the model
with `ollama pull gpt-oss:20b` before running. The complete result is
`data/enriched_ollama/<county>_final.csv`; `_enriched.csv` and `_geocoded.csv`
are checkpoints that let the pipeline resume. The final CSV has a fixed 48-column schema: the original 10 publication columns
followed by pipeline fields. Multi-fire input annotations are used as model
context but do not add extra output columns. Run counties individually, check
the final CSV and validation output, then continue with the next county.

To process all 21 counties sequentially, use:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py all
```

For a new set of input files that should not reuse old checkpoints, choose a fresh
output directory:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py all --output-dir .\data\enriched_ollama_v2
```

If the machine restarts or an external geocoding/weather API is interrupted,
rerun the same command; completed event extractions, geocodes, and weather rows
are checkpointed. Local LLM extraction does not use a Groq API key or Groq quota.

The order is LLM extraction (`enrich_county_events.py`), Nominatim geocoding
(`getCoordinates.py`), and D0 weather/FWI enrichment (`getMeteoData.py`).
`LLMInference.py` is the older article-level workflow; it is not the county
pipeline.

## Files and setup needed

- The repository scripts: `run_county_pipeline.py`, `enrich_county_events.py`,
  `getCoordinates.py`, `getMeteoData.py` / `weather_enrichment.py`, and
  `restore_source_columns.py` when migrating prior results.
- The selected cleaned input: `articole_curate/per_judet/<county>_incendii.csv`.
- Input format can be the existing 16-column cleaned-event file, or the 10
  original article columns plus the seven event-level fields below.
- The `articole_colectate/<sursa>_incendii.csv` files referenced by that county's
  rows (`sursa` and `rand_sursa` identify the article). The `*_visited.tsv` files
  are not needed.
- `data/romania_judete.geojson` for county-centroid weather fallback.
- The project Python dependencies from `README.md`, Ollama for Windows, and
  `gpt-oss:20b` pulled locally. Internet is still needed for Nominatim and
  Open-Meteo, but article text is sent only to local Ollama.

The county pipeline does not require `GROQ_API_KEY`. `Scripts/LLMInference.py`
is a separate legacy script that still uses Groq. Do not send or commit `.env`
files, API keys, or credentials.

## Single-fire and multi-fire input files

The original publication columns are:

`data_publicare,titlu,descriere,link,thumbnail,full_description,continut,data_publicare_iso,sursa,judet_sursa`

For each county, provide the single-fire articles in
`articole_curate/per_judet/<county>_incendii.csv`, with those 10 columns. Each
row in this main file must be a reviewed article that describes one fire. The
pipeline creates a stable event ID from `sursa` and `link`.

If an article describes multiple fires, place its split event rows in the
optional `articole_curate/per_judet/<county>_incendii_multi.csv`. Repeat the
article's original 10 values once per fire, and add these 7 event fields:

`id_eveniment,judet_eveniment,localitate_eveniment,data_eveniment,precizie_data,nota_data,rezumat_eveniment`

Each multi-fire row needs its own stable, unique `id_eveniment` and event-specific
location/date/summary. Leave `data_eveniment` blank if unsupported. The same
source article must not appear in both files; the pipeline checks for this and
rejects overlaps. It concatenates both inputs into one enriched and one final CSV
per county. Deduplicate cross-publication mentions to one canonical event before
processing; different IDs alone cannot identify the same real-world fire across
articles.

## Restore original columns on older completed outputs

For completed files made before article columns were preserved, first make sure
their matching `articole_colectate` files are present. From the repository root,
restore all final CSVs in a chosen output folder, preserving their current fields:

```powershell
.\.venv\Scripts\python.exe .\Scripts\restore_source_columns.py .\data\enriched_ollama --in-place
```

The script checks `sursa`, `rand_sursa`, and source link, writes a `.bak` beside
each changed file, then puts the original 10 columns first. It skips files that
already match the source columns. Omit `--in-place` to create
`*_with_source_columns.csv` copies instead. For older Groq outputs, pass
`.\data\enriched` instead; run this only on folders containing the relevant
completed results and source article CSVs.

## Output contract and assumptions

The final CSV includes the colleague's extraction, geocoding, and weather fields,
plus event/source IDs. `incredere` is `ridicata`, `medie`, or `scazuta`.
`cauza_categorie` uses the approved enum in `enrich_county_events.py`; missing
or unknown causes are `necunoscuta`. Events without an event date or county get
`weather_precision=none` and blank weather fields.

Weather is for D0. Antecedent precipitation excludes D0; `dry_days` counts
consecutive prior days below 1 mm, capped at 30. FWI is calculated with the
Canadian FWI chain from Open-Meteo history, initialized each January 1 with
FFMC/DMC/DC 85/6/15 and the standard 46°N tables. FWI classes use EFFIS
thresholds. Treat this FWI initialization as a documented modeling assumption,
not an observed EFFIS value. Risk statistics should include only rows with
`data_sigura=true` and `weather_precision=cell`.

The older Groq outputs in `data/enriched/` include a one-event Ilfov pilot and a
partial Ialomița checkpoint. The local Ollama pipeline writes to the separate
`data/enriched_ollama/` folder, so the two providers' outputs are not mixed. The
cleaned county files remain the inputs; do not recreate the deleted batch-review
folders or auxiliary cleaning reports.

## Latest run

Harghita completed through all three stages using Groq: 30 input events and 30
final rows in `data/enriched/harghita_final.csv`. There are 25 dated events with cell-level
weather and 5 events without dates, which correctly have `weather_precision=none`.
All requested weather fields are populated for the 25 cell-level rows. One
geocode returned `eroare`; that event has no event date, so no weather lookup was
attempted. The other results are 2 `precis` and 27 `sat`.
