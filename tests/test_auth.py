from __future__ import annotations

import http.cookiejar
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from unittest.mock import patch

from planttrace import auth
from planttrace.server import PlantTraceHandler, create_server
from planttrace.utils import PROJECT_ROOT

ROOT = PROJECT_ROOT


class AuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = ROOT / "tests" / "_tmp" / f"auth_{uuid.uuid4().hex[:8]}"
        self.scratch.mkdir(parents=True, exist_ok=True)
        self.db = self.scratch / "auth.sqlite3"
        self.env = patch.dict(
            os.environ,
            {"PLANTRACE_AUTH_DB": str(self.db), "PLANTRACE_SESSION_TTL_SECONDS": "3600"},
        )
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()

    def test_create_authenticate_sessions_and_public_fields(self) -> None:
        admin = auth.create_user("admin", "correct-horse-1", role="admin", display_name="值班管理员")
        self.assertEqual(admin["username"], "admin")
        self.assertEqual(admin["role"], "admin")
        self.assertEqual(admin["display_name"], "值班管理员")
        self.assertNotIn("password_hash", admin)
        self.assertNotIn("password_salt", admin)
        self.assertEqual(auth.status()["configured"], True)
        self.assertEqual(auth.status()["user_count"], 1)
        self.assertIsNone(auth.authenticate("admin", "wrong-password"))
        self.assertEqual(auth.authenticate("admin", "correct-horse-1")["username"], "admin")
        self.assertIsNone(auth.authenticate("ADMIN", "wrong-password"))
        self.assertEqual(auth.authenticate("ADMIN", "correct-horse-1")["role"], "admin")

        session = auth.create_session("admin")
        self.assertIsNotNone(session)
        self.assertTrue(session["token"])
        user = auth.get_user_by_token(session["token"])
        self.assertEqual(user["username"], "admin")
        self.assertEqual(user["role"], "admin")
        self.assertIsNone(auth.get_user_by_token("not-a-session"))
        auth.revoke_session(session["token"])
        self.assertIsNone(auth.get_user_by_token(session["token"]))
        self.assertEqual(auth.list_users()[0]["username"], "admin")
        self.assertTrue(auth.get_user_by_token(auth.create_session("admin")["token"])["role"] == "admin")

    def test_role_validation_last_admin_and_password_policy(self) -> None:
        admin = auth.create_user("admin", "correct-horse-1", role="admin")
        self.assertEqual(admin["role"], "admin")
        with self.assertRaises(ValueError):
            auth.create_user("shortpass", "1234567", role="viewer")
        with self.assertRaises(ValueError):
            auth.create_user("badrole", "correct-horse-1", role="owner")
        with self.assertRaises(ValueError):
            auth.create_user("admin", "another-pass-2", role="viewer")
        with self.assertRaises(ValueError):
            auth.update_user("admin", role="viewer")
        with self.assertRaises(ValueError):
            auth.delete_user("admin")
        second = auth.create_user("admin2", "correct-horse-2", role="admin")
        self.assertEqual(second["role"], "admin")
        updated = auth.update_user("admin", role="viewer")
        self.assertEqual(updated["role"], "viewer")
        with self.assertRaises(ValueError):
            auth.delete_user("admin2")
        with self.assertRaises(ValueError):
            auth.delete_user("missing")
        self.assertEqual({user["username"] for user in auth.list_users()}, {"admin", "admin2"})

    def test_password_reset_revokes_sessions_and_audit_is_recorded(self) -> None:
        auth.create_user("operator", "initial-pass-1", role="engineer", display_name="操作员")
        session = auth.create_session("operator")
        self.assertIsNotNone(auth.get_user_by_token(session["token"]))
        updated = auth.update_user("operator", password="new-pass-2")
        self.assertEqual(updated["username"], "operator")
        self.assertIsNone(auth.get_user_by_token(session["token"]))
        self.assertIsNotNone(auth.authenticate("operator", "new-pass-2"))
        self.assertIsNone(auth.authenticate("operator", "initial-pass-1"))
        actions = {row["action"] for row in auth.list_audit()}
        self.assertIn("user_create", actions)
        self.assertIn("user_update", actions)
        self.assertEqual(auth.get_user_by_token(auth.create_session("operator")["token"])["role"], "engineer")

    def test_http_login_rbac_bearer_and_logout(self) -> None:
        auth.create_user("admin", "correct-horse-1", role="admin", display_name="管理员")
        auth.create_user("viewer", "correct-horse-2", role="viewer", display_name="只读用户")
        server = create_server("127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        base = f"http://127.0.0.1:{server.server_address[1]}"
        thread.start()

        def request(opener, method: str, path: str, payload=None, headers=None):
            data = None if payload is None else json.dumps(payload).encode("utf-8")
            req_headers = {"Content-Type": "application/json"}
            req_headers.update(headers or {})
            request_obj = urllib.request.Request(base + path, data=data, method=method, headers=req_headers)
            try:
                with opener.open(request_obj, timeout=20) as response:
                    body = json.loads(response.read().decode("utf-8"))
                    return response.status, body, response.headers
            except urllib.error.HTTPError as exc:
                body = json.loads(exc.read().decode("utf-8"))
                return exc.code, body, exc.headers

        try:
            with patch.object(PlantTraceHandler, "log_message", lambda *args, **kwargs: None):
                anonymous = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                self.assertEqual(request(anonymous, "GET", "/api/overview")[0], 401)
                self.assertEqual(request(anonymous, "GET", "/api/auth/status")[1]["configured"], True)
                self.assertEqual(request(anonymous, "POST", "/api/auth/login", {"username": "admin", "password": "bad"})[0], 401)

                admin_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                status, login, headers = request(admin_opener, "POST", "/api/auth/login", {"username": "admin", "password": "correct-horse-1"})
                self.assertEqual(status, 200)
                self.assertEqual(login["user"]["role"], "admin")
                self.assertIn("planttrace_session=", headers.get("Set-Cookie", ""))
                token = login["token"]
                self.assertEqual(request(admin_opener, "GET", "/api/overview")[0], 200)

                bearer = urllib.request.build_opener()
                self.assertEqual(request(bearer, "GET", "/api/overview", headers={"Authorization": f"Bearer {token}"})[0], 200)

                created = request(admin_opener, "POST", "/api/users/create", {"username": "engineer2", "password": "correct-horse-3", "role": "engineer"})
                self.assertEqual(created[0], 200)
                self.assertEqual(created[1]["user"]["role"], "engineer")
                self.assertIn("engineer2", {user["username"] for user in request(admin_opener, "GET", "/api/users")[1]["users"]})
                self.assertEqual(request(admin_opener, "POST", "/api/users/delete", {"username": "admin"})[0], 400)

                viewer_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                self.assertEqual(request(viewer_opener, "POST", "/api/auth/login", {"username": "viewer", "password": "correct-horse-2"})[0], 200)
                self.assertEqual(request(viewer_opener, "GET", "/api/overview")[0], 200)
                self.assertEqual(request(viewer_opener, "GET", "/api/users")[0], 403)
                self.assertEqual(request(viewer_opener, "POST", "/api/run", {"task_id": "cnc_001_weekly_health_diagnosis"})[0], 403)
                self.assertEqual(request(viewer_opener, "POST", "/api/ingest", {"kind": "logs", "format": "csv", "content": "date,failure_mode_id,check_id,passed,duration_sec\\n"})[0], 403)

                self.assertEqual(request(admin_opener, "POST", "/api/auth/logout")[0], 200)
                self.assertEqual(request(admin_opener, "GET", "/api/overview")[0], 401)
                self.assertIn("login", {row["action"] for row in auth.list_audit()})
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)


if __name__ == "__main__":
    unittest.main()
