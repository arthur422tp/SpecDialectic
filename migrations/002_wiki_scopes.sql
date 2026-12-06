ALTER TABLE workspace_members ADD COLUMN is_admin boolean NOT NULL DEFAULT false;
ALTER TABLE projects ADD COLUMN created_by uuid REFERENCES accounts;

CREATE TABLE workspace_wiki (
    workspace_id uuid PRIMARY KEY REFERENCES workspaces,
    revision integer NOT NULL CHECK (revision > 0),
    body text NOT NULL CHECK (char_length(body) <= 6000),
    updated_by uuid NOT NULL REFERENCES accounts,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE project_wiki (
    project_id uuid PRIMARY KEY REFERENCES projects,
    revision integer NOT NULL CHECK (revision > 0),
    body text NOT NULL CHECK (char_length(body) <= 6000),
    updated_by uuid NOT NULL REFERENCES accounts,
    updated_at timestamptz NOT NULL DEFAULT now()
);
