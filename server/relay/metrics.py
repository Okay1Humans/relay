"""Numbers for the organizer dashboard and the project-wide adoption report."""
from statistics import fmean, stdev

from psycopg import Connection

from .packs import Exercise, Pack

LATE_SECONDS = 120  # an answer arriving later than this was probably given offline


def labels(pack: Pack):
    """Answers in words: the text of a choice, the settings of sliders."""
    options = {e.id: {o.id: o.text for o in e.options} for e in pack.exercises() if e.type == "choice"}

    def label(exercise_id: str, answer) -> str:
        if isinstance(answer, dict):
            return ", ".join(f"{name} = {value:g}" for name, value in answer.items())
        if isinstance(answer, float) and answer.is_integer():
            answer = int(answer)
        return options.get(exercise_id, {}).get(answer) or f"{answer}"
    return label


def person(conn: Connection, challenge: dict, pack: Pack, participant_id) -> dict | None:
    """One participant's page: what they solved, and what they answered where they are still stuck."""
    who = conn.execute("SELECT id, nickname, joined_at FROM participants WHERE id = %s AND challenge_id = %s",
                       (participant_id, challenge["id"])).fetchone()
    if not who:
        return None
    label, answers = labels(pack), {}
    for r in conn.execute("SELECT exercise_id, answer, correct, answered_at FROM submissions WHERE participant_id = %s "
                          "AND phase IS NULL ORDER BY answered_at, received_at, id", (participant_id,)):
        answers.setdefault(r["exercise_id"], []).append(r)
    days = []
    for day in pack.days:
        exercises = []
        for block in day.blocks:
            if isinstance(block, Exercise):
                given = answers.get(block.id, [])
                wrong = list(dict.fromkeys(label(block.id, r["answer"]) for r in given if not r["correct"]))
                exercises.append({"id": block.id, "prompt": block.prompt, "attempts": len(given),
                                  "solved": any(r["correct"] for r in given), "wrong": wrong[:5]})
        days.append({"id": day.id, "title": day.title, "exercises": exercises})
    quiz = None
    if pack.quiz:
        mine = next((s for s in quiz_scores(conn, challenge["id"], len(pack.quiz)) if s["person"] == who["id"]), {})
        quiz = {"questions": len(pack.quiz), **{phase: sum(mine[phase].values()) if mine.get(phase) else None
                                                for phase in ("before", "after")}}
    times = [r["answered_at"] for given in answers.values() for r in given]
    return {**who, "last_active": max(times, default=None), "days": days, "quiz": quiz}


def challenge_metrics(conn: Connection, challenge: dict, pack: Pack) -> dict:
    cid = challenge["id"]
    days = [day.id for day in pack.days]
    totals = conn.execute(
        """
        WITH people AS (SELECT id FROM participants WHERE challenge_id = %(cid)s),
        activity AS (
            SELECT s.participant_id,
                   bool_or(s.correct AND s.phase IS NULL) AS solved_one,
                   count(DISTINCT (s.answered_at AT TIME ZONE 'UTC')::date) AS active_dates
            FROM submissions s WHERE s.challenge_id = %(cid)s
            GROUP BY s.participant_id),
        finished AS (
            SELECT d.participant_id FROM day_completions d JOIN people p ON p.id = d.participant_id
            WHERE d.day_id = ANY(%(days)s)
            GROUP BY d.participant_id HAVING count(*) = %(n)s)
        SELECT (SELECT count(*) FROM people) AS joined,
               (SELECT count(*) FROM activity) AS answered,
               (SELECT count(*) FROM activity WHERE solved_one) AS activated,
               (SELECT count(*) FROM activity WHERE active_dates >= 2) AS returned,
               (SELECT count(*) FROM finished) AS completed
        """, {"cid": cid, "days": days, "n": len(days)}).fetchone()

    done = {r["day_id"]: r["n"] for r in conn.execute(
        "SELECT day_id, count(*) AS n FROM day_completions d JOIN participants p ON p.id = d.participant_id "
        "WHERE p.challenge_id = %s GROUP BY day_id", (cid,))}

    per_exercise = {r["exercise_id"]: r for r in conn.execute(
        """
        WITH ranked AS (
            SELECT s.participant_id, s.exercise_id, s.correct,
                   row_number() OVER (PARTITION BY s.participant_id, s.exercise_id
                                      ORDER BY s.answered_at, s.received_at, s.id) AS attempt
            FROM submissions s WHERE s.challenge_id = %s),
        person AS (
            SELECT participant_id, exercise_id, count(*) AS attempts,
                   bool_or(correct) AS solved, bool_or(correct AND attempt = 1) AS first_try
            FROM ranked GROUP BY participant_id, exercise_id)
        SELECT exercise_id, count(*) AS tried,
               count(*) FILTER (WHERE solved) AS solved,
               count(*) FILTER (WHERE first_try) AS first_try,
               count(*) FILTER (WHERE NOT solved) AS stuck,
               avg(attempts)::float AS avg_attempts
        FROM person GROUP BY exercise_id
        """, (cid,))}

    label = labels(pack)
    wrong: dict[str, list] = {}
    for r in conn.execute(
        """
        SELECT exercise_id, answer, people FROM (
            SELECT s.exercise_id, s.answer, count(DISTINCT s.participant_id) AS people,
                   row_number() OVER (PARTITION BY s.exercise_id
                                      ORDER BY count(DISTINCT s.participant_id) DESC, s.answer) AS place
            FROM submissions s WHERE s.challenge_id = %s AND NOT s.correct
            GROUP BY s.exercise_id, s.answer) ranked
        WHERE place <= 3 ORDER BY exercise_id, place
        """, (cid,)):
        wrong.setdefault(r["exercise_id"], []).append({"label": label(r["exercise_id"], r["answer"]), "people": r["people"]})

    empty = {"tried": 0, "solved": 0, "first_try": 0, "stuck": 0, "avg_attempts": None}
    day_rows = []
    for day in pack.days:
        exercises = []
        for block in day.blocks:
            if not isinstance(block, Exercise):
                continue
            row = per_exercise.get(block.id, empty)
            exercises.append({"id": block.id, "type": block.type, "prompt": block.prompt,
                              **{key: row[key] for key in empty}, "wrong": wrong.get(block.id, [])})
        day_rows.append({"id": day.id, "title": day.title, "completed": done.get(day.id, 0), "exercises": exercises})

    sync = conn.execute(
        """
        SELECT count(*) AS batches, coalesce(sum(accepted), 0)::int AS accepted,
               coalesce(sum(duplicate), 0)::int AS duplicate, coalesce(sum(rejected), 0)::int AS rejected
        FROM sync_batches b JOIN participants p ON p.id = b.participant_id WHERE p.challenge_id = %s
        """, (cid,)).fetchone()
    sync["late"] = conn.execute(
        "SELECT count(*) AS n FROM submissions s WHERE s.challenge_id = %s AND s.received_at - s.answered_at > make_interval(secs => %s)",
        (cid, LATE_SECONDS)).fetchone()["n"]

    people = conn.execute(
        """
        SELECT p.id, p.nickname, p.joined_at,
               (SELECT count(*) FROM day_completions d WHERE d.participant_id = p.id) AS days_done,
               (SELECT max(answered_at) FROM submissions s WHERE s.participant_id = p.id) AS last_active
        FROM participants p WHERE p.challenge_id = %s ORDER BY days_done DESC, p.joined_at LIMIT 500
        """, (cid,)).fetchall()
    return {"totals": totals, "days": day_rows, "sync": sync, "participants": people,
            "learning": learning(conn, challenge, pack)}


# Two-sided 95% t values for 4, 5, ... 30 degrees of freedom. Above that, 2.042 errs on the wide side.
T95 = [2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101,
       2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]
MIN_PAIRS = 5  # with fewer people an average says more about who they were than about the lessons


def quiz_scores(conn: Connection, challenge_id: int, size: int) -> list[dict]:
    """Per person: which questions they got right before and after, for the quizzes they completed.

    Only the first answer to a question counts. A "before" quiz answered after the
    lessons had begun is dropped, because it would not measure the starting point.
    """
    lessons = {r["participant_id"]: r["at"] for r in conn.execute(
        "SELECT s.participant_id, min(s.answered_at) AS at FROM submissions s "
        "WHERE s.challenge_id = %s AND s.phase IS NULL "
        "GROUP BY s.participant_id", (challenge_id,))}
    people: dict = {}
    for r in conn.execute(
            "SELECT DISTINCT ON (s.participant_id, s.exercise_id) s.participant_id, s.exercise_id, s.phase, s.correct, "
            "s.answered_at FROM submissions s WHERE s.challenge_id = %s AND s.phase IS NOT NULL "
            "ORDER BY s.participant_id, s.exercise_id, s.answered_at, s.received_at, s.id", (challenge_id,)):
        people.setdefault(r["participant_id"], {"before": [], "after": []})[r["phase"]].append(r)
    result = []
    for person, quiz in people.items():
        before, after = (rows if len(rows) == size else None for rows in (quiz["before"], quiz["after"]))
        if before and person in lessons and max(r["answered_at"] for r in before) > lessons[person]:
            before = None
        if before and after and max(r["answered_at"] for r in before) > min(r["answered_at"] for r in after):
            before = None
        result.append({"person": person} | {phase: {r["exercise_id"]: r["correct"] for r in rows} if rows else None
                       for phase, rows in (("before", before), ("after", after))})
    return result


def learning(conn: Connection, challenge: dict, pack: Pack) -> dict | None:
    if not pack.quiz:
        return None
    size = len(pack.quiz)
    scores = quiz_scores(conn, challenge["id"], size)
    both = [s for s in scores if s["before"] and s["after"]]
    result = {"questions": size, "took_before": sum(bool(s["before"]) for s in scores),
              "took_after": sum(bool(s["after"]) for s in scores), "both": len(both), "enough": MIN_PAIRS,
              "before_avg": None, "after_avg": None, "change": None, "change_low": None, "change_high": None,
              "improved": 0, "same": 0, "worse": 0, "topics": []}
    changes = [sum(s["after"].values()) - sum(s["before"].values()) for s in both]
    result |= {"improved": sum(c > 0 for c in changes), "same": changes.count(0), "worse": sum(c < 0 for c in changes)}
    if len(both) >= MIN_PAIRS:
        change = fmean(changes)
        margin = T95[min(len(both) - 5, len(T95) - 1)] * stdev(changes) / len(both) ** 0.5
        result |= {"before_avg": fmean(sum(s["before"].values()) for s in both),
                   "after_avg": fmean(sum(s["after"].values()) for s in both),
                   "change": change, "change_low": change - margin, "change_high": change + margin,
                   "topics": [{"topic": pair.topic, **{phase: sum(
                       s[phase].get(pair.a.id, False) or s[phase].get(pair.b.id, False) for s in both)
                       for phase in ("before", "after")}} for pair in pack.quiz]}
    return result


ADOPTION = """
WITH real AS (SELECT * FROM challenges WHERE is_test = %(test)s),
launched AS (  -- a challenge counts as launched once someone has answered something
    SELECT DISTINCT c.id, c.organizer_id FROM real c
    JOIN participants p ON p.challenge_id = c.id JOIN submissions s ON s.participant_id = p.id),
people AS (
    SELECT p.id, count(s.id) AS answers, coalesce(bool_or(s.correct AND s.phase IS NULL), false) AS activated,
           count(DISTINCT (s.answered_at AT TIME ZONE 'UTC')::date) AS dates
    FROM real c JOIN participants p ON p.challenge_id = c.id
    LEFT JOIN submissions s ON s.participant_id = p.id GROUP BY p.id)
SELECT (SELECT count(*) FROM real) AS challenges_created,
       (SELECT count(*) FROM launched) AS challenges_launched,
       (SELECT count(DISTINCT organizer_id) FROM launched) AS organizers_launched,
       (SELECT count(*) FROM (SELECT 1 FROM launched GROUP BY organizer_id HAVING count(*) > 1) r) AS organizers_repeat,
       (SELECT count(*) FROM people) AS participants_joined,
       (SELECT count(*) FROM people WHERE answers > 0) AS participants_active,
       (SELECT count(*) FROM people WHERE activated) AS participants_activated,
       (SELECT count(*) FROM people WHERE dates > 1) AS participants_returned
"""


def adoption(conn: Connection) -> dict:
    return {name: conn.execute(ADOPTION, {"test": test}).fetchone() | _quiz_totals(conn, test)
            for name, test in (("real", False), ("test", True))}


def _quiz_totals(conn: Connection, test: bool) -> dict:
    """Percent scores over everyone who finished both quizzes, in any challenge."""
    before, after = [], []
    for c in conn.execute(
            "SELECT c.id, jsonb_array_length(k.content->'quiz') AS size FROM challenges c JOIN packs k "
            "ON k.pack_id = c.pack_id AND k.version = c.pack_version "
            "WHERE c.is_test = %s AND k.content ? 'quiz'", (test,)).fetchall():
        for s in quiz_scores(conn, c["id"], c["size"]):
            if s["before"] and s["after"]:
                before.append(100 * sum(s["before"].values()) / c["size"])
                after.append(100 * sum(s["after"].values()) / c["size"])
    enough = len(before) >= MIN_PAIRS
    return {"quiz_both": len(before), "quiz_before_percent": round(fmean(before), 1) if enough else None,
            "quiz_after_percent": round(fmean(after), 1) if enough else None}
