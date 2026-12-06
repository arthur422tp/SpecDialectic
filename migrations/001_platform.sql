CREATE TABLE accounts (
    id uuid PRIMARY KEY,
    email text NOT NULL UNIQUE,
    password_hash text NOT NULL
);
CREATE TABLE workspaces (
    id uuid PRIMARY KEY,
    name text NOT NULL UNIQUE
);
CREATE TABLE workspace_members (
    workspace_id uuid REFERENCES workspaces ON DELETE CASCADE,
    account_id uuid REFERENCES accounts ON DELETE CASCADE,
    PRIMARY KEY (workspace_id, account_id)
);
CREATE TABLE projects (
    id uuid PRIMARY KEY,
    workspace_id uuid NOT NULL REFERENCES workspaces,
    name text NOT NULL,
    UNIQUE (id, workspace_id),
    UNIQUE (workspace_id, name)
);
CREATE TABLE project_members (
    project_id uuid,
    workspace_id uuid,
    account_id uuid,
    PRIMARY KEY (project_id, account_id),
    FOREIGN KEY (project_id, workspace_id) REFERENCES projects (id, workspace_id),
    FOREIGN KEY (workspace_id, account_id) REFERENCES workspace_members
);
CREATE TABLE login_sessions (
    token_hash text PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES accounts ON DELETE CASCADE,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '7 days'
);
CREATE TABLE discovery_sessions (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES projects,
    requester_id uuid NOT NULL,
    rd_id uuid NOT NULL,
    title text NOT NULL,
    state jsonb,
    lookup_offer text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (requester_id <> rd_id),
    FOREIGN KEY (project_id, requester_id) REFERENCES project_members,
    FOREIGN KEY (project_id, rd_id) REFERENCES project_members
);
CREATE TABLE handoffs (
    session_id uuid PRIMARY KEY REFERENCES discovery_sessions,
    submitted_revision integer NOT NULL CHECK (submitted_revision >= 0),
    draft text NOT NULL,
    items jsonb NOT NULL,
    submitted_at timestamptz NOT NULL DEFAULT now(),
    notes text,
    reply text,
    decision text CHECK (decision IN ('accepted', 'returned')),
    CHECK ((notes IS NULL) = (reply IS NULL)),
    CHECK (decision IS NULL OR reply IS NOT NULL)
);
