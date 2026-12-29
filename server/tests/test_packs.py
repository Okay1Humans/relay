import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from conftest import make_pack
from relay.expr import ExprError, evaluate
from relay.packs import Pack, grade

PACKS = Path(__file__).resolve().parents[2] / "packs"
VECTORS = json.loads((PACKS / "expr-vectors.json").read_text())


@pytest.mark.parametrize("source,variables,expected", VECTORS["ok"])
def test_formula(source, variables, expected):
    assert evaluate(source, variables) == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize("source,variables", VECTORS["error"])
def test_bad_formula(source, variables):
    with pytest.raises(ExprError):
        evaluate(source, variables)


def test_deep_nesting_is_refused_not_a_crash():
    for source in ("(" * 140 + "1" + ")" * 140, "-" * 290 + "1"):
        with pytest.raises(ExprError):
            evaluate(source, {})


@pytest.mark.parametrize("file", sorted(PACKS.glob("*/pack.json")), ids=lambda f: f.parent.name)
def test_shipped_packs_are_valid(file):
    pack = Pack.model_validate_json(file.read_text())
    assert pack.id == file.parent.name


def explore(**changes):
    pack = make_pack()
    pack["days"][1]["blocks"][0] |= changes
    return pack


@pytest.mark.parametrize("pack,message", [
    (make_pack(id="Bad Id"), "pattern"),
    (make_pack(surprise=1), "Extra inputs"),
    (make_pack(days=[{"id": "d", "title": "T", "minutes": 1, "blocks": [{"type": "text", "body": "x"}]}]), "no exercise"),
    (make_pack(days=make_pack()["days"] + [make_pack()["days"][0] | {"id": "three"}]), "unique in the whole pack"),
    (explore(goals=[{"output": "y", "min": 41, "max": 42}]), "no slider position"),
    (explore(goals=[{"output": "y", "min": 0, "max": 1}]), "already solved"),
    (explore(goals=[{"output": "z", "min": 0, "max": 1}]), "unknown output"),
    (explore(outputs=[{"name": "y", "label": "Y", "formula": "1 / x"}]), "fails at"),
])
def test_bad_packs_are_explained(pack, message):
    with pytest.raises(ValidationError, match=message):
        Pack.model_validate(pack)


def trace(**changes):
    pack = make_pack()
    pack["days"][0]["blocks"].append({"type": "trace", "title": "T", "x_label": "s", "y_label": "m", "source": "made up",
                                      "points": [[0, 1], [1, 2]], "after": "pick"} | changes)
    return pack


def test_traces():
    Pack.model_validate(trace())
    for changes, message in [({"after": "tune"}, "not an earlier exercise"), ({"points": [[1, 1], [0, 2]]}, "forward in time"),
                             ({"spans": [{"start": 2, "end": 1, "label": "x"}]}, "start before it ends")]:
        with pytest.raises(ValidationError, match=message):
            Pack.model_validate(trace(**changes))


def test_grading():
    pick, count, tune = Pack.model_validate(make_pack()).exercises()
    assert [grade(pick, v) for v in ("b", "a", "zzz", 3, ["b"])] == [True, False, None, None, None]
    assert [grade(count, v) for v in (10, 10.5, 10.51, "10", True, float("nan"), 10**400)] == [
        True, True, False, None, None, None, None]
    assert [grade(tune, v) for v in ({"x": 5}, {"x": 4}, {"x": 11}, {"y": 5}, {}, None)] == [
        True, False, None, None, None, None]
