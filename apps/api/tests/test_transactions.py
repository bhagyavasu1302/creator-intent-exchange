"""Transaction invariants. DB tests run in an isolated temporary PostgreSQL schema."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
from fastapi import HTTPException
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app import transactions as tx
from app.db import close_pool, connect, migrate


class SplitTest(unittest.TestCase):
    def test_reference_split(self):
        self.assertEqual(tx.split_reward(135_000, 5000, 3000), (67_500, 40_500, 27_000))

    def test_largest_remainder_preserves_every_paisa(self):
        for amount in range(1000):
            with self.subTest(amount=amount):
                self.assertEqual(sum(tx.split_reward(amount, 4478, 5265)), amount)


@unittest.skipUnless(os.getenv("IX_TRANSACTION_TEST_DATABASE_URL"), "Set a PostgreSQL test database URL")
class TransactionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.test_database = os.environ["IX_TRANSACTION_TEST_DATABASE_URL"]
        cls.schema = "tx_test_" + uuid4().hex
        cls.old_url = os.getenv("IX_DATABASE_URL")
        cls.old_secret = os.getenv("IX_CLAIM_SECRET")
        with psycopg.connect(cls.test_database) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(cls.schema)))
        cls.addClassCleanup(cls.cleanup_schema)
        close_pool()
        os.environ["IX_DATABASE_URL"] = make_conninfo(cls.test_database, options=f"-c search_path={cls.schema}")
        os.environ["IX_CLAIM_SECRET"] = uuid4().hex
        migrate()
        with connect() as conn:
            conn.execute("""
                INSERT INTO settings (key, value) VALUES ('claim_limit','10'), ('member_confirm_hours','24')
                ON CONFLICT (key) DO UPDATE SET value = excluded.value
                """)
            conn.execute("UPDATE settings SET value = '0' WHERE key = 'hold_hours'")
            conn.execute("""
                INSERT INTO users (id, email) SELECT n::text, n || '@example.test' FROM generate_series(1, 30) n;
                INSERT INTO merchants(id, name, verified) VALUES ('merchant','Transaction test merchant',true);
                INSERT INTO merchant_staff(merchant_id, user_id, role) VALUES ('merchant', '1', 'owner');
                INSERT INTO passes(id, creator_id, slug, name) VALUES ('pass','2','test-pass','Test pass');
                INSERT INTO community_members(user_id, pass_id) VALUES ('3','pass');
                INSERT INTO offers(id, merchant_id, title, description, category, market, price, reward, budget, inventory, status)
                    VALUES ('main','merchant','Main offer','Test offer','test','test',1800000,90000,90000,1,'live'),
                           ('race','merchant','Race offer','Test offer','test','test',100000,10000,50000,20,'live'),
                           ('expire','merchant','Expiring offer','Test offer','test','test',100000,10000,10000,1,'live');
                """)

    @classmethod
    def cleanup_schema(cls):
        close_pool()
        for name, value in (("IX_DATABASE_URL", cls.old_url), ("IX_CLAIM_SECRET", cls.old_secret)):
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        with psycopg.connect(cls.test_database) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(cls.schema)))

    def test_accept_dispute_resolve_release_and_reverse(self):
        member, merchant, creator = {"id": "3"}, {"id": "1"}, {"id": "2"}
        claim = tx.create_claim("main", "main-claim", member)
        self.assertEqual(tx.create_claim("main", "main-claim", member)["code"], claim["code"])
        confirmation = tx.MerchantConfirmation(code=claim["code"], amount_paise=1800000, order_reference="sale")
        tx.confirm_at_merchant(confirmation, merchant)
        accepted = tx.confirm_as_member(claim["id"], tx.MemberConfirmation(accepted=True), member)
        self.assertEqual(accepted["creator_reward"], 27000)
        tx.confirm_as_member(claim["id"], tx.MemberConfirmation(accepted=False, reason="Needs review"), member)
        self.assertEqual(tx.maintain_claims(), 0)
        tx.resolve_dispute(claim["id"], tx.StaffResolution(release=True), {"id": "4"})
        self.assertEqual(tx.maintain_claims(), 1)
        self.assertEqual(tx.rewards(creator)[0]["available_paise"], 27000)
        tx.reverse_reward(claim["id"], tx.StaffReversal(reason="Refunded"), {"id": "4"})
        self.assertEqual(tx.rewards(creator), [])
        with connect() as conn:
            balances = conn.execute(
                "SELECT sum(amount_paise) AS net FROM claim_ledger_entries WHERE claim_id = %s GROUP BY action",
                (claim["id"],),
            ).fetchall()
            self.assertTrue(balances)
            self.assertTrue(all(row["net"] == 0 for row in balances))
        with self.assertRaises(psycopg.errors.RaiseException):
            with connect() as conn:
                conn.execute("DELETE FROM claim_journal WHERE claim_id = %s", (claim["id"],))

    def test_expiry_restores_offer(self):
        claim = tx.create_claim("expire", "expire-claim", {"id": "4"})
        with connect() as conn:
            conn.execute("UPDATE claims SET expires_at = now() WHERE id = %s", (claim["id"],))
        self.assertEqual(tx.maintain_claims(), 1)
        with connect() as conn:
            offer = conn.execute("SELECT budget, inventory FROM offers WHERE id = 'expire'").fetchone()
        self.assertEqual(offer, {"budget": 10000, "inventory": 1})

    def test_parallel_claims_cannot_exceed_budget(self):
        def attempt(index):
            try:
                return tx.create_claim("race", f"key-{index}", {"id": str(index)})
            except HTTPException as exc:
                if exc.status_code != 409:
                    raise
                return None

        with ThreadPoolExecutor(max_workers=12) as executor:
            results = list(executor.map(attempt, range(5, 25)))
        self.assertEqual(sum(result is not None for result in results), 5)
        with connect() as conn:
            offer = conn.execute("SELECT budget, inventory FROM offers WHERE id = 'race'").fetchone()
        self.assertEqual(offer, {"budget": 0, "inventory": 15})


if __name__ == "__main__":
    unittest.main()
