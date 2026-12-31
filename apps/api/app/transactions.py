"""Claim state transitions and the internal rewards ledger."""

import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints

from .auth import current_user, require_role
from .catalog import settings
from .db import connect

router = APIRouter(tags=["transactions"])
Member = Annotated[dict, Depends(require_role("member"))]
Merchant = Annotated[dict, Depends(require_role("merchant"))]
Staff = Annotated[dict, Depends(require_role("staff"))]
User = Annotated[dict, Depends(current_user)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)]
PageSize = Annotated[int, Query(ge=1, le=100)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=32, max_length=32, pattern=r"^[a-fA-F0-9]+$")]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class MerchantConfirmation(BaseModel):
    code: Code
    amount_paise: Annotated[int, Field(gt=0, le=2**63 - 1)]
    order_reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class MerchantRejection(BaseModel):
    code: Code
    reason: Reason


class MemberConfirmation(BaseModel):
    accepted: bool
    reason: Reason | None = None


class StaffResolution(BaseModel):
    release: bool
    reason: Reason | None = None


class StaffReversal(BaseModel):
    reason: Reason


class ClaimView(BaseModel):
    id: str
    offer_id: str
    offer_title: str | None = None
    status: str
    currency: str
    reward_paise: int
    confirmed_amount_paise: int | None = None
    expires_at: datetime
    hold_until: datetime | None = None
    confirm_by: datetime | None = None
    created_at: datetime
    dispute_reason: str | None = None
    member_reward: int
    creator_reward: int
    platform_reward: int


class IssuedClaim(ClaimView):
    code: str | None = None


class RewardBalance(BaseModel):
    currency: str
    held_paise: int
    available_paise: int


def now() -> datetime:
    return datetime.now(timezone.utc)


def code_for(claim_id: str) -> str:
    secret = os.getenv("IX_CLAIM_SECRET", "")
    if len(secret.encode()) < 32:
        raise HTTPException(503, "Claim issuance requires a configured server secret")
    return hmac.new(secret.encode(), claim_id.encode(), hashlib.sha256).hexdigest()[:32]


def digest(code: str) -> str:
    return hashlib.sha256(code.lower().encode()).hexdigest()


def claim_view(claim: dict) -> dict:
    return {
        field: claim.get(field)
        for field in (
            "id", "offer_id", "offer_title", "status", "currency", "reward_paise",
            "confirmed_amount_paise", "expires_at", "hold_until", "confirm_by", "created_at",
            "dispute_reason", "member_reward", "creator_reward", "platform_reward",
        )
    }


def offer_account(claim: dict) -> str:
    return f"offer:{claim['offer_id']}:budget"


def reserved_account(claim: dict) -> str:
    return f"claim:{claim['id']}:reserved"


def held_account(claim: dict) -> str:
    return f"claim:{claim['id']}:held"


def journal(conn, claim: dict, action: str, postings: dict[str, int]) -> None:
    conn.execute(
        "INSERT INTO claim_journal (claim_id, action, currency, postings) VALUES (%s,%s,%s,%s)",
        (claim["id"], action, claim["currency"], Jsonb({k: v for k, v in postings.items() if v})),
    )


def split_reward(pool: int, member_bps: int, creator_bps: int) -> tuple[int, int, int]:
    weights = (member_bps, creator_bps, 10000 - member_bps - creator_bps)
    if pool < 0 or min(weights) < 0:
        raise ValueError("Invalid reward split")
    amounts = [pool * weight // 10000 for weight in weights]
    priority = sorted(range(len(weights)), key=lambda i: (-(pool * weights[i] % 10000), i))
    for index in priority[:pool - sum(amounts)]:
        amounts[index] += 1
    return tuple(amounts)


def update_status(conn, claim: dict, status: str, reason: str | None = None) -> dict:
    return conn.execute(
        "UPDATE claims SET status = %s, resolution = %s WHERE id = %s RETURNING *",
        (status, reason, claim["id"]),
    ).fetchone()


@router.post("/offers/{offer_id}/claims", status_code=201, response_model=IssuedClaim, response_model_exclude_unset=True)
def create_claim(offer_id: str, key: IdempotencyKey, member: Member):
    with connect() as conn:
        conn.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (member["id"],))
        existing = conn.execute(
            "SELECT * FROM claims WHERE member_id = %s AND request_key = %s",
            (member["id"], key),
        ).fetchone()
        if existing:
            if existing["offer_id"] != offer_id:
                raise HTTPException(409, "Idempotency key already used for another offer")
            result = claim_view(existing)
            if existing["status"] == "reserved" and existing["expires_at"] > now():
                code = code_for(existing["id"])
                if hmac.compare_digest(digest(code), existing["code_hash"]):
                    result["code"] = code
            return result

        policy = settings(conn)
        active = conn.execute(
            """
            SELECT count(*) AS total, coalesce(bool_or(offer_id = %s),false) AS duplicate
            FROM claims WHERE member_id = %s AND status IN ('reserved','merchant_confirmed','hold','disputed')
            """,
            (offer_id, member["id"]),
        ).fetchone()
        if active["duplicate"] or active["total"] >= policy["claim_limit"]:
            raise HTTPException(409, "An active claim already exists or the claim limit has been reached")

        partner = conn.execute(
            """
            SELECT p.creator_id FROM community_members cm JOIN passes p ON cm.pass_id = p.id
            WHERE cm.user_id = %s AND p.active
            """,
            (member["id"],),
        ).fetchone()
        creator_id = partner["creator_id"] if partner else None
        offer = conn.execute(
            """
            UPDATE offers o SET budget = budget - reward, inventory = inventory - 1
            WHERE id = %s AND status = 'live' AND inventory > 0 AND budget >= reward
                AND (ends_at IS NULL OR ends_at > now())
                AND NOT EXISTS (
                    SELECT 1 FROM merchant_staff ms WHERE ms.merchant_id = o.merchant_id
                    AND (ms.user_id = %s OR ms.user_id = %s)
                )
                AND NOT EXISTS (
                    SELECT 1 FROM agency_blocks b WHERE b.creator_id = %s
                    AND ((b.kind = 'category' AND b.value = o.category)
                         OR (b.kind = 'merchant' AND b.value = o.merchant_id))
                )
            RETURNING id, merchant_id, title, price, reward
            """,
            (offer_id, member["id"], creator_id, creator_id),
        ).fetchone()
        if not offer:
            raise HTTPException(409, "This offer is unavailable")
        claim_id = uuid4().hex
        code = code_for(claim_id)
        claim = conn.execute(
            """
            INSERT INTO claims (
                id, member_id, creator_id, offer_id, merchant_id, status, currency,
                reward_paise, reserved_paise, price_paise, member_bps, creator_bps,
                hold_hours, code_hash, request_key, expires_at
            )
            VALUES (%s,%s,%s,%s,%s,'reserved',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            RETURNING *
            """,
            (
                claim_id, member["id"], creator_id, offer["id"], offer["merchant_id"], policy["currency"],
                offer["reward"], offer["reward"], offer["price"], policy["member_bps"],
                policy["creator_bps"] if creator_id else 0, policy["hold_hours"], digest(code), key,
                now() + timedelta(minutes=policy["claim_minutes"]),
            ),
        ).fetchone()
        journal(conn, claim, "reserve", {
            offer_account(claim): -offer["reward"], reserved_account(claim): offer["reward"],
        })
        return {**claim_view(claim), "offer_title": offer["title"], "code": code}


@router.get("/claims")
def list_claims(member: Member, limit: PageSize = 50) -> list[ClaimView]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT c.*, o.title AS offer_title FROM claims c JOIN offers o ON o.id = c.offer_id
            WHERE c.member_id = %s ORDER BY c.created_at DESC, c.id DESC LIMIT %s
            """,
            (member["id"], limit),
        ).fetchall()
    return [claim_view(row) for row in rows]


@router.get("/claims/{claim_id}")
def get_claim(claim_id: str, member: Member) -> ClaimView:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT c.*, o.title AS offer_title FROM claims c JOIN offers o ON o.id = c.offer_id
            WHERE c.id = %s AND c.member_id = %s
            """,
            (claim_id, member["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Claim was not found")
    return claim_view(row)


@router.get("/merchant/claims")
def merchant_claims(merchant: Merchant, limit: PageSize = 50) -> list[ClaimView]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT c.*, o.title AS offer_title FROM claims c JOIN offers o ON o.id = c.offer_id
            JOIN merchant_staff ms ON ms.merchant_id = c.merchant_id
            WHERE ms.user_id = %s ORDER BY c.created_at DESC, c.id DESC LIMIT %s
            """,
            (merchant["id"], limit),
        ).fetchall()
    return [claim_view(row) for row in rows]


def merchant_claim(conn, user_id: str, code: str) -> dict:
    row = conn.execute(
        """
        SELECT c.* FROM claims c JOIN merchant_staff ms ON ms.merchant_id = c.merchant_id
        WHERE c.code_hash = %s AND ms.user_id = %s AND ms.role IN ('owner','manager','cashier')
        FOR UPDATE OF c
        """,
        (digest(code), user_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Claim was not found")
    return row


def require_status(claim: dict, *statuses: str) -> None:
    if claim["status"] not in statuses:
        raise HTTPException(409, "This action is unavailable at the current claim stage")


@router.post("/merchant/claims/confirm")
def confirm_at_merchant(body: MerchantConfirmation, merchant: Merchant) -> ClaimView:
    with connect() as conn:
        claim = merchant_claim(conn, merchant["id"], body.code)
        if claim["order_reference"] == body.order_reference and claim["confirmed_amount_paise"] == body.amount_paise:
            return claim_view(claim)
        require_status(claim, "reserved")
        if claim["expires_at"] <= now():
            raise HTTPException(409, "This claim expired")
        if body.amount_paise > claim["price_paise"]:
            raise HTTPException(422, "The amount exceeds the offer price limit")
        actual_reward = claim["reserved_paise"] * body.amount_paise // claim["price_paise"]
        if actual_reward <= 0:
            raise HTTPException(422, "The amount is too low to earn a reward")
        awards = split_reward(actual_reward, claim["member_bps"], claim["creator_bps"])
        policy = settings(conn)
        try:
            updated = conn.execute(
                """
                UPDATE claims SET status = 'merchant_confirmed', order_reference = %s,
                    confirmed_amount_paise = %s, reward_paise = %s, member_reward = %s,
                    creator_reward = %s, platform_reward = %s, confirm_by = %s
                WHERE id = %s RETURNING *
                """,
                (body.order_reference, body.amount_paise, actual_reward, *awards,
                 now() + timedelta(hours=policy["member_confirm_hours"]), claim["id"]),
            ).fetchone()
        except UniqueViolation as exc:
            if exc.diag.constraint_name != "claims_merchant_id_order_reference_key":
                raise
            raise HTTPException(409, "This order reference already belongs to another claim") from exc
        return claim_view(updated)


def return_reservation(conn, claim: dict, status: str, reason: str | None = None) -> dict:
    amount = claim["reserved_paise"]
    account = reserved_account(claim)
    if claim["hold_until"] is not None:
        amount = claim["reward_paise"]
        account = held_account(claim)
    conn.execute(
        "UPDATE offers SET budget = budget + %s, inventory = inventory + 1 WHERE id = %s",
        (amount, claim["offer_id"]),
    )
    journal(conn, claim, status, {account: -amount, offer_account(claim): amount})
    return update_status(conn, claim, status, reason)


@router.post("/merchant/claims/reject")
def reject_at_merchant(body: MerchantRejection, merchant: Merchant) -> ClaimView:
    with connect() as conn:
        claim = merchant_claim(conn, merchant["id"], body.code)
        require_status(claim, "reserved")
        if claim["expires_at"] <= now():
            raise HTTPException(409, "This claim expired")
        return claim_view(return_reservation(conn, claim, "rejected", body.reason))


def begin_hold(conn, claim: dict) -> dict:
    amount = claim["reward_paise"]
    excess = claim["reserved_paise"] - amount
    journal(conn, claim, "hold", {
        reserved_account(claim): -claim["reserved_paise"],
        held_account(claim): amount,
        offer_account(claim): excess,
    })
    if excess:
        conn.execute("UPDATE offers SET budget = budget + %s WHERE id = %s", (excess, claim["offer_id"]))
    return conn.execute(
        "UPDATE claims SET status = 'hold', hold_until = %s WHERE id = %s RETURNING *",
        (now() + timedelta(hours=claim["hold_hours"]), claim["id"]),
    ).fetchone()


@router.post("/claims/{claim_id}/confirm")
def confirm_as_member(claim_id: str, body: MemberConfirmation, member: Member) -> ClaimView:
    with connect() as conn:
        claim = conn.execute(
            "SELECT * FROM claims WHERE id = %s AND member_id = %s FOR UPDATE",
            (claim_id, member["id"]),
        ).fetchone()
        if not claim:
            raise HTTPException(404, "Claim was not found")
        if body.accepted:
            require_status(claim, "merchant_confirmed")
            if claim["confirm_by"] <= now():
                raise HTTPException(409, "The confirmation window has closed")
            return claim_view(begin_hold(conn, claim))
        require_status(claim, "merchant_confirmed", "hold")
        if not body.reason:
            raise HTTPException(422, "Enter a reason for disputing this transaction")
        row = conn.execute(
            "UPDATE claims SET status = 'disputed', dispute_reason = %s WHERE id = %s RETURNING *",
            (body.reason, claim["id"]),
        ).fetchone()
        return claim_view(row)


@router.get("/staff/disputes")
def disputes(_staff: Staff, limit: PageSize = 50) -> list[ClaimView]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT c.*, o.title AS offer_title FROM claims c JOIN offers o ON o.id = c.offer_id
            WHERE c.status = 'disputed' ORDER BY c.created_at DESC, c.id DESC LIMIT %s
            """,
            (limit,),
        ).fetchall()
    return [claim_view(row) for row in rows]


@router.post("/staff/disputes/{claim_id}/resolve")
def resolve_dispute(claim_id: str, body: StaffResolution, _staff: Staff) -> ClaimView:
    with connect() as conn:
        claim = conn.execute("SELECT * FROM claims WHERE id = %s FOR UPDATE", (claim_id,)).fetchone()
        if not claim:
            raise HTTPException(404, "Claim was not found")
        require_status(claim, "disputed")
        if not body.release:
            return claim_view(return_reservation(conn, claim, "rejected", body.reason))
        if claim["hold_until"] is None:
            claim = begin_hold(conn, claim)
        return claim_view(update_status(conn, claim, "hold", body.reason))


@router.get("/rewards")
def rewards(user: User) -> list[RewardBalance]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT currency,
              coalesce(sum(amount) FILTER (WHERE status = 'hold'), 0)::bigint AS held_paise,
              coalesce(sum(amount) FILTER (WHERE status = 'released'), 0)::bigint AS available_paise
            FROM (
                SELECT status, currency, member_reward AS amount
                FROM claims WHERE member_id = %s AND status IN ('hold','released')
                UNION ALL
                SELECT status, currency, creator_reward AS amount
                FROM claims WHERE creator_id = %s AND status IN ('hold','released')
            ) credits
            GROUP BY currency ORDER BY currency
            """,
            (user["id"], user["id"]),
        ).fetchall()


def released_accounts(claim: dict) -> dict[str, int]:
    accounts = {
        f"user:{claim['member_id']}:member:payable": claim["member_reward"],
        "platform:earned": claim["platform_reward"],
    }
    if claim["creator_id"]:
        accounts[f"user:{claim['creator_id']}:creator:payable"] = claim["creator_reward"]
    return accounts


@router.post("/staff/claims/{claim_id}/reverse")
def reverse_reward(claim_id: str, body: StaffReversal, _staff: Staff) -> ClaimView:
    with connect() as conn:
        claim = conn.execute("SELECT * FROM claims WHERE id = %s FOR UPDATE", (claim_id,)).fetchone()
        if not claim:
            raise HTTPException(404, "Claim was not found")
        require_status(claim, "released")
        journal(conn, claim, "reverse", {
            **{account: -amount for account, amount in released_accounts(claim).items()},
            offer_account(claim): claim["reward_paise"],
        })
        conn.execute(
            "UPDATE offers SET budget = budget + %s WHERE id = %s", (claim["reward_paise"], claim["offer_id"])
        )
        return claim_view(update_status(conn, claim, "reversed", body.reason))


def maintain_claims(batch_size: int = 100) -> int:
    """Process overdue work with short, independent row-locked transactions."""
    completed = 0
    for _ in range(batch_size):
        with connect() as conn:
            claim = conn.execute(
                """
                SELECT * FROM claims WHERE status = 'reserved' AND expires_at <= now()
                ORDER BY expires_at, id LIMIT 1 FOR UPDATE SKIP LOCKED
                """
            ).fetchone()
            if claim:
                return_reservation(conn, claim, "expired")
            claim_ack = conn.execute(
                """
                SELECT * FROM claims WHERE status = 'merchant_confirmed' AND confirm_by <= now()
                ORDER BY confirm_by, id LIMIT 1 FOR UPDATE SKIP LOCKED
                """
            ).fetchone() if not claim else None
            if claim_ack:
                conn.execute("UPDATE claims SET status = 'disputed' WHERE id = %s", (claim_ack["id"],))
            due = conn.execute(
                """
                SELECT * FROM claims WHERE status = 'hold' AND hold_until <= now()
                ORDER BY hold_until, id LIMIT 1 FOR UPDATE SKIP LOCKED
                """
            ).fetchone() if not claim and not claim_ack else None
            if due:
                journal(conn, due, "release", {
                    held_account(due): -due["reward_paise"], **released_accounts(due),
                })
                update_status(conn, due, "released", due["resolution"])
            if not any((claim, claim_ack, due)):
                break
            completed += 1
    return completed
