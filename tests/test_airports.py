import unittest

from src.providers.airports import AirportDirectory, load_directory
from tests.helpers import directory

RECORDS = {
    "SPA": {"name": "Alpha Field", "city": "Springfield", "country": "US", "lat": 1, "lon": 1},
    "SPB": {"name": "Beta Field", "city": "Springfield", "country": "US", "lat": 2, "lon": 2},
    "XXX": {"name": "Broken", "city": "Nowhere"},  # missing coordinates: must be skipped
}


class AirportTests(unittest.TestCase):
    def test_city_resolves_to_primary_airport(self):
        r = directory().resolve("Paris")
        self.assertEqual((r.status, r.airport.iata), ("exact", "CDG"))
        self.assertEqual([a.iata for a in r.alternates], ["ORY"])

    def test_case_accents_and_whitespace_are_ignored(self):
        self.assertEqual(directory().resolve("  PARIS ").airport.iata, "CDG")
        self.assertEqual(directory().resolve("Zürich").airport.iata, "ZRH")

    def test_old_names_use_aliases(self):
        self.assertEqual(directory().resolve("Bombay").airport.iata, "BOM")
        self.assertEqual(directory().resolve("Delhi").airport.iata, "DEL")
        self.assertEqual(directory().resolve("New Delhi").airport.iata, "DEL")

    def test_iata_code_resolves_to_itself(self):
        self.assertEqual(directory().resolve("nag").airport.city, "Nagpur")

    def test_airport_name_resolves(self):
        self.assertEqual(directory().resolve("Charles de Gaulle").airport.iata, "CDG")

    def test_regions_and_countries_are_not_found(self):
        for place in ("Europe", "France", "somewhere warm", ""):
            self.assertEqual(directory().resolve(place).status, "not_found", place)

    def test_several_airports_without_primary_is_ambiguous_not_guessed(self):
        d = AirportDirectory(RECORDS, primary_by_city={})
        r = d.resolve("Springfield")
        self.assertEqual(r.status, "ambiguous")
        self.assertIsNone(r.airport)
        self.assertEqual([a.iata for a in r.alternates], ["SPA", "SPB"])
        self.assertIn("SPA", r.note)

    def test_curated_primary_resolves_ambiguity(self):
        d = AirportDirectory(RECORDS, primary_by_city={"springfield": "SPB"})
        self.assertEqual(d.resolve("Springfield").airport.iata, "SPB")

    def test_malformed_records_are_skipped(self):
        self.assertEqual(len(AirportDirectory(RECORDS)), 2)

    def test_bundled_fallback_loads(self):
        self.assertGreaterEqual(len(load_directory(prefer_full_dataset=False)), 30)


if __name__ == "__main__":
    unittest.main()


# Records shaped like the real airportsdata file, including its known typo.
REAL_LIKE = {
    "NAG": {"name": "Dr. Babasaheb Ambedkar International Airport", "city": "Naqpur", "country": "IN", "lat": 21.09, "lon": 79.05},
    "BLR": {"name": "Kempegowda International Airport", "city": "Bangalore", "country": "IN", "lat": 13.2, "lon": 77.7},
    "DEL": {"name": "Indira Gandhi International Airport", "city": "New Delhi", "country": "IN", "lat": 28.5, "lon": 77.1},
}
PRIMARY = {"nagpur": "NAG", "bengaluru": "BLR", "delhi": "DEL"}


class DatasetTypoTests(unittest.TestCase):
    def setUp(self):
        self.d = AirportDirectory(REAL_LIKE, PRIMARY)

    def test_dataset_typo_does_not_break_a_curated_city(self):
        r = self.d.resolve("Nagpur")
        self.assertEqual((r.status, r.airport.iata), ("exact", "NAG"))

    def test_curated_name_is_what_the_user_sees(self):
        self.assertEqual(self.d.resolve("nagpur").airport.city, "Nagpur")
        self.assertEqual(self.d.resolve("Bangalore").airport.city, "Bengaluru")
        self.assertEqual(self.d.get("DEL").city, "Delhi")

    def test_the_datasets_own_spelling_still_resolves(self):
        self.assertEqual(self.d.resolve("Naqpur").airport.iata, "NAG")

    def test_close_misspelling_gets_a_question_not_a_silent_guess(self):
        r = self.d.resolve("Nagpurr")
        self.assertEqual(r.status, "not_found")
        self.assertIsNone(r.airport)
        self.assertEqual(r.suggestion, "Nagpur")
        self.assertIn("Did you mean Nagpur", r.note)

    def test_unrelated_text_gets_no_suggestion(self):
        self.assertIsNone(self.d.resolve("Europe").suggestion)
        self.assertIsNone(self.d.resolve("xyz").suggestion)


@unittest.skipUnless(
    __import__("importlib").util.find_spec("airportsdata"),
    "airportsdata is not installed",
)
class FullDatasetTests(unittest.TestCase):
    """Runs only where the real dataset is installed (e.g. after `uv sync`)."""

    CITIES = {
        "Nagpur": "NAG", "Delhi": "DEL", "New Delhi": "DEL", "Mumbai": "BOM",
        "Bangalore": "BLR", "Bengaluru": "BLR", "Hyderabad": "HYD",
        "Kolkata": "CCU", "Chennai": "MAA", "Pune": "PNQ", "Goa": "GOI",
        "Paris": "CDG", "London": "LHR", "New York": "JFK", "Rome": "FCO",
        "Tokyo": "HND", "Dubai": "DXB", "Singapore": "SIN", "Bangkok": "BKK",
    }

    def test_main_cities_resolve_against_the_real_dataset(self):
        d = load_directory(prefer_full_dataset=True)
        self.assertGreater(len(d), 1000, "the full dataset did not load")

        failures = {}

        for city, code in self.CITIES.items():
            r = d.resolve(city)
            got = r.airport.iata if r.airport else r.status

            if got != code:
                failures[city] = got

        self.assertEqual(failures, {})


class CityVersusCodeTests(unittest.TestCase):
    """A three-letter city name must not be mistaken for someone else's airport code."""

    RECORDS = {
        "GOI": {"name": "Goa International Airport", "city": "Goa", "country": "IN", "lat": 15.4, "lon": 73.8},
        "GOA": {"name": "Cristoforo Colombo Airport", "city": "Genoa", "country": "IT", "lat": 44.4, "lon": 8.8},
    }

    def setUp(self):
        self.d = AirportDirectory(self.RECORDS, {"goa": "GOI"})

    def test_mixed_case_city_name_wins_over_a_matching_code(self):
        for text in ("Goa", "goa"):
            self.assertEqual(self.d.resolve(text).airport.iata, "GOI", text)

    def test_capitals_are_read_as_an_airport_code(self):
        self.assertEqual(self.d.resolve("GOA").airport.city, "Genoa")
        self.assertEqual(self.d.resolve("GOI").airport.iata, "GOI")

    def test_lowercase_code_still_works_when_it_is_not_a_city(self):
        d = AirportDirectory(REAL_LIKE, PRIMARY)
        self.assertEqual(d.resolve("nag").airport.iata, "NAG")


class SuggestionAndAlternatesTests(unittest.TestCase):
    RECORDS = {
        "BLR": {"name": "Kempegowda", "city": "Bangalore", "country": "IN", "lat": 13.2, "lon": 77.7},
        "BGR": {"name": "Bangor Intl", "city": "Bangor", "country": "US", "lat": 44.8, "lon": -68.8},
        "CDG": {"name": "Charles de Gaulle", "city": "Paris", "country": "FR", "lat": 49.0, "lon": 2.5},
        "ORY": {"name": "Orly", "city": "Paris", "country": "FR", "lat": 48.7, "lon": 2.4},
        "LBG": {"name": "Le Bourget", "city": "Paris", "country": "FR", "lat": 48.9, "lon": 2.4},
        "PHT": {"name": "Tiny field", "city": "Paris", "country": "US", "lat": 36.3, "lon": -88.3},
    }
    PRIMARY = {"bengaluru": "BLR", "paris": "CDG"}
    SECONDARY = {"paris": ["ORY"]}

    def setUp(self):
        self.d = AirportDirectory(self.RECORDS, self.PRIMARY, self.SECONDARY)

    def test_common_misspellings_resolve_directly(self):
        for text in ("Banglore", "Bangalore", "bengalore", "Bengaluru"):
            self.assertEqual(self.d.resolve(text).airport.iata, "BLR", text)

    def test_suggestion_prefers_the_right_city_over_a_lookalike(self):
        r = self.d.resolve("Bangalor")
        self.assertEqual(r.suggestion, "Bengaluru")

    def test_only_curated_secondary_airports_are_offered(self):
        r = self.d.resolve("Paris")
        self.assertEqual(r.airport.iata, "CDG")
        self.assertEqual([a.iata for a in r.alternates], ["ORY"])

    def test_without_a_secondary_list_no_alternates_are_shown(self):
        d = AirportDirectory(self.RECORDS, self.PRIMARY)
        self.assertEqual(d.resolve("Paris").alternates, [])
