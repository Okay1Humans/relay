import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api, ApiError } from "./api";
import { Link, navigate, useTitle } from "./ui";

const KEY = "relay:organizer";
type PackRow = { pack_id: string; version: number; title: string; summary: string; language: string; level: string; license: string; days: number; mine: boolean };
type ChallengeRow = { id: number; code: string; title: string; is_test: boolean; closed_at: string | null; joined: number };
type Me = { name: string; challenges: ChallengeRow[]; packs: PackRow[] };

export function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function Problem({ error }: { error: Error | null }) {
  if (!error) return null;
  return <div className="verdict no" role="alert"><p>{error.message}</p>
    {error instanceof ApiError && error.details.length > 0 && <ul>{error.details.map((d) => <li key={d}>{d}</li>)}</ul>}</div>;
}

export function OrganizerPage({ challengeId }: { challengeId?: string }) {
  const [key, setKey] = useState(() => localStorage.getItem(KEY));
  const [fresh, setFresh] = useState(false);
  useTitle("Organize · Relay");
  const signIn = (value: string, isNew: boolean) => {
    localStorage.setItem(KEY, value);
    setFresh(isNew);
    setKey(value);
  };
  const signOut = () => {
    if (!confirm("Remove your organizer key from this browser? You need a saved copy to get back in.")) return;
    localStorage.removeItem(KEY);
    setKey(null);
  };
  if (!key) return <SignIn onKey={signIn} />;
  if (fresh) return <SaveKey value={key} onDone={() => setFresh(false)} />;
  return challengeId ? <Dashboard id={challengeId} secret={key} /> : <Home secret={key} onSignOut={signOut} />;
}

function SignIn({ onKey }: { onKey: (key: string, isNew: boolean) => void }) {
  const [name, setName] = useState("");
  const [invite, setInvite] = useState("");
  const [needInvite, setNeedInvite] = useState(false);
  const [existing, setExisting] = useState("");
  const [error, setError] = useState<Error | null>(null);
  useEffect(() => { api<{ invite_required: boolean }>("/config").then((c) => setNeedInvite(c.invite_required), setError); }, []);
  const create = (e: FormEvent) => {
    e.preventDefault();
    api<{ key: string }>("/organizers", { body: { name, invite } }).then((r) => onKey(r.key, true), setError);
  };
  const enter = (e: FormEvent) => {
    e.preventDefault();
    const key = existing.trim();
    api("/organizer", { key }).then(() => onKey(key, false), setError);
  };
  return (
    <main className="narrow">
      <h1>Run a challenge</h1>
      <p className="lead">Pick a pack, share a code, and see where your group gets stuck.</p>
      <form className="stack" onSubmit={create}>
        <h2>New organizer</h2>
        <label>Name participants will see<input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required placeholder="Lakeside Robotics Club" /></label>
        {needInvite && <label>Invite code<input value={invite} onChange={(e) => setInvite(e.target.value)} required autoComplete="off" /></label>}
        <button className="primary">Create organizer key</button>
      </form>
      <form className="stack" onSubmit={enter}>
        <h2>Already have a key?</h2>
        <label>Organizer key<input type="password" value={existing} onChange={(e) => setExisting(e.target.value)} required autoComplete="current-password" /></label>
        <button>Continue</button>
      </form>
      <Problem error={error} />
    </main>
  );
}

function SaveKey({ value, onDone }: { value: string; onDone: () => void }) {
  return (
    <main className="narrow">
      <h1>Save your organizer key</h1>
      <p className="lead">This key is your only way back to your challenges on another device. Relay has no email for you and cannot recover it.</p>
      <code className="key">{value}</code>
      <div className="row"><Copy text={value} label="Copy key" /><button className="primary" onClick={onDone}>I saved it</button></div>
    </main>
  );
}

function Copy({ text, label }: { text: string; label: string }) {
  const [state, setState] = useState("");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setState("Copied");
    } catch {
      setState("Select the text and copy it yourself");
    }
    setTimeout(() => setState(""), 2500);
  };
  return <button type="button" onClick={copy}>{state || label}</button>;
}

function Home({ secret, onSignOut }: { secret: string; onSignOut: () => void }) {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [notice, setNotice] = useState("");
  const [choice, setChoice] = useState("");
  const [title, setTitle] = useState("");
  const [test, setTest] = useState(false);
  const refresh = useCallback(() => api<Me>("/organizer", { key: secret }).then((m) => { setMe(m); return m; }), [secret]);
  useEffect(() => { refresh().catch(setError); }, [refresh]);
  if (!me) return <main className="narrow"><p role="status">{error ? "" : "Loading…"}</p><Problem error={error} />
    {error instanceof ApiError && error.status === 401 && <button onClick={onSignOut}>Use a different key</button>}</main>;

  const selected = me.packs.find((p) => p.pack_id === choice) ?? me.packs[0];
  const launch = (e: FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    api<{ id: number }>("/challenges", { key: secret, body: { pack_id: selected.pack_id, pack_version: selected.version, title: title.trim() || selected.title, is_test: test } })
      .then((c) => navigate(`/organize/${c.id}`), setError);
  };
  const upload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setError(null);
    setNotice("");
    try {
      let content: unknown;
      try {
        content = JSON.parse(await file.text());
      } catch (problem) {
        throw new Error(`${file.name} is not valid JSON. ${(problem as Error).message}`);
      }
      const result = await api<{ pack_id: string; version: number; created: boolean }>("/packs", { key: secret, body: content });
      await refresh();
      setChoice(result.pack_id);
      setNotice(result.created ? `Published ${result.pack_id}, version ${result.version}.` : "That exact version was already published.");
    } catch (problem) {
      setError(problem as Error);
    }
  };
  const save = (p: PackRow) => api<object>(`/packs/${p.pack_id}/${p.version}`, { key: secret })
    .then((c) => download(new Blob([JSON.stringify(c, null, 2)], { type: "application/json" }), `${p.pack_id}-v${p.version}.json`), setError);

  return (
    <main>
      <div className="pagehead"><h1>{me.name}</h1><button className="quiet" onClick={onSignOut}>Remove key from this browser</button></div>
      <div className="columns">
        <section>
          <h2>Start a challenge</h2>
          <form className="stack" onSubmit={launch}>
            <label>Pack<select value={selected?.pack_id ?? ""} onChange={(e) => setChoice(e.target.value)}>
              {me.packs.map((p) => <option key={p.pack_id} value={p.pack_id}>{p.title} ({p.language}, v{p.version})</option>)}</select></label>
            {selected && <p className="help">{selected.summary} {selected.days} {selected.days === 1 ? "day" : "days"}, {selected.level}.</p>}
            <label>Title for your group<input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={80} placeholder={selected?.title} /></label>
            <label className="check"><input type="checkbox" checked={test} onChange={(e) => setTest(e.target.checked)} />This is a rehearsal. Keep it out of the usage numbers.</label>
            <button className="primary">Create join code</button>
          </form>
          <h2>Your challenges</h2>
          {me.challenges.length === 0 ? <p className="help">None yet. A rehearsal is a good first one.</p> :
            <ul className="list">{me.challenges.map((c) => <li key={c.id}><Link to={`/organize/${c.id}`}><strong>{c.title}</strong>
              <span>{c.code}, {c.joined} joined{c.is_test && ", rehearsal"}{c.closed_at && ", ended"}</span></Link></li>)}</ul>}
        </section>
        <section>
          <h2>Packs</h2>
          <p className="help">To adapt one, download it, edit the text file, give it a new id, and upload it.</p>
          <ul className="list">{me.packs.map((p) => <li key={p.pack_id}><div><strong>{p.title}</strong>
            <span>{p.mine ? "Yours" : "Included"}, v{p.version}, {p.license}</span></div><button onClick={() => save(p)} aria-label={`Download ${p.title}`}>Download</button></li>)}</ul>
          <label className="button file">Upload a pack file<input type="file" accept=".json,application/json" onChange={upload} /></label>
          {notice && <p className="verdict yes" role="status">{notice}</p>}
          <Problem error={error} />
        </section>
      </div>
    </main>
  );
}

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
  participants: { nickname: string; joined_at: string; days_done: number; last_active: string | null }[];
};

const plain = (text: string) => text.replace(/^> /gm, "").replace(/[*`#]/g, "").replace(/\s+/g, " ").trim();

function Bar({ value, of, label }: { value: number; of: number; label: string }) {
  return <div className="bar" title={`${label}: ${value} of ${of}`}><i style={{ width: `${of ? (value / of) * 100 : 0}%` }} /></div>;
}

const signed = (n: number) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n).toFixed(1)}`;

function Learning({ data: l }: { data: NonNullable<Board["learning"]> }) {
  return <>
    <h2>Before and after</h2>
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

/** The public site has no organizers. It shows this page for a class that does not exist. */
export function Demo() {
  useTitle("Simulated class · Relay");
  return <Dashboard id="demo" secret="" demo />;
}

function Dashboard({ id, secret, demo }: { id: string; secret: string; demo?: boolean }) {
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const refresh = useCallback(() => api<Board>(`/organizer/challenges/${encodeURIComponent(id)}`, { key: secret })
    .then((b) => { setBoard(b); setError(null); }, setError), [id, secret]);
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => { if (!document.hidden) void refresh(); }, 15000);
    return () => clearInterval(timer);
  }, [refresh]);
  const back = <Link to={demo ? "/" : "/organize"} className="back">← {demo ? "Front page" : "All challenges"}</Link>;
  if (!board) return <main>{back}<p role="status">{error ? "" : "Loading…"}</p><Problem error={error} /></main>;

  const { challenge: c, totals, sync } = board;
  const link = `${location.origin}/c/${c.code}`;
  const all = board.days.flatMap((d, i) => d.exercises.map((e) => ({ ...e, day: i + 1 })));
  const stuck = all.filter((e) => e.tried > 0).sort((a, b) => b.stuck - a.stuck || (b.avg_attempts ?? 0) - (a.avg_attempts ?? 0));
  const setClosed = (closed: boolean) => {
    if (closed && !confirm("End this challenge? Nobody new can join. Answers given before now still arrive.")) return;
    api(`/organizer/challenges/${c.id}`, { method: "PATCH", key: secret, body: { closed } }).then(refresh, setError);
  };
  const csv = () => api<Blob>(`/organizer/challenges/${c.id}/answers.csv`, { key: secret }).then((b) => download(b, `relay-${c.code}.csv`), setError);
  const stats: [string, number, string][] = [
    ["Joined", totals.joined, "opened the link and picked a nickname"],
    ["Got started", totals.activated, "solved at least one exercise"],
    ["Came back", totals.returned, "answered on two or more dates"],
    ["Finished", totals.completed, "solved every exercise"],
  ];
  return (
    <main>
      {back}
      {demo && <p className="notice demo"><strong>These 40 students are made up.</strong> A program answered for them, and we chose how much they improve. This page shows what an organizer sees. It is not evidence that Relay teaches.</p>}
      <div className="pagehead">
        <div><h1>{c.title}</h1><p className="help">{board.pack_title}, v{c.pack_version}{c.is_test && !demo && ". Rehearsal: not counted as real usage"}{c.closed_at && ". Ended"}</p></div>
        {!demo && <div className="row"><button onClick={csv}>Export answers (CSV)</button><button onClick={() => setClosed(!c.closed_at)}>{c.closed_at ? "Reopen" : "End challenge"}</button></div>}
      </div>
      <Problem error={error} />
      {!demo && <div className="share"><strong>{c.code}</strong><span>{link}</span><Copy text={link} label="Copy link" /></div>}
      <dl className="stats">{stats.map(([name, value, help]) => <div key={name}><dt>{name}</dt><dd>{value}</dd><p>{help}</p></div>)}</dl>

      {board.learning && <Learning data={board.learning} />}

      <h2>Finished each day</h2>
      <div className="scroll"><table className="funnel"><tbody>{board.days.map((d, i) => <tr key={d.id}><th scope="row">{i + 1}. {d.title}</th>
        <td><Bar value={d.completed} of={totals.joined} label={d.title} /></td><td className="n">{d.completed} of {totals.joined}</td></tr>)}</tbody></table></div>

      <h2>Where people get stuck</h2>
      {stuck.length === 0 ? <p className="help">This fills in once someone answers.</p> :
        <div className="scroll"><table><thead><tr><th>Exercise</th><th className="n">Tried</th><th className="n">Not solved yet</th><th className="n">Right first time</th><th className="n">Attempts each</th><th>Common wrong answers</th></tr></thead>
          <tbody>{stuck.map((e) => <tr key={e.id}><th scope="row"><small>Day {e.day}</small> <span className="clip" title={plain(e.prompt)}>{plain(e.prompt)}</span></th>
            <td className="n">{e.tried}</td><td className="n">{e.stuck}</td><td className="n">{e.first_try}</td><td className="n">{e.avg_attempts?.toFixed(1)}</td>
            <td>{e.wrong.map((w) => `${w.label} (${w.people})`).join("; ") || "None"}</td></tr>)}</tbody></table></div>}

      <div className="columns">
        <section><h2>People</h2>
          {board.participants.length === 0 ? <p className="help">Nobody has joined yet. Share the code above.</p> :
            <div className="scroll"><table><thead><tr><th>Nickname</th><th className="n">Days done</th><th>Last answer</th></tr></thead><tbody>
              {board.participants.map((p, i) => <tr key={i}><th scope="row">{p.nickname}</th><td className="n">{p.days_done}</td>
                <td>{p.last_active ? new Date(p.last_active).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "None"}</td></tr>)}</tbody></table></div>}
        </section>
        <section><h2>Delivery</h2>
          <table><tbody>
            <tr><th scope="row">Answers received</th><td className="n">{sync.accepted}</td></tr>
            <tr><th scope="row">Arrived more than 2 minutes late, probably offline</th><td className="n">{sync.late}</td></tr>
            <tr><th scope="row">Repeats ignored</th><td className="n">{sync.duplicate}</td></tr>
            <tr><th scope="row">Refused</th><td className="n">{sync.rejected}</td></tr>
          </tbody></table></section>
      </div>
    </main>
  );
}
