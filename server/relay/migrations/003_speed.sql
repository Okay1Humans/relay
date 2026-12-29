-- Both found with bench/load.py and EXPLAIN; see docs/engineering.md.

-- Every participant request looks its key up here. Without an index that read every participant.
CREATE UNIQUE INDEX participants_token_hash ON participants (token_hash);

-- A dashboard needs one challenge's answers. Reaching them through participants made
-- PostgreSQL read everybody's, so each new challenge slowed down all the others.
ALTER TABLE submissions ADD COLUMN challenge_id bigint REFERENCES challenges(id);
UPDATE submissions s SET challenge_id = p.challenge_id FROM participants p WHERE p.id = s.participant_id;
ALTER TABLE submissions ALTER COLUMN challenge_id SET NOT NULL;
CREATE INDEX submissions_challenge ON submissions (challenge_id);
