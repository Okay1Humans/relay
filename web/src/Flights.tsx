import { useEffect, useState } from "react";
import { api } from "./api";
import { FlightChart } from "./FlightChart";
import { More } from "./Class";
import { deviceId } from "./store";
import { Link, navigate, useTitle } from "./ui";

type Row = { flight: string; firmware: string; length: number; max_height: number | null; lowest_battery: number | null; modes: string[]; losses_air: number; losses_ground: number; losses_off: number; failsafes: string[] };
type List = { overview: { flights: number; hours: number; events: number; air: number; ground: number; off: number; failsafe: number; incomplete: number; rejected: number }; engine: string; found: number; flights: Row[] };
type State = { t: number; mode: string; armed: boolean; failsafe: boolean; radio_lost: boolean | null; landed: boolean | null };
type Trace = Row & { radio_action: number | null; samples: [number, number | null, number | null][]; states: State[]; notes: [number, string][] };

const FILTERS = [["", "All"], ["air", "Radio lost in the air"], ["ground", "on the ground"], ["off", "after the motors stopped"], ["failsafe", "Failsafe"]] as const;
const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const what = (f: Row) => [f.losses_air && "radio lost in the air", f.losses_ground && "radio lost on the ground", f.losses_off && "radio off after the motors stopped",
  ...f.failsafes.map((n) => n.replace(/^Failsafe( enabled)?: /, "failsafe: "))].filter(Boolean).join(", ");

export function FlightsPage({ flight }: { flight?: string }) {
  return flight ? <OneFlight key={flight} id={flight} /> : <FlightList />;
}

function FlightList() {
  useTitle("Flights · Relay");
  const [words, setWords] = useState("");
  const [where, setWhere] = useState("");
  const [list, setList] = useState<List | null>(null);
  const [error, setError] = useState("");
  const [shown, setShown] = useState(12);
  useEffect(() => setShown(12), [words, where]);
  const [surprise, setSurprise] = useState(false);
  useEffect(() => { api<{ flags?: Record<string, boolean> }>("/config", { device: deviceId() }).then((c) => setSurprise(c.flags?.["surprise-flight"] ?? false), () => {}); }, []);
  const open = async () => {
    const { flights } = await api<List>("/flights?where=failsafe");
    if (flights.length) navigate(`/flights/${flights[Math.floor(Math.random() * flights.length)]!.flight}`);
  };
  useEffect(() => {
    let current = true; // an older, slower answer must not replace a newer one
    const timer = setTimeout(() => {
      api<List>(`/flights?${new URLSearchParams({ q: words, where })}`, { device: deviceId() })
        .then((l) => { if (current) { setList(l); setError(""); } }, (e: Error) => { if (current) setError(e.message); });
    }, words ? 200 : 0);
    return () => { current = false; clearTimeout(timer); };
  }, [words, where]);
  if (list?.overview.flights === 0) return <main className="narrow"><h1>No flights yet</h1><p>Whoever runs this server can add them with <code>python -m relay.admin flights ../flights/events.jsonl.gz</code></p></main>;
  const o = list?.overview;
  return (
    <main>
      <h1>{o ? `${o.flights} flights` : "Flights"}</h1>
      {o && <p className="lead">{o.hours.toFixed(1)} hours, {o.events.toLocaleString("en-US")} events. {o.incomplete ? `Events are missing from ${o.incomplete} flights.` : "No event is missing."} {o.rejected > 0 && `${o.rejected} damaged records were set aside.`}</p>}
      {surprise && <p><button type="button" onClick={() => void open()}>Show me a flight that went wrong</button></p>}
      <div className="finder">
        <label>Search modes and messages<input type="search" value={words} maxLength={100} onChange={(e) => setWords(e.target.value)} placeholder="offboard failsafe" /></label>
        <div className="row" role="group" aria-label="Show only">{FILTERS.map(([key, name]) => <button key={key} type="button" aria-pressed={where === key} onClick={() => setWhere(key)}>{name}</button>)}</div>
      </div>
      {error && <p className="verdict no" role="alert">{error}</p>}
      {list && <><p className="help" role="status">{list.found} found{list.engine === "elasticsearch" && ", typing mistakes forgiven"}</p>
        <div className="scroll"><table className="flights"><thead><tr><th>Flight</th><th className="n">Length</th><th className="n">Highest</th><th className="n">Battery at worst</th><th>Modes</th><th>Worth a look</th></tr></thead>
          <tbody>{list.flights.slice(0, shown).map((f) => <tr key={f.flight}><th scope="row"><Link to={`/flights/${f.flight}`}>{f.flight.slice(0, 8)}</Link></th><td className="n">{clock(f.length)}</td>
            <td className="n">{f.max_height === null ? "" : `${f.max_height.toFixed(1)} m`}</td><td className="n">{f.lowest_battery === null ? "" : `${Math.round(f.lowest_battery * 100)}%`}</td>
            <td>{f.modes.join(", ")}</td><td>{what(f)}</td></tr>)}</tbody></table></div>
        <More shown={shown} all={list.flights.length} onMore={() => setShown(shown + 12)} />
        {list.found > list.flights.length && shown >= list.flights.length && <p className="help">Only the first {list.flights.length} are listed. Search to narrow it down.</p>}</>}
    </main>
  );
}

function OneFlight({ id }: { id: string }) {
  useTitle(`Flight ${id.slice(0, 8)} · Relay`);
  const [f, setF] = useState<Trace | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api<Trace>(`/flights/${encodeURIComponent(id)}`).then(setF, (e: Error) => setError(e.message)); }, [id]);
  if (!f) return <main><Link to="/flights" className="back">← All flights</Link><p role="status">{error || "Loading…"}</p></main>;
  const points = f.samples.filter((s) => s[1] !== null).map((s) => [s[0], s[1]] as [number, number]);
  const lost = f.notes.filter((n) => /control lost/i.test(n[1]));
  const log = [...f.states.map((s, i) => {
    const old = f.states[i - 1];
    const news = !old ? [`${s.mode}, motors on`] : [s.mode !== old.mode && `Mode: ${s.mode}`, s.armed !== old.armed && (s.armed ? "Motors on" : "Motors off"),
      s.radio_lost !== old.radio_lost && (s.radio_lost ? "Status: no radio" : "Status: radio is back"), s.failsafe !== old.failsafe && (s.failsafe ? "Status: failsafe" : "Status: failsafe over"),
      s.landed !== old.landed && s.landed !== null && old.landed !== null && (s.landed ? "Landed flag: on the ground" : "Landed flag: flying")].filter(Boolean);
    return [s.t, news.join(". ")] as [number, string];
  }).filter((l) => l[1]), ...f.notes.map((n) => [n[0], `“${n[1]}”`] as [number, string])].sort((a, b) => a[0] - b[0]);
  return (
    <main>
      <Link to="/flights" className="back">← All flights</Link>
      <h1>Flight {id.slice(0, 8)}</h1>
      <p className="lead">{clock(f.length)} long, firmware {f.firmware}{what(f) && `. Worth a look: ${what(f)}`}.</p>
      {points.length > 1 ? <FlightChart tall curves={[{ points, color: "var(--blue)" }]} from={0} to={Math.max(1, f.length)} marks={lost.slice(0, 2).map((n) => ({ at: n[0], label: "radio lost" }))}
        xLabel="seconds since the motors started" yLabel="height, m" describe={`Height during the flight, up to ${f.max_height} metres.`} /> : <p className="help">This drone recorded no height.</p>}
      <h2>What the drone wrote down</h2>
      <p className="help">Its own messages are in quotation marks. Status is only written about once a second, so short events can be missing there.</p>
      <ol className="log">{log.map(([t, line], i) => <li key={i}><span>{t.toFixed(1)} s</span>{line}</li>)}</ol>
    </main>
  );
}
