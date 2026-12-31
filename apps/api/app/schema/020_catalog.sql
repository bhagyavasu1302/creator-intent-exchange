CREATE TABLE settings (
    key text PRIMARY KEY,
    value jsonb NOT NULL
);
INSERT INTO settings VALUES
    ('categories', '[]'), ('markets', '[]'), ('currency', '"INR"'),
    ('member_bps', '5000'), ('creator_bps', '3000'),
    ('hold_hours', '168'), ('claim_minutes', '120'),
    ('switch_hours', '720'), ('intent_days', '30'), ('demand_min', '10'),
    ('match_limit', '12'), ('page_size', '24');

CREATE TABLE settings_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id text NOT NULL REFERENCES users(id),
    changes jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE passes (
    id text PRIMARY KEY,
    creator_id text NOT NULL UNIQUE REFERENCES users(id),
    slug text NOT NULL UNIQUE,
    name text NOT NULL,
    active boolean NOT NULL DEFAULT true
);
CREATE TABLE community_members (
    user_id text PRIMARY KEY REFERENCES users(id),
    pass_id text REFERENCES passes(id),
    joined_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX community_by_pass ON community_members(pass_id);

CREATE TABLE merchants (
    id text PRIMARY KEY,
    name text NOT NULL,
    verified boolean NOT NULL DEFAULT false
);
CREATE TABLE merchant_staff (
    merchant_id text REFERENCES merchants(id),
    user_id text REFERENCES users(id),
    role text NOT NULL DEFAULT 'owner',
    PRIMARY KEY (merchant_id, user_id)
);
CREATE INDEX merchant_staff_by_user ON merchant_staff(user_id);
CREATE TABLE agency_blocks (
    creator_id text REFERENCES users(id),
    kind text CHECK (kind IN ('merchant', 'category')),
    value text,
    PRIMARY KEY (creator_id, kind, value)
);

CREATE TABLE offers (
    id text PRIMARY KEY,
    merchant_id text NOT NULL REFERENCES merchants(id),
    title text NOT NULL,
    description text NOT NULL,
    category text NOT NULL,
    market text NOT NULL,
    price bigint NOT NULL CHECK (price > 0),
    reward bigint NOT NULL CHECK (reward > 0 AND reward <= price),
    budget bigint NOT NULL CHECK (budget >= 0),
    inventory integer NOT NULL CHECK (inventory >= 0),
    ends_at timestamptz,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','live','rejected'))
);
CREATE INDEX offers_match ON offers(category, market, price, id) WHERE status = 'live';
CREATE INDEX offers_manage ON offers(merchant_id, id);
CREATE INDEX offers_live_page ON offers(id) WHERE status = 'live';

CREATE TABLE intents (
    id text PRIMARY KEY,
    user_id text NOT NULL REFERENCES users(id),
    category text NOT NULL,
    market text NOT NULL,
    max_price bigint NOT NULL CHECK (max_price > 0),
    description text NOT NULL,
    keep_active boolean NOT NULL,
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX intents_by_user ON intents(user_id, created_at DESC, id);
CREATE INDEX intents_demand ON intents(category, market, expires_at) WHERE keep_active;
INSERT INTO settings VALUES
    ('member_confirm_hours', '48'), ('claim_limit', '10'), ('worker_interval_seconds', '15');
