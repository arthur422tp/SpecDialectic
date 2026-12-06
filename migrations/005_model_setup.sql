ALTER TABLE discovery_sessions
    ADD COLUMN strategy text CHECK (strategy IN ('b', 'br'));

CREATE TABLE platform_model_settings (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    settings jsonb NOT NULL
);
