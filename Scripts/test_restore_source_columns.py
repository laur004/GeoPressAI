import csv
import tempfile
import unittest
from pathlib import Path

from enrich_county_events import ARTICLE_FIELDS, OUTPUT_FIELDS
from weather_enrichment import WEATHER_FIELDS
from restore_source_columns import restore_file


class RestoreSourceColumnsTests(unittest.TestCase):
    def test_restores_original_article_columns_from_source_row(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            sources = root / "articole_colectate"
            sources.mkdir()
            source_fields = list(ARTICLE_FIELDS)
            article = {
                "data_publicare": "2024-01-03",
                "titlu": "Incendiu",
                "descriere": "Descriere originală",
                "link": "https://example.test/fire",
                "thumbnail": "https://example.test/image.jpg",
                "full_description": "Text integral",
                "continut": "Articol integral despre incendiu.",
                "data_publicare_iso": "2024-01-03",
                "sursa": "gazeta",
                "judet_sursa": "Iași",
            }
            with (sources / "gazeta_incendii.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as source_file:
                writer = csv.DictWriter(source_file, fieldnames=source_fields)
                writer.writeheader()
                writer.writerow(article)

            final_path = root / "county_final.csv"
            with final_path.open("w", encoding="utf-8-sig", newline="") as final_file:
                writer = csv.DictWriter(
                    final_file,
                    fieldnames=[
                        "id_eveniment",
                        "sursa",
                        "rand_sursa",
                        "link",
                        "titlu",
                        "data_publicare",
                        "data_eveniment",
                        "weather_precision",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id_eveniment": "gazeta-1-01",
                        "sursa": "gazeta",
                        "rand_sursa": "1",
                        "link": article["link"],
                        "titlu": article["titlu"],
                        "data_publicare": article["data_publicare"],
                        "data_eveniment": "2024-01-02",
                        "weather_precision": "cell",
                    }
                )

            restored_path, changed = restore_file(final_path, sources)
            with restored_path.open(encoding="utf-8-sig", newline="") as restored_file:
                reader = csv.DictReader(restored_file)
                restored = next(reader)
                fields = reader.fieldnames or []

            self.assertEqual(fields[: len(ARTICLE_FIELDS)], ARTICLE_FIELDS)
            self.assertEqual(fields, [*OUTPUT_FIELDS, *WEATHER_FIELDS])
            self.assertEqual(
                [restored[field] for field in ARTICLE_FIELDS],
                [article[field] for field in ARTICLE_FIELDS],
            )
            self.assertEqual(restored["data_eveniment"], "2024-01-02")
            self.assertEqual(restored["weather_precision"], "cell")
            self.assertTrue(changed)
            idempotent_path, changed_again = restore_file(restored_path, sources)
            self.assertEqual(idempotent_path, restored_path)
            self.assertFalse(changed_again)

    def test_restore_refuses_source_link_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            sources = root / "sources"
            sources.mkdir()
            article = {field: "" for field in ARTICLE_FIELDS}
            article.update(
                {
                    "sursa": "gazeta",
                    "link": "https://example.test/source",
                }
            )
            with (sources / "gazeta_incendii.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as source_file:
                writer = csv.DictWriter(source_file, fieldnames=ARTICLE_FIELDS)
                writer.writeheader()
                writer.writerow(article)
            final_path = root / "wrong_link.csv"
            with final_path.open("w", encoding="utf-8-sig", newline="") as final_file:
                writer = csv.DictWriter(
                    final_file, fieldnames=["id_eveniment", "sursa", "rand_sursa", "link"]
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id_eveniment": "gazeta-1-01",
                        "sursa": "gazeta",
                        "rand_sursa": "1",
                        "link": "https://example.test/not-source",
                    }
                )

            with self.assertRaisesRegex(ValueError, "Source link mismatch"):
                restore_file(final_path, sources)

    def test_inline_article_columns_normalize_extra_fields_without_source_lookup(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            final_path = root / "county_final.csv"
            original = {field: "" for field in ARTICLE_FIELDS}
            original.update(
                {
                    "data_publicare": "2024-01-03",
                    "titlu": "Fire",
                    "link": "https://example.test/fire",
                    "continut": "Original article text",
                    "sursa": "gazeta",
                    "judet_sursa": "Iași",
                }
            )
            extra_fields = ["judet_eveniment", "rezumat_eveniment", "fwi"]
            with final_path.open("w", encoding="utf-8-sig", newline="") as output_file:
                writer = csv.DictWriter(
                    output_file,
                    fieldnames=[*ARTICLE_FIELDS, "id_eveniment", *extra_fields],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        **original,
                        "id_eveniment": "gazeta-1-01",
                        "judet_eveniment": "Iași",
                        "rezumat_eveniment": "One fire",
                        "fwi": "12.3",
                    }
                )

            restored_path, changed = restore_file(final_path, root / "missing_sources")
            with restored_path.open(encoding="utf-8-sig", newline="") as restored_file:
                reader = csv.DictReader(restored_file)
                restored = next(reader)
                fields = reader.fieldnames or []
            self.assertTrue(changed)
            self.assertEqual(fields, [*OUTPUT_FIELDS, *WEATHER_FIELDS])
            self.assertNotIn("judet_eveniment", fields)
            self.assertNotIn("rezumat_eveniment", fields)
            self.assertEqual(restored["fwi"], "12.3")


if __name__ == "__main__":
    unittest.main()
