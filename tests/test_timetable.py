import unittest
from datetime import date
from src.providers.timetable import StaticTimetable, TrainService, load_timetable


class TimetableTests(unittest.TestCase):
    def setUp(self):
        self.timetable = load_timetable()

    def test_bundled_timetable_loads(self):
        self.assertIsInstance(self.timetable, StaticTimetable)
        self.assertIsInstance(self.timetable.as_of, date)
        self.assertTrue(self.timetable.source)
        self.assertGreater(len(self.timetable.services), 10)

    def test_key_corridors_are_present(self):
        corridors = [
            ("NDLS", "CDG"),
            ("CDG", "NDLS"),
            ("NDLS", "KLK"),
            ("NDLS", "AGC"),
            ("NDLS", "JP"),
            ("NDLS", "BSB"),
            ("CSMT", "MAO"),
            ("HWH", "NJP"),
            ("SBC", "MYS"),
            ("MAS", "CBE"),
        ]
        for src, dst in corridors:
            trains = self.timetable.direct_trains(src, dst)
            self.assertGreater(len(trains), 0, f"No trains found for corridor {src} -> {dst}")
            for t in trains:
                self.assertIsInstance(t, TrainService)
                self.assertTrue(t.number)
                self.assertTrue(t.name)
                self.assertRegex(t.departs, r"^\d{2}:\d{2}$")
                self.assertRegex(t.arrives, r"^\d{2}:\d{2}$")
                self.assertGreater(t.minutes, 0)

    def test_station_codes_are_case_insensitive(self):
        upper = self.timetable.direct_trains("NDLS", "CDG")
        lower = self.timetable.direct_trains("ndls", "cdg")
        self.assertEqual(upper, lower)
        self.assertGreater(len(lower), 0)

    def test_unknown_corridor_returns_empty_list(self):
        trains = self.timetable.direct_trains("ZZZ", "YYY")
        self.assertEqual(trains, [])

    def test_build_options_marks_train_leg_scheduled(self):
        from src.agents.journey_agent import build_options
        from src.domain.models import TripRequest
        from src.providers.base import Providers
        from src.providers.places import load_places
        from tests.helpers import directory

        places = load_places()
        origin = places.resolve("Delhi")
        dest = places.resolve("Manali")
        prov = Providers(directory=directory(), places=places, timetable=self.timetable)
        req = TripRequest(raw_query="q", origin="Delhi", destinations=["Manali"], duration_days=5, travellers=2)

        options, _ = build_options(req, dest, origin, prov)
        cdg_option = next(o for o in options if "Chandigarh" in o.title)
        train_leg = next(l for l in cdg_option.legs if l.mode == "train")
        self.assertEqual(train_leg.basis, "scheduled")
        self.assertEqual(train_leg.minutes, 170)
        self.assertIn("Vande Bharat", train_leg.detail)


if __name__ == "__main__":
    unittest.main()
