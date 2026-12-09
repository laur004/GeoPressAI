from __future__ import annotations

import argparse
import csv
import re
import unicodedata
from pathlib import Path


VEGETATION_TERMS = (
    "vegetatie",
    "vegetal",
    "miriste",
    "litiera",
    "padure",
    "forestier",
    "stuf",
    "lan de",
)

FIRE_ACTION_TERMS = (
    "incendiu produs",
    "incendiu izbucnit",
    "a izbucnit",
    "au izbucnit",
    "a ars",
    "au ars",
    "arde vegetatie",
    "ard vegetatie",
    "ardea vegetatie",
    "se manifesta",
    "s-a manifestat",
    "a cuprins",
    "au intervenit",
    "intervin",
    "a fost lichidat",
    "au lichidat",
)

STRUCTURAL_TERMS = (
    "locuinta",
    "casa",
    "cladire",
    "imobil",
    "anexa",
    "acoperis",
    "garaj",
    "autoturism",
    "masina",
    "grajd",
    "magazie",
)

COUNT_TERMS = (
    "mai multe incendii",
    "doua incendii",
    "trei incendii",
    "patru incendii",
    "cinci incendii",
    "sase incendii",
    "sapte incendii",
    "opt incendii",
    "noua incendii",
    "zece incendii",
)

FOLLOWUP_TERMS = (
    "actualizare",
    "update",
    "in continuare",
    "incendiul continua",
    "incendiul a fost stins",
    "revin cu detalii",
    "revenim cu detalii",
    "incendiul de ieri",
    "acelasi incendiu",
)
AGGREGATE_TERMS = (
    "val de incendii",
    "suprafata totala",
    "incendii in mai multe localitati",
    "incendii din mai multe localitati",
    "un numar de incendii",
)

FURNITURE_TERMS = (
    "vezi mai mult",
    "citeste mai departe",
    "articole similare",
    "publicitate",
    "pe aceeasi tema",
    "articolul anterior",
    "articolul urmator",
)

LOCATION_RE = re.compile(
    r"\b(?:satul|sat|comuna|orasul|municipiul|localitatea|"
    r"strada|str\.|cartierul|zona|pe raza|in localitatea|"
    r"in comuna|in municipiul|in orasul)\b"
)
TITLE_FIRE_RE = re.compile(
    r"\b(?:incendiu|incendiul|incendiului|incendii|incendiile|incendiilor|flacari|arde|ard)\b"
)
ARCHIVE_TITLE_RE = re.compile(r"\b(?:arhive|archives)\b")
MEASURE_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:ha|hectare|hectare|mp|m2|m²|"
    r"metri patrati|metri cubi|tone|kg)\b"
)
TIME_OR_DATE_RE = re.compile(
    r"\b(?:ora\s*)?\d{1,2}[:.]\d{2}\b|\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b"
)
SENTENCE_BOUNDARY_RE = re.compile(
    r"(?<=[.!?])\s+(?=[A-ZĂÂÎȘȚ0-9„\"«])"
)
LIST_START_RE = re.compile(r"^\s*(?:[-*•▪✔☑]|\d+[.)])\s*")


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_marks = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return re.sub(r"\s+", " ", without_marks).strip()


def split_blocks(text: str) -> list[tuple[str, bool]]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]*([✔☑•▪])\s*", r"\n\1 ", text)
    text = re.sub(r";\s*[-–—]\s+", "\n- ", text)

    blocks: list[tuple[str, bool]] = []
    current: list[str] = []
    current_is_list = False

    def flush() -> None:
        nonlocal current, current_is_list
        value = " ".join(part.strip() for part in current if part.strip()).strip()
        if value:
            blocks.append((value, current_is_list))
        current = []
        current_is_list = False

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        match = LIST_START_RE.match(stripped)
        if match:
            flush()
            current_is_list = True
            current.append(stripped[match.end():])
        elif current:
            current.append(stripped)
        else:
            current.append(stripped)
    flush()

    sentence_blocks: list[tuple[str, bool]] = []
    for block, is_list_item in blocks:
        if is_list_item:
            sentence_blocks.append((block, True))
            continue
        sentence_blocks.extend(
            (sentence.strip(), False)
            for sentence in SENTENCE_BOUNDARY_RE.split(block)
            if sentence.strip()
        )
    return sentence_blocks


def analyze_article(row: dict[str, str]) -> dict[str, object]:
    title = row.get("titlu", "") or ""
    body = next(
        (
            row.get(field, "")
            for field in ("continut_curatat", "continut", "full_description", "descriere")
            if row.get(field)
        ),
        "",
    )
    text = f"{title}\n{body}"
    normalized_text = normalize(text)
    normalized_title = normalize(title)
    is_archive_page = bool(ARCHIVE_TITLE_RE.search(normalized_title))
    blocks = split_blocks(body)

    evidence: list[dict[str, object]] = []
    list_items: list[dict[str, object]] = []
    for block, is_list_item in blocks:
        normalized_block = normalize(block)
        has_vegetation = any(term in normalized_block for term in VEGETATION_TERMS)
        has_action = any(term in normalized_block for term in FIRE_ACTION_TERMS)
        has_structural = any(term in normalized_block for term in STRUCTURAL_TERMS)
        has_location = bool(LOCATION_RE.search(normalized_block))
        has_fire_description = "incendiu de vegetatie" in normalized_block
        has_event_action = has_action or (has_fire_description and has_location)
        has_detail = bool(
            MEASURE_RE.search(normalized_block)
            or TIME_OR_DATE_RE.search(normalized_block)
        )
        claim = {
            "text": block,
            "vegetation": has_vegetation,
            "fire_action": has_event_action,
            "structural": has_structural,
            "location_anchor": has_location,
            "measured_or_timed": has_detail,
            "individually_mapped": (
                has_vegetation and has_event_action and has_location and has_detail
            ),
        }
        if has_vegetation or (has_action and has_structural):
            evidence.append(claim)
        if is_list_item:
            list_items.append(claim)

    event_evidence = [
        claim
        for claim in evidence
        if claim["vegetation"] and claim["fire_action"]
    ]
    mapped_list_items = [
        item
        for item in list_items
        if item["vegetation"] and item["fire_action"] and item["individually_mapped"]
    ]
    has_count = (
        any(term in normalized_text for term in COUNT_TERMS)
        or any(term in normalized_text for term in AGGREGATE_TERMS)
        or bool(re.search(r"\b\d+\s+(?:de\s+)?incendii?\b", normalized_text))
    )
    aggregate_risk = has_count and (
        len(mapped_list_items) != len([item for item in list_items if item["vegetation"]])
        or not list_items
    )
    followup_risk = any(term in normalized_text for term in FOLLOWUP_TERMS)
    furniture = any(term in normalized_text for term in FURNITURE_TERMS)
    structural_only_risk = any(
        claim["structural"] and claim["fire_action"] for claim in evidence
    ) and not event_evidence
    title_context_review = bool(TITLE_FIRE_RE.search(normalized_title)) and (
        any(term in normalized_text for term in VEGETATION_TERMS)
        or has_count
        or bool(MEASURE_RE.search(normalized_text))
    )
    if normalized_title.startswith(("prevenirea", "prevenire", "primarii", "cod rosu")):
        title_context_review = False

    flags = []
    if event_evidence:
        flags.append("vegetation-fire evidence")
    if len(event_evidence) > 1 or len(mapped_list_items) > 1:
        flags.append("multiple-event review")
    if aggregate_risk:
        flags.append("aggregate/mapping review")
    if followup_risk:
        flags.append("possible update/follow-up")
    if structural_only_risk:
        flags.append("possible structural-only fire")
    if furniture:
        flags.append("possible page furniture")
    if is_archive_page:
        flags.append("archive page")
    if not event_evidence and not structural_only_risk:
        flags.append("no clear event claim")

    return {
        "candidate": bool(
            not is_archive_page
            and (event_evidence or structural_only_risk or title_context_review)
        ),
        "flags": flags,
        "evidence": evidence,
        "list_item_count": len(list_items),
        "mapped_list_item_count": len(mapped_list_items),
        "aggregate_risk": aggregate_risk,
        "followup_risk": followup_risk,
    }


def read_rows(path: Path) -> list[dict[str, str]]:
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                return list(csv.DictReader(handle))
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Unable to decode CSV: {path}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract local evidence blocks and review flags; never makes final inclusion decisions."
    )
    parser.add_argument("source_csv", type=Path)
    parser.add_argument("--all", action="store_true", help="Print all articles, not just candidates.")
    parser.add_argument("--limit", type=int, default=0, help="Limit printed articles (0 means no limit).")
    parser.add_argument("--from-row", type=int, default=1, help="First 1-based source data row to scan.")
    parser.add_argument("--to-row", type=int, default=0, help="Last 1-based source data row to scan (0 means all).")
    args = parser.parse_args()

    rows = read_rows(args.source_csv)
    printed = 0
    for index, row in enumerate(rows, start=1):
        if index < args.from_row or (args.to_row and index > args.to_row):
            continue
        result = analyze_article(row)
        if not args.all and not result["candidate"]:
            continue
        printed += 1
        if args.limit and printed > args.limit:
            break
        print(f"\n[{index}] {row.get('data_publicare_iso', '')} | {row.get('titlu', '')}")
        print("Flags:", ", ".join(result["flags"]))
        for claim in result["evidence"]:
            text = re.sub(r"\s+", " ", str(claim["text"]))
            print(
                "  EVIDENCE:",
                f"mapped={claim['individually_mapped']}",
                text[:700],
            )
    scanned = sum(
        1
        for index in range(1, len(rows) + 1)
        if index >= args.from_row and (not args.to_row or index <= args.to_row)
    )
    print(f"\nArticles scanned: {scanned}; candidates printed: {min(printed, args.limit) if args.limit else printed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
