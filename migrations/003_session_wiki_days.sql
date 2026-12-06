CREATE TABLE session_wiki_entries (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES discovery_sessions,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    record_date date GENERATED ALWAYS AS ((recorded_at AT TIME ZONE 'Asia/Taipei')::date) STORED,
    draft_revision integer NOT NULL CHECK (draft_revision >= 0),
    event_type text NOT NULL CHECK (event_type IN ('draft', 'rd_reply', 'disposition')),
    body text NOT NULL
);
CREATE INDEX session_wiki_entries_session_date
    ON session_wiki_entries (session_id, record_date, id);
