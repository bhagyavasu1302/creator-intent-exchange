CREATE TABLE IF NOT EXISTS claims (
    id text PRIMARY KEY,
    member_id text NOT NULL REFERENCES users(id),
    creator_id text REFERENCES users(id),
    offer_id text NOT NULL REFERENCES offers(id),
    merchant_id text NOT NULL REFERENCES merchants(id),
    status text NOT NULL CHECK (status IN (
        'reserved', 'merchant_confirmed', 'hold', 'disputed',
        'released', 'rejected', 'expired', 'reversed'
    )),
    currency text NOT NULL,
    reward_paise bigint NOT NULL CHECK (reward_paise > 0),
    reserved_paise bigint NOT NULL CHECK (reserved_paise > 0),
    price_paise bigint NOT NULL CHECK (price_paise > 0),
    member_bps integer NOT NULL CHECK (member_bps BETWEEN 0 AND 10000),
    creator_bps integer NOT NULL CHECK (creator_bps BETWEEN 0 AND 10000),
    hold_hours integer NOT NULL CHECK (hold_hours >= 0),
    member_reward bigint NOT NULL DEFAULT 0,
    creator_reward bigint NOT NULL DEFAULT 0,
    platform_reward bigint NOT NULL DEFAULT 0,
    code_hash text NOT NULL UNIQUE,
    request_key text NOT NULL,
    order_reference text,
    confirmed_amount_paise bigint,
    dispute_reason text,
    resolution text,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    confirm_by timestamptz,
    hold_until timestamptz,
    UNIQUE (member_id, request_key),
    UNIQUE (merchant_id, order_reference),
    CHECK (member_bps + creator_bps <= 10000)
);

CREATE UNIQUE INDEX IF NOT EXISTS claims_active_member_offer
ON claims (member_id, offer_id) WHERE status IN ('reserved', 'merchant_confirmed', 'hold', 'disputed');

CREATE INDEX IF NOT EXISTS claims_member_recent ON claims (member_id, created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS claims_creator_rewards ON claims (creator_id, status, currency);
CREATE INDEX IF NOT EXISTS claims_merchant_recent ON claims (merchant_id, created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS claims_expire_due ON claims (expires_at, id) WHERE status = 'reserved';
CREATE INDEX IF NOT EXISTS claims_acknowledgement_due ON claims (confirm_by, id) WHERE status = 'merchant_confirmed';
CREATE INDEX IF NOT EXISTS claims_release_due ON claims (hold_until, id) WHERE status = 'hold';

-- Each immutable journal record holds an entire balanced posting. Keeping the
-- posting atomic makes partial inserts and extra lines on old journals impossible.
CREATE OR REPLACE FUNCTION valid_journal_postings(postings jsonb)
RETURNS boolean LANGUAGE sql IMMUTABLE STRICT AS $fn$
    SELECT jsonb_typeof(postings) = 'object'
           AND count(*) >= 2
           AND bool_and(
               account <> '' AND jsonb_typeof(amount) = 'number'
               AND amount::text ~ '^-?[0-9]+$' AND amount::numeric <> 0
           )
           AND sum(amount::numeric) = 0
    FROM jsonb_each(postings) AS entry(account, amount);
$fn$;

CREATE TABLE IF NOT EXISTS claim_journal (
    claim_id text NOT NULL REFERENCES claims(id),
    action text NOT NULL,
    currency text NOT NULL,
    postings jsonb NOT NULL CHECK (valid_journal_postings(postings)),
    posted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (claim_id, action)
);

CREATE OR REPLACE FUNCTION reject_journal_edits() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    RAISE EXCEPTION 'Journal postings are immutable';
END;
$fn$;

DROP TRIGGER IF EXISTS immutable_claim_journal ON claim_journal;
CREATE TRIGGER immutable_claim_journal BEFORE UPDATE OR DELETE OR TRUNCATE ON claim_journal
FOR EACH STATEMENT EXECUTE FUNCTION reject_journal_edits();

CREATE OR REPLACE VIEW claim_ledger_entries AS
SELECT journal.claim_id, journal.action, journal.currency, entry.account, entry.amount::numeric AS amount_paise,
       journal.posted_at
FROM claim_journal journal CROSS JOIN LATERAL jsonb_each(journal.postings) AS entry(account, amount);
