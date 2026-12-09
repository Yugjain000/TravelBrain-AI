"""
End-to-End Test Suite for Phase 4 Features:
1. User Registration, Login, Session / JWT Verification, Logout
2. Trip Persistence (CRUD) with multi-user tenant isolation
3. Markdown and HTML Itinerary Exporting
4. Public Share Link Generation & Anonymous Viewing
5. Interactive Itinerary Refinement
6. Live Server-Sent Events (SSE) Streaming
"""

import sys
from pathlib import Path

# Ensure workspace root is in sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import uuid
from fastapi.testclient import TestClient

from app import app
from src.agents.nodes import Deps, make_nodes
from src.graph.state import initial_state
from src.providers.registry import build_providers


def run_phase4_e2e():
    print("=" * 70)
    print("TRAVELBRAIN AI - PHASE 4 END-TO-END VERIFICATION SUITE")
    print("=" * 70)

    client = TestClient(app)

    # ---------------------------------------------------------
    # STEP 1: User Registration & Authentication
    # ---------------------------------------------------------
    print("\n[1/7] Testing User Registration & Authentication...")
    user_email = f"traveler_{uuid.uuid4().hex[:6]}@example.com"
    password = "SuperSecretPassword2026!"
    name = "Aarav Sharma"

    # Register
    reg_resp = client.post(
        "/api/auth/register",
        json={"email": user_email, "password": password, "name": name},
    )
    assert reg_resp.status_code == 200, f"Register failed: {reg_resp.text}"
    reg_data = reg_resp.json()
    assert reg_data["success"] is True
    assert reg_data["user"]["email"] == user_email
    assert reg_data["user"]["id"].startswith("usr_")
    token = reg_data["token"]
    headers = {"Authorization": f"Bearer {token}"}
    print(f"  [OK] User registered successfully: id={reg_data['user']['id']}, email={user_email}")

    # Verify Current User (/api/auth/me) with Bearer Token
    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200, f"/me failed: {me_resp.text}"
    assert me_resp.json()["user"]["email"] == user_email
    print(f"  [OK] /api/auth/me returned correct profile via JWT Bearer header")

    # Login with credentials
    login_resp = client.post(
        "/api/auth/login",
        json={"email": user_email, "password": password},
    )
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    assert login_resp.json()["success"] is True
    print(f"  [OK] /api/auth/login authenticated successfully")

    # Bad login
    bad_login = client.post(
        "/api/auth/login",
        json={"email": user_email, "password": "WrongPassword123"},
    )
    assert bad_login.status_code == 401
    print(f"  [OK] /api/auth/login rejected invalid credentials with 401 Unauthorized")

    # ---------------------------------------------------------
    # STEP 2: Plan Generation & Trip Persistence (FR-10)
    # ---------------------------------------------------------
    print("\n[2/7] Generating Real Trip Plan & Persisting to Database...")
    providers = build_providers()

    def fake_llm(system, user):
        return (
            "## Trip Summary\nA 5-day winter journey from Delhi to Manali for 2 travellers.\n\n"
            "## Day-by-Day Itinerary\n"
            "Day 1: Scenic journey from New Delhi to Chandigarh, transfer to Manali. Check-in.\n"
            "Day 2: Stroll down Mall Road, visit Hadimba Temple and Old Manali riverside.\n"
            "Day 3: Solang Valley snow excursions, cable car ride, winter landscapes.\n"
            "Day 4: Vashisht hot water sulphur springs and Jogini Waterfall trail.\n"
            "Day 5: Tibetan Monastery, handicraft shopping and return transfer.\n\n"
            "## Budget Breakdown\n"
            "Total estimated spend is fully structured with verified hotel nightly pricing."
        )

    deps = Deps(providers, fake_llm)
    nodes = make_nodes(deps)

    plan_state = initial_state("Plan a 5 day trip from Delhi to Manali for 2 people in December")
    plan_state.update({
        "request": {
            "origin": "Delhi",
            "destinations": ["Manali"],
            "start_date": "2026-12-05",
            "end_date": "2026-12-09",
            "duration_days": 5,
            "travellers": 2,
            "budget_tier": "mid",
        }
    })
    for agent_name in ("flight_agent", "hotel_agent", "weather_agent", "journey_agent"):
        plan_state.update(nodes[agent_name](dict(plan_state)))
    plan_state.update(nodes["budget"](plan_state))
    plan_state.update(nodes["itinerary"](plan_state))
    plan_state.update(nodes["final"](plan_state))

    trip_payload = {
        "title": "5-Day Winter Wonderland in Manali",
        "destination": "Manali",
        "duration_days": 5,
        "state": {
            "answer": plan_state["answer"],
            "plan_status": plan_state["plan_status"],
            "budget_summary": plan_state.get("budget_summary"),
        },
    }

    save_resp = client.post("/api/trips", json=trip_payload, headers=headers)
    assert save_resp.status_code == 200, f"Save trip failed: {save_resp.text}"
    saved_trip = save_resp.json()["trip"]
    trip_id = saved_trip["id"]
    assert trip_id.startswith("trip_")
    print(f"  [OK] Saved trip to SQLite database: trip_id={trip_id}, title='{saved_trip['title']}'")

    # Fetch Trip by ID
    get_resp = client.get(f"/api/trips/{trip_id}", headers=headers)
    assert get_resp.status_code == 200
    retrieved_trip = get_resp.json()["trip"]
    assert retrieved_trip["id"] == trip_id
    assert retrieved_trip["destination"] == "Manali"
    assert "Solang Valley" in retrieved_trip["state"]["answer"]
    print(f"  [OK] Retrieved trip by ID with verified itinerary content")

    # List Trips
    list_resp = client.get("/api/trips", headers=headers)
    assert list_resp.status_code == 200
    trips_list = list_resp.json()["trips"]
    assert len(trips_list) >= 1
    assert any(t["id"] == trip_id for t in trips_list)
    print(f"  [OK] Listed user trips: found {len(trips_list)} trip(s)")

    # ---------------------------------------------------------
    # STEP 3: Export Capabilities (Markdown & HTML) (FR-11)
    # ---------------------------------------------------------
    print("\n[3/7] Testing Export Features (Markdown & HTML)...")

    # Export Markdown
    exp_md = client.get(f"/api/trips/{trip_id}/export?format=md", headers=headers)
    assert exp_md.status_code == 200
    assert "text/markdown" in exp_md.headers["content-type"]
    assert "attachment; filename=" in exp_md.headers["content-disposition"]
    assert "## Day-by-Day Itinerary" in exp_md.text
    assert "Solang Valley" in exp_md.text
    print(f"  [OK] Exported Markdown ({len(exp_md.text)} bytes) with Content-Disposition headers")

    # Export HTML
    exp_html = client.get(f"/api/trips/{trip_id}/export?format=html", headers=headers)
    assert exp_html.status_code == 200
    assert "text/html" in exp_html.headers["content-type"]
    assert "<!DOCTYPE html>" in exp_html.text
    assert "<style>" in exp_html.text
    assert "5-Day Winter Wonderland in Manali" in exp_html.text
    print(f"  [OK] Exported Standalone Styled HTML ({len(exp_html.text)} bytes) with embedded styles")

    # ---------------------------------------------------------
    # STEP 4: Public Share Link Generation & Anonymous Viewing (FR-11)
    # ---------------------------------------------------------
    print("\n[4/7] Testing Public Sharing & Unauthenticated Viewing...")

    share_resp = client.post(f"/api/trips/{trip_id}/share", headers=headers)
    assert share_resp.status_code == 200
    share_token = share_resp.json()["share_token"]
    assert share_token
    print(f"  [OK] Generated unique share token: {share_token}")

    # Anonymous user views shared trip (no auth header, no cookies)
    anon_client = TestClient(app)
    public_view = anon_client.get(f"/api/shared/{share_token}")
    assert public_view.status_code == 200
    shared_data = public_view.json()
    assert shared_data["id"] == trip_id
    assert shared_data["title"] == "5-Day Winter Wonderland in Manali"
    assert "password" not in shared_data
    assert "user_id" not in shared_data
    print(f"  [OK] Anonymous viewer accessed shared trip without credentials (safe sanitized payload)")

    # Invalid token check
    invalid_view = anon_client.get("/api/shared/invalid_token_xyz_999")
    assert invalid_view.status_code == 404
    print(f"  [OK] Invalid share token correctly returned 404 Not Found")

    # ---------------------------------------------------------
    # STEP 5: Itinerary Refinement (FR-7)
    # ---------------------------------------------------------
    print("\n[5/7] Testing Conversational Itinerary Refinement...")
    refine_instruction = "Add 2 authentic local Himachali food joints (Siddu, Dham) and a café recommendation in Old Manali."
    refine_resp = client.post(
        f"/api/trips/{trip_id}/refine",
        json={"refinement_instruction": refine_instruction},
        headers=headers,
    )
    assert refine_resp.status_code == 200
    refine_data = refine_resp.json()
    assert refine_data["success"] is True
    assert "Himachali food joints" in refine_data["refined_answer"]

    # Verify updated trip in DB reflects refinement
    updated_trip = client.get(f"/api/trips/{trip_id}", headers=headers).json()["trip"]
    assert "Himachali food joints" in updated_trip["state"]["answer"]
    print(f"  [OK] Itinerary successfully refined and persisted back to database")

    # ---------------------------------------------------------
    # STEP 6: Multi-Tenant Security & User Isolation
    # ---------------------------------------------------------
    print("\n[6/7] Testing Multi-Tenant Data Isolation...")
    user2_email = f"user2_{uuid.uuid4().hex[:6]}@example.com"
    user2_reg = client.post(
        "/api/auth/register",
        json={"email": user2_email, "password": "Password456!", "name": "Other User"},
    )
    user2_token = user2_reg.json()["token"]
    user2_headers = {"Authorization": f"Bearer {user2_token}"}

    # User 2 list should not include User 1's trip
    u2_trips = client.get("/api/trips", headers=user2_headers).json()["trips"]
    assert not any(t["id"] == trip_id for t in u2_trips)
    print(f"  [OK] User 2 trip list is strictly isolated (cannot see User 1's trips)")

    # User 2 cannot access User 1's trip directly
    u2_get = client.get(f"/api/trips/{trip_id}", headers=user2_headers)
    assert u2_get.status_code == 404
    print(f"  [OK] User 2 denied access to User 1's private trip (404 Not Found)")

    # User 2 cannot delete User 1's trip
    u2_del = client.delete(f"/api/trips/{trip_id}", headers=user2_headers)
    assert u2_del.status_code == 404
    print(f"  [OK] User 2 denied deletion of User 1's private trip (404 Not Found)")

    # User 1 can delete their own trip
    u1_del = client.delete(f"/api/trips/{trip_id}", headers=headers)
    assert u1_del.status_code == 200
    print(f"  [OK] User 1 successfully deleted their own trip")

    # ---------------------------------------------------------
    # STEP 7: Live SSE Streaming Validation (FR-13)
    # ---------------------------------------------------------
    print("\n[7/7] Testing Live Server-Sent Events (SSE) Streaming...")

    # Empty payload rejection
    sse_empty = client.post("/api/travel/stream", json={"message": "   "})
    assert sse_empty.status_code == 400
    print(f"  [OK] SSE endpoint validates empty messages with 400 Bad Request")

    # Live SSE streaming response structure
    with client.stream(
        "POST",
        "/api/travel/stream",
        json={"message": "Weekend in Jaipur"},
    ) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        events_received = []
        for line in response.iter_lines():
            if line.startswith("event:"):
                events_received.append(line)
            if len(events_received) >= 4:
                break
        print(f"  [OK] SSE stream connected and received live event types:")
        for ev in events_received:
            print(f"       -> {ev}")

    print("\n" + "=" * 70)
    print("ALL PHASE 4 END-TO-END VERIFICATION CHECKS PASSED WITH 100% SUCCESS!")
    print("=" * 70)


if __name__ == "__main__":
    try:
        run_phase4_e2e()
    except Exception as e:
        print(f"\n[FAILED] Verification error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
