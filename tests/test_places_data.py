"""Data-quality tests for the curated places. These run on every commit."""

import unittest
from dataclasses import replace
from datetime import date, timedelta

from src.domain.journey import Gateway, Place
from src.providers.airports import AirportDirectory, load_directory
from src.providers.places import PlaceDirectory, load_places, load_stations, validate_places

TODAY = date(2026, 10, 31)
AIRPORTS = AirportDirectory({
    "AAA": {"name": "A", "city": "A", "country": "IN", "lat": 1, "lon": 1},
})
STATIONS = {"STN": {"name": "Station"}}


def gateway(**kw):
    base = dict(kind="airport", code="AAA", name="A", verified_on=TODAY, source="a source",
                road_km_low=50, road_km_high=60, road_minutes_low=90, road_minutes_high=120)
    base.update(kw)
    return Gateway(**base)


def place(**kw):
    base = dict(id="x", name="Xville", state="S", kind="city", lat=20.0, lon=78.0, gateways=[gateway()])
    base.update(kw)
    return Place(**base)


def problems(*places, today=TODAY):
    return validate_places(PlaceDirectory(list(places)), AIRPORTS, STATIONS, today)


class ShippedDataTests(unittest.TestCase):
    """The data file that actually ships with the app."""

    def test_shipped_places_are_valid(self):
        found = validate_places(
            load_places(), load_directory(prefer_full_dataset=False), load_stations(), date.today())
        self.assertEqual(found, [])

    def test_pilot_places_are_present_and_resolvable_by_alias(self):
        d = load_places()
        for name, expected in [("Manali", "manali"), ("Kullu Manali", "manali"), ("Darjeeling", "darjeeling"),
                               ("Darjeling", "darjeeling"), ("Srinagar", "srinagar"), ("New Delhi", "delhi"),
                               ("Nagpur", "nagpur")]:
            self.assertEqual(d.resolve(name).id, expected, name)
        self.assertIsNone(d.resolve("Paris"))

    def test_every_hill_station_has_an_advisory(self):
        for p in load_places().all():
            if p.kind == "hill_station":
                self.assertTrue(p.advisory, p.id)

    def test_no_sourced_value_is_missing_a_source(self):
        for p in load_places().all():
            for g in p.gateways:
                self.assertTrue(g.source.strip(), (p.id, g.code))

    @unittest.skipUnless(__import__("importlib").util.find_spec("airportsdata"), "airportsdata not installed")
    def test_airport_codes_exist_in_the_full_dataset(self):
        full = load_directory(prefer_full_dataset=True)
        missing = [(p.id, g.code) for p in load_places().all() for g in p.gateways
                   if g.kind == "airport" and full.get(g.code) is None]
        self.assertEqual(missing, [])


class ValidatorTests(unittest.TestCase):
    def test_a_good_place_passes(self):
        self.assertEqual(problems(place()), [])

    def test_no_gateway(self):
        self.assertTrue(any("no gateway" in p for p in problems(place(gateways=[]))))

    def test_unknown_airport_and_station_codes(self):
        self.assertTrue(any("airport code not found" in p for p in problems(place(gateways=[gateway(code="ZZZ")]))))
        self.assertTrue(any("station code not found" in p for p in
                            problems(place(gateways=[gateway(kind="railhead", code="NOPE")]))))

    def test_a_railhead_code_may_equal_an_airport_code_elsewhere(self):
        # Chandigarh station and Paris airport are both "CDG": kinds are checked separately.
        stations = {"CDG": {"name": "Chandigarh"}}
        airports = AirportDirectory({"CDG": {"name": "P", "city": "Paris", "country": "FR", "lat": 1, "lon": 1}})
        d = PlaceDirectory([place(gateways=[gateway(kind="railhead", code="CDG")])])
        self.assertEqual(validate_places(d, airports, stations, TODAY), [])

    def test_missing_source_and_future_and_stale_dates(self):
        self.assertTrue(any("missing source" in p for p in problems(place(gateways=[gateway(source=" ")]))))
        self.assertTrue(any("future" in p for p in
                            problems(place(gateways=[gateway(verified_on=TODAY + timedelta(days=2))]))))
        self.assertTrue(any("older than" in p for p in
                            problems(place(gateways=[gateway(verified_on=TODAY - timedelta(days=900))]))))

    def test_road_values(self):
        self.assertTrue(any("road km range" in p for p in
                            problems(place(gateways=[gateway(road_km_low=90, road_km_high=50)]))))
        self.assertTrue(any("needs road_km" in p for p in
                            problems(place(gateways=[gateway(road_km_low=None, road_km_high=None)]))))
        self.assertTrue(any("implausible" in p for p in
                            problems(place(gateways=[gateway(road_km_low=500, road_km_high=500,
                                                             road_minutes_low=30, road_minutes_high=30)]))))
        self.assertTrue(any("both road minutes" in p for p in
                            problems(place(gateways=[gateway(road_minutes_high=None)]))))

    def test_in_place_gateway_must_not_carry_road_values(self):
        self.assertTrue(any("in-place" in p for p in problems(place(gateways=[gateway(in_place=True)]))))
        self.assertEqual(problems(place(gateways=[gateway(in_place=True, road_km_low=None, road_km_high=None,
                                                          road_minutes_low=None, road_minutes_high=None)])), [])

    def test_hill_station_needs_an_advisory(self):
        self.assertTrue(any("advisory" in p for p in problems(place(kind="hill_station"))))
        self.assertEqual(problems(place(kind="hill_station", advisory="Check roads.")), [])

    def test_outside_india_and_bad_kind(self):
        self.assertTrue(any("outside India" in p for p in problems(place(lat=48.8, lon=2.3))))
        self.assertTrue(any("unknown kind" in p for p in problems(place(kind="spaceport"))))

    def test_duplicate_names_between_places(self):
        a, b = place(id="a", name="Alpha"), place(id="b", name="Beta", aliases=["alpha"])
        self.assertTrue(any("also used by" in p for p in problems(a, b)))


if __name__ == "__main__":
    unittest.main()


class SeasonalValidatorTests(unittest.TestCase):
    def note(self, **kw):
        from src.domain.journey import SeasonalNote
        base = dict(months=[12, 1], text="Closed by snow.", source="a source", verified_on=TODAY)
        base.update(kw)
        return SeasonalNote(**base)

    def test_a_good_note_passes(self):
        self.assertEqual(problems(place(seasonal_notes=[self.note()])), [])

    def test_bad_months_text_source_and_dates(self):
        for kw, word in [(dict(months=[]), "months"), (dict(months=[13]), "months"), (dict(text=" "), "missing text"),
                         (dict(source=""), "missing source"),
                         (dict(verified_on=TODAY + timedelta(days=3)), "future"),
                         (dict(verified_on=TODAY - timedelta(days=900)), "older than")]:
            found = problems(place(seasonal_notes=[self.note(**kw)]))
            self.assertTrue(any(word in p for p in found), (kw, found))

    def test_shipped_seasonal_notes_exist_where_a_pass_closes(self):
        d = load_places()
        self.assertTrue(d.resolve("Manali").seasonal_notes)
        self.assertTrue(d.resolve("Leh").seasonal_notes)

    def test_shipped_data_has_at_least_eleven_places(self):
        self.assertGreaterEqual(len(load_places()), 11)
