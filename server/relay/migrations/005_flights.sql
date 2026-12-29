-- Real drone flights, as small events. (flight, n) names an event for good, so a repeated delivery changes nothing.
CREATE TABLE flight_events (
    flight text NOT NULL,
    n      integer NOT NULL CHECK (n >= 0),
    kind   text NOT NULL CHECK (kind IN ('begin', 'state', 'sample', 'note', 'end')),
    t      double precision NOT NULL CHECK (t >= 0),  -- seconds since the motors started
    data   jsonb NOT NULL,
    PRIMARY KEY (flight, n)
);

-- What did not pass the checks, kept so it can be looked at and not silently lost.
CREATE TABLE flight_rejects (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reason      text NOT NULL,
    record      text NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (reason, record)
);

-- One row per flight, recalculated in the same transaction as the events it comes from.
CREATE TABLE flight_summaries (
    flight         text PRIMARY KEY,
    complete       boolean NOT NULL,
    firmware       text,
    length         double precision,
    events         integer NOT NULL,
    max_height     double precision,
    lowest_battery double precision,
    modes          text[] NOT NULL,
    losses_air     integer NOT NULL,
    losses_ground  integer NOT NULL,
    losses_off     integer NOT NULL,
    failsafes      text[] NOT NULL,
    description    text NOT NULL
);
