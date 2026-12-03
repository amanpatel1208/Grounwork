CREATE TABLE IF NOT EXISTS prospects (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  company TEXT NOT NULL,
  domain TEXT,
  role TEXT,
  linkedin_url TEXT,
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  prospect_id TEXT NOT NULL REFERENCES prospects(id) ON DELETE CASCADE,
  status TEXT NOT NULL,
  outcome TEXT,
  confidence DOUBLE PRECISION NOT NULL DEFAULT 0,
  provider TEXT,
  model TEXT,
  sources_json JSONB NOT NULL DEFAULT '[]'::jsonb,
  conflicts_json JSONB NOT NULL DEFAULT '[]'::jsonb,
  started_at TIMESTAMPTZ NOT NULL,
  finished_at TIMESTAMPTZ,
  review_status TEXT NOT NULL DEFAULT 'pending',
  error_json JSONB
);
CREATE INDEX IF NOT EXISTS runs_prospect ON runs(prospect_id);

CREATE TABLE IF NOT EXISTS stages (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL,
  stage TEXT NOT NULL,
  label TEXT NOT NULL,
  status TEXT NOT NULL,
  summary TEXT,
  details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  started_at TIMESTAMPTZ,
  finished_at TIMESTAMPTZ,
  duration_ms INTEGER
);
CREATE INDEX IF NOT EXISTS stages_run ON stages(run_id);

CREATE TABLE IF NOT EXISTS findings (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL,
  title TEXT NOT NULL,
  detail TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_title TEXT NOT NULL,
  published_at TIMESTAMPTZ,
  strength DOUBLE PRECISION NOT NULL,
  sensitivity TEXT NOT NULL,
  selected INTEGER NOT NULL DEFAULT 0,
  claim TEXT NOT NULL,
  verified INTEGER NOT NULL DEFAULT 0,
  targeted_run_id TEXT
);
CREATE INDEX IF NOT EXISTS findings_run ON findings(run_id);

CREATE TABLE IF NOT EXISTS drafts (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL UNIQUE REFERENCES runs(id) ON DELETE CASCADE,
  subject TEXT NOT NULL,
  body TEXT NOT NULL,
  hook TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  unsupported_json JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS targeted_runs (
  id TEXT PRIMARY KEY,
  prospect_id TEXT NOT NULL REFERENCES prospects(id) ON DELETE CASCADE,
  instruction TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  completed_at TIMESTAMPTZ,
  error_json JSONB
);
CREATE INDEX IF NOT EXISTS targeted_runs_prospect ON targeted_runs(prospect_id);
