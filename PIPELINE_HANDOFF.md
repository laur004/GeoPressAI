# County fire-enrichment pipeline handoff

## What the pipeline does

`Scripts/run_county_pipeline.py` runs, in order:

1. Local Ollama extraction for each reviewed fire event.
2. Nominatim geocoding.
3. D0 historical weather and FWI enrichment from Open-Meteo and the Canadian
   Fire Weather Index chain.
4. Validation and writing of one final CSV per county.

The fixed final schema has **48 columns**: the original 10 publication columns,
event/extraction fields, geocoding fields, pipeline status, and weather fields.
The optional seven multi-fire cleaning fields are input context; they do not
become extra columns in the final file.

## Files and folder structure to provide

Copy the project scripts and data to the other computer, preserving this layout:

```text
project-root/
  Scripts/
    run_county_pipeline.py
    enrich_county_events.py
    getCoordinates.py
    getMeteoData.py
    weather_enrichment.py
    restore_source_columns.py
  articole_curate/
    per_judet/
      <county>_incendii.csv
      <county>_incendii_multi.csv   # only if that county has multi-fire articles
  articole_colectate/
    *_incendii.csv                 # required only for legacy 16-column input or migration
  data/
    romania_judete.geojson
```

Also useful: `README.md` and `CLEANING_RULES.md`. Do not copy `.venv`, `.env`,
Groq keys, or other credentials. Each computer needs its own Python environment.
`*_visited.tsv` files are not required for this pipeline.

For the new inline-article input contract, the 10 or 17 columns contain the
original article fields and article text, so `articole_colectate` is not required
at runtime. Keep it available for older 16-column cleaned-event files and for
restoring article fields in old outputs.

## Input contract

For each county, provide the single-fire article file:

`articole_curate/per_judet/<county>_incendii.csv`

It has exactly the 10 original article columns:

`data_publicare,titlu,descriere,link,thumbnail,full_description,continut,data_publicare_iso,sursa,judet_sursa`

Each row must be a reviewed article that describes one fire. The pipeline derives
a stable event ID from `sursa` and `link`.

If an article reports multiple individually supported fires, put its event rows in
the optional:

`articole_curate/per_judet/<county>_incendii_multi.csv`

It has the same 10 article columns followed by exactly these seven event fields:

`id_eveniment,judet_eveniment,localitate_eveniment,data_eveniment,precizie_data,nota_data,rezumat_eveniment`

Use one row per supported fire, repeat the article's 10 original values on each
row, and use a unique stable event ID and event-specific location/date/summary.
The same article link cannot occur in both files. Deduplicate cross-publication
mentions to one canonical event before handoff; the pipeline does not infer that
two different URLs describe the same real-world fire.

Legacy 16-column cleaned-event files are supported for backward compatibility.
Their source article CSVs must be available under `articole_colectate`.

## Setup on a new Windows machine

1. Install Ollama from <https://ollama.com/download/windows>.
2. Start Ollama and download the default model:

   ```powershell
   ollama pull gpt-oss:20b
   ```

3. Create a fresh project environment and install dependencies:

   ```powershell
   Set-Location <project-root>
   uv venv
   uv pip install --python .\.venv\Scripts\python.exe pandas python-dotenv geopy requests fwi-chain
   ```

4. Check the local Ollama API:

   ```powershell
   Invoke-RestMethod http://127.0.0.1:11434/api/tags
   ```

The pipeline uses `http://127.0.0.1:11434`, model `gpt-oss:20b`, context 8192,
and 4096 output tokens by default. Optional local environment settings are
`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_NUM_CTX`, `OLLAMA_NUM_PREDICT`, and
`OLLAMA_THINK`. The extractor rejects non-loopback Ollama URLs so article text is
not accidentally sent to a remote LLM. Nominatim and Open-Meteo still require
internet access.

## Run and resume

From the project root, run one county at a time:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py <county>
```

Use `--limit 1` for a test row. `all` discovers every main
`*_incendii.csv` input in `articole_curate/per_judet` and runs them sequentially:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py all
```

The final result for each county is
`data/enriched_ollama/<county>_final.csv`. Intermediate `_enriched.csv` and
`_geocoded.csv` and `_weather_checkpoint.csv` files are resumable checkpoints.
The final CSV keeps the fixed 48-column schema; input-only event annotations
remain in the weather checkpoint. `all` skips a county when a valid final with
the same event IDs is already in `data/enriched_ollama/` or
`data/enriched_ollama_v2/`. To intentionally reprocess matching IDs, move the
existing final files out of both folders before running:

```powershell
.\.venv\Scripts\python.exe .\Scripts\run_county_pipeline.py all --output-dir .\data\enriched_ollama_v2
```

Run the same command again after a normal interruption; completed IDs and rows
are reused. A pipeline/provider/model change should use a separate output
directory if results must not mix across model versions.

## Existing final CSVs

New pipeline runs write the fixed 48-column schema. To restore the original 10
article columns and normalize older finished CSVs, use the migration script:

```powershell
.\.venv\Scripts\python.exe .\Scripts\restore_source_columns.py <output-folder> --pattern "*_final.csv" --in-place
```

The script uses `sursa` and `rand_sursa` to look up original article columns,
verifies article links when available, creates a `.bak` (or `.bak.N`) before
changing a file, and skips files already matching the canonical schema.
`articole_colectate` must be available for outputs that do not already contain
the original article columns.

## Data interpretation

- `incredere` is `ridicata`, `medie`, or `scazuta`.
- `cauza_categorie` uses the approved enum in `Scripts/enrich_county_events.py`;
  absent or unknown cause is `necunoscuta`.
- Events without an event date or county have `weather_precision=none` and blank
  weather fields.
- Weather is for D0. Antecedent precipitation excludes D0; `dry_days` counts
  consecutive previous days below 1 mm, capped at 30.
- FWI is computed from historical weather with a Canadian FWI chain initialized
  each January 1 at FFMC/DMC/DC 85/6/15 using the standard 46-degree-N tables.
  Treat this as a reproducible modeling assumption, not an observed EFFIS FWI.
- Risk statistics should use only rows with `data_sigura=true` and
  `weather_precision=cell`.
- The final CSV preserves the original article fields, including `continut`.
  Handle outputs as article text: they may contain personal information and
  copyrighted content.
