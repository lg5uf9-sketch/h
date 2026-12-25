-- Sim 6 schema. Runs unchanged on Supabase (SQL editor / supabase db push) and on local Postgres + pgvector.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS sim6_sandbox;
SET search_path TO sim6_sandbox, public;

CREATE TABLE IF NOT EXISTS runs (
  run_id uuid PRIMARY KEY, condition text NOT NULL, repeat int NOT NULL,
  filler_model text NOT NULL, verifier_model text NOT NULL, model_c text NOT NULL,
  feedback_loop boolean NOT NULL, test_set_sha text, started_at timestamptz DEFAULT now(), finished_at timestamptz,
  status text NOT NULL DEFAULT 'running', meta jsonb,
  CHECK (filler_model <> verifier_model)
);
CREATE TABLE IF NOT EXISTS entities (
  id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES runs(run_id), seed_id text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('company','founder','job','deal','news','event')),
  canonical_name text NOT NULL, domain text, parent_id uuid REFERENCES entities(id), aliases jsonb,
  verification_status text NOT NULL DEFAULT 'pending', verification_evidence jsonb,
  category text, startup_judgment jsonb, board_verified boolean, ats_provider text, board_verdict jsonb
);
CREATE TABLE IF NOT EXISTS raw_responses (
  id bigserial PRIMARY KEY, run_id uuid NOT NULL, entity_id uuid REFERENCES entities(id), source text NOT NULL,
  url text NOT NULL, fetched_at timestamptz NOT NULL, http_status int, raw_body text, content_hash text,
  tool_label text NOT NULL CHECK (tool_label IN ('live','mocked')), cleaned_text text, same_entity boolean, identity_note text
);
CREATE TABLE IF NOT EXISTS tool_call_log (
  id bigserial PRIMARY KEY, run_id uuid NOT NULL, entity_id uuid, agent text NOT NULL, tool text NOT NULL, target text,
  status text, http_status int, duration_ms int, tool_label text NOT NULL CHECK (tool_label IN ('live','mocked')),
  meta jsonb, created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS embedding_cache (sha text NOT NULL, provider text NOT NULL, emb vector(384) NOT NULL, PRIMARY KEY (sha));
CREATE TABLE IF NOT EXISTS chunks (
  id bigserial PRIMARY KEY, run_id uuid NOT NULL, entity_id uuid NOT NULL, raw_id bigint REFERENCES raw_responses(id),
  source text NOT NULL, url text NOT NULL, ord int NOT NULL, text text NOT NULL, emb vector(384) NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_entity ON chunks (run_id, entity_id);
CREATE TABLE IF NOT EXISTS verifier_verdicts (
  id bigserial PRIMARY KEY, entity_id uuid REFERENCES entities(id), attribute text NOT NULL,
  verdict text NOT NULL CHECK (verdict IN ('supported','insufficient','contradicted','unclear')),
  confidence float4 NOT NULL, reasoning text NOT NULL, instructions jsonb, missing_evidence jsonb, rephrasing text,
  quote_found boolean, draft jsonb, model text NOT NULL, run_id uuid NOT NULL, created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS claims (
  id bigserial PRIMARY KEY, run_id uuid NOT NULL, entity_id uuid NOT NULL REFERENCES entities(id), attribute text NOT NULL,
  value jsonb NOT NULL, evidence_quote text NOT NULL CHECK (length(evidence_quote) >= 20), evidence_url text NOT NULL,
  source text NOT NULL, confidence float4 NOT NULL, status text NOT NULL DEFAULT 'published', rephrasing text,
  loops int NOT NULL, produced_by text NOT NULL, created_at timestamptz DEFAULT now(),
  is_inferred boolean DEFAULT false,
  verifier_verdict_id bigint NOT NULL REFERENCES verifier_verdicts(id),
  confidence_by_agent boolean NOT NULL DEFAULT true CHECK (confidence_by_agent)
);
CREATE TABLE IF NOT EXISTS hint_claims (
  id bigserial PRIMARY KEY, entity_id uuid REFERENCES entities(id), attribute text NOT NULL, value jsonb NOT NULL,
  hint_type text NOT NULL CHECK (hint_type IN ('weak_model','pattern','indirect')), source text NOT NULL,
  confidence float4 NOT NULL CHECK (confidence < 0.7), used_by uuid, resolved boolean DEFAULT false, run_id uuid NOT NULL,
  chunk_id bigint
);
CREATE TABLE IF NOT EXISTS unsure_claims (
  id bigserial PRIMARY KEY, entity_id uuid REFERENCES entities(id), attribute text NOT NULL, reason text NOT NULL,
  missing_evidence jsonb, verifier_verdict_id bigint REFERENCES verifier_verdicts(id), run_id uuid NOT NULL
);
CREATE TABLE IF NOT EXISTS conflict_log (
  id bigserial PRIMARY KEY, run_id uuid NOT NULL, entity_id uuid REFERENCES entities(id), attribute text NOT NULL,
  draft jsonb, reasoning text, verifier_verdict_id bigint REFERENCES verifier_verdicts(id), needs_human boolean DEFAULT true
);
CREATE TABLE IF NOT EXISTS feedback_loops (
  id bigserial PRIMARY KEY, entity_id uuid REFERENCES entities(id), attribute text NOT NULL, loop_index int NOT NULL,
  filler_invocation_id uuid NOT NULL, verdict_id bigint REFERENCES verifier_verdicts(id),
  next_filler_invocation_id uuid, run_id uuid NOT NULL
);
CREATE TABLE IF NOT EXISTS social_links (
  id bigserial PRIMARY KEY, run_id uuid NOT NULL, entity_id uuid REFERENCES entities(id), platform text NOT NULL,
  url text NOT NULL, found_on text NOT NULL
);
CREATE TABLE IF NOT EXISTS generated_content (
  id bigserial PRIMARY KEY, run_id uuid NOT NULL, entity_id uuid REFERENCES entities(id), kind text NOT NULL, subject text NOT NULL,
  text text NOT NULL, sentences jsonb NOT NULL, used_quote_ids jsonb, verifier_verdict_id bigint REFERENCES verifier_verdicts(id),
  status text NOT NULL
);
CREATE TABLE IF NOT EXISTS ingestion_queue (
  id bigserial PRIMARY KEY, run_id uuid NOT NULL, entity_id uuid REFERENCES entities(id), source text NOT NULL, position int,
  state text NOT NULL, content_hash text, planned_by text
);
