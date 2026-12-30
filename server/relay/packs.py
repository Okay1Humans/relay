"""The challenge pack format (v1), its validation, and answer grading."""
import hashlib
import itertools
import json
import math
from typing import Annotated, Any, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .expr import CONSTANTS, FUNCTIONS, ExprError, evaluate

Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=60)]
VarName = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,19}$")]
Short = Annotated[str, Field(min_length=1, max_length=200)]
Long = Annotated[str, Field(min_length=1, max_length=6000)]
Finite = Annotated[float, Field(allow_inf_nan=False)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Block(Strict):
    after: Slug | None = Field(default=None, description="Hidden until this earlier exercise of the day is solved.")


class TextBlock(Block):
    type: Literal["text"]
    body: Long


class Mark(Strict):
    at: Finite
    label: Short


class Span(Strict):
    start: Finite
    end: Finite
    label: Short


class Curve(Strict):
    label: Short
    points: Annotated[list[tuple[Finite, Finite]], Field(min_length=2, max_length=1000)]


class TraceBlock(Block):
    """A recorded curve, such as a drone's height over time, with moments and periods marked on it."""
    type: Literal["trace"]
    title: Short
    x_label: Short
    y_label: Short
    points: Annotated[list[tuple[Finite, Finite]], Field(min_length=2, max_length=1000)]
    marks: Annotated[list[Mark], Field(max_length=6)] = []
    spans: Annotated[list[Span], Field(max_length=4)] = []
    until: Finite | None = Field(default=None, description="Leave room up to here, so the curve visibly stops early.")
    label: Short | None = Field(default=None, description="Names the curve when there is a second one.")
    second: Curve | None = None
    source: Short

    @model_validator(mode="after")
    def check(self):
        curves = [self.points, *([self.second.points] if self.second else [])]
        if any([x for x, _ in c] != sorted({x for x, _ in c}) for c in curves):
            raise ValueError(f"trace '{self.title}': points must go forward in time")
        if any(span.start >= span.end for span in self.spans):
            raise ValueError(f"trace '{self.title}': a span must start before it ends")
        return self


class Exercise(Block):
    id: Slug
    prompt: Long
    hint: Long | None = None
    explain: Long = Field(description="Shown after a correct answer.")


class Option(Strict):
    id: Slug
    text: Short
    feedback: Annotated[str, Field(max_length=600)] | None = None


class ChoiceBlock(Exercise):
    type: Literal["choice"]
    options: Annotated[list[Option], Field(min_length=2, max_length=8)]
    answer: Slug

    @model_validator(mode="after")
    def check(self):
        ids = [option.id for option in self.options]
        if len(set(ids)) != len(ids):
            raise ValueError(f"exercise '{self.id}' repeats an option id")
        if self.answer not in ids:
            raise ValueError(f"exercise '{self.id}': answer '{self.answer}' is not one of its options")
        return self


class NumberBlock(Exercise):
    type: Literal["number"]
    answer: Finite
    tolerance: Annotated[float, Field(ge=0, allow_inf_nan=False)] = Field(description="Absolute, in the same unit.")
    unit: Annotated[str, Field(max_length=20)] = ""


class Slider(Strict):
    name: VarName
    label: Short
    min: Finite
    max: Finite
    step: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    start: Finite
    unit: Annotated[str, Field(max_length=20)] = ""

    @model_validator(mode="after")
    def check(self):
        if not self.min <= self.start <= self.max or self.min == self.max:
            raise ValueError(f"slider '{self.name}' needs min <= start <= max, with min below max")
        if (self.max - self.min) / self.step > 1000:
            raise ValueError(f"slider '{self.name}' has more than 1000 steps")
        if self.name in FUNCTIONS or self.name in CONSTANTS:
            raise ValueError(f"slider '{self.name}' uses a reserved name")
        return self


class Output(Strict):
    name: VarName
    label: Short
    formula: Annotated[str, Field(min_length=1, max_length=300)]
    unit: Annotated[str, Field(max_length=20)] = ""
    decimals: Annotated[int, Field(ge=0, le=6)] = 2


class Goal(Strict):
    output: VarName
    min: Finite
    max: Finite


class ExploreBlock(Exercise):
    """Sliders drive formulas; the exercise is solved when every goal is in range."""
    type: Literal["explore"]
    sliders: Annotated[list[Slider], Field(min_length=1, max_length=4)]
    outputs: Annotated[list[Output], Field(min_length=1, max_length=4)]
    goals: Annotated[list[Goal], Field(min_length=1, max_length=4)]

    @model_validator(mode="after")
    def check(self):
        names = [item.name for item in [*self.sliders, *self.outputs]]
        if len(set(names)) != len(names):
            raise ValueError(f"exercise '{self.id}' repeats a slider or output name")
        outputs = {output.name for output in self.outputs}
        for goal in self.goals:
            if goal.output not in outputs:
                raise ValueError(f"exercise '{self.id}': goal names unknown output '{goal.output}'")
            if goal.min > goal.max:
                raise ValueError(f"exercise '{self.id}': goal min is above max")
        for corner in itertools.product(*[(s.min, s.start, s.max) for s in self.sliders]):
            values = dict(zip([s.name for s in self.sliders], corner))
            for output in self.outputs:
                try:
                    evaluate(output.formula, values)
                except ExprError as error:
                    raise ValueError(f"exercise '{self.id}': formula '{output.name}' fails at {values}: {error}")
        if self._meets_goals({s.name: s.start for s in self.sliders}):
            raise ValueError(f"exercise '{self.id}' is already solved at its starting position")
        if not self._solvable():
            raise ValueError(f"exercise '{self.id}': no slider position reaches the goal")
        return self

    def _meets_goals(self, values: dict[str, float]) -> bool:
        try:
            results = {o.name: evaluate(o.formula, values) for o in self.outputs}
        except ExprError:
            return False
        return all(g.min - 1e-9 <= results[g.output] <= g.max + 1e-9 for g in self.goals)

    def _solvable(self) -> bool:
        """Scan the real slider positions, thinned out when there are too many to try."""
        per_slider = max(3, int(4000 ** (1 / len(self.sliders))))
        axes = []
        for s in self.sliders:
            count = math.floor((s.max - s.min) / s.step + 1e-9)
            stride = max(1, math.ceil(count / per_slider))
            axes.append([s.min + i * s.step for i in range(0, count + 1, stride)])
        names = [s.name for s in self.sliders]
        return any(self._meets_goals(dict(zip(names, point))) for point in itertools.product(*axes))


AnyBlock = Annotated[Union[TextBlock, TraceBlock, ChoiceBlock, NumberBlock, ExploreBlock], Field(discriminator="type")]


class Day(Strict):
    id: Slug
    title: Short
    minutes: Annotated[int, Field(ge=1, le=240)]
    blocks: Annotated[list[AnyBlock], Field(min_length=1, max_length=40)]

    @model_validator(mode="after")
    def check(self):
        earlier = set()
        for block in self.blocks:
            if block.after and block.after not in earlier:
                raise ValueError(f"day '{self.id}': 'after' names '{block.after}', which is not an earlier exercise of that day")
            if isinstance(block, Exercise):
                earlier.add(block.id)
        return self


QuizItem = Annotated[Union[ChoiceBlock, NumberBlock], Field(discriminator="type")]


class QuizPair(Strict):
    """Two questions of similar difficulty on one topic. Each person gets one before and the other after."""
    topic: Short
    a: QuizItem
    b: QuizItem

    @model_validator(mode="after")
    def check(self):
        for item in (self.a, self.b):
            if item.hint or item.after or (item.type == "choice" and any(o.feedback for o in item.options)):
                raise ValueError(f"quiz question '{item.id}' cannot have a hint, option feedback or 'after'; "
                                 "nothing is shown until the final quiz is done")
        return self


class Pack(Strict):
    format: Literal[1]
    id: Slug
    version: Annotated[int, Field(ge=1, le=100000)]
    title: Short
    summary: Annotated[str, Field(min_length=1, max_length=600)]
    language: Annotated[str, Field(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$")]
    level: Literal["beginner", "intermediate", "advanced"]
    topics: Annotated[list[Slug], Field(min_length=1, max_length=8)]
    authors: Annotated[list[Short], Field(min_length=1, max_length=20)]
    license: Short
    adapted_from: Annotated[str, Field(max_length=300)] | None = None
    notes: Annotated[str, Field(max_length=1000)] | None = Field(
        default=None, description="Shown to participants, e.g. sources or AI-assistance disclosure.")
    quiz: Annotated[list[QuizPair], Field(min_length=3, max_length=20)] | None = None
    days: Annotated[list[Day], Field(min_length=1, max_length=60)]

    @model_validator(mode="after")
    def check(self):
        day_ids = [day.id for day in self.days]
        if len(set(day_ids)) != len(day_ids):
            raise ValueError("two days share the same id")
        ids = [e.id for e in [*self.exercises(), *(i for pair in self.quiz or [] for i in (pair.a, pair.b))]]
        repeated = {i for i in ids if ids.count(i) > 1}
        if repeated:
            raise ValueError(f"exercise ids must be unique in the whole pack; repeated: {', '.join(sorted(repeated))}")
        for day in self.days:
            if not any(isinstance(block, Exercise) for block in day.blocks):
                raise ValueError(f"day '{day.id}' has no exercise, so nobody could complete it")
        return self

    def exercises(self) -> list[Exercise]:
        """The lesson exercises. Quiz questions are separate and never count as lesson progress."""
        return [b for day in self.days for b in day.blocks if isinstance(b, Exercise)]

    def quiz_phases(self, participant_id: UUID) -> dict[str, tuple[Exercise, Literal["before", "after"]]]:
        """Which quiz questions this person meets before and after.

        Half of the people get form a first and half get form b, decided by the
        random participant id. If one form is easier, that cancels out across the
        group instead of looking like learning. web/src/pack.ts makes the same split.
        """
        a_first = participant_id.int % 2 == 0
        phases = {}
        for pair in self.quiz or []:
            phases[pair.a.id] = (pair.a, "before" if a_first else "after")
            phases[pair.b.id] = (pair.b, "after" if a_first else "before")
        return phases


def canonical(content: dict[str, Any]) -> str:
    return json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(content: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(content).encode()).hexdigest()


def _is_number(value: Any) -> bool:
    # The bound also rejects NaN, infinity and integers too large to convert to float.
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) <= 1e300


def grade(exercise: Exercise, answer: Any) -> bool | None:
    """True or False for a graded answer, None when its shape makes no sense."""
    if isinstance(exercise, ChoiceBlock):
        if answer not in [o.id for o in exercise.options]:
            return None
        return answer == exercise.answer
    if isinstance(exercise, NumberBlock):
        if not _is_number(answer):
            return None
        slack = 1e-9 * max(1.0, abs(exercise.answer))
        return abs(answer - exercise.answer) <= exercise.tolerance + slack
    if isinstance(exercise, ExploreBlock):
        if not isinstance(answer, dict) or set(answer) != {s.name for s in exercise.sliders}:
            return None
        for s in exercise.sliders:
            if not _is_number(answer[s.name]) or not s.min - 1e-9 <= answer[s.name] <= s.max + 1e-9:
                return None
        return exercise._meets_goals(answer)
    return None
