CREATE TABLE discovery_items (
    session_id uuid NOT NULL REFERENCES discovery_sessions ON DELETE CASCADE,
    id text NOT NULL,
    category text NOT NULL,
    content text NOT NULL,
    source text NOT NULL,
    stance text NOT NULL,
    verification text NOT NULL,
    revision integer NOT NULL,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    sequence integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, id),
    UNIQUE (session_id, sequence)
);
CREATE INDEX discovery_items_session_sequence_idx
    ON discovery_items (session_id, sequence);

INSERT INTO discovery_items (
    session_id, id, category, content, source, stance, verification,
    revision, payload, sequence
)
SELECT
    s.id,
    item.elem->>'id',
    COALESCE(item.elem->>'category', 'context'),
    COALESCE(item.elem->>'content', ''),
    COALESCE(item.elem->>'source', 'ai'),
    COALESCE(item.elem->>'stance', 'not_applicable'),
    COALESCE(item.elem->>'verification', 'not_applicable'),
    COALESCE((item.elem->>'revision')::integer, 1),
    (
        COALESCE(item.elem, '{}'::jsonb)
        - 'id' - 'category' - 'content' - 'source'
        - 'stance' - 'verification' - 'revision'
    ),
    (item.ordinality - 1)::integer
FROM discovery_sessions AS s
CROSS JOIN LATERAL jsonb_array_elements(
    COALESCE(s.state->'snapshot'->'items', '[]'::jsonb)
) WITH ORDINALITY AS item(elem, ordinality)
WHERE s.state IS NOT NULL
  AND jsonb_typeof(s.state->'snapshot'->'items') = 'array'
  AND jsonb_typeof(item.elem) = 'object'
  AND COALESCE(item.elem->>'id', '') <> '';

UPDATE discovery_sessions
SET state = jsonb_set(
    state,
    '{snapshot,items}',
    COALESCE((
        SELECT jsonb_agg(elem)
        FROM jsonb_array_elements(COALESCE(state->'snapshot'->'items', '[]'::jsonb)) AS elem
        WHERE jsonb_typeof(elem) = 'string'
    ), '[]'::jsonb),
    true
)
WHERE state IS NOT NULL
  AND state ? 'snapshot';

UPDATE discovery_sessions SET state_schema_version = 4;

ALTER TABLE discovery_sessions
    ALTER COLUMN state_schema_version SET DEFAULT 4;
