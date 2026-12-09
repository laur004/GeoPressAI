import argparse
import csv
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path

from enrich_county_events import (
    ARTICLE_FIELDS,
    INPUT_DIR,
    OUTPUT_FIELDS,
    OUTPUT_DIR,
    ROOT,
    SOURCE_DIR,
    _prepare_county_inputs,
    create_ollama_client,
    enrich_county,
)
from getCoordinates import geo_enrichment
from weather_enrichment import WEATHER_FIELDS, meteo_enrichment


FINAL_FIELDS = [*OUTPUT_FIELDS, *WEATHER_FIELDS]
OUTPUT_DIRS_TO_CHECK = (
    OUTPUT_DIR,
    ROOT / "data" / "enriched_ollama_v2",
)


REQUIRED_FIELDS = {
    *ARTICLE_FIELDS,
    "id_eveniment",
    "sursa",
    "rand_sursa",
    "link",
    "titlu",
    "data_publicare",
    "data_eveniment",
    "data_sigura",
    "judet",
    "localitate",
    "comuna",
    "locatie_specifica",
    "tip_eveniment",
    "tip_vegetatie",
    "suprafata_mp",
    "cauza_categorie",
    "cauza_umana",
    "pagube",
    "raniti",
    "decese",
    "evacuati",
    "incredere",
    "citat_cauza",
    "citat_suprafata",
    "latitudine",
    "longitudine",
    "precizie_geocodare",
    "weather_precision",
    "cell_lat",
    "cell_lon",
    "fwi",
    "fwi_class",
    "tmax",
    "tmin",
    "precip",
    "precip_7d",
    "precip_30d",
    "dry_days",
    "temp12",
    "rh12",
    "wind12",
    "ai_extraction_status",
}
CONFIDENCE_LEVELS = {"ridicata", "medie", "scazuta"}
CAUSE_CATEGORIES = {
    "ardere_vegetatie_resturi",
    "ardere_deseuri",
    "mucuri_tigara",
    "scurtcircuit_electric",
    "trasnet",
    "cos_fum_instalatie",
    "joaca_copii",
    "incendiere_intentionata",
    "scantei_mecanice",
    "sudura",
    "efect_solar",
    "lumanare",
    "accident_vehicul",
    "foc_nesupravegheat",
    "alta",
    "necunoscuta",
}
def _event_ids(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as input_file:
        rows = list(csv.DictReader(input_file))
    ids = [row.get("id_eveniment", "") for row in rows]
    if not ids or any(not event_id for event_id in ids):
        raise ValueError(f"Missing event IDs in pipeline file: {path}")
    if len(ids) != len(set(ids)):
        raise ValueError(f"Duplicate event IDs in pipeline file: {path}")
    return ids


def _validate_final_output(path: Path, expected_ids: list[str]) -> None:
    with path.open(encoding="utf-8-sig", newline="") as output_file:
        reader = csv.DictReader(output_file)
        field_order = reader.fieldnames or []
        fields = set(field_order)
        rows = list(reader)
    if field_order != FINAL_FIELDS:
        missing = REQUIRED_FIELDS - fields
        extra = fields - REQUIRED_FIELDS
        raise ValueError(
            "Final output schema is not the fixed 48-column contract. "
            f"Missing fields: {sorted(missing)}; extra fields: {sorted(extra)}."
        )
    if [row["id_eveniment"] for row in rows] != expected_ids:
        raise ValueError("Final pipeline output does not match the extracted event IDs.")

    for row in rows:
        if row["incredere"] not in CONFIDENCE_LEVELS:
            raise ValueError(f"Invalid confidence value for {row['id_eveniment']}.")
        if row["cauza_categorie"] not in CAUSE_CATEGORIES:
            raise ValueError(f"Invalid cause category for {row['id_eveniment']}.")
        if row["data_eveniment"]:
            parsed_date = date.fromisoformat(row["data_eveniment"])
            if parsed_date.isoformat() != row["data_eveniment"]:
                raise ValueError(f"Invalid event date for {row['id_eveniment']}.")
        data_sigura = row["data_sigura"].casefold()
        if data_sigura not in {"true", "false"}:
            raise ValueError(f"Invalid data_sigura for {row['id_eveniment']}.")
        if data_sigura == "true" and not row["data_eveniment"]:
            raise ValueError(f"Certain date is blank for {row['id_eveniment']}.")
        if row["weather_precision"] not in {"cell", "county", "none"}:
            raise ValueError(f"Invalid weather precision for {row['id_eveniment']}.")
        if (
            (not row["data_eveniment"] or not row["judet"])
            and row["weather_precision"] != "none"
        ):
            raise ValueError(
                f"Weather must be none without D0 and county for {row['id_eveniment']}."
            )
        if row["precizie_geocodare"] not in {"precis", "sat", "eroare"}:
            raise ValueError(f"Invalid geocoding precision for {row['id_eveniment']}.")
        if row["weather_precision"] == "cell" and not (
            row["cell_lat"] and row["cell_lon"]
        ):
            raise ValueError(f"Cell weather is missing cell coordinates for {row['id_eveniment']}.")
        if row["weather_precision"] != "cell" and (
            row["cell_lat"] or row["cell_lon"]
        ):
            raise ValueError(f"Non-cell weather has cell coordinates for {row['id_eveniment']}.")
        if row["weather_precision"] == "none" and any(
            row[field]
            for field in (
                "fwi",
                "fwi_class",
                "tmax",
                "tmin",
                "precip",
                "precip_7d",
                "precip_30d",
                "dry_days",
                "temp12",
                "rh12",
                "wind12",
            )
        ):
            raise ValueError(f"Weather values present for a no-weather event {row['id_eveniment']}.")
        if row["fwi_class"] and row["fwi_class"] not in {
            "low",
            "moderate",
            "high",
            "very_high",
            "extreme",
            "very_extreme",
        }:
            raise ValueError(f"Invalid FWI class for {row['id_eveniment']}.")


def _has_matching_geocoded_file(
    path: Path,
    expected_ids: list[str],
    required_fields: set[str],
) -> bool:
    if not path.is_file():
        return False
    with path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        existing_fields = set(reader.fieldnames or [])
        if existing_fields != required_fields or not {
            "id_eveniment",
            "latitudine",
            "longitudine",
            "precizie_geocodare",
        }.issubset(existing_fields):
            return False
        rows = list(reader)
    return [row["id_eveniment"] for row in rows] == expected_ids


def _has_matching_final_output(path: Path, expected_ids: list[str]) -> bool:
    if not path.is_file():
        return False
    with path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        if reader.fieldnames != FINAL_FIELDS:
            return False
    try:
        _validate_final_output(path, expected_ids)
    except ValueError:
        return False
    return True


def _find_existing_final_output(
    county: str,
    expected_ids: list[str],
    output_dirs: tuple[Path, ...],
) -> Path | None:
    checked: set[Path] = set()
    for output_dir in output_dirs:
        if output_dir in checked:
            continue
        checked.add(output_dir)
        final_path = output_dir / f"{county}_final.csv"
        if _has_matching_final_output(final_path, expected_ids):
            return final_path
    return None


def _has_matching_weather_file(
    path: Path,
    expected_ids: list[str],
    required_fields: set[str],
) -> bool:
    if not path.is_file():
        return False
    with path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        if set(reader.fieldnames or []) != required_fields:
            return False
        rows = list(reader)
    return [row["id_eveniment"] for row in rows] == expected_ids


def _write_fixed_final_output(source_path: Path, output_path: Path) -> None:
    with source_path.open(encoding="utf-8-sig", newline="") as source_file:
        reader = csv.DictReader(source_file)
        source_fields = set(reader.fieldnames or [])
        if missing := set(FINAL_FIELDS) - source_fields:
            raise ValueError(
                f"Weather output is missing final fields: {sorted(missing)}."
            )
        rows = list(reader)

    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            dir=output_path.parent,
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = temporary_file.name
            writer = csv.DictWriter(temporary_file, fieldnames=FINAL_FIELDS)
            writer.writeheader()
            writer.writerows(
                {field: row[field] for field in FINAL_FIELDS} for row in rows
            )
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def run_county_pipeline(
    county: str,
    limit: int | None = None,
    output_dir: Path = OUTPUT_DIR,
) -> Path:
    client = create_ollama_client()
    enriched_path = enrich_county(
        county,
        client,
        output_dir=output_dir,
        limit=limit,
    )
    ids = _event_ids(enriched_path)
    with enriched_path.open(encoding="utf-8-sig", newline="") as input_file:
        enriched_fields = set(csv.DictReader(input_file).fieldnames or [])
    geocoded_path = output_dir / f"{county}_geocoded.csv"
    if _has_matching_geocoded_file(geocoded_path, ids, enriched_fields):
        print(f"Using geocoding checkpoint: {geocoded_path}", flush=True)
    else:
        geo_enrichment(enriched_path, geocoded_path)

    final_path = output_dir / f"{county}_final.csv"
    weather_checkpoint_path = output_dir / f"{county}_weather_checkpoint.csv"
    weather_fields = enriched_fields | set(WEATHER_FIELDS)
    if not weather_checkpoint_path.exists() and _has_matching_weather_file(
        final_path, ids, weather_fields
    ):
        shutil.copy2(final_path, weather_checkpoint_path)
    meteo_enrichment(
        geocoded_path,
        weather_checkpoint_path,
        ROOT / "data" / "romania_judete.geojson",
    )
    _write_fixed_final_output(weather_checkpoint_path, final_path)
    _validate_final_output(final_path, ids)
    return final_path


def run_all_counties(
    limit: int | None = None,
    output_dir: Path = OUTPUT_DIR,
) -> list[Path]:
    results = []
    input_paths = sorted(INPUT_DIR.glob("*_incendii.csv"))
    if not input_paths:
        raise FileNotFoundError(f"No county input files found in {INPUT_DIR}.")

    output_dirs = (*OUTPUT_DIRS_TO_CHECK, output_dir)
    for input_path in input_paths:
        county = input_path.stem[: -len("_incendii")]
        multi_path = INPUT_DIR / f"{county}_incendii_multi.csv"
        event_rows, _ = _prepare_county_inputs(
            input_path,
            multi_path,
            SOURCE_DIR,
        )
        if limit is not None:
            event_rows = event_rows[:limit]
        expected_ids = [event["id_eveniment"] for event in event_rows]
        existing_final = _find_existing_final_output(
            county,
            expected_ids,
            output_dirs,
        )
        if existing_final is not None:
            print(
                f"Skipping county pipeline: {county}; matching final already exists "
                f"at {existing_final}",
                flush=True,
            )
            results.append(existing_final)
            continue
        print(f"Starting county pipeline: {county}", flush=True)
        results.append(
            run_county_pipeline(county, limit=limit, output_dir=output_dir)
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run extraction, geocoding, and D0 weather enrichment."
    )
    parser.add_argument(
        "county",
        help="County filename stem (e.g. iasi) or 'all' for every county input file.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Process only the first N events for a pilot run.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help=f"Checkpoint and result folder (default: {OUTPUT_DIR}).",
    )
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be greater than zero.")
    if args.county == "all":
        results = run_all_counties(
            limit=args.limit,
            output_dir=args.output_dir,
        )
        print(f"Complete county datasets saved: {len(results)}")
    else:
        final_path = run_county_pipeline(
            args.county,
            limit=args.limit,
            output_dir=args.output_dir,
        )
        print(f"Complete county dataset saved to {final_path}")


if __name__ == "__main__":
    main()
