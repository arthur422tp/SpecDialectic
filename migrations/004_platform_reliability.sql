ALTER TABLE discovery_sessions ADD COLUMN state_version integer NOT NULL DEFAULT 1;

CREATE TABLE login_limits (
    bucket text PRIMARY KEY,
    expires_at timestamptz NOT NULL,
    attempts integer NOT NULL CHECK (attempts > 0)
);
CREATE INDEX login_limits_expires_at_idx ON login_limits (expires_at);
