import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { ExerciseCard } from "./Exercises";
import { dayLabel, strings, type Strings } from "./i18n";
import { FlightChart } from "./FlightChart";
import { exercisesOf, type Day, type Phase, type TraceBlock } from "./pack";
import { QuizPage } from "./Quiz";
import { NO_SERVER } from "./online";
import * as store from "./store";
import { Link, Markdown, navigate, useTitle } from "./ui";

export function ChallengePage({ code, dayId }: { code: string; dayId?: string }) {
  useSyncExternalStore(store.subscribe, store.snapshot);
  const [error, setError] = useState("");
  const saved = store.load(code);
  useTitle(saved ? `${saved.title} · Relay` : "Relay");
  useEffect(() => {
    setError("");
    store.open(code).then(() => store.flush(code), (e: Error) => setError(e.message));
  }, [code]);

  if (!saved) {
    return <main className="narrow"><p role="status">{error || "Loading…"}</p>{error && <Link to="/">Try another code</Link>}</main>;
  }
  const t = strings(saved.pack.language);
  const day = saved.pack.days.find((d) => d.id === dayId);
  // "_" cannot appear in a day id, so these addresses never clash with a day.
  const phase: Phase | null = dayId === "_before" ? "before" : dayId === "_after" ? "after" : null;
  return (
    <div lang={saved.pack.language}>
      {saved.me && <SyncBar saved={saved} t={t} />}
      {phase && store.quizState(saved, phase) ? <QuizPage key={phase} saved={saved} phase={phase} t={t} />
        : saved.me && day ? <DayView key={day.id} saved={saved} day={day} t={t} /> : <Overview saved={saved} t={t} />}
    </div>
  );
}

function SyncBar({ saved, t }: { saved: store.Saved; t: Strings }) {
  const state = store.syncState(saved.code);
  const waiting = store.pending(saved.code).length;
  return (
    <div className={`syncbar ${state}`} role="status">
      <span>{saved.me!.nickname}</span>
      <span>{t[state]}{state === "waiting" && waiting > 0 && ` (${waiting})`}</span>
      {saved.rejected > 0 && <span>{saved.rejected} {t.rejected}</span>}
    </div>
  );
}

function Overview({ saved, t }: { saved: store.Saved; t: Strings }) {
  const { pack, me } = saved;
  const [nickname, setNickname] = useState("");
  const [error, setError] = useState("");
  const next = pack.days.find((d) => !store.isDone(saved, d));
  const before = store.quizState(saved, "before");
  const after = store.quizState(saved, "after");
  const quizRow = (phase: Phase, state: "open" | "taken" | null) => pack.quiz && (me ? state : true) && (
    <li className={`quiz ${state === "taken" ? "done" : ""}`}>{(() => {
      const row = <><b aria-hidden="true">?</b><span>{t[phase]}</span><small>{state === "taken" ? `✓ ${t.done}` : `${pack.quiz.length} ${t.questions}`}</small></>;
      return me ? <Link to={`/c/${saved.code}/_${phase}`}>{row}</Link> : <div>{row}</div>;
    })()}</li>);
  const join = (e: FormEvent) => {
    e.preventDefault();
    if (nickname.trim()) store.join(saved.code, nickname.trim());
  };
  const leave = async () => {
    if (!confirm(t.leaveAsk)) return;
    try {
      await store.leave(saved.code);
      navigate("/");
    } catch {
      setError(t.leaveFail);
    }
  };
  return (
    <main className="narrow">
      <header className="cover">
        <h1>{saved.title}</h1>
        <p className="lead">{pack.summary}</p>
        <p className="meta">{t.by} {saved.organizer}. {pack.days.length} {t.days}.</p>
      </header>
      {saved.closed && <p className="notice">{t.ended}</p>}
      {!me && !saved.closed && (
        <form className="join" onSubmit={join}>
          {NO_SERVER ? <button type="button" className="primary" onClick={() => store.join(saved.code, "\u200b")}>{t.start}</button> : <>
          <label htmlFor="nickname">{t.nickname}</label>
          <div><input id="nickname" value={nickname} onChange={(e) => setNickname(e.target.value)} maxLength={30} required autoComplete="off" />
            <button className="primary">{t.join}</button></div></>}
          <p>{!NO_SERVER && t.nicknameHelp} {t.joinNote}</p>
        </form>
      )}
      {before === "open" ? <div className="quizstart">
          <p>{t.beforeIntro}</p>
          <div className="row"><Link to={`/c/${saved.code}/_before`} className="button primary">{t.before}</Link>
            <button type="button" className="quiet" onClick={() => store.skipQuiz(saved.code)}>{t.skip}</button></div>
        </div>
        : after === "open" ? <Link to={`/c/${saved.code}/_after`} className="button primary">{t.after}</Link>
        : me && (next
        ? <Link to={`/c/${saved.code}/${next.id}`} className="button primary">{store.lessonsStarted(saved) ? t.resume : t.start}: {next.title}</Link>
        : <p className="notice good">✓ {t.allDone}</p>)}
      <ol className="days">
        {quizRow("before", before)}
        {pack.days.map((day, i) => {
          const list = exercisesOf(day);
          const solved = list.filter((e) => saved.results[e.id]?.correct).length;
          const row = <><b>{i + 1}</b><span>{day.title}</span>
            <small>{solved === list.length ? `✓ ${t.done}` : solved ? `${solved}/${list.length} ${t.solved}` : `${day.minutes} ${t.min}`}</small></>;
          return <li key={day.id} className={solved === list.length ? "done" : ""}>
            {me ? <Link to={`/c/${saved.code}/${day.id}`}>{row}</Link> : <div>{row}</div>}</li>;
        })}
        {quizRow("after", after)}
      </ol>
      <details className="about">
        <summary>{t.about}</summary>
        <p>{t.authors} {pack.authors.join(", ")}. {t.license}: {pack.license}.</p>
        {pack.adapted_from && <p>{t.adapted}: {pack.adapted_from}</p>}
        {pack.notes && <Markdown text={pack.notes} />}
      </details>
      {me && <button type="button" className="quiet" onClick={leave}>{t.leave}</button>}
      {error && <p className="verdict no" role="alert">{error}</p>}
    </main>
  );
}

function Recorded({ trace }: { trace: TraceBlock }) {
  const [first, last] = [trace.points[0]!, trace.points.at(-1)!];
  return (
    <figure className="recorded">
      <h3>{trace.title}</h3>
      <FlightChart curves={[{ points: trace.points, color: "var(--blue)" }, ...(trace.second ? [{ points: trace.second.points, color: "var(--ink)" }] : [])]} from={first[0]} to={trace.until ?? last[0]} unknownFrom={trace.until && last[0]}
        marks={trace.marks} spans={trace.spans} xLabel={trace.x_label} yLabel={trace.y_label}
        describe={`${trace.title}. ${trace.y_label}: ${first[1]} → ${last[1]}. ${trace.marks.map((m) => `${m.at.toFixed(1)} s: ${m.label}`).join(". ")}`} />
      {trace.second && <p className="key2"><span className="swatch blue">{trace.label}</span><span className="swatch">{trace.second.label}</span></p>}
      <figcaption>{trace.source}</figcaption>
    </figure>
  );
}

function DayView({ saved, day, t }: { saved: store.Saved; day: Day; t: Strings }) {
  const days = saved.pack.days;
  const index = days.indexOf(day);
  const next = days[index + 1];
  const left = exercisesOf(day).filter((e) => !saved.results[e.id]?.correct).length;
  return (
    <main className="narrow">
      <Link to={`/c/${saved.code}`} className="back">← {t.back}</Link>
      <header className="dayhead"><b>{dayLabel(saved.pack.language, index + 1)}</b><h1>{day.title}</h1></header>
      {day.blocks.map((block, i) => block.after && !saved.results[block.after]?.correct
        ? (day.blocks.findIndex((b) => b.after === block.after) === i && <p key={i} className="sealed">{t.sealed}</p>)
        : block.type === "trace" ? <Recorded key={i} trace={block} />
        : block.type === "text" ? <div key={i} className="prose"><Markdown text={block.body} /></div>
        : <ExerciseCard key={block.id} exercise={block} result={saved.results[block.id]} t={t}
            disabled={saved.closed || store.syncState(saved.code) === "gone"} onAnswer={(a) => store.submit(saved.code, block, a)} />)}
      <footer className="dayend">
        <p>{left ? `${left} ${t.stillOpen}` : `✓ ${t.dayDone}`}</p>
        {next ? <Link to={`/c/${saved.code}/${next.id}`} className={left ? "button" : "button primary"}>{t.next}: {next.title}</Link>
          : store.quizState(saved, "after") === "open" ? <Link to={`/c/${saved.code}/_after`} className="button primary">{t.next}: {t.after}</Link>
          : <Link to={`/c/${saved.code}`} className="button">{t.back}</Link>}
      </footer>
    </main>
  );
}
