import unittest
import csv
import tempfile
from pathlib import Path
from unittest.mock import patch

import run_county_pipeline


class RunAllCountiesTests(unittest.TestCase):
    @patch("run_county_pipeline.run_county_pipeline")
    def test_runs_each_existing_county_in_assignment_order(self, run_county):
        run_county.side_effect = (
            lambda county, limit=None, output_dir=None: Path(county)
        )
        output_dir = Path("separate-model-run")

        results = run_county_pipeline.run_all_counties(
            limit=2,
            output_dir=output_dir,
        )

        self.assertEqual(
            results,
            [Path(county) for county in run_county_pipeline.COUNTY_ORDER],
        )
        self.assertEqual(run_county.call_count, len(run_county_pipeline.COUNTY_ORDER))
        self.assertTrue(all(call.kwargs["limit"] == 2 for call in run_county.call_args_list))
        self.assertTrue(
            all(call.kwargs["output_dir"] == output_dir for call in run_county.call_args_list)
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


if __name__ == "__main__":
    unittest.main()
