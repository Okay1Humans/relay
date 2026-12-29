-- Organizers hold a secret key; there are no emails or passwords to store.
CREATE TABLE organizers (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       text NOT NULL,
    key_hash   text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- A published (pack_id, version) never changes, so a running challenge is stable.
CREATE TABLE packs (
    pack_id     text NOT NULL,
    version     integer NOT NULL,
    content     jsonb NOT NULL,
    sha256      text NOT NULL,
    uploaded_by bigint REFERENCES organizers(id),   -- NULL: shipped with Relay
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (pack_id, version)
);

CREATE TABLE challenges (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code         text NOT NULL UNIQUE,
    organizer_id bigint NOT NULL REFERENCES organizers(id),
    pack_id      text NOT NULL,
    pack_version integer NOT NULL,
    title        text NOT NULL,
    -- Rehearsals and load tests are marked so they never count as real usage.
    is_test      boolean NOT NULL DEFAULT false,
    created_at   timestamptz NOT NULL DEFAULT now(),
    closed_at    timestamptz,
    FOREIGN KEY (pack_id, pack_version) REFERENCES packs (pack_id, version)
);
CREATE INDEX ON challenges (organizer_id);

CREATE TABLE participants (
    id           uuid PRIMARY KEY,          -- chosen by the client: a retried join is the same row
    challenge_id bigint NOT NULL REFERENCES challenges(id),
    nickname     text NOT NULL,
    token_hash   text NOT NULL,
    joined_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON participants (challenge_id);

CREATE TABLE submissions (
    id             uuid PRIMARY KEY,        -- chosen by the client: a retried send is the same row
    participant_id uuid NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
    exercise_id    text NOT NULL,
    answer         jsonb NOT NULL,
    correct        boolean NOT NULL,
    answered_at    timestamptz NOT NULL,    -- the device's clock, capped at received_at
    received_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON submissions (participant_id, exercise_id);

CREATE TABLE day_completions (
    participant_id uuid NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
    day_id         text NOT NULL,
    completed_at   timestamptz NOT NULL,
    PRIMARY KEY (participant_id, day_id)
);

-- One row per sync request, for reliability numbers.
CREATE TABLE sync_batches (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    participant_id uuid NOT NULL REFERENCES participants(id) ON DELETE CASCADE,
    received_at    timestamptz NOT NULL DEFAULT now(),
    accepted       integer NOT NULL,
    duplicate      integer NOT NULL,
    rejected       integer NOT NULL
);
CREATE INDEX ON sync_batches (participant_id);
