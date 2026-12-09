import unittest

from review_incident_claims import analyze_article


class AnalyzeArticleTests(unittest.TestCase):
    def test_individually_described_bullets_are_exposed_as_separate_evidence(self):
        result = analyze_article(
            {
                "titlu": "Mai multe incendii de vegetație",
                "continut": (
                    "Intervențiile au fost următoarele:\n"
                    "✔ în comuna Alpha unde au ars vegetație uscată pe 8 ha;\n"
                    "✔ în satul Beta, comuna Gamma, unde au ars 500 mp de vegetație."
                ),
            }
        )

        self.assertEqual(result["list_item_count"], 2)
        self.assertEqual(result["mapped_list_item_count"], 2)
        self.assertFalse(result["aggregate_risk"])
        self.assertEqual(len(result["evidence"]), 2)

    def test_count_without_per_fire_mapping_is_flagged_for_manual_review(self):
        result = analyze_article(
            {
                "titlu": "Patru incendii în mai multe comune",
                "continut": (
                    "Au fost patru incendii de vegetație în comunele Alpha, Beta "
                    "și Gamma, cu o suprafață totală de 12 hectare."
                ),
            }
        )

        self.assertTrue(result["aggregate_risk"])
        self.assertEqual(result["mapped_list_item_count"], 0)
        self.assertIn("aggregate/mapping review", result["flags"])

    def test_followup_is_flagged_without_automatic_merging(self):
        result = analyze_article(
            {
                "titlu": "Incendiul continuă",
                "continut": "Incendiul de vegetație continuă în comuna Alpha.",
            }
        )

        self.assertTrue(result["followup_risk"])
        self.assertIn("possible update/follow-up", result["flags"])
        self.assertEqual(result["list_item_count"], 0)

    def test_structural_only_fire_is_flagged_but_not_as_vegetation_evidence(self):
        result = analyze_article(
            {
                "titlu": "Incendiu la o locuință",
                "continut": "A ars acoperișul unei case din comuna Alpha.",
            }
        )

        self.assertTrue(result["candidate"])
        self.assertNotIn("vegetation-fire evidence", result["flags"])
        self.assertIn("possible structural-only fire", result["flags"])

    def test_metaphorical_burning_and_overgrown_land_are_not_fire_evidence(self):
        result = analyze_article(
            {
                "titlu": "Incendiul care a scos la lumină o zonă urbană abandonată",
                "continut": (
                    "Nu a ars doar o clădire veche. A ars o parte din istoria orașului. "
                    "Terenul a fost lăsat pradă vegetației și a devenit o junglă urbană."
                ),
            }
        )

        self.assertTrue(result["candidate"])
        self.assertNotIn("vegetation-fire evidence", result["flags"])
        self.assertIn("possible structural-only fire", result["flags"])

    def test_fire_prevention_article_is_not_a_vegetation_fire_candidate(self):
        result = analyze_article(
            {
                "titlu": "Prevenirea incendiilor pe acoperișuri verzi",
                "continut": (
                    "Plantele rezistente la foc reduc riscul incendiilor. "
                    "Sistemele vegetale pot proteja acoperișurile."
                ),
            }
        )

        self.assertFalse(result["candidate"])
        self.assertNotIn("vegetation-fire evidence", result["flags"])

    def test_inflected_fire_reference_is_included_for_review(self):
        result = analyze_article(
            {
                "titlu": "O femeie cercetată pentru declanșarea incendiului de vegetație",
                "continut": "Poliția cercetează împrejurările incendiului din comuna Alpha.",
            }
        )

        self.assertTrue(result["candidate"])

    def test_archive_page_is_not_an_event_candidate_even_if_it_repeats_fire_text(self):
        result = analyze_article(
            {
                "titlu": "Arhive incendii de vegetație",
                "continut": (
                    "Un incendiu de vegetație a izbucnit în comuna Alpha, "
                    "unde au ars 5 ha."
                ),
            }
        )

        self.assertFalse(result["candidate"])
        self.assertIn("archive page", result["flags"])

    def test_mixed_fire_keeps_vegetation_evidence_and_structural_context(self):
        result = analyze_article(
            {
                "titlu": "Incendiu la anexă și vegetație",
                "continut": (
                    "A ars o anexă și 2 ha de vegetație uscată în comuna Alpha."
                ),
            }
        )

        self.assertTrue(result["candidate"])
        self.assertIn("vegetation-fire evidence", result["flags"])
        self.assertTrue(result["evidence"][0]["structural"])


if __name__ == "__main__":
    unittest.main()
