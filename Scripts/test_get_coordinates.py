import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from getCoordinates import geolocate


class GeocodePrecisionTests(unittest.TestCase):
    @patch("getCoordinates._geocode")
    def test_specific_location_uses_precis(self, geocode):
        geocode.return_value = SimpleNamespace(latitude=45.0, longitude=26.0)
        row = pd.Series(
            {
                "judet": "Prahova",
                "localitate": "Mizil",
                "comuna": None,
                "locatie_specifica": "strada Principală",
            }
        )

        self.assertEqual(geolocate(row), (45.0, 26.0, "precis"))
        geocode.assert_called_once()

    @patch("getCoordinates._geocode")
    def test_settlement_fallback_uses_sat(self, geocode):
        geocode.return_value = SimpleNamespace(latitude=45.0, longitude=26.0)
        row = pd.Series(
            {
                "judet": "Prahova",
                "localitate": None,
                "comuna": "Mizil",
                "locatie_specifica": None,
            }
        )

        self.assertEqual(geolocate(row), (45.0, 26.0, "sat"))

    def test_missing_settlement_uses_eroare_without_request(self):
        row = pd.Series(
            {
                "judet": "Prahova",
                "localitate": None,
                "comuna": None,
                "locatie_specifica": "strada Principală",
            }
        )
        with patch("getCoordinates._geocode") as geocode:
            self.assertEqual(geolocate(row), (None, None, "eroare"))
            geocode.assert_not_called()


if __name__ == "__main__":
    unittest.main()
