-- 0 is off and 100 is everyone. No row means off.
CREATE TABLE feature_flags (
    name    text PRIMARY KEY,
    percent integer NOT NULL CHECK (percent BETWEEN 0 AND 100)
);

CREATE TABLE flag_changes (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       text NOT NULL,
    percent    integer NOT NULL,
    note       text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now()
);

-- Challenges the server's owner offers on the front page, for people with no organizer.
ALTER TABLE challenges ADD COLUMN practice boolean NOT NULL DEFAULT false;
