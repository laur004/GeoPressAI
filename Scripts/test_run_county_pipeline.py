import unittest
import csv
import tempfile
from pathlib import Path
from unittest.mock import patch

import run_county_pipeline


class RunAllCountiesTests(unittest.TestCase):
    @patch("run_county_pipeline.run_county_pipeline")
    @patch("run_county_pipeline._prepare_county_inputs")
    def test_all_discovers_inputs_and_skips_matching_results_in_both_dirs(
        self, prepare_inputs, run_county
    ):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            inputs = root / "input"
            v1_output = root / "v1"
            v2_output = root / "v2"
            requested_output = root / "requested"
            for directory in (inputs, v1_output, v2_output):
                directory.mkdir()

            for county in ("alpha", "beta", "gamma"):
                (inputs / f"{county}_incendii.csv").touch()
            (inputs / "ignored.csv").touch()
            (inputs / "alpha_incendii_multi.csv").touch()

            prepare_inputs.side_effect = lambda path, *_: (
                [{"id_eveniment": f"{path.stem[:-9]}-event"}],
                [],
            )

            def write_existing_final(path, event_id):
                row = {field: "" for field in run_county_pipeline.FINAL_FIELDS}
                row.update(
                    {
                        "id_eveniment": event_id,
                        "data_sigura": "false",
                        "incredere": "medie",
                        "cauza_categorie": "necunoscuta",
                        "precizie_geocodare": "eroare",
                        "weather_precision": "none",
                    }
                )
                with path.open("w", encoding="utf-8-sig", newline="") as output_file:
                    writer = csv.DictWriter(
                        output_file,
                        fieldnames=run_county_pipeline.FINAL_FIELDS,
                    )
                    writer.writeheader()
                    writer.writerow(row)

            write_existing_final(v1_output / "alpha_final.csv", "alpha-event")
            write_existing_final(v2_output / "beta_final.csv", "beta-event")
            run_county.side_effect = (
                lambda county, limit=None, output_dir=None: output_dir
                / f"{county}_final.csv"
            )

            with (
                patch.object(run_county_pipeline, "INPUT_DIR", inputs),
                patch.object(
                    run_county_pipeline,
                    "OUTPUT_DIRS_TO_CHECK",
                    (v1_output, v2_output),
                ),
            ):
                results = run_county_pipeline.run_all_counties(
                    limit=2,
                    output_dir=requested_output,
                )

            self.assertEqual(
                results,
                [
                    v1_output / "alpha_final.csv",
                    v2_output / "beta_final.csv",
                    requested_output / "gamma_final.csv",
                ],
            )
            run_county.assert_called_once_with(
                "gamma",
                limit=2,
                output_dir=requested_output,
            )
            self.assertEqual(
                [call.args[0].name for call in prepare_inputs.call_args_list],
                ["alpha_incendii.csv", "beta_incendii.csv", "gamma_incendii.csv"],
            )

    def test_geocoding_checkpoint_with_extra_columns_is_not_reused(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "county_geocoded.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as output_file:
                writer = csv.DictWriter(
                    output_file,
                    fieldnames=[
                        "id_eveniment",
                        "latitudine",
                        "longitudine",
                        "precizie_geocodare",
                        "old_cleaning_note",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id_eveniment": "event-1",
                        "latitudine": "46",
                        "longitudine": "25",
                        "precizie_geocodare": "sat",
                        "old_cleaning_note": "extra",
                    }
                )

            self.assertFalse(
                run_county_pipeline._has_matching_geocoded_file(
                    path,
                    ["event-1"],
                    {
                        "id_eveniment",
                        "latitudine",
                        "longitudine",
                        "precizie_geocodare",
                    },
                )
            )

    def test_weather_checkpoint_can_be_reused_and_final_drops_event_annotations(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            weather_path = root / "county_weather.csv"
            final_path = root / "county_final.csv"
            fields = [
                *run_county_pipeline.FINAL_FIELDS,
                "judet_eveniment",
                "localitate_eveniment",
                "precizie_data",
                "nota_data",
                "rezumat_eveniment",
            ]
            row = {field: "" for field in fields}
            row.update(
                {
                    "id_eveniment": "event-1",
                    "judet_eveniment": "Galati",
                    "rezumat_eveniment": "Event context",
                }
            )
            with weather_path.open("w", encoding="utf-8-sig", newline="") as output_file:
                writer = csv.DictWriter(output_file, fieldnames=fields)
                writer.writeheader()
                writer.writerow(row)

            self.assertTrue(
                run_county_pipeline._has_matching_weather_file(
                    weather_path,
                    ["event-1"],
                    set(fields),
                )
            )
            run_county_pipeline._write_fixed_final_output(weather_path, final_path)

            with final_path.open(encoding="utf-8-sig", newline="") as output_file:
                reader = csv.DictReader(output_file)
                final_row = next(reader)
                self.assertEqual(reader.fieldnames, run_county_pipeline.FINAL_FIELDS)
            self.assertEqual(final_row["id_eveniment"], "event-1")


if __name__ == "__main__":
    unittest.main()
