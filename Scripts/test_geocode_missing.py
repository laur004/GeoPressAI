import unittest

from geocode_missing import geocode, place_name


class GeocodeMissingTests(unittest.TestCase):
    def test_unique_place_in_county(self):
        places = {("tulcea", "greci"): {(45.19, 28.23)}}
        self.assertEqual(geocode(places, "Tulcea", "satul Greci", ""), (45.19, 28.23))

    def test_same_name_in_other_county_is_ignored(self):
        places = {("olt", "greci"): {(44.5, 24.4)}}
        self.assertIsNone(geocode(places, "Tulcea", "Greci", ""))

    def test_ambiguous_place_is_rejected(self):
        places = {("alba", "valea"): {(46.0, 23.0), (46.4, 23.6)}}
        self.assertIsNone(geocode(places, "Alba", "Valea", ""))

    def test_commune_selects_between_homonyms(self):
        places = {
            ("alba", "valea"): {(46.0, 23.0), (46.4, 23.6)},
            ("alba", "mare"): {(46.41, 23.61)},
        }
        self.assertEqual(geocode(places, "Alba", "Valea", "Mare"), (46.4, 23.6))

    def test_unknown_place_falls_back_to_commune(self):
        places = {("alba", "sasciori"): {(45.86, 23.63)}}
        self.assertEqual(geocode(places, "Alba", "Necunoscut", "Săsciori"), (45.86, 23.63))

    def test_place_name_strips_prefix_and_diacritics(self):
        self.assertEqual(place_name("Comuna Săsciori"), "sasciori")


if __name__ == "__main__":
    unittest.main()
