CREATE TABLE discovery_question_events (
    session_id uuid NOT NULL REFERENCES discovery_sessions ON DELETE CASCADE,
    id text NOT NULL,
    turn_id text NOT NULL DEFAULT '',
    message_id text NOT NULL DEFAULT '',
    text text NOT NULL,
    target_item_id text NULL,
    sequence integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, id),
    UNIQUE (session_id, sequence)
);
CREATE INDEX discovery_question_events_session_sequence_idx
    ON discovery_question_events (session_id, sequence);

INSERT INTO discovery_question_events (
    session_id, id, turn_id, message_id, text, target_item_id, sequence
)
SELECT
    s.id,
    ev.elem->>'id',
    COALESCE(ev.elem->>'turn_id', ''),
    COALESCE(ev.elem->>'message_id', ''),
    COALESCE(ev.elem->>'text', ''),
    ev.elem->>'target_item_id',
    (ev.ordinality - 1)::integer
FROM discovery_sessions AS s
CROSS JOIN LATERAL jsonb_array_elements(
    COALESCE(s.state->'snapshot'->'question_events', '[]'::jsonb)
) WITH ORDINALITY AS ev(elem, ordinality)
WHERE s.state IS NOT NULL
  AND jsonb_typeof(s.state->'snapshot'->'question_events') = 'array'
  AND jsonb_array_length(s.state->'snapshot'->'question_events') > 0
  AND COALESCE(ev.elem->>'id', '') <> '';

UPDATE discovery_sessions
SET state = jsonb_set(state, '{snapshot,question_events}', '[]'::jsonb, true)
WHERE state IS NOT NULL
  AND state ? 'snapshot';

UPDATE discovery_sessions SET state_schema_version = 3;

ALTER TABLE discovery_sessions
    ALTER COLUMN state_schema_version SET DEFAULT 3;