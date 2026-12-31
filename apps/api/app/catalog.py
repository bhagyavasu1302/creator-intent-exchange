"""Community, catalog and intent endpoints."""

import os
import re
from datetime import datetime, timezone
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

from .auth import current_user, require_role
from .db import connect

router = APIRouter()
User = Annotated[dict, Depends(current_user)]
Staff = Annotated[dict, Depends(require_role("staff"))]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Money = Annotated[int, Field(gt=0, le=10**12)]


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    categories: list[Label] = Field(max_length=500)
    markets: list[Label] = Field(max_length=500)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    member_bps: int = Field(ge=0, le=10000)
    creator_bps: int = Field(ge=0, le=10000)
    hold_hours: int = Field(ge=0, le=8760)
    claim_minutes: int = Field(ge=1, le=10080)
    member_confirm_hours: int = Field(ge=1, le=8760)
    claim_limit: int = Field(ge=1, le=1000)
    worker_interval_seconds: int = Field(ge=1, le=600)
    switch_hours: int = Field(ge=0, le=8760)
    intent_days: int = Field(ge=1, le=365)
    demand_min: int = Field(ge=2, le=100000)
    match_limit: int = Field(ge=1, le=50)
    page_size: int = Field(ge=1, le=100)

    @model_validator(mode="after")
    def validate_rules(self):
        if self.member_bps + self.creator_bps > 10000:
            raise ValueError("Member and creator splits exceed 100%.")
        for labels in (self.categories, self.markets):
            if len({label.casefold() for label in labels}) != len(labels):
                raise ValueError("Category and market names must be unique.")
        return self


class CreatorPass(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=60)
    name: Label


class Join(BaseModel):
    slug: str | None


class Merchant(BaseModel):
    name: Label


class Offer(BaseModel):
    merchant_id: str
    title: Label
    description: Description
    category: Label
    market: Label
    price: Money
    reward: Money
    budget: Money
    inventory: int = Field(gt=0, le=10**7)
    ends_at: datetime | None = None

    @model_validator(mode="after")
    def validate_offer(self):
        if self.reward > min(self.budget, self.price):
            raise ValueError("Reward must fit within both price and budget.")
        if self.ends_at and (
            self.ends_at.tzinfo is None or self.ends_at <= datetime.now(timezone.utc)
        ):
            raise ValueError("Expiry must be a future date with a timezone.")
        return self


class Intent(BaseModel):
    category: Label
    market: Label
    max_price: Money
    description: Description
    keep_active: bool


class Review(BaseModel):
    approve: bool


class Block(BaseModel):
    kind: str = Field(pattern=r"^(merchant|category)$")
    value: Label


def settings(conn):
    return {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM settings")}


def integrations():
    return {"email": bool(os.getenv("IX_SMTP_HOST")), "llm": False, "payments": False}


@router.get("/config")
def get_config():
    with connect() as conn:
        rules = settings(conn)
    return {**rules, "integrations": integrations()}


@router.put("/config")
def update_config(changes: dict, user: Staff):
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(101)")
        original = settings(conn)
        try:
            validated = Rules.model_validate({**original, **changes}).model_dump()
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_context=False, include_input=False)) from exc
        if validated["currency"] != original["currency"] and conn.execute(
            "SELECT 1 FROM offers LIMIT 1"
        ).fetchone():
            raise HTTPException(409, "Currency is locked once an offer exists.")
        delta = {key: value for key, value in validated.items() if original[key] != value}
        for key, value in delta.items():
            conn.execute("UPDATE settings SET value = %s WHERE key = %s", (Jsonb(value), key))
        if delta:
            conn.execute("INSERT INTO settings_audit(user_id, changes) VALUES (%s,%s)",
                         (user["id"], Jsonb(delta)))
    return {**validated, "integrations": integrations()}


def grant(conn, user_id, role):
    conn.execute("INSERT INTO user_roles(user_id,role) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                 (user_id, role))


@router.get("/pass/me")
def own_pass(user: User):
    with connect() as conn:
        return conn.execute("""
            SELECT p.slug,p.name,p.active,
                (SELECT count(*) FROM community_members WHERE pass_id = p.id) AS member_count
            FROM passes p WHERE creator_id = %s
        """, (user["id"],)).fetchone()


@router.post("/pass/me")
def save_pass(body: CreatorPass, user: User):
    from psycopg.errors import UniqueViolation

    try:
        with connect() as conn:
            result = conn.execute("""
                INSERT INTO passes (id,creator_id,slug,name) VALUES (%s,%s,%s,%s)
                ON CONFLICT (creator_id) DO UPDATE SET name = excluded.name
                RETURNING slug,name,active
            """, (uuid4().hex, user["id"], body.slug, body.name)).fetchone()
            if result["slug"] != body.slug:
                raise HTTPException(409, "Your permanent link already has a different slug.")
            grant(conn, user["id"], "creator")
            return result
    except UniqueViolation as exc:
        raise HTTPException(409, "That link is already taken.") from exc


@router.get("/pass/{slug}")
def public_pass(slug: str):
    with connect() as conn:
        result = conn.execute("SELECT slug,name FROM passes WHERE slug = %s AND active", (slug,)).fetchone()
    if not result:
        raise HTTPException(404, "Pass unavailable.")
    return result


@router.get("/community")
def community(user: User):
    with connect() as conn:
        return conn.execute("""
            SELECT p.slug,p.name FROM community_members cm JOIN passes p ON p.id = cm.pass_id
            WHERE cm.user_id = %s AND p.active
        """, (user["id"],)).fetchone()


@router.post("/community")
def join(body: Join, user: User):
    with connect() as conn:
        conn.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user["id"],))
        target = None
        if body.slug:
            target = conn.execute("SELECT * FROM passes WHERE slug = %s AND active",
                                  (body.slug,)).fetchone()
            if not target:
                raise HTTPException(404, "Pass unavailable.")
            if target["creator_id"] == user["id"]:
                raise HTTPException(422, "You cannot join your own pass.")
        existing = conn.execute("SELECT * FROM community_members WHERE user_id = %s",
                                (user["id"],)).fetchone()
        pass_id = target["id"] if target else None
        if existing and pass_id != existing["pass_id"] and pass_id:
            elapsed = (datetime.now(timezone.utc) - existing["joined_at"]).total_seconds()
            if elapsed < settings(conn)["switch_hours"] * 3600:
                raise HTTPException(409, "Community switching is in its cooldown period.")
        if not existing or pass_id != existing["pass_id"]:
            conn.execute("""
                INSERT INTO community_members(user_id,pass_id) VALUES (%s,%s)
                ON CONFLICT(user_id) DO UPDATE SET pass_id=excluded.pass_id,joined_at=now()
            """, (user["id"], pass_id))
        return {"slug": target["slug"], "name": target["name"]} if target else None


@router.get("/merchants")
def merchants(user: User):
    with connect() as conn:
        return conn.execute("""
            SELECT m.* FROM merchants m JOIN merchant_staff s ON m.id = s.merchant_id
            WHERE s.user_id = %s ORDER BY m.name
        """, (user["id"],)).fetchall()


@router.post("/merchants")
def create_merchant(body: Merchant, user: User):
    with connect() as conn:
        result = conn.execute("INSERT INTO merchants(id,name) VALUES (%s,%s) RETURNING *",
                              (uuid4().hex, body.name)).fetchone()
        conn.execute("INSERT INTO merchant_staff(merchant_id,user_id) VALUES (%s,%s)",
                     (result["id"], user["id"]))
        grant(conn, user["id"], "merchant")
        return result


@router.get("/agency")
def list_blocks(user: User):
    with connect() as conn:
        return conn.execute("SELECT kind,value FROM agency_blocks WHERE creator_id=%s ORDER BY kind,value",
                            (user["id"],)).fetchall()


@router.post("/agency")
def block(body: Block, user: Annotated[dict, Depends(require_role("creator"))]):
    with connect() as conn:
        if body.kind == "category" and body.value not in settings(conn)["categories"]:
            raise HTTPException(422, "Choose a configured category.")
        if body.kind == "merchant" and not conn.execute(
            "SELECT 1 FROM merchants WHERE id=%s", (body.value,)
        ).fetchone():
            raise HTTPException(404, "Merchant unavailable.")
        conn.execute("INSERT INTO agency_blocks VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                     (user["id"], body.kind, body.value))
    return body


@router.delete("/agency/{kind}/{value}", status_code=204)
def unblock(kind: str, value: str, user: User):
    with connect() as conn:
        conn.execute("DELETE FROM agency_blocks WHERE creator_id=%s AND kind=%s AND value=%s",
                     (user["id"], kind, value))
    return Response(status_code=204)


VISIBLE = """
    o.status='live' AND o.budget >= o.reward AND o.inventory > 0
    AND (o.ends_at IS NULL OR o.ends_at > now())
    AND NOT EXISTS (
        SELECT 1 FROM community_members cm JOIN passes p ON p.id=cm.pass_id AND p.active
        JOIN agency_blocks b ON b.creator_id=p.creator_id
        WHERE cm.user_id=%s AND (
            (b.kind='category' AND b.value=o.category) OR
            (b.kind='merchant' AND b.value=o.merchant_id)
        )
    )
"""


def offer_rows(conn, user_id, *, category=None, market=None, max_price=None, after=None, q=None, limit):
    clauses = [VISIBLE]
    params = [user_id]
    for column, operator, value in (
        ("category", "=", category), ("market", "=", market),
        ("price", "<=", max_price), ("id", ">", after),
    ):
        if value is not None:
            clauses.append(f"o.{column} {operator} %s")
            params.append(value)
    if q:
        clauses.append("strpos(lower(o.title || ' ' || o.description), lower(%s)) > 0")
        params.append(q)
    order = "o.price,o.id" if max_price is not None else "o.id"
    return conn.execute(
        f"SELECT o.*,m.name AS merchant_name FROM offers o JOIN merchants m ON m.id=o.merchant_id "
        f"WHERE {' AND '.join(clauses)} ORDER BY {order} LIMIT %s",
        (*params, limit),
    ).fetchall()


@router.get("/offers")
def browse(user: User, response: Response, category: Label | None = None,
           market: Label | None = None, q: Label | None = None, after: str | None = None):
    with connect() as conn:
        limit = settings(conn)["page_size"]
        rows = offer_rows(conn, user["id"], category=category, market=market, after=after, q=q, limit=limit + 1)
        if len(rows) > limit:
            response.headers["X-Next-Cursor"] = rows[limit - 1]["id"]
        return rows[:limit]


@router.get("/offers/manage")
def manage_offers(user: User, response: Response, after: str = ""):
    with connect() as conn:
        limit = settings(conn)["page_size"]
        rows = conn.execute("""
            SELECT o.*,m.name AS merchant_name FROM offers o JOIN merchants m ON m.id=o.merchant_id
            WHERE o.id > %s AND (%s OR EXISTS (
                SELECT 1 FROM merchant_staff s WHERE s.merchant_id=o.merchant_id AND s.user_id=%s
            )) ORDER BY o.id LIMIT %s
        """, (after, "staff" in user["roles"], user["id"], limit + 1)).fetchall()
        if len(rows) > limit:
            response.headers["X-Next-Cursor"] = rows[limit - 1]["id"]
        return rows[:limit]


def validate_taxonomy(rules, category, market):
    if category not in rules["categories"] or market not in rules["markets"]:
        raise HTTPException(422, "Choose a configured category and market.")


@router.post("/offers")
def create_offer(body: Offer, user: User):
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock_shared(101)")
        validate_taxonomy(settings(conn), body.category, body.market)
        if not conn.execute("""
            SELECT 1 FROM merchant_staff WHERE merchant_id=%s AND user_id=%s AND role IN ('owner','manager')
        """, (body.merchant_id, user["id"])).fetchone():
            raise HTTPException(404, "Merchant unavailable.")
        return conn.execute("""
            INSERT INTO offers(id,merchant_id,title,description,category,market,price,reward,budget,inventory,ends_at)
            VALUES (%(id)s,%(merchant_id)s,%(title)s,%(description)s,%(category)s,%(market)s,
                    %(price)s,%(reward)s,%(budget)s,%(inventory)s,%(ends_at)s) RETURNING *
        """, {"id": uuid4().hex, **body.model_dump()}).fetchone()


@router.post("/offers/{offer_id}/review")
def review_offer(offer_id: str, body: Review, user: Staff):
    with connect() as conn:
        record = conn.execute("""
            UPDATE offers SET status=%s WHERE id=%s AND status='pending'
                AND (NOT %s OR ends_at IS NULL OR ends_at > now())
            RETURNING *
        """, ("live" if body.approve else "rejected", offer_id, body.approve)).fetchone()
        if not record:
            raise HTTPException(409, "Offer is unavailable for review.")
        return record


def redact(description):
    description = re.sub(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", "[email removed]", description)
    return re.sub(r"(?<!\w)\+?\d(?:[ .()\-]*\d){8,14}(?!\d)", "[phone removed]", description)


@router.get("/intents")
def list_intents(user: User):
    with connect() as conn:
        rules = settings(conn)
        rows = conn.execute("""
            SELECT *, expires_at > now() AS active FROM intents WHERE user_id=%s
            ORDER BY created_at DESC,id LIMIT %s
        """, (user["id"], rules["page_size"])).fetchall()
        # A lateral query resolves all visible matches in one database round trip.
        matches = conn.execute(f"""
            SELECT i.id AS intent_id, matched.* FROM unnest(%s::text[]) AS ids(id)
            JOIN intents i ON i.id=ids.id
            CROSS JOIN LATERAL (
                SELECT o.*,m.name AS merchant_name FROM offers o JOIN merchants m ON m.id=o.merchant_id
                WHERE {VISIBLE} AND o.category=i.category AND o.market=i.market AND o.price<=i.max_price
                ORDER BY o.price,o.id LIMIT %s
            ) matched WHERE i.expires_at > now()
        """, ([row["id"] for row in rows], user["id"], rules["match_limit"])).fetchall()
    grouped = {row["id"]: [] for row in rows}
    for match in matches:
        grouped[match.pop("intent_id")].append(match)
    return [{**row, "matches": grouped[row["id"]]} for row in rows]


@router.post("/intents")
def create_intent(body: Intent, user: User):
    with connect() as conn:
        rules = settings(conn)
        validate_taxonomy(rules, body.category, body.market)
        row = conn.execute("""
            INSERT INTO intents(id,user_id,category,market,max_price,description,keep_active,expires_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,now() + make_interval(days => %s)) RETURNING *
        """, (uuid4().hex, user["id"], body.category, body.market, body.max_price,
              redact(body.description), body.keep_active, rules["intent_days"])).fetchone()
        matches = offer_rows(conn, user["id"], category=body.category, market=body.market,
                             max_price=body.max_price, limit=rules["match_limit"])
        return {**row, "active": True, "matches": matches}


@router.delete("/intents/{intent_id}", status_code=204)
def delete_intent(intent_id: str, user: User):
    with connect() as conn:
        if not conn.execute("DELETE FROM intents WHERE id=%s AND user_id=%s RETURNING id",
                            (intent_id, user["id"])).fetchone():
            raise HTTPException(404, "Request unavailable.")
    return Response(status_code=204)


@router.get("/demand")
def demand(user: Annotated[dict, Depends(require_role("merchant", "staff"))],
           market: Annotated[str | None, Query(max_length=100)] = None):
    with connect() as conn:
        rules = settings(conn)
        return conn.execute("""
            SELECT i.category,i.market,count(DISTINCT i.user_id) AS count FROM intents i
            WHERE i.keep_active AND i.expires_at > now() AND (%s::text IS NULL OR i.market=%s)
                AND NOT EXISTS (
                    SELECT 1 FROM offers o WHERE o.status='live' AND o.category=i.category
                    AND o.market=i.market AND o.price<=i.max_price AND o.budget>=o.reward AND o.inventory>0
                    AND (o.ends_at IS NULL OR o.ends_at > now())
                )
            GROUP BY i.category,i.market HAVING count(DISTINCT i.user_id) >= %s
            ORDER BY count DESC,i.category,i.market LIMIT %s
        """, (market, market, rules["demand_min"], rules["page_size"])).fetchall()
