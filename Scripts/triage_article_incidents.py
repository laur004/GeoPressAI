from __future__ import annotations

import argparse
import csv
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path


ASSIGNED_COUNTIES = {
    "batch_01": {"Harghita", "Hunedoara", "Ialomița", "Iași", "Ilfov"},
    "batch_02": {"Maramureș", "Mehedinți", "Mureș", "Neamț", "Olt"},
}

VEGETATION_TERMS = (
    "incendiu de vegeta",
    "incendiu de vegetatie",
    "incendii de vegeta",
    "vegetatie uscata",
    "vegetație uscată",
    "vegetatie",
    "vegetație",
    "miriște",
    "vegetation",
)

STRUCTURAL_TERMS = (
    "apartament",
    "casă",
    "casa ",
    "gospodarie",
    "gospodărie",
    "anexa",
    "anexă",
    "garaj",
    "bloc de",
    "acoperi",
)

FUZZ_TERMS = (
    "vezi mai mult",
    "vezi mai multe",
    "citește mai departe",
    "citeste mai departe",
    "articole similare",
    "publicitate",
)


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", "" if value is None else str(value).lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip()


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle)
                fieldnames = list(reader.fieldnames or [])
                rows = list(reader)
            return fieldnames, rows
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("unknown", b"", 0, 1, f"cannot decode {path}")


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def find_one(directory: Path, patterns: tuple[str, ...]) -> Path | None:
    matches = []
    for pattern in patterns:
        matches.extend(directory.glob(pattern))
    matches = sorted(set(matches))
    return matches[0] if len(matches) == 1 else None


def source_text(row: dict[str, str]) -> str:
    for field in ("continut_curatat", "continut", "full_description", "descriere"):
        value = row.get(field)
        if value:
            return str(value)
    return ""


def source_row_text(row: dict[str, str]) -> str:
    return " ".join(str(row.get(field, "") or "") for field in (
        "titlu", "descriere", "full_description", "continut",
        "descriere_original", "full_description_original", "continut_original",
    ))


def has_probable_unqueued_fire(row: dict[str, str]) -> bool:
    title = norm(row.get("titlu", ""))
    text = norm(source_row_text(row))
    if any(term in text for term in FUZZ_TERMS):
        return False
    title_has_fire = any(term in title for term in ("incendiu", "incendii"))
    title_has_vegetation = any(term in title for term in VEGETATION_TERMS)
    title_is_structural = any(term in title for term in STRUCTURAL_TERMS)
    text_has_vegetation = any(term in text for term in VEGETATION_TERMS)
    title_fire = title_has_fire and (title_has_vegetation or (text_has_vegetation and not title_is_structural))
    intervention_vegetation = (
        "pompier" in text
        and text_has_vegetation
        and any(term in text for term in ("intervenit", "stingere", "lichidat"))
    )
    return title_fire or intervention_vegetation


def report_row(
    category: str,
    severity: str,
    source: str = "",
    source_row: str = "",
    event_id: str = "",
    details: str = "",
) -> dict[str, str]:
    return {
        "categorie": category,
        "severitate": severity,
        "sursa": source,
        "rand_sursa": source_row,
        "id_eveniment": event_id,
        "detalii": details,
    }


def triage_batch(root: Path, batch_name: str, fix_safe: bool) -> tuple[Path, dict[str, int]]:
    directory = root / "articole_curate" / batch_name
    if not directory.exists():
        raise FileNotFoundError(directory)

    decision_path = find_one(
        directory,
        ("review_decizii*.csv",),
    )
    event_path = find_one(
        directory,
        ("evenimente_candidati*.csv",),
    )
    audit_path = find_one(
        directory,
        ("posibile_duplicate*.csv",),
    )

    if decision_path is None:
        raise FileNotFoundError(f"review_decizii*.csv not found in {directory}")
    if event_path is None:
        raise FileNotFoundError(f"evenimente_candidati*.csv not found in {directory}")

    _, decisions = read_csv(decision_path)
    _, events = read_csv(event_path)
    audits = []
    if audit_path is not None:
        _, audits = read_csv(audit_path)

    findings: list[dict[str, str]] = []
    county_set = ASSIGNED_COUNTIES.get(batch_name)
    if county_set is None:
        county_set = set()

    event_counts = Counter()
    for event in events:
        key = (event.get("sursa", ""), event.get("rand_sursa", ""))
        event_counts[key] += 1

        event_id = event.get("id_eveniment", "")
        event_text = " ".join(
            str(event.get(field, "") or "")
            for field in ("judet_eveniment", "localitate_eveniment", "rezumat_eveniment",
                          "nota_extragere", "nota_revizuire_articol")
        )
        if "?" in event_text:
            findings.append(report_row(
                "encoding_or_marker",
                "high",
                event.get("sursa", ""),
                event.get("rand_sursa", ""),
                event_id,
                "One or more event fields contain '?'; inspect the source rather than replacing globally.",
            ))

        county = event.get("judet_eveniment", "")
        if county_set and county not in county_set:
            findings.append(report_row(
                "county_mismatch",
                "high",
                event.get("sursa", ""),
                event.get("rand_sursa", ""),
                event_id,
                f"Event county {county!r} is outside the batch; expected one of {sorted(county_set)}.",
            ))

        summary = norm(event.get("rezumat_eveniment", ""))
        has_vegetation = any(term in summary for term in VEGETATION_TERMS)
        has_structural = any(term in summary for term in STRUCTURAL_TERMS)
        if has_structural and not has_vegetation:
            findings.append(report_row(
                "possibly_non_vegetation",
                "high",
                event.get("sursa", ""),
                event.get("rand_sursa", ""),
                event_id,
                "Summary describes a structural/building fire and does not mention vegetation.",
            ))

    # Audit unresolved/confirmed duplicate groups.
    audit_groups: Counter[str] = Counter()
    confirmed_update_keys: set[tuple[str, str]] = set()
    for audit in audits:
        group = audit.get("grup_posibila_dublura", "")
        if group:
            audit_groups[group] += 1
            note = norm(audit.get("nota_extragere", ""))
            if (
                audit.get("statut_extragere") == "confirmed_same_event"
                or "confirmat acelasi incendiu" in note
                or "confirmed_same_event" in group
            ):
                confirmed_update_keys.add((audit.get("sursa", ""), audit.get("rand_sursa", "")))
            if "nu se consolideaza" in note or "posibila" in group or "possible" in group or "repeat" in group:
                findings.append(report_row(
                    "unresolved_duplicate",
                    "medium",
                    audit.get("sursa", ""),
                    audit.get("rand_sursa", ""),
                    audit.get("id_eveniment", ""),
                    f"Unresolved duplicate group {group}: {audit.get('nota_extragere', '')}",
                ))

    # Check review decisions against extracted event counts.
    for decision in decisions:
        source = decision.get("sursa", "")
        source_row = decision.get("rand_sursa", "")
        label = decision.get("review_decizie", "")
        key = (source, source_row)
        count = event_counts[key]
        if label == "include_single" and count != 1 and key not in confirmed_update_keys:
            findings.append(report_row(
                "decision_event_count_mismatch",
                "high",
                source,
                source_row,
                "",
                f"include_single has {count} event row(s); review whether the article has one or multiple incidents.",
            ))
        if label == "split_events" and count < 2 and key not in confirmed_update_keys:
            findings.append(report_row(
                "decision_event_count_mismatch",
                "high",
                source,
                source_row,
                "",
                f"split_events has {count} event row(s); expected at least two.",
            ))
        if label in ("include_partial", "include_single") and decision.get("evenimente_individual_descrise", ""):
            described = decision.get("evenimente_individual_descrise", "")
            try:
                described_count = int(re.search(r"\b(\d+)\b", described).group(1))
            except (AttributeError, ValueError):
                described_count = None
            if (
                described_count is not None
                and described_count != count
                and key not in confirmed_update_keys
            ):
                findings.append(report_row(
                    "decision_description_mismatch",
                    "medium",
                    source,
                    source_row,
                    "",
                    f"Decision says {described_count} individual event(s), but {count} event row(s) exist.",
                ))

    # Scan cleaned source copies for article-row coverage and obvious missed vegetation reports.
    queued_keys = {
        (decision.get("sursa", ""), decision.get("rand_sursa", ""))
        for decision in decisions
    }
    missed_candidates = []
    cleaned_files = sorted(directory.glob("*_incendii_curate.csv"))
    for source_path in cleaned_files:
        _, source_rows = read_csv(source_path)
        source_id = source_path.name.removesuffix("_incendii_curate.csv")
        for index, row in enumerate(source_rows, start=1):
            text = norm(source_row_text(row))
            is_queue_row = (source_id, str(index)) in queued_keys
            if has_probable_unqueued_fire(row) and not is_queue_row:
                missed_candidates.append((source_id, str(index), row.get("titlu", ""), source_text(row)[:180]))

    for source_id, source_row, title, excerpt in missed_candidates:
        findings.append(report_row(
            "possible_unqueued_event",
            "medium",
            source_id,
            source_row,
            "",
            f"{title} | {excerpt}",
        ))

    # The only safe automatic repair is county names; it does not alter article text.
    if fix_safe:
        repaired = 0
        county_repairs = {"Ia?i": "Iași", "Ialomi?a": "Ialomița"}
        for event in events:
            old_county = event.get("judet_eveniment", "")
            if old_county in county_repairs:
                event["judet_eveniment"] = county_repairs[old_county]
                repaired += 1
        if repaired:
            event_fields, _ = read_csv(event_path)
            write_csv(event_path, event_fields, events)
            findings.append(report_row(
                "safe_auto_repair",
                "low",
                "",
                "",
                "",
                f"Repaired {repaired} corrupted county field(s): Ia?i/Ialomi?a.",
            ))

    report_fields = ["categorie", "severitate", "sursa", "rand_sursa", "id_eveniment", "detalii"]
    report_path = directory / f"triage_report_{batch_name}.csv"
    write_csv(report_path, report_fields, findings)

    category_counts = Counter(row["categorie"] for row in findings)
    severity_counts = Counter(row["severitate"] for row in findings)
    md_path = directory / f"triage_report_{batch_name}.md"
    with md_path.open("w", encoding="utf-8") as handle:
        handle.write(f"# Triage report: {batch_name}\n\n")
        handle.write(f"- Decision rows: {len(decisions)}\n")
        handle.write(f"- Event rows: {len(events)}\n")
        handle.write(f"- Duplicate audit rows: {len(audits)}\n")
        handle.write(f"- Possible unqueued vegetation articles: {len(missed_candidates)}\n")
        handle.write(f"- Total findings: {len(findings)}\n\n")
        handle.write("## Findings by category\n\n")
        for category, count in sorted(category_counts.items()):
            handle.write(f"- `{category}`: {count}\n")
        handle.write("\n## Findings by severity\n\n")
        for severity, count in sorted(severity_counts.items()):
            handle.write(f"- `{severity}`: {count}\n")
        handle.write("\n## Batch-specific status\n\n")
        if batch_name == "batch_01":
            handle.write("- Reconcile the 65-vs-67 event discrepancy against source rows before finalizing.\n")
            handle.write("- Hunedoara audit groups `hun_forest_buces_2019` and `hun_forest_petros_2019` are confirmed updates to canonical row 58/60 reports; canonical extraction and source mentions must remain distinguished.\n")
            handle.write("- Use the source text to repair remaining `?` characters in event text; do not perform a global replacement.\n")
        if batch_name == "batch_02":
            handle.write("- Keep `obs_schitul_possible_2024` and `mn_repeat_location_municipiul_roman` unresolved until manually supported otherwise.\n")
            handle.write("- Investigate all `include_single`/event-count mismatches and structural-fire summaries in source text.\n")
        handle.write("\n## Remaining high-severity findings\n\n")
        for finding in findings:
            if finding["severitate"] == "high":
                handle.write(
                    "- "
                    + " | ".join(
                        [
                            finding["categorie"],
                            finding["sursa"],
                            finding["rand_sursa"],
                            finding["id_eveniment"],
                            finding["detalii"],
                        ]
                    ).rstrip(" |")
                    + "\n"
                )

    counts = {
        "decisions": len(decisions),
        "events": len(events),
        "audits": len(audits),
        "missed": len(missed_candidates),
        "findings": len(findings),
    }
    print(f"{batch_name}: {counts}")
    print(f"  CSV: {report_path}")
    print(f"  MD:  {md_path}")
    return report_path, counts


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Triaging report for the GeoPressAI fire-article cleaning batches."
    )
    parser.add_argument(
        "batches",
        nargs="+",
        choices=("batch_01", "batch_02", "all"),
        help="Batch folder(s) to triage.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root (default: parent of Scripts/).",
    )
    parser.add_argument(
        "--fix-safe",
        action="store_true",
        help="Apply only the known safe Batch 1 county-name repairs.",
    )
    args = parser.parse_args()

    batches = args.batches
    if "all" in batches:
        batches = ["batch_01", "batch_02"]

    for batch_name in dict.fromkeys(batches):
        triage_batch(args.root, batch_name, args.fix_safe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
