ALTER TABLE auth_sessions
    ADD COLUMN created_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE TABLE auth_totp (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    encrypted_secret BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    activated_at TIMESTAMPTZ,
    last_step BIGINT NOT NULL DEFAULT -1
);

CREATE TABLE auth_step_up_proofs (
    digest TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES auth_sessions(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ
);

CREATE INDEX auth_step_up_proofs_session_id ON auth_step_up_proofs (session_id);
CREATE INDEX auth_step_up_proofs_expiry ON auth_step_up_proofs (expires_at);
