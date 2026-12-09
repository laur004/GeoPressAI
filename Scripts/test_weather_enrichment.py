import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from weather_enrichment import (
    _polygon_centroid,
    _fwi_for_day,
    effis_fwi_class,
    weather_for_event,
)


class WeatherEnrichmentTests(unittest.TestCase):
    def test_effis_class_thresholds(self):
        self.assertEqual(effis_fwi_class(0), "low")
        self.assertEqual(effis_fwi_class(11.2), "moderate")
        self.assertEqual(effis_fwi_class(21.3), "high")
        self.assertEqual(effis_fwi_class(38), "very_high")
        self.assertEqual(effis_fwi_class(50), "extreme")
        self.assertEqual(effis_fwi_class(70), "extreme")
        self.assertEqual(effis_fwi_class(70.01), "very_extreme")
        self.assertIsNone(effis_fwi_class(None))

    def test_polygon_centroid_uses_geojson_lon_lat_order(self):
        square = [
            [
                [24.0, 46.0],
                [26.0, 46.0],
                [26.0, 48.0],
                [24.0, 48.0],
                [24.0, 46.0],
            ]
        ]
        longitude, latitude = _polygon_centroid([square])
        self.assertAlmostEqual(longitude, 25.0)
        self.assertAlmostEqual(latitude, 47.0)

    def test_fwi_chain_returns_d0_value_from_noon_weather(self):
        event_day = date(2024, 1, 3)
        hourly = {}
        start = datetime(2023, 12, 31, tzinfo=timezone.utc)
        end = datetime(2024, 1, 4, 23, tzinfo=timezone.utc)
        current = start
        while current <= end:
            hourly[current] = {
                "temperature_2m": 10.0,
                "relative_humidity_2m": 50.0,
                "wind_speed_10m": 20.0,
                "precipitation": 0.0,
            }
            current += timedelta(hours=1)

        result = _fwi_for_day(hourly, event_day)
        self.assertIsNotNone(result)
        self.assertGreaterEqual(result, 0)

    def test_no_date_or_county_skips_weather_requests(self):
        fetcher = Mock()
        weather = weather_for_event(
            {
                "data_eveniment": "",
                "judet": "Hunedoara",
                "latitudine": "46",
                "longitudine": "23",
            },
            {"hunedoara": (23.0, 46.0)},
            fetcher=fetcher,
        )
        self.assertEqual(weather["weather_precision"], "none")
        self.assertEqual(weather["fwi"], "")
        fetcher.assert_not_called()

    def test_county_fallback_emits_weather_without_cell_coordinates(self):
        event_day = date(2024, 1, 3)
        centroid = (23.0, 46.0)
        calls = []

        def fake_fetcher(
            latitude,
            longitude,
            start_date,
            end_date,
            *,
            hourly,
            daily,
            timezone_name,
        ):
            calls.append((hourly, daily, timezone_name))
            if daily:
                days = []
                current = start_date
                while current <= end_date:
                    days.append(current.isoformat())
                    current += timedelta(days=1)
                precipitation = [3.0 if value == event_day.isoformat() else 0.5 for value in days]
                return {
                    "daily": {
                        "time": days,
                        "temperature_2m_max": [12.0] * len(days),
                        "temperature_2m_min": [1.0] * len(days),
                        "precipitation_sum": precipitation,
                    }
                }

            hours = []
            temperatures = []
            humidities = []
            winds = []
            precip = []
            current = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
            end = datetime.combine(end_date, time(23), tzinfo=timezone.utc)
            while current <= end:
                hours.append(current.strftime("%Y-%m-%dT%H:%M"))
                temperatures.append(9.0)
                humidities.append(55.0)
                winds.append(18.0)
                precip.append(0.0)
                current += timedelta(hours=1)
            return {
                "latitude": latitude,
                "longitude": longitude,
                "hourly": {
                    "time": hours,
                    "temperature_2m": temperatures,
                    "relative_humidity_2m": humidities,
                    "wind_speed_10m": winds,
                    "precipitation": precip,
                },
            }

        weather = weather_for_event(
            {
                "id_eveniment": "test-1",
                "data_eveniment": event_day.isoformat(),
                "judet": "Hunedoara",
                "latitudine": "",
                "longitudine": "",
            },
            {"hunedoara": centroid},
            fetcher=fake_fetcher,
        )
        self.assertEqual(weather["weather_precision"], "county")
        self.assertEqual(weather["cell_lat"], "")
        self.assertEqual(weather["cell_lon"], "")
        self.assertEqual(weather["tmax"], "12.0")
        self.assertEqual(weather["tmin"], "1.0")
        self.assertEqual(weather["precip"], "3.0")
        self.assertEqual(weather["precip_7d"], "3.5")
        self.assertEqual(weather["precip_30d"], "15.0")
        self.assertEqual(weather["dry_days"], "30")
        self.assertEqual(weather["temp12"], "9.0")
        self.assertTrue(weather["fwi"])
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
