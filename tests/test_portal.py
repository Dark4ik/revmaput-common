"""Run with PORTAL_TEST_DB=1 against a disposable migrated PostgreSQL database."""
import os
import secrets
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


@unittest.skipUnless(os.getenv("PORTAL_TEST_DB") == "1", "requires isolated PostgreSQL")
class AccountTest(unittest.TestCase):
    def test_oauth_ownership_diary_and_roles(self):
        uid = secrets.token_hex(10)
        name = "test-" + uid
        with patch.object(settings, "yandex_client_id", "test"), patch.object(
                settings, "yandex_admin_login", name), TestClient(
                    app, base_url=settings.site_origin, headers={"Origin": settings.site_origin}) as c:
            def login(user, login_name, screening=None):
                start = c.post("/account/login", json={"screening": screening})
                self.assertEqual(start.status_code, 200)
                qs = parse_qs(urlsplit(start.json()["url"]).query)
                self.assertEqual(qs["code_challenge_method"], ["S256"])
                params = {"state": qs["state"][0], "code": "test"}
                with patch("app.api.auth.yandex_profile", return_value=(user, login_name)):
                    res = c.get("/account/callback", params=params, follow_redirects=False)
                self.assertEqual(res.status_code, 303)
                self.assertIn("HttpOnly", res.headers["set-cookie"])
                current = c.get("/account/me").json()["user"]
                self.assertIsNotNone(current)
                return current

            self.assertEqual(c.get("/account/diary").status_code, 401)
            self.assertEqual(c.post("/account/login", json={}, headers={"Origin": "https://example.com"}).status_code, 403)
            self.assertEqual(c.get("/account/callback?code=x&state=y", follow_redirects=False).headers["location"],
                             "/account?auth=expired")
            token = c.post("/screening/sessions").json()["session_token"]
            path = "/screening/sessions/" + token
            c.post(path + "/answers", json={"question_code": "В1", "value": "yes"}).raise_for_status()
            patient = login(uid, "patient", token)
            self.assertFalse(patient["admin"])
            self.assertEqual(c.get("/account/admin").status_code, 403)
            self.assertEqual(c.get("/account/results").json()[0]["token"], token)
            c.get(path + "/result.pdf").raise_for_status()
            entry = {"date": "2026-03-10", "pain": 4, "notes": "Тестовая запись"}
            headers = {"X-Portal-User": patient["id"]}
            for value in (4, 6):
                entry["pain"] = value
                c.put("/account/diary", json=entry, headers=headers).raise_for_status()
            self.assertEqual(c.get("/account/diary").json()[0]["pain"], 6)
            self.assertEqual(len(c.get("/account/diary").json()), 1)
            c.post("/account/logout").raise_for_status()
            self.assertEqual(c.get(path + "/result").status_code, 404)
            admin = login("2" + uid, name.replace("-", "."))
            self.assertTrue(admin["admin"])
            self.assertEqual(c.get("/account/diary").json(), [])
            self.assertEqual(c.put("/account/diary", json=entry, headers=headers).status_code, 409)
            self.assertEqual(c.get(path + "/result.pdf").status_code, 404)
            report = c.get("/account/admin")
            report.raise_for_status()
            self.assertNotIn(entry["notes"], report.text)
            self.assertNotIn(token, report.text)
            c.post("/account/logout").raise_for_status()
            self.assertFalse(login("3" + uid, name)["admin"])
            c.post("/account/logout").raise_for_status()
            self.assertEqual(login(uid, "renamed")["id"], patient["id"])
            self.assertEqual(c.get("/account/diary").json()[0]["notes"], entry["notes"])
