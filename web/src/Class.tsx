import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import { Copy, download, Problem } from "./Organizer";
import { Link, useTitle } from "./ui";

type Row = { id: string; type: string; prompt: string; tried: number; solved: number; first_try: number; stuck: number; avg_attempts: number | null; wrong: { label: string; people: number }[] };
type Board = {
  challenge: { id: number; code: string; title: string; pack_id: string; pack_version: number; is_test: boolean; closed_at: string | null };
  pack_title: string;
  totals: { joined: number; answered: number; activated: number; returned: number; completed: number };
  days: { id: string; title: string; completed: number; exercises: Row[] }[];
  sync: { batches: number; accepted: number; duplicate: number; rejected: number; late: number };
  learning: null | {
    questions: number; took_before: number; took_after: number; both: number; enough: number;
    before_avg: number | null; after_avg: number | null; change: number | null; change_low: number | null; change_high: number | null;
    improved: number; same: number; worse: number; topics: { topic: string; before: number; after: number }[];
  };
  participants: { id: string; nickname: string; joined_at: string; days_done: number; last_active: string | null }[];
};
type Person = {
  id: string; nickname: string; joined_at: string; last_active: string | null; quiz: null | { questions: number; before: number | null; after: number | null };
  days: { id: string; title: string; exercises: { id: string; prompt: string; attempts: number; solved: boolean; wrong: string[] }[] }[];
};

const plain = (text: string) => text.replace(/^> /gm, "").replace(/[*`#]/g, "").replace(/\s+/g, " ").trim();
const signed = (n: number) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n).toFixed(1)}`;
const when = (time: string | null) => (time ? new Date(time).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "None");
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function Bar({ value, of, label }: { value: number; of: number; label: string }) {
  return <div className="bar" title={`${label}: ${value} of ${of}`}><i style={{ width: `${of ? (value / of) * 100 : 0}%` }} /></div>;
}

/** The public site has no organizers. It shows these pages for a class that does not exist. */
export function Demo({ view, item }: { view?: string; item?: string }) {
  return <ClassPages id="demo" secret="" demo view={view} item={item} />;
}

export function ClassPages({ id, secret, demo, view, item }: { id: string; secret: string; demo?: boolean; view?: string; item?: string }) {
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const source = `/organizer/challenges/${encodeURIComponent(id)}`;
  const refresh = useCallback(() => api<Board>(source, { key: secret }).then((b) => { setBoard(b); setError(null); }, setError), [source, secret]);
  useEffect(() => {
    void refresh();
    if (demo) return;
    const timer = setInterval(() => { if (!document.hidden) void refresh(); }, 15000);
    return () => clearInterval(timer);
  }, [refresh, demo]);
  const home = demo ? "/demo" : `/organize/${id}`;
  if (!board) return <main><Link to={demo ? "/classes" : "/organize"} className="back">← Back</Link><p role="status">{error ? "" : "Loading…"}</p><Problem error={error} /></main>;

  const page = (title: string, content: ReactNode, back: [string, string] = [home, board.challenge.title]) => (
    <main className="medium">
      <Link to={back[0]} className="back">← {back[1]}</Link>
      <Named title={title} />
      {demo && <p className="help">These students are made up.</p>}
      <Problem error={error} />
      {content}
    </main>
  );
  const everyone = [`${home}/people`, "People"] as [string, string];
  const questions = [`${home}/questions`, "Questions"] as [string, string];
  if (view === "people" && item) {
    const known = board.participants.find((p) => p.id === item);
    return page(known?.nickname ?? "Student", <OnePerson key={item} source={`${source}/people/${encodeURIComponent(item)}`} secret={secret} home={home} />, everyone);
  }
  if (view === "people") return page("People", <People board={board} home={home} />);
  if (view === "questions" && item) {
    const day = board.days.findIndex((d) => d.exercises.some((e) => e.id === item));
    const question = board.days[day]?.exercises.find((e) => e.id === item);
    return question ? page(`Day ${day + 1}: ${board.days[day]!.title}`, <Question q={question} />, questions) : page("Question not found", null, questions);
  }
  if (view === "questions") return page("Questions", <Questions board={board} home={home} />);
  if (view === "quiz" && board.learning) return page("Before and after", <Learning data={board.learning} />);
  if (view === "days") return page("Finished each day", <Days board={board} />);
  if (view === "delivery") return page("Delivery", <Delivery board={board} />);
  return <Overview board={board} home={home} demo={demo} secret={secret} source={source} refresh={refresh} error={error} setError={setError} />;
}

function Named({ title }: { title: string }) {
  useTitle(`${title} · Relay`);
  return <h1>{title}</h1>;
}

type OverviewProps = { board: Board; home: string; demo?: boolean; secret: string; source: string; refresh: () => void; error: Error | null; setError: (e: Error) => void };
function Overview({ board, home, demo, secret, source, refresh, error, setError }: OverviewProps) {
  const { challenge: c, totals, learning: l, sync } = board;
  const link = `${location.origin}/c/${c.code}`;
  const setClosed = (closed: boolean) => {
    if (closed && !confirm("End this challenge? Nobody new can join. Answers given before now still arrive.")) return;
    api(source, { method: "PATCH", key: secret, body: { closed } }).then(refresh, setError);
  };
  const csv = () => api<Blob>(`${source}/answers.csv`, { key: secret }).then((b) => download(b, `relay-${c.code}.csv`), setError);
  const waiting = board.days.flatMap((d) => d.exercises).filter((e) => e.stuck > 0).length;
  const stats: [string, number, string][] = [
    ["Joined", totals.joined, demo ? "made-up students" : "opened the link and picked a nickname"],
    ["Got started", totals.activated, "solved at least one exercise"],
    ["Came back", totals.returned, "answered on two or more dates"],
    ["Finished", totals.completed, "solved every exercise"],
  ];
  const pages: [string, string, string][] = [
    ["people", "People", totals.joined ? `${totals.joined} joined. Open a name to see that student's answers.` : "Nobody has joined yet. Share the code above."],
    ["questions", "Questions", waiting ? `Someone is still stuck on ${plural(waiting, "question")}.` : "Which ones take the most tries."],
    ...(l ? [["quiz", "Before and after", l.change === null ? `Appears once ${l.enough} people have finished both quizzes.` : `${l.before_avg!.toFixed(1)} → ${l.after_avg!.toFixed(1)} of ${l.questions} on average.`] as [string, string, string]] : []),
    ["days", "Finished each day", `${board.days[0]?.completed ?? 0} finished day 1, ${board.days.at(-1)?.completed ?? 0} finished day ${board.days.length}.`],
    ["delivery", "Delivery", `${sync.accepted} answers received, ${sync.late} of them late.`],
  ];
  return (
    <main className="medium">
      <Link to={demo ? "/classes" : "/organize"} className="back">← {demo ? "For classes" : "All challenges"}</Link>
      <div className="pagehead">
        <div><Named title={c.title} /><p className="help">{board.pack_title}, v{c.pack_version}{c.is_test && !demo && ". Rehearsal: not counted as real usage"}{c.closed_at && ". Ended"}</p></div>
        {!demo && <div className="row"><button onClick={csv}>Export answers (CSV)</button><button onClick={() => setClosed(!c.closed_at)}>{c.closed_at ? "Reopen" : "End challenge"}</button></div>}
      </div>
      {demo && <p className="notice demo"><strong>These {totals.joined} students are made up.</strong> A program answered for them, and we chose how much they improve. It shows what an organizer sees, not that Relay teaches.</p>}
      <Problem error={error} />
      {!demo && <div className="share"><strong>{c.code}</strong><span>{link}</span><Copy text={link} label="Copy link" /></div>}
      <dl className="stats">{stats.map(([name, value, help]) => <div key={name}><dt>{name}</dt><dd>{value}</dd><p>{help}</p></div>)}</dl>
      <ul className="list pages">{pages.map(([path, name, about]) => <li key={path}><Link to={`${home}/${path}`}><strong>{name}</strong><span>{about}</span></Link></li>)}</ul>
    </main>
  );
}

function People({ board, home }: { board: Board; home: string }) {
  const [words, setWords] = useState("");
  const [shown, setShown] = useState(15);
  if (!board.participants.length) return <p className="help">Nobody has joined yet.</p>;
  const found = board.participants.filter((p) => p.nickname.toLowerCase().includes(words.trim().toLowerCase()));
  return <>
    {board.participants.length > 15 && <div className="finder"><label>Find a name<input type="search" value={words} onChange={(e) => { setWords(e.target.value); setShown(15); }} /></label></div>}
    <div className="scroll"><table><thead><tr><th>Nickname</th><th className="n">Days done</th><th>Last answer</th></tr></thead><tbody>
      {found.slice(0, shown).map((p) => <tr key={p.id}><th scope="row" className="name"><Link to={`${home}/people/${p.id}`}>{p.nickname}</Link></th><td className="n">{p.days_done} of {board.days.length}</td><td className="name">{p.last_active ? new Date(p.last_active).toLocaleDateString([], { dateStyle: "medium" }) : "None"}</td></tr>)}</tbody></table></div>
    <More shown={shown} all={found.length} onMore={() => setShown(shown + 15)} />
  </>;
}

export function More({ shown, all, onMore }: { shown: number; all: number; onMore: () => void }) {
  return <div className="more"><span role="status">{all === 0 ? "None found" : `${Math.min(shown, all)} of ${all}`}</span>{shown < all && <button type="button" onClick={onMore}>Show more</button>}</div>;
}

function OnePerson({ source, secret, home }: { source: string; secret: string; home: string }) {
  const [p, setP] = useState<Person | null>(null);
  const [error, setError] = useState<Error | null>(null);
  useEffect(() => { api<Person>(source, { key: secret }).then(setP, setError); }, [source, secret]);
  if (!p) return error ? <Problem error={error} /> : <p role="status">Loading…</p>;
  const all = p.days.flatMap((d) => d.exercises);
  return <>
    <p className="lead">Solved {all.filter((e) => e.solved).length} of {all.length} questions. Last answer: {when(p.last_active)}.</p>
    {p.quiz && <p>Starting quiz: {p.quiz.before === null ? "not taken" : `${p.quiz.before} of ${p.quiz.questions}`}. Final quiz: {p.quiz.after === null ? "not taken" : `${p.quiz.after} of ${p.quiz.questions}`}.</p>}
    {p.days.map((d, i) => {
      const solved = d.exercises.filter((e) => e.solved).length;
      return <details key={d.id} className="fold"><summary><span>Day {i + 1}. {d.title}</span><small>{solved === d.exercises.length ? "✓ Done" : d.exercises.some((e) => e.attempts) ? `${solved} of ${d.exercises.length} solved` : "Not started"}</small></summary>
        <ul>{d.exercises.map((e) => <li key={e.id}><Link to={`${home}/questions/${e.id}`}>{plain(e.prompt)}</Link>
          <span>{!e.attempts ? "Not tried." : e.solved ? `✓ Solved in ${plural(e.attempts, "try", "tries")}.` : `Not solved after ${plural(e.attempts, "try", "tries")}.`}{e.wrong.length > 0 && ` Wrong: ${e.wrong.join("; ")}.`}</span></li>)}</ul></details>;
    })}
  </>;
}

function Questions({ board, home }: { board: Board; home: string }) {
  const [shown, setShown] = useState(10);
  const tried = board.days.flatMap((d, i) => d.exercises.map((e) => ({ ...e, day: i + 1 }))).filter((e) => e.tried > 0)
    .sort((a, b) => b.stuck - a.stuck || (b.avg_attempts ?? 0) - (a.avg_attempts ?? 0));
  if (!tried.length) return <p className="help">This fills in once someone answers.</p>;
  return <>
    <p className="help">Hardest first. Open a question to see the common wrong answers.</p>
    <div className="scroll"><table><thead><tr><th>Question</th><th className="n">Not solved yet</th><th className="n">Tries each</th></tr></thead>
      <tbody>{tried.slice(0, shown).map((e) => <tr key={e.id}><th scope="row"><small>Day {e.day}</small> <Link to={`${home}/questions/${e.id}`} className="clip">{plain(e.prompt)}</Link></th>
        <td className="n">{e.stuck} of {e.tried}</td><td className="n">{e.avg_attempts?.toFixed(1)}</td></tr>)}</tbody></table></div>
    <More shown={shown} all={tried.length} onMore={() => setShown(shown + 10)} />
  </>;
}

function Question({ q }: { q: Row }) {
  return <>
    <p className="lead">{plain(q.prompt)}</p>
    {q.tried === 0 ? <p className="help">Nobody has tried this one yet.</p> : <>
      <table><tbody>
        <tr><th scope="row">Tried it</th><td className="n">{q.tried}</td></tr>
        <tr><th scope="row">Right the first time</th><td className="n">{q.first_try}</td></tr>
        <tr><th scope="row">Not solved yet</th><td className="n">{q.stuck}</td></tr>
        <tr><th scope="row">Tries per person</th><td className="n">{q.avg_attempts?.toFixed(1)}</td></tr></tbody></table>
      <h2>Common wrong answers</h2>
      {q.wrong.length === 0 ? <p className="help">None.</p> : <table><tbody>{q.wrong.map((w) => <tr key={w.label}><th scope="row">{w.label}</th><td className="n">{plural(w.people, "person", "people")}</td></tr>)}</tbody></table>}
    </>}
  </>;
}

function Learning({ data: l }: { data: NonNullable<Board["learning"]> }) {
  return <>
    <p className="help">{l.took_before} took the starting quiz, {l.took_after} took the final quiz, {l.both} count for both.</p>
    {l.change === null ? <p>The score change appears once {l.enough} people have finished both quizzes.</p> : <>
      <p className="score">{l.before_avg!.toFixed(1)} → {l.after_avg!.toFixed(1)} <small>/ {l.questions} correct on average</small></p>
      <p>Average change {signed(l.change)} questions (95% interval {signed(l.change_low!)} to {signed(l.change_high!)}, {l.both} people).
        {" "}{l.improved} scored higher, {l.same} the same, {l.worse} lower.</p>
      <div className="scroll"><table><thead><tr><th>Topic</th><th className="n">Right before</th><th className="n">Right after</th></tr></thead>
        <tbody>{l.topics.map((r) => <tr key={r.topic}><th scope="row">{r.topic}</th><td className="n">{r.before} of {l.both}</td><td className="n">{r.after} of {l.both}</td></tr>)}</tbody></table></div>
      <p className="help">This covers only people who finished. It shows change, not proof that the challenge caused it: they may also be studying elsewhere.</p>
    </>}
  </>;
}

function Days({ board }: { board: Board }) {
  const of = board.totals.joined;
  return <div className="scroll"><table className="funnel"><tbody>{board.days.map((d, i) => <tr key={d.id}><th scope="row">{i + 1}. {d.title}</th>
    <td><Bar value={d.completed} of={of} label={d.title} /></td><td className="n">{d.completed} of {of}</td></tr>)}</tbody></table></div>;
}

function Delivery({ board: { sync } }: { board: Board }) {
  return <table><tbody>
    <tr><th scope="row">Answers received</th><td className="n">{sync.accepted}</td></tr>
    <tr><th scope="row">Arrived more than 2 minutes late, probably offline</th><td className="n">{sync.late}</td></tr>
    <tr><th scope="row">Repeats ignored</th><td className="n">{sync.duplicate}</td></tr>
    <tr><th scope="row">Refused</th><td className="n">{sync.rejected}</td></tr>
  </tbody></table>;
}
