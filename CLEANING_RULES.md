# Article Cleaning Rules and Handoff

## Read this first

If you are a new AI session, read this file before changing any data. Then inspect the current workspace files and their headers; this document records the last known state, which may have changed. Continue from **Current status and next actions**. Do not rely on earlier chat history or overwrite source data. Ask the user when a decision could change whether incidents are included, split, or merged.

The first-layer cleaning for all 21 assigned counties is complete. The user confirmed that work may proceed to the enrichment pipeline. Do not overwrite the source CSVs or the reviewed county exports.

## Scope and input files

The 21 assigned counties, in assignment order, are:

Harghita, Hunedoara, Ialomița, Iași, Ilfov, Maramureș, Mehedinți, Mureș, Neamț, Olt, Prahova, Satu Mare, Sălaj, Sibiu, Suceava, Teleorman, Timiș, Tulcea, Vaslui, Vâlcea, Vrancea.

- The final cleaned outputs are `articole_curate\per_judet\<county>_incendii.csv`. The original `articole_colectate\*_incendii.csv` files remain unchanged. The user requested no audit or other auxiliary cleaning outputs; the historical `batch_01` and `batch_02` work folders have been removed.
- `*_incendii.csv` files are the current article-text inputs. `*_visited.tsv` files are URL/status records for articles with “incendiu” in the title but not the relevant article-body keywords. They are out of scope unless the user asks to include them.
- Preserve the downloaded article text and provenance. Clean only obvious page furniture: “vezi mai mult”, “citește mai departe”, recommendation/sidebar/footer articles, ads, and unrelated text appended before or after the article. Do not remove substantive article paragraphs.
- The candidate/review queue is a heuristic, not a complete list of incidents. Inspect every queued candidate and scan the unqueued articles for missed reports, especially articles describing multiple fires, several localities, a count of incidents, or an update. Batch 2 had false negatives that were found by scanning outside the queue.
- Use `surse_articole.yaml` as a source reference, not as unquestioned authority. Its entries include examples and unverified sitemap/RSS URLs; there are duplicate source IDs (`caon`, `observtot`) and a `Timisoara` county value that needs verification. Do not use it to initiate or configure scraping without checking the actual files and resolving these issues. Assign an event to a county based on the event location, not the publisher.

## What counts as an event

The unit of analysis is a distinct, reported vegetation-fire incident in an assigned county.

- Include a vegetation fire even if it spreads to a building, vehicle, or other property. Exclude a purely structural, vehicle, or other non-vegetation fire when no vegetation fire is reported.
- Exclude prevention advice, general fire-safety articles, statistics without individually identifiable incidents, and unrelated/non-event pages.
- Extract only incidents in the county batch being worked. If an article reports a concrete event in another assigned county that has not yet been processed, record it for that later batch rather than silently losing it. Do not create target-county records for events outside the assignment.
- One incident can have several foci or fire fronts. Do not turn each focus into a separate event unless the article establishes separate incidents.
- Conversely, do not collapse separate incidents just because they occurred in the same locality or on the same date. Explicitly new outbreaks at different times can be different incidents; the two Neamț cemetery fires reported at 13:31 and 18:05 are a precedent for keeping separate events.
- If an article reports several incidents, create one event row for each incident that can be individually supported by the text. Do not infer a one-to-one mapping between a count and named localities unless the article makes that mapping clear.
- Project-owner clarification: each recorded fire must be individually identifiable from its own reported details, such as location and date. A total count plus a list of towns is not enough when the article does not say which fire occurred in which town or provide other distinguishing details; exclude those unassignable aggregate fires.
- Where the number of fires, localities, and their relationships are ambiguous, do not invent event rows or assign aggregate details to individual fires. Use `exclude_aggregate` when the report only supports an aggregate, or `include_partial` when some events are individually supported but other reported activity is not.
- Shared totals must not be divided or copied into each event row. If distinct events and their localities are clear but their individual burned areas are not, leave `suprafata_afectata` blank for those rows and explain the shared figure in a note if useful. There are earlier decisions that vary in how strictly they treat named localities with aggregate counts; preserve existing decisions and ask the user before retroactively standardizing an ambiguous precedent.

## Inclusion, exclusion, and extraction decisions

Use the existing `review_decizie` labels consistently:

- `include_single`: one supported incident.
- `include_partial`: include the individually supported incident(s), but omit unsupported/aggregate portions.
- `split_events`: the article supports multiple distinct incidents; create one row per incident.
- `exclude_aggregate`: only aggregate activity is supported, or incidents cannot be reliably separated/mapped.
- `exclude_general_statistics`: general statistics, prevention, or context without a qualifying event.
- `exclude_non_event`: no qualifying incident (for example a scrape artifact, unrelated page, or recommendation).
- `exclude_non_target_fire`: a fire is discussed, but it is not a vegetation-fire event.
- `exclude_outside_assigned_counties`: the described event is outside the 21-county assignment and is not being deferred to a later batch.
- `exclude_aggregate_other_assigned_county`: aggregate activity belongs to another assigned county but cannot be assigned to this county's batch.
- `defer_other_county_batch`: a concrete event belongs to another assigned county to be processed later.

Every queue row needs a review decision and a concise explanation where the decision is not self-evident. When a new case conflicts with an earlier decision, do not silently change the standard or existing records; document the inconsistency and ask the user.

## Article text, dates, locations, and details

- Keep all original article/provenance fields. The cleaned copies commonly append `continut_original` and `full_description_original`; some also append `descriere_original`. Preserve whichever originals exist. Trim page furniture from working text without altering those original fields.
- Correct spelling or encoding in extracted summaries only when supported by the source. Do not rewrite the article itself to make an interpretation fit.
- Keep `data_publicare_iso` (publication date) separate from `data_eveniment` (event date).
- Store `data_eveniment` as `YYYY-MM-DD` when supported; otherwise leave it blank. Do not put ranges or guessed dates in that field. Use `precizie_data` and `nota_data` to retain wording such as a period or relative date.
- Resolve “today/this afternoon” to the publication date only when the text establishes that it refers to the same day. Otherwise do not infer a date. For a period report, preserve the period in the date note/precision rather than selecting an arbitrary date.
- Use the locality and county actually supported by the article. Do not guess a locality from a nearby place, publisher location, road name, or administrative region. Where the article only gives an imprecise location, preserve the limitation in the notes.
- Record only area figures that the article supports for that individual event. Preserve units and meaning in a consistent form; do not apportion a shared total.
- Distinguish an article's stated cause from speculation. Leave `cauza_probabila` blank or qualified when the source does not establish a cause.

## Duplicate and update policy

Location and date alone are not enough to decide that two reports describe the same fire.

1. Compare locality, date/time, chronology, incident details, and explicit continuity/update wording.
2. Treat explicit updates to one continuing incident as mentions of the same event. Do not add successive burned-area totals together; retain the best-supported/current figure and preserve the update evidence in the audit/notes.
3. Keep reports separate when the text establishes new incidents, even if they share a locality or date.
4. If the relationship is uncertain, keep the event rows separate, assign a shared `grup_posibila_dublura`, and retain each source mention in the audit file. Do not merge or delete evidence without a supported decision.
5. Audit rows are provenance, not extra event rows. A mention-only audit ID may use a suffix such as `-mention`.

Batch 1's Hunedoara groups are especially important: the audit labels them `confirmed_same_event`, but prior notes conflict about whether their final representation was resolved. Recheck the event and audit files and ask the user before merging or treating those groups as settled. Batch 2 has two unresolved candidate groups, `mn_repeat_location_municipiul_roman` and `obs_schitul_possible_2024`; retain them as separate events unless evidence or the user resolves them.

## IDs, filenames, and schemas

- Event IDs use `source_id-source_row-event_ordinal`, for example `ziarpiatraneamt-195-01`. The source row is the 1-based data-row number in the original CSV (not counting the header); ordinals are two-digit, starting at `01` for each event in that source row.
- Preserve existing IDs whenever possible. Do not renumber merely to make a file look sequential. Ensure newly created IDs are unique.
- Keep the existing batch folder/file naming pattern, for example `articole_curate\batch_02\evenimente_candidati_batch_02.csv`.
- Read/write CSVs with UTF-8 or UTF-8 with BOM (`utf-8-sig`) as appropriate to the existing files. Preserve Romanian diacritics. After writing, inspect the output for literal question marks that may represent encoding loss. Do not globally replace `?`; re-extract affected text from its source.

Verified schemas in the current Batch 1/2 files:

**Cleaned article copies** — retain source columns and append original-text columns where present. Common base columns are `data_publicare`, `titlu`, `descriere`, `link`, `thumbnail`, `full_description`, `continut`, `data_publicare_iso`, `sursa`, `judet_sursa`; existing copies append `continut_original`, `full_description_original`, and sometimes `descriere_original`.

**Review queue (8 columns):** `judet_sursa`, `sursa`, `rand_sursa`, `titlu`, `link`, `indicatori_detectati`, `expresii_detectate`, `continut_curatat`.

**Review decision log (11 columns):** the 8 queue columns, followed by `review_decizie`, `evenimente_individual_descrise`, `nota_revizuire`.

**Event candidates (23 columns):** `id_eveniment`, `judet_eveniment`, `localitate_eveniment`, `data_eveniment`, `precizie_data`, `nota_data`, `suprafata_afectata`, `tip_incendiu`, `rezumat_eveniment`, `cauza_probabila`, `sursa`, `judet_sursa`, `rand_sursa`, `data_publicare_iso`, `titlu_articol`, `link_articol`, `decizie_revizuire`, `statut_extragere`, `grup_posibila_dublura`, `nota_extragere`, `nota_revizuire_articol`, `evenimente_individual_descrise_in_decizie`, `numar_focare_mentionate`.

**Possible-duplicate audit (23 columns):** same schema as the event candidates file. Use the existing fields to preserve the mention and its relationship to the event/group; do not silently remove duplicate source mentions.

**Deferred events (17 columns in Batch 1):** `sursa`, `rand_sursa`, `judet_eveniment`, `localitate_eveniment`, `data_eveniment`, `precizie_data`, `nota_data`, `suprafata_afectata`, `tip_incendiu`, `rezumat_eveniment`, `nota_extragere`, `data_publicare_iso`, `titlu_articol`, `link_articol`, `judet_sursa`, `decizie_revizuire`, `id_eveniment`.

When adding a batch or file, use the actual current file header as the schema authority. Keep one decision per queue candidate and ensure every included/split decision has corresponding event rows. A report excluded as aggregate/general/non-event should not acquire unsupported event rows.

## Required batch workflow and validation

1. Inspect the batch's source files, source IDs, actual CSV headers, row counts, encodings, and any prior cleaned copies. Do not assume YAML metadata is correct.
2. Copy source data into the batch working folder and preserve originals. Clean only obvious page furniture in the working text.
3. Build/refresh a candidate queue, but do not treat it as exhaustive.
4. Review every candidate against the article text. Record exactly one decision per candidate, with a reason where needed.
5. Scan articles outside the queue for false negatives. Pay special attention to multi-fire language, counts, named localities, updates, and wording not caught by keyword rules. Add missed rows to the queue and decision log rather than leaving them undocumented.
6. Extract supported incidents, dates, localities, details, and source provenance. Split only distinct incidents; keep multiple foci of one incident together.
7. Compare candidate duplicates and updates across sources and within the batch. Keep uncertain cases separate and fully documented.
8. Validate:
   - Every review-queue row has exactly one decision-log row, with the same source, source row, and link.
   - Included/split decisions have the expected event rows; excluded/deferred decisions are represented only as intended.
   - Every event ID is unique and points to a real source row and article link.
   - Event counties are within the assigned batch (deferred/out-of-county rows are handled separately).
   - Dates are valid ISO dates or blank, and publication dates are not confused with event dates.
   - Duplicate groups and audit rows agree with the event file; no update areas have been added together.
   - The file has the expected schema, valid UTF-8/diacritics, and no accidental recommendation/ad text in cleaned content.
   - Review unqueued source rows for missed incidents; report the search method and any limitations.
9. Save a concise status summary with counts, decisions, unresolved issues, and validation results. Do not call a batch final if counts conflict with prior records or there are unexplained encoding defects.

## Automated triage script

The repeatable triage tool is `Scripts\triage_article_incidents.py`. Run it with the selected interpreter:

```powershell
c:/Users/Matei/Desktop/GeoPressAI/.venv/Scripts/python.exe Scripts/triage_article_incidents.py all
```

For one batch:

```powershell
c:/Users/Matei/Desktop/GeoPressAI/.venv/Scripts/python.exe Scripts/triage_article_incidents.py batch_02
```

Use `--fix-safe` only for the known, reversible Batch 1 county-name repair:

```powershell
c:/Users/Matei/Desktop/GeoPressAI/.venv/Scripts/python.exe Scripts/triage_article_incidents.py batch_01 --fix-safe
```

The script is diagnostic and does not infer incident inclusion, split, or duplicate decisions. It writes:

- `articole_curate\batch_NN\triage_report_batch_NN.csv`
- `articole_curate\batch_NN\triage_report_batch_NN.md`

It checks decision/event count mismatches, event counties, literal `?` markers, structural-fire summaries, unresolved duplicate groups, and likely unqueued incident titles. The false-negative scan requires an explicit fire title or a vegetation-intervention passage and excludes obvious recommendation/ad furniture. It remains heuristic: review the report rather than treating all findings as defects, and verify every candidate against source text.

## Batch finalization rules

A batch is not finished merely because a queue was reviewed:

1. Reconcile the decision log, event file, duplicate audit, and source text.
2. Repair only confirmed encoding problems. Never run a blind global replacement of `?`.
3. Fix county names when the evidence is unambiguous; record the exact repair.
4. Remove event rows that describe only structural/vehicle incidents when no vegetation incident is attached.
5. Change a misleading decision label if source text establishes a split. Update the event file and decision text together.
6. Keep duplicate source mentions in the audit and keep one canonical row per real-world incident only when the evidence supports it.
7. Resolve or preserve as unresolved all ambiguous duplicate groups; never merge solely because location/date overlap.
8. Re-run the triage script and save the report. Inspect high-severity findings manually.

## Current status and next actions

Cleaning is complete. All 21 assigned county CSVs are in `articole_curate\per_judet`; a full integrity check found 1,832 event rows and no schema, county, date-format, duplicate-ID, source-link, or replacement-character issues. The user asked that cleaning outputs contain only the per-county files, so do not recreate batch review folders, audit logs, or triage reports.

Some source ambiguity remains and was handled conservatively: unsupported dates and areas were left blank, and uncertain updates or aggregates were not merged or apportioned. These limitations do not block enrichment.

The user has confirmed moving to the enrichment pipeline. `Scripts\run_county_pipeline.py` runs event extraction, geocoding, and weather enrichment in order; the final schema is documented in `README.md`. `incredere` is the enum `ridicata`, `medie`, `scazuta`. `cauza_categorie` uses the approved categories in `Scripts\enrich_county_events.py`; absent/unknown causes map to `necunoscuta`. Weather is D0 with the approved precision gating.

Ilfov was rechecked after the owner questioned its low count. Its cleaned output now has four unique events: the April 2020 and August 2020 Periș fires are separate, and the April fire date is resolved as 7 April from the contemporaneous reports; fires at Pantelimon (2019-02-27) and between Bragadiru and Măgurele (2023, date left blank) were added from source rows 65 and 49. The fire reported near Strada Brașov/Prelungirea Ghencea is in Bucharest, outside the assigned counties. Viitorul Ilfovean source row 76 is a tag/archive page that points to a Popești-Leordeni fire story dated 2024-07-02, but its article body is not in the collected article CSV; keep it unresolved unless the owner approves using that external article or updating the collected source. The Ilfov `*_visited.tsv` files also contain URL-only records and were not included in the original cleaning scope; do not promote them to events without explicit approval and article-body review.

The batch-specific instructions above remain historical guidance only. Do not treat their old batch status counts, queues, or unresolved-audit notes as current work items.
