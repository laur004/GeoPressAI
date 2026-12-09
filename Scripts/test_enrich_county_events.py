import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch

from enrich_county_events import (
    ARTICLE_FIELDS,
    CAUSE_CATEGORIES,
    CONFIDENCE_LEVELS,
    ENTITY_SCHEMA,
    MINIMUM_EVENT_FIELDS,
    OllamaClient,
    OUTPUT_FIELDS,
    _make_output_row,
    _normalize_event_date,
    build_output_fields,
    create_ollama_client,
    enrich_county,
    extract_event_entities,
    normalize_commune,
    validate_entities,
)
from weather_enrichment import WEATHER_FIELDS


def valid_entities():
    return {
        "data_eveniment": "2024-06-01",
        "data_sigura": True,
        "judet": "Tulcea",
        "localitate": "Isaccea",
        "comuna": None,
        "locatie_specifica": None,
        "tip_eveniment": "vegetatie",
        "tip_vegetatie": "miriste",
        "suprafata_mp": 12000,
        "cauza_categorie": "ardere_vegetatie_resturi",
        "cauza_umana": True,
        "pagube": [],
        "raniti": None,
        "decese": None,
        "evacuati": None,
        "incredere": "ridicata",
        "citat_cauza": "ardere a miriștii",
        "citat_suprafata": "1,2 hectare",
    }


class EventSchemaTests(unittest.TestCase):
    def test_confidence_and_cause_categories_are_enums(self):
        self.assertEqual(CONFIDENCE_LEVELS, ("ridicata", "medie", "scazuta"))
        self.assertIn("efect_solar", CAUSE_CATEGORIES)
        self.assertNotIn("autoaprindere", CAUSE_CATEGORIES)
        self.assertIn("necunoscuta", CAUSE_CATEGORIES)

    def test_pipeline_output_schema_is_fixed_for_all_input_shapes(self):
        multi_fields = [*ARTICLE_FIELDS, *MINIMUM_EVENT_FIELDS]
        self.assertEqual(len(OUTPUT_FIELDS) + len(WEATHER_FIELDS), 48)
        self.assertEqual(
            build_output_fields(ARTICLE_FIELDS),
            build_output_fields(multi_fields),
        )

    def test_validate_entities_rejects_unknown_enum_values(self):
        entities = valid_entities()
        entities["incredere"] = "0.9"
        with self.assertRaisesRegex(ValueError, "Invalid incredere"):
            validate_entities(entities)

        entities = valid_entities()
        entities["cauza_categorie"] = "null"
        with self.assertRaisesRegex(ValueError, "Invalid cauza_categorie"):
            validate_entities(entities)

    def test_normalize_event_date_accepts_iso_datetime_and_romanian_month(self):
        self.assertEqual(_normalize_event_date("2026-08-17"), "2026-08-17")
        self.assertEqual(
            _normalize_event_date("2026-08-17T11:15:00"),
            "2026-08-17",
        )
        self.assertEqual(_normalize_event_date("17 august 2026"), "2026-08-17")
        self.assertEqual(_normalize_event_date("6 APRILIE 2019"), "2019-04-06")

    def test_normalize_event_date_rejects_invalid_calendar_dates(self):
        with self.assertRaisesRegex(ValueError, "valid Romanian calendar date"):
            _normalize_event_date("31 februarie 2026")

    def test_extraction_normalizes_romanian_event_date_before_validation(self):
        entities = valid_entities()
        entities["data_eveniment"] = "17 august 2026"
        client = Mock()
        client.extract.return_value = json.dumps(entities, ensure_ascii=False)

        result = extract_event_entities(
            client,
            {"id_eveniment": "test-event"},
            {"continut": "Articol de test."},
        )

        self.assertEqual(result["data_eveniment"], "2026-08-17")

    def test_duplicate_locality_is_not_inferred_as_commune(self):
        entities = {"localitate": "Buceș", "comuna": "Buceș"}
        normalize_commune(entities, "Incendiul a izbucnit în zona Buceș.")
        self.assertIsNone(entities["comuna"])

        explicit = {"localitate": "Buceș", "comuna": "Buceș"}
        normalize_commune(explicit, "Incendiul a izbucnit în comuna Buceș.")
        self.assertEqual(explicit["comuna"], "Buceș")

    def test_ollama_client_posts_schema_to_local_api(self):
        response = Mock()
        response.ok = True
        response.json.return_value = {
            "message": {
                "content": json.dumps(valid_entities(), ensure_ascii=False)
            },
            "done_reason": "stop",
        }
        session = Mock()
        session.post.return_value = response
        client = OllamaClient(
            base_url="http://127.0.0.1:11434",
            model="gpt-oss:20b",
            num_ctx=8192,
            num_predict=4096,
            think="low",
            session=session,
        )

        result = extract_event_entities(
            client,
            {"id_eveniment": "source-1-01", "localitate_eveniment": "Isaccea"},
            {
                "data_publicare": "2024-06-02",
                "continut": "Miriștea a ars în Isaccea.",
            },
        )

        self.assertEqual(result["cauza_categorie"], "ardere_vegetatie_resturi")
        request = session.post.call_args.kwargs
        self.assertEqual(
            session.post.call_args.args[0],
            "http://127.0.0.1:11434/api/chat",
        )
        self.assertEqual(request["json"]["model"], "gpt-oss:20b")
        self.assertEqual(request["json"]["format"], ENTITY_SCHEMA)
        self.assertEqual(request["json"]["options"]["num_ctx"], 8192)
        self.assertEqual(request["json"]["options"]["num_predict"], 4096)
        self.assertEqual(request["timeout"], (10, 900))

    def test_ollama_client_rejects_truncated_completion(self):
        response = Mock()
        response.ok = True
        response.json.return_value = {
            "message": {"content": ""},
            "done_reason": "length",
        }
        session = Mock()
        session.post.return_value = response
        client = OllamaClient(
            base_url="http://127.0.0.1:11434",
            model="gpt-oss:20b",
            num_ctx=8192,
            num_predict=4096,
            think="low",
            session=session,
        )
        with self.assertRaisesRegex(RuntimeError, "raise OLLAMA_NUM_PREDICT"):
            client.extract("prompt", ENTITY_SCHEMA, "source-1-01")

    @patch("enrich_county_events.OLLAMA_BASE_URL", "https://example.com")
    def test_ollama_client_refuses_remote_endpoints(self):
        with self.assertRaisesRegex(ValueError, "local Ollama server"):
            create_ollama_client()

    def test_output_row_uses_source_metadata_and_serializes_damage_list(self):
        event = {"id_eveniment": "tribuna-1-01", "sursa": "tribuna", "rand_sursa": "1"}
        source = {
            "link": "https://example.test/article",
            "titlu": "Fire article",
            "data_publicare": "2024-06-02",
        }
        row = _make_output_row(event, source, valid_entities())
        self.assertEqual(list(row), OUTPUT_FIELDS)
        self.assertEqual(row["data_publicare"], "2024-06-02")
        self.assertEqual(row["pagube"], "[]")
        self.assertEqual(row["data_sigura"], "true")
        self.assertEqual(row["precizie_geocodare"], "")
        self.assertEqual([field for field in ARTICLE_FIELDS if field in row], ARTICLE_FIELDS)

    def test_county_enrichment_resumes_by_event_id_and_checks_source_link(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "input"
            sources = root / "sources"
            outputs = root / "outputs"
            inputs.mkdir()
            sources.mkdir()
            event_path = inputs / "tulcea_incendii.csv"
            with event_path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=[
                        "id_eveniment",
                        "sursa",
                        "rand_sursa",
                        "link_articol",
                        "judet_eveniment",
                        "localitate_eveniment",
                        "data_eveniment",
                        "precizie_data",
                        "nota_data",
                        "rezumat_eveniment",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id_eveniment": "radio-1-01",
                        "sursa": "radio",
                        "rand_sursa": "1",
                        "link_articol": "https://example.test/article",
                        "judet_eveniment": "Tulcea",
                        "localitate_eveniment": "Isaccea",
                        "data_eveniment": "2024-06-01",
                        "precizie_data": "explicit",
                        "nota_data": "",
                        "rezumat_eveniment": "Un incendiu de miriște în Isaccea.",
                    }
                )
            with (sources / "radio_incendii.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as f:
                writer = csv.DictWriter(
                    f, fieldnames=["link", "titlu", "data_publicare", "continut"]
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "link": "https://example.test/article",
                        "titlu": "Fire",
                        "data_publicare": "2024-06-02",
                        "continut": "Miriștea a ars.",
                    }
                )

            entities = valid_entities()
            with patch(
                "enrich_county_events.extract_event_entities",
                return_value=entities,
            ) as extract:
                output_path = enrich_county(
                    "tulcea",
                    Mock(),
                    input_dir=inputs,
                    source_dir=sources,
                    output_dir=outputs,
                )
                enrich_county(
                    "tulcea",
                    Mock(),
                    input_dir=inputs,
                    source_dir=sources,
                    output_dir=outputs,
                )
            with output_path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["id_eveniment"], "radio-1-01")
            self.assertEqual(rows[0]["cauza_categorie"], "ardere_vegetatie_resturi")
            self.assertEqual(rows[0]["continut"], "Miriștea a ars.")
            self.assertEqual(rows[0]["judet_sursa"], "")
            self.assertEqual(len(reader.fieldnames or []), len(OUTPUT_FIELDS))
            extract.assert_called_once()

    def test_article_columns_plus_event_fields_enriches_without_source_lookup(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "input"
            sources = root / "sources"
            outputs = root / "outputs"
            inputs.mkdir()
            sources.mkdir()
            event_path = inputs / "iasi_incendii.csv"
            fields = [*ARTICLE_FIELDS, *MINIMUM_EVENT_FIELDS]
            row = {
                "data_publicare": "2024-06-02",
                "titlu": "Incendiu la Isaccea",
                "descriere": "Descriere originală",
                "link": "https://example.test/iasi",
                "thumbnail": "https://example.test/image.jpg",
                "full_description": "Text integral original",
                "continut": "Miriștea a ars în Isaccea.",
                "data_publicare_iso": "2024-06-02",
                "sursa": "gazeta-iasi",
                "judet_sursa": "Iași",
                "id_eveniment": "gazeta-iasi-22-01",
                "judet_eveniment": "Iași",
                "localitate_eveniment": "Isaccea",
                "data_eveniment": "2024-06-01",
                "precizie_data": "explicit",
                "nota_data": "",
                "rezumat_eveniment": "Un singur incendiu de miriște în Isaccea.",
            }
            with event_path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerow(row)

            with patch(
                "enrich_county_events.extract_event_entities",
                return_value=valid_entities(),
            ) as extract:
                output_path = enrich_county(
                    "iasi",
                    Mock(),
                    input_dir=inputs,
                    source_dir=sources,
                    output_dir=outputs,
                )

            with output_path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                output = next(reader)
                output_fields = reader.fieldnames or []
            self.assertEqual(
                [output[field] for field in ARTICLE_FIELDS],
                [row[field] for field in ARTICLE_FIELDS],
            )
            self.assertEqual(output["id_eveniment"], row["id_eveniment"])
            self.assertEqual(output["data_eveniment"], row["data_eveniment"])
            self.assertEqual(output["judet"], "Iași")
            self.assertEqual(output["localitate"], "Isaccea")
            self.assertTrue(set(ARTICLE_FIELDS).issubset(output_fields))
            self.assertEqual(output_fields[: len(ARTICLE_FIELDS)], ARTICLE_FIELDS)
            extract.assert_called_once()

    def test_original_article_columns_are_accepted_as_single_fire_rows(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "input"
            inputs.mkdir()
            event_path = inputs / "iasi_incendii.csv"
            row = {field: "" for field in ARTICLE_FIELDS}
            row.update(
                {
                    "sursa": "gazeta-iasi",
                    "link": "https://example.test/iasi",
                    "continut": "Articol despre un singur incendiu.",
                }
            )
            with event_path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=ARTICLE_FIELDS)
                writer.writeheader()
                writer.writerow(row)

            with patch(
                "enrich_county_events.extract_event_entities",
                return_value=valid_entities(),
            ) as extract:
                output_path = enrich_county(
                    "iasi",
                    Mock(),
                    input_dir=inputs,
                    source_dir=root / "sources",
                    output_dir=root / "outputs",
                )
            with output_path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                result = next(reader)
                output_fields = reader.fieldnames or []
            self.assertTrue(result["id_eveniment"].startswith("single-gazeta-iasi-"))
            self.assertEqual(result["continut"], "Articol despre un singur incendiu.")
            self.assertEqual(output_fields[: len(ARTICLE_FIELDS)], ARTICLE_FIELDS)
            self.assertEqual(extract.call_count, 1)

    def test_single_and_multi_article_files_combine_to_one_enriched_csv(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "input"
            sources = root / "sources"
            outputs = root / "outputs"
            inputs.mkdir()
            sources.mkdir()
            single_article = {
                "data_publicare": "2024-06-02",
                "titlu": "Single fire",
                "descriere": "Description one",
                "link": "https://example.test/single",
                "thumbnail": "",
                "full_description": "Full single article",
                "continut": "A single fire in Isaccea.",
                "data_publicare_iso": "2024-06-02",
                "sursa": "gazeta-iasi",
                "judet_sursa": "Iași",
            }
            single_path = inputs / "iasi_incendii.csv"
            with single_path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=ARTICLE_FIELDS)
                writer.writeheader()
                writer.writerow(single_article)

            multi_fields = [*ARTICLE_FIELDS, *MINIMUM_EVENT_FIELDS]
            multi_path = inputs / "iasi_incendii_multi.csv"
            multi_rows = [
                {
                    **single_article,
                    "titlu": "Two fires",
                    "link": "https://example.test/multi",
                    "continut": "Two individual fires in Iași.",
                    "id_eveniment": "gazeta-iasi-22-01",
                    "judet_eveniment": "Iași",
                    "localitate_eveniment": "Isaccea",
                    "data_eveniment": "2024-06-01",
                    "precizie_data": "explicit",
                    "nota_data": "",
                    "rezumat_eveniment": "First individually described fire.",
                },
                {
                    **single_article,
                    "titlu": "Two fires",
                    "link": "https://example.test/multi",
                    "continut": "Two individual fires in Iași.",
                    "id_eveniment": "gazeta-iasi-22-02",
                    "judet_eveniment": "Iași",
                    "localitate_eveniment": "Tomești",
                    "data_eveniment": "2024-06-01",
                    "precizie_data": "explicit",
                    "nota_data": "",
                    "rezumat_eveniment": "Second individually described fire.",
                },
            ]
            with multi_path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=multi_fields)
                writer.writeheader()
                writer.writerows(multi_rows)

            with patch(
                "enrich_county_events.extract_event_entities",
                return_value=valid_entities(),
            ) as extract:
                output_path = enrich_county(
                    "iasi",
                    Mock(),
                    input_dir=inputs,
                    source_dir=sources,
                    output_dir=outputs,
                )

            with output_path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                output_fields = reader.fieldnames or []
            self.assertEqual(len(rows), 3)
            self.assertEqual(output_fields[: len(ARTICLE_FIELDS)], ARTICLE_FIELDS)
            self.assertEqual(rows[1]["id_eveniment"], "gazeta-iasi-22-01")
            self.assertEqual(rows[2]["id_eveniment"], "gazeta-iasi-22-02")
            self.assertEqual(rows[1]["continut"], rows[2]["continut"])
            self.assertEqual(output_fields, OUTPUT_FIELDS)
            self.assertNotEqual(
                extract.call_args_list[1].args[1]["rezumat_eveniment"],
                extract.call_args_list[2].args[1]["rezumat_eveniment"],
            )
            self.assertEqual(extract.call_count, 3)

    def test_article_cannot_be_in_single_and_multi_input(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "input"
            inputs.mkdir()
            article = {
                "data_publicare": "",
                "titlu": "One article",
                "descriere": "",
                "link": "https://example.test/same",
                "thumbnail": "",
                "full_description": "",
                "continut": "Article body",
                "data_publicare_iso": "",
                "sursa": "gazeta-iasi",
                "judet_sursa": "Iași",
            }
            with (inputs / "iasi_incendii.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as f:
                writer = csv.DictWriter(f, fieldnames=ARTICLE_FIELDS)
                writer.writeheader()
                writer.writerow(article)
            multi_fields = [*ARTICLE_FIELDS, *MINIMUM_EVENT_FIELDS]
            with (inputs / "iasi_incendii_multi.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as f:
                writer = csv.DictWriter(f, fieldnames=multi_fields)
                writer.writeheader()
                writer.writerow(
                    {
                        **article,
                        "id_eveniment": "gazeta-iasi-1-01",
                        "judet_eveniment": "Iași",
                        "localitate_eveniment": "Isaccea",
                        "data_eveniment": "",
                        "precizie_data": "unknown",
                        "nota_data": "",
                        "rezumat_eveniment": "One fire",
                    }
                )
            with self.assertRaisesRegex(ValueError, "appears in both"):
                enrich_county(
                    "iasi",
                    Mock(),
                    input_dir=inputs,
                    source_dir=root / "sources",
                    output_dir=root / "outputs",
                )


if __name__ == "__main__":
    unittest.main()
