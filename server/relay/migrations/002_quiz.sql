-- NULL: a lesson exercise. Otherwise the quiz this answer belongs to for this person,
-- so quiz answers never count as lesson progress.
ALTER TABLE submissions ADD COLUMN phase text CHECK (phase IN ('before', 'after'));
