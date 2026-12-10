CREATE TABLE discovery_messages (
    session_id uuid NOT NULL REFERENCES discovery_sessions ON DELETE CASCADE,
    id text NOT NULL,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    text text NOT NULL,
    turn_id text NOT NULL DEFAULT '',
    sequence integer NOT NULL,
    is_control boolean NOT NULL DEFAULT false,
    public_sources jsonb NOT NULL DEFAULT '[]',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, id),
    UNIQUE (session_id, sequence)
);
CREATE INDEX discovery_messages_session_sequence_idx
    ON discovery_messages (session_id, sequence);

ALTER TABLE discovery_sessions
    ADD COLUMN state_schema_version integer NOT NULL DEFAULT 1;

INSERT INTO discovery_messages (
    session_id, id, role, text, turn_id, sequence, is_control, public_sources
)
SELECT
    s.id,
    msg.elem->>'id',
    msg.elem->>'role',
    COALESCE(msg.elem->>'text', ''),
    COALESCE(msg.elem->>'turn_id', ''),
    COALESCE((msg.elem->>'sequence')::integer, 0),
    COALESCE((msg.elem->>'is_control')::boolean, false),
    COALESCE(msg.elem->'public_sources', '[]'::jsonb)
FROM discovery_sessions AS s
CROSS JOIN LATERAL jsonb_array_elements(
    COALESCE(s.state->'snapshot'->'messages', '[]'::jsonb)
) AS msg(elem)
WHERE s.state IS NOT NULL
  AND jsonb_typeof(s.state->'snapshot'->'messages') = 'array'
  AND jsonb_array_length(s.state->'snapshot'->'messages') > 0
  AND COALESCE(msg.elem->>'id', '') <> ''
  AND msg.elem->>'role' IN ('user', 'assistant');

UPDATE discovery_sessions
SET state = jsonb_set(state, '{snapshot,messages}', '[]'::jsonb, true)
WHERE state IS NOT NULL
  AND state ? 'snapshot';

UPDATE discovery_sessions SET state_schema_version = 2;

ALTER TABLE discovery_sessions
    ALTER COLUMN state_schema_version SET DEFAULT 2;