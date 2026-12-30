import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api, ApiError } from "./api";
import { ClassPages } from "./Class";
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
export function Problem({ error }: { error: Error | null }) {
  if (!error) return null;
  return <div className="verdict no" role="alert"><p>{error.message}</p>
    {error instanceof ApiError && error.details.length > 0 && <ul>{error.details.map((d) => <li key={d}>{d}</li>)}</ul>}</div>;
}

export function OrganizerPage({ challengeId, view, item }: { challengeId?: string; view?: string; item?: string }) {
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
  return challengeId ? <ClassPages key={challengeId} id={challengeId} secret={key} view={view} item={item} /> : <Home secret={key} onSignOut={signOut} />;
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

export function Copy({ text, label }: { text: string; label: string }) {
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
