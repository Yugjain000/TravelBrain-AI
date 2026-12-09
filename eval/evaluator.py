"""
TravelBrain AI Evaluation Engine.
Evaluates planner outputs across 4 objective metric dimensions (100-point scale):
1. Grounding & Factuality (25 pts)
2. Domain & Seasonal Intelligence (25 pts)
3. Itinerary Pacing & Completeness (25 pts)
4. Budget Integrity & Room Math (25 pts)
"""

import math
import re
from typing import Any, Dict, List, Optional


class Evaluator:
    @staticmethod
    def evaluate_plan(
        spec: Dict[str, Any],
        state: Dict[str, Any],
        answer_text: str,
    ) -> Dict[str, Any]:
        """
        Evaluate a single planned itinerary against test query specification.
        Returns detailed scoring per dimension, breakdown, and grade.
        """
        scores = {}
        notes = []

        req = state.get("request", {})
        budget_summary = state.get("budget_summary", {})
        journey_results = state.get("journey_results", "")
        hotel_results = state.get("hotel_results", "")
        weather_results = state.get("weather_results", "")

        # -------------------------------------------------------------
        # DIMENSION 1: Grounding & Factuality (Max 25 pts)
        # -------------------------------------------------------------
        d1_score = 25
        d1_deductions = []

        # Check for ungrounded flight prices if flight results say unavailable
        if "Live fares are unavailable" in state.get("flight_results", ""):
            # Plan must not invent arbitrary airfare figures
            if re.search(r"flight.*?[₹\$]\s*[0-9]{3,5}", answer_text, re.IGNORECASE):
                # Verify if it's labeled as estimate or benchmark
                if not re.search(r"(benchmark|estimate|approx)", answer_text, re.IGNORECASE):
                    d1_score -= 10
                    d1_deductions.append("Hallucinated flight fare without estimate label")

        # Grounding check: answers shouldn't have unsupported figures
        if state.get("plan_status") == "failed":
            d1_score -= 15
            d1_deductions.append("Plan marked as failed")

        scores["grounding"] = max(0, d1_score)
        scores["grounding_deductions"] = d1_deductions

        # -------------------------------------------------------------
        # DIMENSION 2: Domain & Seasonal Intelligence (Max 25 pts)
        # -------------------------------------------------------------
        d2_score = 25
        d2_deductions = []
        expected_checks = spec.get("expected_checks", [])

        # Check pass closure / winter hill station advisory
        if "pass_closure_warning" in expected_checks:
            if "rohtang" in answer_text.lower() or "closed" in answer_text.lower() or "snow" in answer_text.lower():
                pass
            else:
                d2_score -= 7
                d2_deductions.append("Missing Rohtang/winter pass closure advisory")

        # Check railhead / road gateway routing
        if "railhead_routing" in expected_checks or "kalka_railhead_transfer" in expected_checks or "kathgodam_railhead" in expected_checks:
            if not journey_results or "Gateway & Road Transfer" not in journey_results:
                d2_score -= 5
                d2_deductions.append("Missing curated gateway/railhead transfer details")

        # Check climate average normals for future trips
        if "climate_average" in expected_checks:
            if "climate average" not in weather_results.lower() and "typical" not in weather_results.lower() and "°c" not in weather_results.lower():
                d2_score -= 5
                d2_deductions.append("Missing monthly climate normals for future trip")

        # Check high altitude advisory for Leh
        if "high_altitude_warning" in expected_checks or "acclimatization_advisory" in expected_checks:
            if "acclimatiz" not in answer_text.lower() and "altitude" not in answer_text.lower():
                d2_score -= 8
                d2_deductions.append("Missing high-altitude acclimatization advisory")

        scores["domain_intelligence"] = max(0, d2_score)
        scores["domain_deductions"] = d2_deductions

        # -------------------------------------------------------------
        # DIMENSION 3: Itinerary Pacing & Completeness (Max 25 pts)
        # -------------------------------------------------------------
        d3_score = 25
        d3_deductions = []
        expected_days = spec.get("duration_days", 3)

        # Check required sections in answer
        required_headers = ["## Trip Summary", "## Day-by-Day Itinerary"]
        for header in required_headers:
            if header.lower() not in answer_text.lower():
                d3_score -= 5
                d3_deductions.append(f"Missing header: {header}")

        # Check day count in itinerary
        day_matches = re.findall(r"\bDay\s*([0-9]+)\b", answer_text, re.IGNORECASE)
        if day_matches:
            planned_days = max(int(d) for d in day_matches)
            if planned_days < expected_days:
                d3_score -= min(10, (expected_days - planned_days) * 3)
                d3_deductions.append(f"Itinerary planned {planned_days} days, expected {expected_days}")

        scores["itinerary_pacing"] = max(0, d3_score)
        scores["pacing_deductions"] = d3_deductions

        # -------------------------------------------------------------
        # DIMENSION 4: Budget Integrity & Room Math (Max 25 pts)
        # -------------------------------------------------------------
        d4_score = 25
        d4_deductions = []
        travellers = spec.get("travellers", 2)
        expected_rooms = math.ceil(travellers / 2)

        # Room occupancy math check
        if expected_rooms > 1 and "room_math" in str(expected_checks):
            # Check if lodging mentions rooms or double occupancy
            if "room" not in answer_text.lower() and "sharing" not in answer_text.lower() and "night" not in answer_text.lower():
                d4_score -= 5
                d4_deductions.append("Lodging does not account for room count")

        # Total cost sanity check
        if budget_summary:
            total = budget_summary.get("total_amount")
            if total is not None and total <= 0:
                d4_score -= 10
                d4_deductions.append("Budget total is non-positive")

        scores["budget_math"] = max(0, d4_score)
        scores["budget_deductions"] = d4_deductions

        # -------------------------------------------------------------
        # AGGREGATE TOTAL & GRADE
        # -------------------------------------------------------------
        total_score = (
            scores["grounding"]
            + scores["domain_intelligence"]
            + scores["itinerary_pacing"]
            + scores["budget_math"]
        )
        scores["total_score"] = total_score

        if total_score >= 90:
            grade = "A"
        elif total_score >= 80:
            grade = "B"
        elif total_score >= 70:
            grade = "C"
        else:
            grade = "F"

        scores["grade"] = grade
        scores["passed"] = total_score >= 70

        return scores
