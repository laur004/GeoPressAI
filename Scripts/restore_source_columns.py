import argparse
import csv
import os
import shutil
import tempfile
from pathlib import Path

from enrich_county_events import ARTICLE_FIELDS, OUTPUT_FIELDS, SOURCE_DIR
from weather_enrichment import WEATHER_FIELDS


FINAL_FIELDS = [*OUTPUT_FIELDS, *WEATHER_FIELDS]


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        if not reader.fieldnames:
            raise ValueError(f"CSV has no header: {path}")
        return list(reader.fieldnames), list(reader)


def restore_file(
    input_path: Path,
    source_dir: Path = SOURCE_DIR,
    *,
    in_place: bool = False,
) -> tuple[Path, bool]:
    input_fields, rows = _read_csv(input_path)
    already_has_article_fields = set(ARTICLE_FIELDS).issubset(input_fields)
    has_source_reference_fields = {"sursa", "rand_sursa"}.issubset(input_fields)
    if not already_has_article_fields and not has_source_reference_fields:
        raise ValueError(
            f"{input_path} needs 'sursa' and 'rand_sursa' columns to restore "
            "article fields, or all ten original article columns inline."
        )

    output_fields = list(FINAL_FIELDS)
    source_cache: dict[str, list[dict[str, str]]] = {}
    restored_rows: list[dict[str, str]] = []
    fields_already_match = input_fields == FINAL_FIELDS
    for row_number, row in enumerate(rows, start=2):
        article: dict[str, str]
        source_id = (row.get("sursa") or "").strip()
        raw_source_index = (row.get("rand_sursa") or "").strip()
        if has_source_reference_fields and source_id and raw_source_index:
            if source_id not in source_cache:
                source_path = source_dir / f"{source_id}_incendii.csv"
                if not source_path.is_file():
                    if not already_has_article_fields:
                        raise FileNotFoundError(
                            f"Missing source article CSV for {source_id}: {source_path}"
                        )
                    source_cache[source_id] = []
                else:
                    _, source_cache[source_id] = _read_csv(source_path)
            source_rows = source_cache[source_id]
            try:
                source_index = int(raw_source_index) - 1
            except ValueError as error:
                if not already_has_article_fields:
                    raise ValueError(
                        f"Invalid rand_sursa in {input_path}, row {row_number}."
                    ) from error
                source_index = -1
            if 0 <= source_index < len(source_rows):
                article = source_rows[source_index]
                if row.get("link") and article.get("link") != row.get("link"):
                    raise ValueError(
                        f"Source link mismatch for event "
                        f"{row.get('id_eveniment', row_number)}."
                    )
            elif already_has_article_fields:
                article = row
            else:
                raise ValueError(
                    f"Invalid or out-of-range rand_sursa in {input_path}, "
                    f"row {row_number}."
                )
        elif already_has_article_fields:
            article = row
        else:
            raise ValueError(
                f"Missing source reference in {input_path}, row {row_number}."
            )

        if any(row.get(field, "") != article.get(field, "") for field in ARTICLE_FIELDS):
            fields_already_match = False
        restored = {
            field: row.get(field, "")
            for field in FINAL_FIELDS
            if field not in ARTICLE_FIELDS
        }
        for field in ARTICLE_FIELDS:
            restored[field] = article.get(field, "")
        restored_rows.append(restored)

    if fields_already_match:
        return input_path, False

    if in_place:
        output_path = input_path
        backup_path = input_path.with_suffix(input_path.suffix + ".bak")
        backup_number = 1
        while backup_path.exists():
            backup_path = input_path.with_suffix(
                f"{input_path.suffix}.bak.{backup_number}"
            )
            backup_number += 1
        shutil.copy2(input_path, backup_path)
    else:
        output_path = input_path.with_name(
            f"{input_path.stem}_with_source_columns{input_path.suffix}"
        )
        if output_path.exists():
            raise FileExistsError(
                f"Refusing to overwrite existing output: {output_path}"
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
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
            writer = csv.DictWriter(temporary_file, fieldnames=output_fields)
            writer.writeheader()
            writer.writerows(
                {field: row.get(field, "") for field in FINAL_FIELDS}
                for row in restored_rows
            )
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)
    return output_path, True


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Restore the original ten article columns to completed pipeline CSVs "
                "and normalize them to the fixed 48-column final schema."
        )
    )
    parser.add_argument(
        "target",
        type=Path,
        help="A completed CSV file or a directory containing completed CSV files.",
    )
    parser.add_argument(
        "--pattern",
        default="*_final.csv",
        help="File glob when target is a directory (default: *_final.csv).",
    )
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=SOURCE_DIR,
        help=f"Collected article CSV directory (default: {SOURCE_DIR}).",
    )
    parser.add_argument(
        "--in-place",
        action="store_true",
        help="Update files in place after creating a .bak backup for each.",
    )
    args = parser.parse_args()

    if args.target.is_dir():
        files = sorted(args.target.glob(args.pattern))
    elif args.target.is_file():
        files = [args.target]
    else:
        raise FileNotFoundError(f"Input path does not exist: {args.target}")
    if not files:
        raise FileNotFoundError(
            f"No CSV files matched {args.pattern!r} in {args.target}."
        )

    for path in files:
        output_path, changed = restore_file(
            path,
            args.source_dir,
            in_place=args.in_place,
        )
        if changed:
            print(f"Updated to {len(FINAL_FIELDS)} columns: {output_path}")
        else:
            print(
                f"Already has the canonical {len(FINAL_FIELDS)}-column schema; "
                f"skipped: {output_path}"
            )


if __name__ == "__main__":
    main()
