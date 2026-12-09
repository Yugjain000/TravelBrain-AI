import json
import unittest
import unittest.mock
from datetime import date

from src.agents.flight_agent import run_flight_agent
from src.agents.itinerary_agent import build_facts
from src.agents.journey_agent import run_journey_agent
from src.agents.nodes import Deps
from src.agents.parse_request import parse_trip_request
from src.agents.render import render_flights, render_journey
from src.agents.weather_agent import run_weather_agent
from src.domain.models import AgentResult, TripRequest
from src.providers.mock import MockFlightProvider, MockHotelProvider, MockWeatherProvider
from src.providers.places import load_places
from src.providers.timetable import StaticTimetable, TrainService
from tests.helpers import FakeLLM, TODAY, directory, parse_reply, providers
from tests.test_pipeline import run_like_graph


def req(origin="Delhi", destination="Manali", **kw):
    base = dict(raw_query="q", origin=origin, destinations=[destination] if destination else [],
                start_date=date(2026, 12, 1), end_date=date(2026, 12, 5), duration_days=5, travellers=2)
    base.update(kw)
    return TripRequest(**base)


def prov(**kw):
    return providers(places=load_places(), **kw)


class JourneyAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_not_a_curated_place_is_skipped_quietly(self):
        r = await run_journey_agent(req(destination="Paris"), prov())
        self.assertEqual((r.status, r.errors), ("skipped", []))

    async def test_delhi_to_manali_builds_options_from_gateways_only(self):
        r = await run_journey_agent(req(), prov())
        titles = [o.title for o in r.data.options]
        self.assertTrue(any("Kullu-Manali Airport" in t for t in titles))
        self.assertTrue(any("Chandigarh" in t for t in titles))
        self.assertLessEqual(len(titles), 4)
        self.assertEqual(r.status, "partial")  # flight and train times are not available yet
        self.assertIn("road status", r.data.advisory)

    async def test_unavailable_legs_are_labelled_not_filled_in(self):
        r = await run_journey_agent(req(), prov())
        for option in r.data.options:
            for leg in option.legs:
                if leg.mode in ("flight", "train"):
                    self.assertEqual(leg.basis, "unavailable")
                    self.assertIsNone(leg.minutes)
            self.assertFalse(option.complete)
            self.assertIsNone(option.total_minutes)

    async def test_road_legs_are_approximate_and_show_a_range(self):
        r = await run_journey_agent(req(), prov())
        road = next(l for o in r.data.options for l in o.legs if l.mode == "road" and "Chandigarh" in l.from_label)
        self.assertEqual(road.basis, "approximate")
        self.assertEqual(road.distance_text, "about 275-316 km")
        self.assertEqual(road.time_text, "driving time not verified")  # no source for it, so none is shown
        self.assertIsNone(road.minutes)

    async def test_with_a_timetable_trains_are_scheduled_and_rank_first(self):
        timetable = StaticTimetable(date(2026, 10, 1), "test timetable", {
            ("NDLS", "NJP"): [TrainService("12345", "Test Express", "20:00", "18:00", 1320)]})
        r = await run_journey_agent(req(destination="Darjeeling"), prov(timetable=timetable))
        first = r.data.options[0]
        self.assertIn("Train", first.title)
        self.assertTrue(first.complete)
        self.assertEqual(first.total_minutes, 1320 + 180)  # train + the 3 h road leg
        train_leg = first.legs[0]
        self.assertEqual(train_leg.basis, "scheduled")
        self.assertIn("12345", train_leg.detail)
        self.assertIn("as of 2026-10-01", train_leg.detail)
        self.assertEqual(r.data.timetable_as_of, date(2026, 10, 1))

    async def test_no_direct_train_is_reported_not_invented(self):
        timetable = StaticTimetable(date(2026, 10, 1), "test", {})
        r = await run_journey_agent(req(destination="Darjeeling"), prov(timetable=timetable))
        leg = next(l for o in r.data.options for l in o.legs if l.mode == "train")
        self.assertEqual(leg.basis, "unavailable")
        self.assertIn("No direct train", leg.detail)

    async def test_gateway_inside_the_place_has_no_road_leg(self):
        r = await run_journey_agent(req(destination="Srinagar"), prov())
        for option in r.data.options:
            self.assertEqual([l.mode for l in option.legs].count("road"), 0)

    async def test_origin_outside_the_curated_list_still_gets_a_flight_option(self):
        r = await run_journey_agent(req(origin="Paris"), prov())
        self.assertTrue(any(o.title.startswith("Fly Paris") for o in r.data.options))
        self.assertTrue(any("No railway gateway" in n for n in r.data.notes))

    async def test_no_origin_lists_nothing_and_says_why(self):
        r = await run_journey_agent(req(origin=None), prov())
        self.assertEqual(r.data.options, [])
        self.assertTrue(any("starting city" in n for n in r.data.notes))
        self.assertEqual(r.status, "partial")

    async def test_same_gateway_at_both_ends_is_not_a_journey(self):
        r = await run_journey_agent(req(origin="Delhi", destination="Delhi"), prov())
        self.assertEqual(r.data.options, [])

    async def test_second_destination_is_noted(self):
        r = await run_journey_agent(req(destinations=["Manali", "Paris"]), prov())
        self.assertTrue(any("Manali only" in n for n in r.data.notes))


class RenderAndFactsTests(unittest.IsolatedAsyncioTestCase):
    async def test_rendered_card_makes_no_claims_about_fares_seats_or_open_roads(self):
        r = await run_journey_agent(req(), prov())
        md = render_journey(r, r.data)
        self.assertIn("## Getting There", md)
        self.assertIn("[approximate]", md)
        self.assertIn("[unavailable]", md)
        self.assertIn("Before you travel", md)
        for banned in ("₹", "INR", "USD", " Rs", "is open", "seats available", "on time"):
            self.assertNotIn(banned, md)

    async def test_a_gateway_note_is_shown_once_not_twice(self):
        r = await run_journey_agent(req(), prov())
        md = render_journey(r, r.data)
        self.assertEqual(md.count("calls it less practical than Chandigarh"), 1)

    async def test_skipped_journey_renders_nothing(self):
        r = await run_journey_agent(req(destination="Paris"), prov())
        self.assertEqual(render_journey(r, r.data), "")

    async def test_the_writer_is_told_what_is_not_known(self):
        r = await run_journey_agent(req(), prov())
        facts = build_facts(req(), None, None, None, None, r.data)
        self.assertIn("Getting there, option 1", facts)
        self.assertIn("NOT known", facts)
        self.assertIn("Travel advisory", facts)


class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_flight_agent_steps_aside_for_a_curated_destination(self):
        r = await run_flight_agent(req(), prov(flights=MockFlightProvider()))
        self.assertEqual((r.status, r.errors), ("skipped", []))
        self.assertIn("Getting There", render_flights(r, None))

    async def test_flight_agent_still_handles_international_trips(self):
        r = await run_flight_agent(req(destination="Paris"), prov(flights=MockFlightProvider()))
        self.assertEqual(r.status, "ok")

    async def test_weather_uses_the_curated_places_coordinates(self):
        seen = {}

        class Recorder:
            name = "rec"
            async def get_weather(self, place, lat, lon, start, end, today):
                seen.update(place=place, lat=lat, lon=lon)
                from src.domain.models import WeatherData
                return WeatherData(place=place)

        await run_weather_agent(req(), prov(weather=Recorder()))
        self.assertEqual((seen["place"], seen["lat"], seen["lon"]), ("Manali", 32.24, 77.19))


class ParsingTests(unittest.TestCase):
    def parse(self, **fields):
        llm = FakeLLM(parse=parse_reply(**fields))
        return parse_trip_request("q", llm, directory(), TODAY, places=load_places())

    def test_manali_is_a_known_destination(self):
        o = self.parse(destinations=["Manali"], origin="Delhi")
        self.assertIsNone(o.clarification)

    def test_hill_station_without_a_start_asks_where_from(self):
        o = self.parse(destinations=["Manali"], origin=None)
        self.assertIn("Where will you start your trip to Manali", o.clarification)

    def test_a_city_without_a_start_is_not_blocked(self):
        self.assertIsNone(self.parse(destinations=["Paris"], origin=None).clarification)

    def test_a_curated_origin_needs_no_airport_match(self):
        self.assertIsNone(self.parse(destinations=["Paris"], origin="Srinagar").clarification)

    def test_misspelled_hill_station_gets_a_suggestion_path_not_a_crash(self):
        o = self.parse(destinations=["Darjeling"], origin="Delhi")
        self.assertIsNone(o.clarification)  # alias is curated


class PipelineJourneyTests(unittest.TestCase):
    def deps(self, **parse):
        p = prov(flights=MockFlightProvider(), hotels=MockHotelProvider(), weather=MockWeatherProvider())
        return Deps(p, FakeLLM(parse=parse_reply(**parse)))

    def test_delhi_to_manali_end_to_end(self):
        state = run_like_graph(self.deps(origin="Delhi", destinations=["Manali"]))
        answer = state["answer"]
        self.assertIn("## Getting There", answer)
        self.assertIn("Before you travel", answer)
        self.assertIn("Flights for this trip are covered in **Getting There**", answer)
        self.assertTrue(state["journey_results"])
        self.assertEqual(state["plan_status"], "partial")  # journey times are not fully verified
        self.assertEqual(state["llm_calls"], 2)
        json.dumps(state)  # still checkpoint-safe

    def test_international_trip_has_no_getting_there_section(self):
        state = run_like_graph(self.deps(origin="Nagpur", destinations=["Paris"]))
        self.assertNotIn("Getting There", state["answer"])
        self.assertEqual(state["journey_results"], "")
        self.assertEqual(state["journey"]["status"], "skipped")

    def test_hill_station_without_a_start_stops_and_asks(self):
        state = run_like_graph(self.deps(origin=None, destinations=["Darjeeling"]))
        self.assertEqual(state["plan_status"], "needs_input")
        self.assertIn("Where will you start", state["answer"])



class OutputQualityTests(unittest.TestCase):
    def deps(self, **parse):
        p = prov(flights=MockFlightProvider(), hotels=MockHotelProvider(), weather=MockWeatherProvider())
        return Deps(p, FakeLLM(parse=parse_reply(**parse)))

    def test_leg_details_are_nested_bullets_not_run_on_text(self):
        state = run_like_graph(self.deps(origin="Delhi", destinations=["Manali"]))
        lines = state["journey_results"].split("\n")
        details = [l for l in lines if "No train timetable is loaded" in l]
        self.assertTrue(details)
        self.assertTrue(all(l.startswith("  - ") for l in details))

    def test_writer_is_not_given_any_cost_total(self):
        state = run_like_graph(self.deps(origin="Delhi", destinations=["Manali"]))
        facts_prompt = [c for c in self.last_prompts if "FACTS" in c][-1]
        self.assertNotIn("Known total cost", facts_prompt)
        self.assertIn("never say whether the plan fits it", facts_prompt)

    def test_an_invented_day_trip_distance_is_removed_from_the_answer(self):
        writer = "## Trip Summary\nx\n## Day-by-Day Itinerary\nDay 4: Continue to Vashisht (\u224812 km) for hot springs; Naggar is 25 km away.\n## Final Recommendations\ny"
        p = prov(flights=MockFlightProvider(), hotels=MockHotelProvider(), weather=MockWeatherProvider())
        state = run_like_graph(Deps(p, FakeLLM(parse=parse_reply(origin="Delhi", destinations=["Manali"]), itinerary=writer)))
        self.assertNotIn("12 km", state["itinerary"])
        self.assertNotIn("25 km", state["itinerary"])
        self.assertEqual(state["itinerary_removed"], 2)

    def test_confidence_table_says_flights_are_covered_elsewhere(self):
        state = run_like_graph(self.deps(origin="Delhi", destinations=["Manali"]))
        self.assertIn("| Flights | covered in Getting there |", state["answer"])
        self.assertNotIn("not attempted", state["answer"])

    def setUp(self):
        self.last_prompts = []
        original = FakeLLM.__call__

        def spy(inner, system, user):
            self.last_prompts.append(user)
            return original(inner, system, user)

        self._patch = unittest.mock.patch.object(FakeLLM, "__call__", spy)
        self._patch.start()
        self.addCleanup(self._patch.stop)


class BatchOnePlacesTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_places_resolve_by_alias(self):
        d = load_places()
        for name, expected in [("Simla", "shimla"), ("Dharamsala", "dharamshala"), ("McLeod Ganj", "dharamshala"),
                               ("Hrishikesh", "rishikesh"), ("Ladakh", "leh"), ("Leh Ladakh", "leh"),
                               ("Gangtok", "gangtok"), ("Munnar", "munnar")]:
            self.assertEqual(d.resolve(name).id, expected, name)

    async def test_shimla_offers_both_airports_and_both_railheads(self):
        r = await run_journey_agent(req(destination="Shimla"), prov())
        titles = " | ".join(o.title for o in r.data.options)
        self.assertEqual(len(r.data.options), 4)
        for needle in ("Shimla Airport", "Chandigarh International", "Kalka", "Chandigarh railway"):
            self.assertIn(needle, titles)

    async def test_a_railhead_inside_the_town_has_no_road_leg(self):
        r = await run_journey_agent(req(destination="Rishikesh"), prov())
        rishikesh = next(o for o in r.data.options if "Rishikesh railway station" in o.title)
        self.assertEqual([l.mode for l in rishikesh.legs], ["train"])
        haridwar = next(o for o in r.data.options if "Haridwar" in o.title)
        self.assertEqual([l.mode for l in haridwar.legs], ["train", "road"])

    async def test_leh_has_only_an_air_option_that_is_not_overland_and_a_very_long_rail_plus_road(self):
        r = await run_journey_agent(req(destination="Leh"), prov())
        fly = next(o for o in r.data.options if o.title.startswith("Fly"))
        self.assertEqual([l.mode for l in fly.legs], ["flight"])  # airport is in the city
        train = next(o for o in r.data.options if o.title.startswith("Train"))
        road = train.legs[-1]
        self.assertEqual(road.distance_text, "about 680-812 km")
        self.assertEqual(road.time_text, "driving time not verified")  # sources conflict, so no time is given

    async def test_gateway_sources_are_recorded_for_every_new_gateway(self):
        for place in load_places().all():
            for g in place.gateways:
                self.assertGreater(len(g.source), 20, (place.id, g.code))


class SeasonalNoteTests(unittest.IsolatedAsyncioTestCase):
    async def test_rohtang_note_applies_in_december(self):
        r = await run_journey_agent(req(), prov())  # start_date 2026-12-01
        self.assertEqual(r.data.travel_month, 12)
        self.assertEqual(len(r.data.seasonal), 1)
        self.assertIn("Rohtang Pass is normally closed", r.data.seasonal[0])

    async def test_a_month_without_dates_still_triggers_the_note(self):
        r = await run_journey_agent(req(start_date=None, end_date=None, travel_month=12), prov())
        self.assertEqual(len(r.data.seasonal), 1)

    async def test_the_note_does_not_apply_in_summer(self):
        r = await run_journey_agent(req(start_date=date(2027, 6, 10), end_date=date(2027, 6, 14)), prov())
        self.assertEqual(r.data.seasonal, [])

    async def test_no_month_known_means_no_seasonal_claim(self):
        r = await run_journey_agent(req(start_date=None, end_date=None), prov())
        self.assertEqual(r.data.seasonal, [])

    async def test_leh_in_winter_says_the_roads_are_closed(self):
        r = await run_journey_agent(req(destination="Leh"), prov())
        self.assertIn("normally closed by snow", r.data.seasonal[0])

    async def test_the_card_shows_the_note_with_the_month_name(self):
        r = await run_journey_agent(req(), prov())
        md = render_journey(r, r.data)
        self.assertIn("**Seasonal note for December:**", md)
        self.assertIn("Rohtang", md)

    async def test_the_writer_is_told_to_follow_it(self):
        from src.agents.prompts import ITINERARY_PROMPT
        r = await run_journey_agent(req(), prov())
        facts = build_facts(req(), None, None, None, None, r.data)
        self.assertIn("Seasonal note for the travel month (must be followed)", facts)
        self.assertIn("Rohtang", facts)
        self.assertIn('"Seasonal note"', ITINERARY_PROMPT)



class SeasonalPipelineTests(unittest.TestCase):
    def test_december_manali_answer_carries_the_rohtang_note_and_tells_the_writer(self):
        p = prov(flights=MockFlightProvider(), hotels=MockHotelProvider(), weather=MockWeatherProvider())
        llm = FakeLLM(parse=parse_reply(origin="Delhi", destinations=["Manali"]))
        state = run_like_graph(Deps(p, llm))
        self.assertIn("Seasonal note for December", state["answer"])
        writer_prompt = [c for c in llm.calls if "FACTS" in c][-1]
        self.assertIn("Rohtang Pass is normally closed", writer_prompt)

    def test_the_same_trip_in_june_has_no_such_note(self):
        p = prov(flights=MockFlightProvider(), hotels=MockHotelProvider(), weather=MockWeatherProvider())
        llm = FakeLLM(parse=parse_reply(origin="Delhi", destinations=["Manali"], start_date="2027-06-10"))
        state = run_like_graph(Deps(p, llm))
        self.assertNotIn("Seasonal note", state["answer"])

if __name__ == "__main__":
    unittest.main()
