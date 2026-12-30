import { useEffect, useState, type FormEvent } from "react";
import { api } from "./api";
import { FlightChart, type Curve } from "./FlightChart";
import { NO_SERVER } from "./online";
import { allSaved, deviceId, isDone } from "./store";
import twice from "./twice.json";
import { Link, navigate, useTitle } from "./ui";

const CODE = "https://github.com/Okay1Humans/relay";
type Practice = { code: string; title: string; language: string; days: number };
const before = (points: number[][]) => points.filter((p) => p[0]! <= 0.2) as [number, number][];

export function Front() {
  useTitle("Relay: real flights, real failures");
  const [guess, setGuess] = useState<"flies" | "lands" | null>(null);
  const points = (key: "flies" | "lands") => (guess ? (twice[key].points as [number, number][]) : before(twice[key].points));
  const curves: Curve[] = [{ points: points("lands"), color: "var(--ink)" }, { points: points("flies"), color: "var(--blue)" }];
  return (
    <main className="front">
      <section className="case">
        <div className="tell">
          <h1>One drone lost its radio twice in ten minutes.</h1>
          <p>Same machine, same morning, same setting: <b>no radio, land.</b> One flight started down within a second. The other kept climbing for 24 seconds without its pilot.</p>
          {!guess ? <>
            <p className="ask">Which one kept climbing?</p>
            <div className="row">
              <button className="swatch blue" onClick={() => setGuess("flies")}>The low one</button>
              <button className="swatch ink" onClick={() => setGuess("lands")}>The high one</button>
            </div>
          </> : <div role="status">
            <p className="ask">{guess === "flies" ? "Yes, the low one." : "No, the low one."}</p>
            <p>Another computer was flying it, so the drone did not count a missing pilot as an emergency. Why the high one came down is harder: <b>its log does not say.</b></p>
          </div>}
        </div>
        <figure>
          <FlightChart curves={curves} from={-6} to={30} top={4} tall unknownFrom={guess ? undefined : 0.2} marks={[{ at: 0, label: "radio lost" }]}
            spans={guess ? [{ start: 0.2, end: twice.flies.back!, label: "low flight has no radio" }] : []} xLabel="seconds after the loss" yLabel="height, m"
            describe={guess ? "Height of two flights. After losing the radio the high flight sinks from 2.9 metres to the ground in about 8 seconds, and the low flight climbs from 1 to 2.9 metres."
              : "Height of two flights up to the moment the radio was lost. One is at 2.9 metres, the other is climbing past 1 metre."} />
          <figcaption>Recorded by the drone on 19 October 2020, flights 06:37 and 06:47.</figcaption>
        </figure>
      </section>

      <ul className="list pages doors">
        <li><Link to="/challenges"><strong>Challenges</strong><span>Real drone flights, a touchscreen study with 20 students, and AP Calculus.</span></Link></li>
        <li><Link to="/alarms"><strong>Eleven alarms</strong><span>What we found in 371 flights, and why most of it was nothing.</span></Link></li>
        <li><Link to="/flights"><strong>Flights</strong><span>Every recording, with the drone's own messages.</span></Link></li>
        <li><Link to={NO_SERVER ? "/classes" : "/organize"}><strong>For classes</strong><span>Run a challenge for your group and see where they get stuck.</span></Link></li>
      </ul>
      <Credits />
    </main>
  );
}

function Credits() {
  return (
      <footer>Flight logs: <a href="https://huggingface.co/datasets/jzx5496/uav-flight-anomaly-dataset" target="_blank" rel="noopener noreferrer">UAV-SEAD</a> by Aykut Kabaoglu, CC BY 4.0. Relay's code and lessons were written with AI assistance. No drone pilot or teacher has reviewed the lessons yet. <a href={CODE} target="_blank" rel="noopener noreferrer">Code and methods</a>{NO_SERVER && <>. <Link to="/rollout">Rollouts</Link></>}</footer>
  );
}

export function Alarms() {
  useTitle("Eleven alarms · Relay");
  return (
    <main className="medium">
      <Link to="/" className="back">← Front page</Link>
      <h1>Eleven alarms, two problems</h1>
      <p className="lead">In 371 real flights, 12 hours in all, the log says <q>manual control lost</q> eleven times.</p>
      <ol className="tally">
        <li className="off"><span aria-hidden="true">{"●".repeat(8)}</span><b>8</b> after the motors had stopped. The likeliest reason is a pilot putting the remote away.</li>
        <li className="ground"><span aria-hidden="true">●</span><b>1</b> on the ground, while the drone's own sensor insisted it was flying.</li>
        <li className="air"><span aria-hidden="true">●●</span><b>2</b> in the air: the same drone, ten minutes apart.</li>
      </ol>
      <p><Link to="/flights" className="button">See the flights</Link></p>
    </main>
  );
}

type Rollout = { flags: Record<string, boolean>; rollout?: Record<string, { percent: number; about: string }>; changes?: { at: string; flag: string; percent: number; note: string }[] };

/** The live site's own feature flags, and which side of them this device is on. */
export function RolloutPage() {
  useTitle("Rollouts · Relay");
  const [data, setData] = useState<Rollout | null>(null);
  useEffect(() => { api<Rollout>("/config", { device: deviceId() }).then(setData, () => {}); }, []);
  return (
    <main className="medium">
      <Link to="/" className="back">← Front page</Link>
      <h1>Rollouts</h1>
      <p className="lead">New features on this site reach some devices first. They can be taken back without a new release.</p>
      {data?.rollout && Object.entries(data.rollout).map(([name, f]) => <section key={name}>
        <h2>{name}</h2><p>{f.about}</p>
        <p><strong>{f.percent}% of devices.</strong> On this device it is {data.flags[name] ? "on" : "off"}.</p></section>)}
      {data?.changes && data.changes.length > 0 && <><h2>Changes</h2>
        <ol className="log">{data.changes.map((c) => <li key={c.at}><span>{c.percent}%</span>{c.flag}{c.note && `: ${c.note}`}, {new Date(c.at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</li>)}</ol></>}
      <p className="help">Your device chooses its side with a random number that never leaves this browser.</p>
    </main>
  );
}

export function Classes() {
  useTitle("For classes · Relay");
  return (
    <main className="medium">
      <Link to="/" className="back">← Front page</Link>
      <h1>For a class or club</h1>
      <p className="lead">Give your group a code, and see which questions stop them.</p>
      <ul className="list pages">
        <li><Link to="/demo"><strong>Look at an example class</strong><span>Forty made-up students and what their organizer sees.</span></Link></li>
        <li><a href={CODE} target="_blank" rel="noopener noreferrer"><strong>Run your own copy</strong><span>Free, on GitHub. It also works in a room without internet.</span></a></li>
      </ul>
      <p className="help">On this website, answers stay in each visitor's browser. Codes and class results need your own copy.</p>
    </main>
  );
}

export function Challenges() {
  useTitle("Challenges · Relay");
  const [code, setCode] = useState("");
  const [practice, setPractice] = useState<Practice[]>([]);
  // Extra, so a failure or an older server simply shows nothing.
  useEffect(() => { api<{ practice?: Practice[] }>("/config", { device: deviceId() }).then((c) => setPractice(c.practice ?? []), () => {}); }, []);
  const mine = allSaved();
  const open = practice.filter((p) => !mine.some((m) => m.code === p.code));
  const go = (e: FormEvent) => {
    e.preventDefault();
    // People paste the whole link as often as the code.
    const clean = (code.match(/\/c\/([A-Za-z0-9]+)/)?.[1] ?? code).replace(/[^A-Za-z0-9]/g, "").toUpperCase();
    if (clean) navigate(`/c/${clean}`);
  };
  return (
    <main className="medium">
      <Link to="/" className="back">← Front page</Link>
      <h1>Challenges</h1>
      {!NO_SERVER && <form onSubmit={go} className="join">
        <label htmlFor="code">Got a code from someone?</label>
        <div><input id="code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="K7MPQ2" autoComplete="off" autoCapitalize="characters" required />
          <button>Open</button></div>
      </form>}
      {mine.length > 0 && <><h2>Started on this device</h2><ul className="list pages">{mine.map((s) => <li key={s.code}>
        <Link to={`/c/${s.code}`}><strong lang={s.pack.language}>{s.title}</strong><span>{s.pack.days.filter((d) => isDone(s, d)).length} of {s.pack.days.length} days done</span></Link></li>)}</ul></>}
      {open.length > 0 && <>{mine.length > 0 && <h2>Not started</h2>}
        <ul className="list pages">{open.map((p) => <li key={p.code}><Link to={`/c/${p.code}`}><strong lang={p.language}>{p.title}</strong><span>{p.days} short {p.days === 1 ? "day" : "days"}{p.language.startsWith("zh") && ", in Chinese"}</span></Link></li>)}</ul></>}
    </main>
  );
}
