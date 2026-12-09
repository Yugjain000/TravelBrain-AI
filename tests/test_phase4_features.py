import unittest
import uuid
from datetime import timedelta
from fastapi.testclient import TestClient

from app import app
from src.api.auth import create_access_token, decode_access_token
from src.db.database import Database, _hash_password, _verify_password


class Phase4DatabaseAndAuthTests(unittest.TestCase):
    def setUp(self):
        # Use an in-memory or temp SQLite database for unit tests
        self.db = Database(":memory:")

    def test_password_hashing_and_verification(self):
        password = "SecretPassword123!"
        h, salt = _hash_password(password)
        self.assertTrue(h)
        self.assertTrue(salt)
        self.assertTrue(_verify_password(password, h, salt))
        self.assertFalse(_verify_password("WrongPassword", h, salt))

    def test_user_creation_and_authentication(self):
        user = self.db.create_user("test@example.com", "mypassword", "Test User")
        self.assertTrue(user["id"].startswith("usr_"))
        self.assertEqual(user["email"], "test@example.com")
        self.assertEqual(user["name"], "Test User")

        # Authenticate with correct credentials
        auth_user = self.db.authenticate_user("test@example.com", "mypassword")
        self.assertIsNotNone(auth_user)
        self.assertEqual(auth_user["id"], user["id"])

        # Authenticate with wrong password
        bad_auth = self.db.authenticate_user("test@example.com", "wrongpass")
        self.assertIsNone(bad_auth)

    def test_duplicate_email_rejected(self):
        self.db.create_user("unique@example.com", "pass123", "First User")
        with self.assertRaises(ValueError):
            self.db.create_user("unique@example.com", "pass456", "Duplicate User")

    def test_jwt_token_roundtrip(self):
        payload = {"sub": "usr_123", "email": "test@example.com"}
        token = create_access_token(payload, expires_delta=timedelta(hours=1))
        self.assertIsInstance(token, str)

        decoded = decode_access_token(token)
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded["sub"], "usr_123")
        self.assertEqual(decoded["email"], "test@example.com")

    def test_trip_crud_and_isolation(self):
        user_a = self.db.create_user("user_a@example.com", "pass123", "User A")
        user_b = self.db.create_user("user_b@example.com", "pass123", "User B")

        # User A saves a trip
        state = {"answer": "## Manali Itinerary\nDay 1...", "plan_status": "complete"}
        trip = self.db.save_trip(user_a["id"], "5 Days in Manali", "Manali", 5, state)
        self.assertTrue(trip["id"].startswith("trip_"))

        # User A can retrieve it
        retrieved = self.db.get_trip(trip["id"], user_id=user_a["id"])
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved["title"], "5 Days in Manali")
        self.assertEqual(retrieved["state"]["plan_status"], "complete")

        # User B cannot access User A's private trip
        unauthorized = self.db.get_trip(trip["id"], user_id=user_b["id"])
        self.assertIsNone(unauthorized)

        # Sharing trip generates token
        share_token = self.db.create_share_token(trip["id"], user_id=user_a["id"])
        self.assertIsNotNone(share_token)

        # Public user can view shared trip via token
        shared_view = self.db.get_shared_trip(share_token)
        self.assertIsNotNone(shared_view)
        self.assertEqual(shared_view["id"], trip["id"])

        # Deleting trip
        deleted = self.db.delete_trip(trip["id"], user_id=user_a["id"])
        self.assertTrue(deleted)
        self.assertIsNone(self.db.get_trip(trip["id"]))


class Phase4ApiEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.email = f"api_user_{uuid.uuid4().hex[:8]}@example.com"
        self.password = "Secr3tPassword!"

    def test_auth_register_login_me_cycle(self):
        # 1. Register
        reg_res = self.client.post(
            "/api/auth/register",
            json={"email": self.email, "password": self.password, "name": "API Tester"}
        )
        self.assertEqual(reg_res.status_code, 200)
        data = reg_res.json()
        self.assertTrue(data["success"])
        token = data["token"]

        headers = {"Authorization": f"Bearer {token}"}

        # 2. Get /me
        me_res = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["user"]["email"], self.email)

        # 3. Save a trip
        trip_payload = {
            "title": "Winter in Goa",
            "destination": "Goa",
            "duration_days": 4,
            "state": {"answer": "## 4 Days in Goa\nBeach & culture.", "plan_status": "complete"}
        }
        save_res = self.client.post("/api/trips", json=trip_payload, headers=headers)
        self.assertEqual(save_res.status_code, 200)
        trip_id = save_res.json()["trip"]["id"]

        # 4. List trips
        list_res = self.client.get("/api/trips", headers=headers)
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()["trips"]), 1)

        # 5. Export Markdown
        export_md = self.client.get(f"/api/trips/{trip_id}/export?format=md", headers=headers)
        self.assertEqual(export_md.status_code, 200)
        self.assertIn("## 4 Days in Goa", export_md.text)

        # 6. Export HTML
        export_html = self.client.get(f"/api/trips/{trip_id}/export?format=html", headers=headers)
        self.assertEqual(export_html.status_code, 200)
        self.assertIn("<!DOCTYPE html>", export_html.text)

        # 7. Share trip
        share_res = self.client.post(f"/api/trips/{trip_id}/share", headers=headers)
        self.assertEqual(share_res.status_code, 200)
        share_token = share_res.json()["share_token"]

        # 8. Unauthenticated public view
        pub_res = self.client.get(f"/api/shared/{share_token}")
        self.assertEqual(pub_res.status_code, 200)
        self.assertEqual(pub_res.json()["title"], "Winter in Goa")

        # 9. Refine trip
        refine_res = self.client.post(
            f"/api/trips/{trip_id}/refine",
            json={"refinement_instruction": "Add more seafood dining recommendations."},
            headers=headers
        )
        self.assertEqual(refine_res.status_code, 200)
        self.assertIn("seafood dining", refine_res.json()["refined_answer"])

        # 10. Login with credentials
        login_res = self.client.post(
            "/api/auth/login",
            json={"email": self.email, "password": self.password}
        )
        self.assertEqual(login_res.status_code, 200)
        self.assertTrue(login_res.json()["success"])

        # Bad login
        bad_login = self.client.post(
            "/api/auth/login",
            json={"email": self.email, "password": "WrongPassword!"}
        )
        self.assertEqual(bad_login.status_code, 401)

        # 11. Delete trip
        del_res = self.client.delete(f"/api/trips/{trip_id}", headers=headers)
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(del_res.json()["success"])

        # Verify deleted
        get_deleted = self.client.get(f"/api/trips/{trip_id}", headers=headers)
        self.assertEqual(get_deleted.status_code, 404)

        # 12. Logout
        logout_res = self.client.post("/api/auth/logout")
        self.assertEqual(logout_res.status_code, 200)

    def test_sse_stream_validation(self):
        empty_res = self.client.post("/api/travel/stream", json={"message": "   "})
        self.assertEqual(empty_res.status_code, 400)


if __name__ == "__main__":
    unittest.main()
