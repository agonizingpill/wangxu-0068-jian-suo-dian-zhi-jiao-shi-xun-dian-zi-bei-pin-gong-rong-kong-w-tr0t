CREATE TABLE sample_withdrawals (
    code text PRIMARY KEY,
    batch_code text,
    sample_codes jsonb NOT NULL,
    withdrawn_by text NOT NULL REFERENCES users(username),
    withdrawn_at timestamptz NOT NULL DEFAULT now(),
    reason text
);
CREATE UNIQUE INDEX sample_withdrawals_batch_code ON sample_withdrawals(batch_code) WHERE batch_code IS NOT NULL;

ALTER TABLE accepted_hole_examples ADD COLUMN batch_code text;
ALTER TABLE accepted_hole_examples ADD COLUMN withdrawn_at timestamptz;
ALTER TABLE accepted_hole_examples ADD COLUMN withdrawal_code text REFERENCES sample_withdrawals(code);
CREATE INDEX accepted_hole_examples_batch ON accepted_hole_examples(batch_code) WHERE batch_code IS NOT NULL;
CREATE INDEX accepted_hole_examples_clean ON accepted_hole_examples(code) WHERE withdrawn_at IS NULL;

ALTER TABLE rail_estimates ADD COLUMN sample_codes jsonb;
ALTER TABLE rail_estimates ADD COLUMN status text NOT NULL DEFAULT 'active'
    CHECK (status IN ('active', 'disabled'));
ALTER TABLE rail_estimates ADD COLUMN disabled_at timestamptz;
ALTER TABLE rail_estimates ADD COLUMN disabled_reason text;
CREATE INDEX rail_estimates_active ON rail_estimates(rail_code) WHERE status = 'active';
-- Snapshots written before provenance tracking cannot be tied to a sample
-- batch, so their inputs are unverifiable and they are retired up front.
UPDATE rail_estimates SET status='disabled', disabled_at=now(),
    disabled_reason='unverifiable_sample_provenance' WHERE sample_codes IS NULL;

CREATE TABLE rail_recalculations (
    rail_code text PRIMARY KEY REFERENCES trainer_rails(code),
    fingerprint text NOT NULL CHECK (length(fingerprint) = 64),
    job_id bigint REFERENCES jobs(id),
    status text NOT NULL CHECK (status IN ('queued', 'waiting_samples', 'succeeded', 'failed')),
    updated_at timestamptz NOT NULL DEFAULT now()
);
