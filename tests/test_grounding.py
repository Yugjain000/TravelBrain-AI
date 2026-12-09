import unittest

from src.agents.grounding import MONEY_MARK, TEMP_MARK, enforce

FACTS = "Flight offer: Air, 600.00 USD per person. Forecast 2026-12-01: 4.0°C to 9.5°C. Known total cost: 38,000.00 INR"


class GroundingTests(unittest.TestCase):
    def test_grounded_figures_survive(self):
        text = "The $600 fare fits. Expect 9.5°C. Total about ₹38,000."
        out, report = enforce(text, FACTS)
        self.assertEqual(out, text)
        self.assertEqual(report.count, 0)

    def test_invented_prices_are_removed(self):
        out, report = enforce("Dinner costs about €45 and a taxi is 20 USD.", FACTS)
        self.assertNotIn("45", out)
        self.assertEqual(out.count(MONEY_MARK), 2)
        self.assertEqual(report.count, 2)

    def test_invented_temperatures_are_removed(self):
        out, report = enforce("Expect highs of 25°C and mild nights.", FACTS)
        self.assertIn(TEMP_MARK, out)
        self.assertEqual(report.removed_temps, ["25°C"])

    def test_formatting_differences_do_not_matter(self):
        out, report = enforce("Fare: USD 600 or 600.00 USD or $600.0", FACTS)
        self.assertEqual(report.count, 0)

    def test_thousand_separators_and_k_suffix(self):
        _, report = enforce("Budget ₹38k", FACTS)
        self.assertEqual(report.count, 0)
        _, report = enforce("Budget ₹55,000", FACTS)
        self.assertEqual(report.count, 1)

    def test_plain_numbers_are_left_alone(self):
        text = "Day 3: visit at 10:30, see 12 rooms, count 3 courtyards, 2 museums."
        out, report = enforce(text, FACTS)
        self.assertEqual((out, report.count), (text, 0))

    def test_small_rounding_of_temperature_is_tolerated(self):
        _, report = enforce("Around 9°C", FACTS)
        self.assertEqual(report.count, 0)

    def test_with_no_facts_every_figure_is_removed(self):
        out, report = enforce("Hotel $120, 20°C", "")
        self.assertEqual(report.count, 2)


DIST_FACTS = "Getting there, option 1: road Kullu-Manali Airport to Manali (about 50 km; approximate) | road Chandigarh to Manali (about 275-316 km; approximate)"


class DistanceGuardTests(unittest.TestCase):
    def test_distances_from_the_facts_survive(self):
        text = "Drive to Manali (\u224850 km) from the airport, or about 275-316 km from Chandigarh."
        out, report = enforce(text, DIST_FACTS)
        self.assertEqual((out, report.count), (text, 0))

    def test_an_invented_aside_is_removed_whole(self):
        # the real case: Vashisht is ~3 km from Manali, the model said 12
        out, report = enforce("Continue to Vashisht (\u224812 km) to visit the hot springs.", DIST_FACTS)
        self.assertEqual(out, "Continue to Vashisht to visit the hot springs.")
        self.assertEqual(report.removed_distances, ["\u224812 km"])

    def test_an_invented_bare_distance_gets_a_marker(self):
        out, report = enforce("Naggar is 25 km away.", DIST_FACTS)
        self.assertEqual(out, "Naggar is [distance not verified] away.")
        self.assertEqual(report.count, 1)

    def test_a_range_must_match_both_ends(self):
        out, report = enforce("It is about 275-400 km.", DIST_FACTS)
        self.assertEqual(report.count, 1)

    def test_miles_and_kilometres_spellings_are_covered(self):
        for text in ("It is 9 miles.", "It is 9 kilometres.", "It is 9 kms."):
            self.assertEqual(enforce(text, DIST_FACTS)[1].count, 1, text)

    def test_other_numbers_are_untouched(self):
        text = "Day 2 starts at 9:30; book 3 tickets for 2 hours."
        self.assertEqual(enforce(text, DIST_FACTS), (text, enforce(text, DIST_FACTS)[1]))
        self.assertEqual(enforce(text, DIST_FACTS)[1].count, 0)



class RealRunDistanceTests(unittest.TestCase):
    def test_an_aside_with_trailing_words_is_removed_whole(self):
        # from the second real run: "(approx. 13 km from Manali)"
        out, report = enforce("Drive to Solang Valley (approx. 13 km from Manali). Return in the evening.", DIST_FACTS)
        self.assertEqual(out, "Drive to Solang Valley. Return in the evening.")
        self.assertEqual(report.count, 1)

    def test_a_grounded_aside_with_trailing_words_is_kept(self):
        text = "Drive to Manali (about 50 km by road) in the evening."
        self.assertEqual(enforce(text, DIST_FACTS)[0], text)

    def test_long_parentheses_are_not_swallowed(self):
        text = "Drive (see the notes below, they explain the 99 km detour clearly and in detail today)."
        out, _ = enforce(text, DIST_FACTS)
        self.assertIn("see the notes below", out)


if __name__ == "__main__":
    unittest.main()
