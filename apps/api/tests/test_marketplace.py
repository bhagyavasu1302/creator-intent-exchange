"""Exercise live API routes against an isolated PostgreSQL schema."""

from contextlib import ExitStack
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient

from app.main import app
from app.db import close_pool


@unittest.skipUnless(os.environ.get("IX_RUN_INTEGRATION") == "1", "requires local PostgreSQL")
class MarketplaceFlow(unittest.TestCase):
    def test_join_find_claim_and_release(self):
        database = os.environ["IX_DATABASE_URL"]
        schema = f"ix_test_{uuid4().hex}"
        with psycopg.connect(database, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                self.run_flow(make_conninfo(database, options=f"-csearch_path={schema}"))
            finally:
                close_pool()
                admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

    def run_flow(self, database):
        codes = {}

        def email_code(email, code, _lifetime):
            codes[email] = code

        def call(client, method, path, expected=200, **kwargs):
            result = client.request(method, "/api" + path, **kwargs)
            self.assertEqual(result.status_code, expected, result.text)
            return result.json() if result.content else None

        with patch.dict(os.environ, {
            "IX_DATABASE_URL": database,
            "IX_BOOTSTRAP_STAFF_EMAILS": "staff@example.test",
            "IX_COOKIE_SECURE": "false",
            "IX_SMTP_HOST": "unused-in-test",
            "IX_SMTP_SENDER": "test@example.test",
            "IX_AUTH_SECRET": uuid4().hex + uuid4().hex,
            "IX_CLAIM_SECRET": uuid4().hex + uuid4().hex,
        }), patch("app.auth.send_otp", side_effect=email_code), ExitStack() as stack:
            stack.enter_context(TestClient(app))
            staff, creator, merchant, member = [TestClient(app) for _ in range(4)]
            for client, name in zip((staff, creator, merchant, member), ("staff", "creator", "merchant", "member")):
                address = name + "@example.test"
                call(client, "POST", "/auth/otp/request", 204, json={"email": address})
                call(client, "POST", "/auth/otp/verify", json={"email": address, "code": codes[address]})
            call(member, "PUT", "/config", 403, json={"hold_hours": 0})
            call(staff, "PUT", "/config", json={"categories": ["Stays"], "markets": ["Goa"], "hold_hours": 0, "demand_min": 2})
            call(creator, "POST", "/pass/me", json={"slug": "goa-community", "name": "Goa community"})
            call(member, "POST", "/community", json={"slug": "goa-community"})
            organization = call(merchant, "POST", "/merchants", json={"name": "Coastal stays"})
            offer = call(merchant, "POST", "/offers", json={
                "merchant_id": organization["id"], "title": "Weekend stay", "description": "Two nights",
                "category": "Stays", "market": "Goa", "price": 1800000, "reward": 90000,
                "budget": 90000, "inventory": 1,
            })
            request = {
                "category": "Stays", "market": "Goa", "max_price": 2000000,
                "description": "Weekend stay", "keep_active": True,
            }
            first_request = call(member, "POST", "/intents", json=request)
            call(member, "POST", "/intents", json=request)
            self.assertEqual(call(merchant, "GET", "/demand"), [])
            other_member = TestClient(app)
            other_email = "other@example.test"
            call(other_member, "POST", "/auth/otp/request", 204, json={"email": other_email})
            call(other_member, "POST", "/auth/otp/verify",
                 json={"email": other_email, "code": codes[other_email]})
            second_request = call(other_member, "POST", "/intents", json=request)
            self.assertEqual(call(merchant, "GET", "/demand"),
                             [{"category": "Stays", "market": "Goa", "count": 2}])
            call(other_member, "DELETE", f"/intents/{first_request['id']}", 404)
            call(other_member, "DELETE", f"/intents/{second_request['id']}", 204)
            self.assertEqual(call(merchant, "GET", "/demand"), [])

            call(staff, "POST", f"/offers/{offer['id']}/review", json={"approve": True})
            call(creator, "POST", "/agency", json={"kind": "category", "value": "Stays"})
            self.assertEqual(call(member, "GET", "/offers"), [])
            self.assertEqual(len(call(other_member, "GET", "/offers")), 1)
            call(creator, "DELETE", "/agency/category/Stays", 204)
            intent = call(member, "POST", "/intents", json={
                "category": "Stays", "market": "Goa", "max_price": 2000000,
                "description": "Weekend stay, contact member@example.test", "keep_active": True,
            })
            self.assertEqual(intent["matches"][0]["id"], offer["id"])
            self.assertNotIn("member@example.test", intent["description"])
            self.assertEqual(call(member, "GET", "/intents")[0]["matches"][0]["id"], offer["id"])
            path = f"/offers/{offer['id']}/claims"
            key = {"Idempotency-Key": uuid4().hex}
            claim = call(member, "POST", path, 201, headers=key)
            retry = call(member, "POST", path, 201, headers=key)
            self.assertEqual(claim["id"], retry["id"])
            self.assertEqual(claim["code"], retry["code"])
            self.assertEqual(call(member, "GET", "/offers"), [])
            call(merchant, "POST", "/merchant/claims/confirm", json={
                "code": claim["code"], "amount_paise": 1800000, "order_reference": "booking-1",
            })
            call(member, "POST", f"/claims/{claim['id']}/confirm", json={"accepted": True})
            from app.transactions import maintain_claims
            maintain_claims()
            self.assertEqual(call(creator, "GET", "/rewards")[0]["available_paise"], 27000)
            self.assertEqual(call(member, "GET", "/rewards")[0]["available_paise"], 45000)


if __name__ == "__main__":
    unittest.main()
