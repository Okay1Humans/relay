import { useState, type FormEvent } from "react";
import type { Strings } from "./i18n";
import { parseNumber, quizFor, type Answer, type Phase, type QuizItem } from "./pack";
import * as store from "./store";
import { Link, Markdown, navigate } from "./ui";

type Props = { saved: store.Saved; phase: Phase; t: Strings };

export function QuizPage({ saved, phase, t }: Props) {
  const state = store.quizState(saved, phase);
  const finished = store.quizState(saved, "after") === "taken" && store.quizState(saved, "before") === "taken";
  return (
    <main className="narrow">
      <Link to={`/c/${saved.code}`} className="back">← {t.back}</Link>
      <header className="dayhead"><h1>{t[phase]}</h1></header>
      {state === "open" ? <QuizForm saved={saved} phase={phase} t={t} />
        : finished ? <Review saved={saved} t={t} />
        : <p className="notice good">✓ {t.beforeSaved}</p>}
    </main>
  );
}

function QuizForm({ saved, phase, t }: Props) {
  const questions = quizFor(saved.pack, saved.me!.id, phase);
  const draftKey = `relay:quiz:${saved.code}:${phase}`; // survives a reload, not a closed tab
  const [draft, setDraft] = useState<Record<string, string>>(() => JSON.parse(sessionStorage.getItem(draftKey) ?? "{}"));
  const [bad, setBad] = useState<string[]>([]);
  const set = (id: string, value: string) => {
    const next = { ...draft, [id]: value };
    sessionStorage.setItem(draftKey, JSON.stringify(next));
    setDraft(next);
    setBad(bad.filter((b) => b !== id));
  };
  const send = (e: FormEvent) => {
    e.preventDefault();
    const answers: Record<string, Answer> = {};
    const invalid: string[] = [];
    for (const q of questions) {
      const text = (draft[q.id] ?? "").trim();
      const value = !text ? null : q.type === "number" ? parseNumber(text) : text;
      if (text && value === null) invalid.push(q.id);
      answers[q.id] = value;
    }
    setBad(invalid);
    if (invalid.length) return document.getElementById(`q-${invalid[0]}`)?.focus();
    const blank = Object.values(answers).filter((a) => a === null).length;
    if (blank && !confirm(`${t.blankAsk} ${blank}`)) return;
    store.submitQuiz(saved.code, phase, answers);
    sessionStorage.removeItem(draftKey);
    if (phase === "before") navigate(`/c/${saved.code}`);
    else scrollTo(0, 0);
  };
  return (
    <form onSubmit={send} noValidate>
      <p>{phase === "before" ? t.beforeIntro : t.afterIntro} {t.noNotes}</p>
      {questions.map((q, i) => (
        <fieldset key={q.id} className="exercise">
          <legend>{i + 1} / {questions.length}</legend>
          <div className="prompt" id={`p-${q.id}`}><Markdown text={q.prompt} /></div>
          {q.type === "choice"
            ? <div className="radios">
                {q.options.map((o) => <label key={o.id}><input type="radio" name={q.id} checked={draft[q.id] === o.id} onChange={() => set(q.id, o.id)} />{o.text}</label>)}
                <label><input type="radio" name={q.id} checked={!draft[q.id]} onChange={() => set(q.id, "")} />{t.dontKnow}</label>
              </div>
            : <div className="number"><div>
                <input id={`q-${q.id}`} aria-labelledby={`p-${q.id}`} aria-invalid={bad.includes(q.id)} value={draft[q.id] ?? ""} inputMode="text" autoComplete="off" maxLength={40}
                  onChange={(e) => set(q.id, e.target.value)} />{q.unit && <span>{q.unit}</span>}</div>
                {bad.includes(q.id) && <p className="verdict no" role="alert">{t.notNumber}</p>}</div>}
        </fieldset>
      ))}
      <button className="primary">{t.send}</button>
    </form>
  );
}

function Review({ saved, t }: Omit<Props, "phase">) {
  const quiz = saved.pack.quiz!;
  const sets = { before: quizFor(saved.pack, saved.me!.id, "before"), after: quizFor(saved.pack, saved.me!.id, "after") };
  const score = (list: QuizItem[]) => list.filter((q) => saved.results[q.id]?.correct).length;
  const text = (q: QuizItem, answer: Answer) => answer === null ? t.dontKnow
    : q.type === "choice" ? q.options.find((o) => o.id === answer)?.text ?? "" : `${answer} ${q.unit}`;
  return <>
    <p className="help">{t.youWent}</p>
    <p className="score">{score(sets.before)} → {score(sets.after)} <small>/ {quiz.length}</small></p>
    {quiz.map((pair, i) => <section key={pair.a.id}>
      <h2>{pair.topic}</h2>
      {(["before", "after"] as const).map((phase) => {
        const q = sets[phase][i]!;
        const { answer, correct } = saved.results[q.id]!;
        return <div key={phase} className={`exercise ${correct ? "solved" : ""}`}>
          <small>{t[phase]}</small>
          <div className="prompt"><Markdown text={q.prompt} /></div>
          <p className={`verdict ${correct ? "yes" : "no"}`}>{correct ? "✓" : "✗"} {t.youSaid}: {text(q, answer)}</p>
          {!correct && <p><strong>{t.answerIs}: {text(q, q.answer)}</strong></p>}
          <Markdown text={q.explain} />
        </div>;
      })}
    </section>)}
  </>;
}
