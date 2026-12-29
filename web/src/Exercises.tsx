import { useId, useState, type FormEvent } from "react";
import type { Strings } from "./i18n";
import { goalMet, outputsOf, parseNumber, type Answer, type Exercise, type Explore } from "./pack";
import type { Result } from "./store";
import { Markdown } from "./ui";

type Props = { exercise: Exercise; result?: Result; disabled: boolean; t: Strings; onAnswer: (answer: Answer) => boolean };

export function ExerciseCard({ exercise, result, disabled, t, onAnswer }: Props) {
  const solved = result?.correct ?? false;
  const [wrong, setWrong] = useState<Answer | null>(result && !result.correct ? result.answer : null);
  const answer = (value: Answer) => setWrong(onAnswer(value) ? null : value);
  const shared = { solved, disabled: disabled || solved, t, onAnswer: answer, onEdit: () => setWrong(null), result };
  const feedback = exercise.type === "choice" ? exercise.options.find((o) => o.id === wrong)?.feedback : undefined;
  return (
    <section className={`exercise ${solved ? "solved" : ""}`}>
      <div className="prompt"><Markdown text={exercise.prompt} /></div>
      {exercise.type === "choice" && <ChoiceInput exercise={exercise} {...shared} wrong={wrong} />}
      {exercise.type === "number" && <NumberInput exercise={exercise} {...shared} />}
      {exercise.type === "explore" && <ExploreInput exercise={exercise} {...shared} />}
      <div role="status">
        {wrong !== null && !solved && <p className="verdict no">{t.wrong} {feedback}</p>}
        {solved && <div className="verdict yes"><strong>{t.right}</strong> <Markdown text={exercise.explain} /></div>}
      </div>
      {exercise.hint && !solved && <details><summary>{t.hint}</summary><Markdown text={exercise.hint} /></details>}
    </section>
  );
}

type Inner<E> = { exercise: E; solved: boolean; disabled: boolean; t: Strings; result?: Result; onAnswer: (a: Answer) => void; onEdit: () => void };

function ChoiceInput({ exercise, solved, disabled, onAnswer, wrong }: Inner<Extract<Exercise, { type: "choice" }>> & { wrong: Answer | null }) {
  return (
    <div className="options">
      {exercise.options.map((o) => (
        <button key={o.id} type="button" disabled={disabled} onClick={() => onAnswer(o.id)}
          className={solved && o.id === exercise.answer ? "chosen right" : wrong === o.id ? "chosen" : ""}>{o.text}</button>
      ))}
    </div>
  );
}

function NumberInput({ exercise, solved, disabled, t, result, onAnswer, onEdit }: Inner<Extract<Exercise, { type: "number" }>>) {
  const id = useId();
  const [text, setText] = useState(result ? String(result.answer) : "");
  const [problem, setProblem] = useState(false);
  const send = (e: FormEvent) => {
    e.preventDefault();
    const value = parseNumber(text);
    setProblem(value === null);
    if (value !== null) onAnswer(value);
  };
  return (
    <form className="number" onSubmit={send}>
      <label htmlFor={id}>{t.yourAnswer}</label>
      <div>
        <input id={id} value={text} disabled={disabled} inputMode="text" autoComplete="off" maxLength={40}
          onChange={(e) => { setText(e.target.value); setProblem(false); onEdit(); }} />
        {exercise.unit && <span>{exercise.unit}</span>}
        {!solved && <button className="primary" disabled={disabled}>{t.check}</button>}
      </div>
      {problem && <p className="verdict no" role="alert">{t.notNumber}</p>}
    </form>
  );
}

const show = (value: number, decimals: number) =>
  value.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });

/** The range each output can cover, so the meter has a fixed scale. */
function spans(e: Explore) {
  let points: Record<string, number>[] = [{}];
  for (const s of e.sliders) points = points.flatMap((p) => [s.min, s.start, s.max].map((v) => ({ ...p, [s.name]: v })));
  const all = points.map((p) => outputsOf(e, p));
  return Object.fromEntries(e.outputs.map((o) => {
    const goal = e.goals.find((g) => g.output === o.name);
    const values = [...all.map((r) => r[o.name]!), ...(goal ? [goal.min, goal.max] : [])];
    return [o.name, [Math.min(...values), Math.max(...values)] as const];
  }));
}

function ExploreInput({ exercise, solved, disabled, t, result, onAnswer, onEdit }: Inner<Explore>) {
  const id = useId();
  const [values, setValues] = useState<Record<string, number>>(() =>
    result && result.answer !== null && typeof result.answer === "object" ? result.answer : Object.fromEntries(exercise.sliders.map((s) => [s.name, s.start])));
  const [range] = useState(() => spans(exercise));
  const results = outputsOf(exercise, values);
  return (
    <div className="explore">
      {exercise.sliders.map((s) => (
        <div key={s.name} className="slider">
          <label htmlFor={id + s.name}>{s.label}</label>
          <output>{Number(values[s.name]!.toFixed(6))} {s.unit}</output>
          <input id={id + s.name} type="range" min={s.min} max={s.max} step={s.step} value={values[s.name]} disabled={disabled}
            onChange={(e) => { setValues({ ...values, [s.name]: Number(e.target.value) }); onEdit(); }} />
        </div>
      ))}
      <dl>
        {exercise.outputs.map((o) => {
          const goal = exercise.goals.find((g) => g.output === o.name);
          const [low, high] = range[o.name]!;
          const at = (v: number) => `${Math.min(100, Math.max(0, ((v - low) / (high - low || 1)) * 100))}%`;
          const met = goal && goalMet(goal, results[o.name]!);
          return (
            <div key={o.name} className={met ? "met" : ""}>
              <dt>{o.label}</dt>
              <dd>{show(results[o.name]!, o.decimals)} <small>{o.unit}</small></dd>
              {goal && <>
                <div className="meter" aria-hidden="true">
                  <i style={{ left: at(goal.min), right: `calc(100% - ${at(goal.max)})` }} /><b style={{ left: at(results[o.name]!) }} />
                </div>
                <p>{t.goal}: {goal.min} {t.to} {goal.max} {o.unit} {met && "✓"}</p>
              </>}
            </div>
          );
        })}
      </dl>
      {!solved && <button type="button" className="primary" disabled={disabled} onClick={() => onAnswer(values)}>{t.check}</button>}
    </div>
  );
}
