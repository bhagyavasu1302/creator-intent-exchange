"""Requires a disposable PostgreSQL database in IX_TEST_DATABASE_URL."""

import base64
import os
import secrets
import time
import unittest
from unittest.mock import patch

from fastapi import Depends
from fastapi.testclient import TestClient

from app import auth, db, step_up
from app.main import app


@app.post("/test-step-up-action", include_in_schema=False)
def private(identity=Depends(step_up.require_step_up("test-fund"))):
    return {"id": identity["id"]}


@unittest.skipUnless(os.getenv("IX_TEST_DATABASE_URL"), "Provide an isolated PostgreSQL database")
class BrowserIdentityTest(unittest.TestCase):
    def setUp(self):
        self.email = f"{secrets.token_hex(10)}@example.net"
        self.env = patch.dict(os.environ, {
            "IX_DATABASE_URL": os.environ["IX_TEST_DATABASE_URL"],
            "IX_AUTH_SECRET": secrets.token_urlsafe(48),
            "IX_SMTP_HOST": "mail.test",
            "IX_SMTP_SENDER": "login@example.net",
            "IX_COOKIE_SECURE": "false",
            "IX_BOOTSTRAP_STAFF_EMAILS": self.email,
            "IX_OTP_ATTEMPT_LIMIT": "3",
            "IX_PUBLIC_ORIGINS": "http://testserver",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(db.close_pool)
        self.client = self.enterContext(TestClient(app))

    def login_code(self):
        with patch("app.auth.send_otp") as deliver:
            sent = self.client.post("/api/auth/otp/request", json={"email": self.email})
            self.assertEqual(sent.status_code, 204, sent.text)
            return deliver.call_args.args[1]

    def verify(self, code):
        return self.client.post("/api/auth/otp/verify", json={"email": self.email, "code": code})

    def test_wrong_codes_exhaust_challenge_and_untrusted_origin_is_rejected(self):
        blocked = self.client.post("/api/auth/otp/request", json={"email": self.email},
                                   headers={"Origin": "http://outside.example.net"})
        self.assertEqual(blocked.status_code, 403)
        code = self.login_code()
        wrong = "000000" if code != "000000" else "000001"
        for _ in range(3):
            self.assertEqual(self.verify(wrong).status_code, 401)
        self.assertEqual(self.verify(code).status_code, 401)

    def test_step_up_is_single_use_and_refresh_reuse_revokes_access(self):
        code = self.login_code()
        verified = self.verify(code)
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertEqual(verified.json()["roles"], ["member", "staff"])
        self.assertEqual(self.verify(code).status_code, 401)
        original_refresh = self.client.cookies.get(auth.REFRESH_COOKIE)
        self.assertEqual(self.client.get("/api/auth/me").json(), verified.json())
        self.assertEqual(self.client.post("/test-step-up-action").status_code, 403)
        enrolled = self.client.post("/api/auth/totp/enroll")
        self.assertEqual(enrolled.status_code, 200, enrolled.text)
        secret = base64.b32decode(enrolled.json()["secret"])
        current = int(time.time()) // 30
        confirmed = self.client.post("/api/auth/totp/confirm", json={"code": step_up.otp_at_step(secret, current)})
        self.assertEqual(confirmed.status_code, 204, confirmed.text)
        fresh_code = step_up.otp_at_step(secret, current + 1)
        issued = self.client.post("/api/auth/step-up", json={"code": fresh_code, "purpose": "test-fund"})
        self.assertEqual(issued.status_code, 200, issued.text)
        header = {"X-Step-Up-Proof": issued.json()["proof"]}
        self.assertEqual(self.client.post("/test-step-up-action", headers=header).status_code, 200)
        self.assertEqual(self.client.post("/test-step-up-action", headers=header).status_code, 403)
        self.assertEqual(self.client.post("/api/auth/refresh").status_code, 200)
        self.assertNotEqual(self.client.cookies.get(auth.REFRESH_COOKIE), original_refresh)
        replay = self.client.post("/api/auth/refresh", headers={"Cookie": f"{auth.REFRESH_COOKIE}={original_refresh}"})
        self.assertEqual(replay.status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)


if __name__ == "__main__":
    unittest.main()
