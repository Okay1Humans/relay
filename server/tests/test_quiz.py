import json
from datetime import timedelta
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

from conftest import Participant, answer, make_pack
from relay.metrics import MIN_PAIRS, T95, adoption
from relay.packs import Pack

PACKS = Path(__file__).resolve().parents[2] / "packs"


def question(id):
    return {"type": "number", "id": id, "prompt": "?", "explain": "1", "answer": 1, "tolerance": 0}


def quiz_pack(**changes):
    return make_pack(quiz=[{"topic": n, "a": question(f"{n}-a"), "b": question(f"{n}-b")} for n in "xyz"]) | changes


def take(person, pack, phase, right, ago):
    """Answer one quiz with the first `right` questions correct and the rest left blank."""
    phases = Pack.model_validate(pack).quiz_phases(UUID(person.id))
    ids = [i for i, (_, p) in phases.items() if p == phase]
    return person.sync(*[answer(i, 1 if n < right else None, ago) for n, i in enumerate(ids)]).json()["results"]


def lessons(person, ago):
    return person.sync(answer("pick", "b", ago), answer("count", 10, ago), answer("tune", {"x": 5}, ago)).json()


HOURS = [timedelta(hours=h) for h in range(5)]


def test_score_change(client, organizer):
    pack = quiz_pack()
    challenge = organizer.launch(pack)
    for before, after in [(0, 2), (1, 3), (1, 1), (2, 3), (3, 2)]:
        person = Participant(client, challenge["code"])
        assert [r["status"] for r in take(person, pack, "before", before, HOURS[3])] == ["accepted"] * 3
        assert lessons(person, HOURS[2])["completed_days"] == ["one", "two"]
        take(person, pack, "after", after, HOURS[1])
    data = organizer.dashboard(challenge)["learning"]
    assert (data["took_before"], data["took_after"], data["both"]) == (5, 5, 5)
    assert (data["improved"], data["same"], data["worse"]) == (3, 1, 1)
    assert (data["before_avg"], data["after_avg"]) == pytest.approx((1.4, 2.2))
    # changes 2, 2, 0, 1, -1: mean 0.8, sd 1.3038, t(4) = 2.776
    assert (data["change"], data["change_low"], data["change_high"]) == pytest.approx((0.8, -0.8187, 2.4187), abs=1e-3)
    assert data["topics"] == [{"topic": "x", "before": 4, "after": 5}, {"topic": "y", "before": 2, "after": 4},
                              {"topic": "z", "before": 1, "after": 2}]


def test_small_groups_get_counts_but_no_average(client, organizer):
    pack = quiz_pack()
    challenge = organizer.launch(pack)
    person = Participant(client, challenge["code"])
    take(person, pack, "before", 0, HOURS[3])
    take(person, pack, "after", 3, HOURS[1])
    data = organizer.dashboard(challenge)["learning"]
    assert (data["both"], data["improved"], data["change"], data["topics"]) == (1, 1, None, [])


def test_quizzes_are_not_lesson_progress(client, organizer):
    pack = quiz_pack()
    challenge = organizer.launch(pack)
    person = Participant(client, challenge["code"])
    take(person, pack, "before", 3, HOURS[0])
    board = organizer.dashboard(challenge)
    assert (board["totals"]["answered"], board["totals"]["activated"], board["totals"]["completed"]) == (1, 0, 0)
    assert person.sync(answer("pick", None)).json()["results"][0]["reason"] == "bad_answer"


def test_only_a_quiz_before_the_lessons_counts_as_before(client, organizer):
    pack = quiz_pack()
    challenge = organizer.launch(pack)
    late, incomplete = Participant(client, challenge["code"]), Participant(client, challenge["code"])
    lessons(late, HOURS[3])
    take(late, pack, "before", 1, HOURS[2])
    take(late, pack, "after", 3, HOURS[1])
    take(incomplete, pack, "before", 1, HOURS[2])
    incomplete.sync(answer("x-a", 1), answer("x-b", 1))
    data = organizer.dashboard(challenge)["learning"]
    assert (data["took_before"], data["took_after"], data["both"]) == (1, 1, 0)


def test_only_the_first_answer_counts_even_if_it_arrives_last(client, organizer):
    pack = quiz_pack()
    challenge = organizer.launch(pack)
    for _ in range(MIN_PAIRS):
        person = Participant(client, challenge["code"])
        take(person, pack, "before", 3, HOURS[2])  # a second try
        take(person, pack, "before", 0, HOURS[3])  # the real first try, delivered later
        take(person, pack, "after", 3, HOURS[1])
    data = organizer.dashboard(challenge)["learning"]
    assert (data["before_avg"], data["after_avg"]) == (0, 3)


def test_forms_split_people_and_never_repeat_a_question():
    pack = Pack.model_validate(quiz_pack())
    even, odd = (pack.quiz_phases(UUID(int=n)) for n in (4, 5))
    assert [i for i, (_, p) in even.items() if p == "before"] == ["x-a", "y-a", "z-a"]
    assert [i for i, (_, p) in odd.items() if p == "before"] == ["x-b", "y-b", "z-b"]


def test_adoption_report_keeps_rehearsals_apart(client, organizer):
    pool = client.app.state.pool
    with pool.connection() as conn:
        before = adoption(conn)
    pack = quiz_pack()
    challenge = organizer.launch(pack, is_test=True)
    person = Participant(client, challenge["code"])
    take(person, pack, "before", 0, HOURS[3])
    take(person, pack, "after", 3, HOURS[1])
    with pool.connection() as conn:
        after = adoption(conn)
    assert after["test"]["quiz_both"] == before["test"]["quiz_both"] + 1
    assert after["real"] == before["real"]


def test_packs_without_a_quiz_have_no_learning_numbers(client, organizer):
    assert organizer.dashboard(organizer.launch())["learning"] is None


def test_t_table_covers_4_to_30_degrees_of_freedom():
    assert len(T95) == 27 and T95 == sorted(T95, reverse=True)


@pytest.mark.parametrize("change,message", [
    ({"id": "pick"}, "unique in the whole pack"), ({"hint": "psst"}, "cannot have a hint")])
def test_bad_quizzes_are_explained(change, message):
    pack = quiz_pack()
    pack["quiz"][0]["a"] |= change
    with pytest.raises(ValidationError, match=message):
        Pack.model_validate(pack)


@pytest.mark.parametrize("name", ["ap-calculus-7-days", "lost-link", "tap-or-swipe"])
def test_translations_have_the_same_math(name):
    """Only words may differ, so an answer fixed in one language cannot stay wrong in the other."""
    keep = {"id", "type", "answer", "tolerance", "formula", "name", "min", "max", "step", "start", "decimals", "output", "minutes", "points", "at", "end", "until", "after"}

    def skeleton(node):
        if isinstance(node, list):
            return [skeleton(n) for n in node]
        if isinstance(node, dict):
            return {k: skeleton(v) for k, v in node.items() if k in keep or isinstance(v, (list, dict))}
        return node

    en, zh = (json.loads((PACKS / f"{name}{suffix}" / "pack.json").read_text(encoding="utf-8")) for suffix in ("", "-zh"))
    assert skeleton([en["days"], en.get("quiz")]) == skeleton([zh["days"], zh.get("quiz")])


def test_one_persons_page(client, organizer):
    from conftest import Organizer
    pack = quiz_pack()
    challenge = organizer.launch(pack)
    sam = Participant(client, challenge["code"], "Sam")
    take(sam, pack, "before", 2, HOURS[4])
    sam.sync(answer("pick", "a", HOURS[3]), answer("pick", "a", HOURS[2]), answer("pick", "b", HOURS[1]), answer("tune", {"x": 1}))
    base = f"/api/organizer/challenges/{challenge['id']}/people/"
    page = client.get(base + sam.id, headers=organizer.headers).json()
    assert (page["nickname"], page["quiz"]) == ("Sam", {"questions": 3, "before": 2, "after": None})
    pick, count, tune = (e for d in page["days"] for e in d["exercises"])
    assert (pick["attempts"], pick["solved"], pick["wrong"]) == (3, True, ["A"])
    assert (count["attempts"], count["solved"]) == (0, False)
    assert (tune["attempts"], tune["solved"], tune["wrong"]) == (1, False, ["x = 1"])
    assert organizer.dashboard(challenge)["participants"][0]["id"] == sam.id
    # Not through someone else's key, and not through another challenge of the same organizer.
    assert client.get(base + sam.id, headers=Organizer(client).headers).status_code == 404
    other = organizer.launch()
    assert client.get(f"/api/organizer/challenges/{other['id']}/people/{sam.id}", headers=organizer.headers).status_code == 404
    assert client.get(base + sam.id, headers=sam.headers).status_code == 401
