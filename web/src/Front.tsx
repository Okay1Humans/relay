import { useEffect, useState, type FormEvent } from "react";
import { api } from "./api";
import { FlightChart, type Curve } from "./FlightChart";
import { NO_SERVER } from "./online";
import { allSaved, deviceId } from "./store";
import twice from "./twice.json";
import { Link, navigate, useTitle } from "./ui";

const CODE = "https://github.com/Okay1Humans/relay";
type Practice = { code: string; title: string; language: string; days: number };
const before = (points: number[][]) => points.filter((p) => p[0]! <= 0.2) as [number, number][];

export function Front() {
  useTitle("Relay: real flights, real failures");
  const [guess, setGuess] = useState<"flies" | "lands" | null>(null);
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

      <section className="alarms">
        <h2>We looked for more, and found eleven.</h2>
        <p className="lead">371 real flights, 12 hours. Eleven times the log says <q>manual control lost</q>.</p>
        <ol className="tally">
          <li className="off"><span aria-hidden="true">{"●".repeat(8)}</span><b>8</b> after the motors had stopped. The likeliest reason is a pilot putting the remote away.</li>
          <li className="ground"><span aria-hidden="true">●</span><b>1</b> on the ground, while the drone's own sensor insisted it was flying.</li>
          <li className="air"><span aria-hidden="true">●●</span><b>2</b> in the air. The two you just saw.</li>
        </ol>
        <Link to="/flights" className="button">Look through all 371 flights</Link>
      </section>

      <section className="doors">
        <div>
          {open.length > 0 && <><h2>Try one yourself</h2>
            <ul className="list">{open.map((p) => <li key={p.code}><Link to={`/c/${p.code}`}><strong lang={p.language}>{p.title}</strong><span>{p.days} short {p.days === 1 ? "day" : "days"}</span></Link></li>)}</ul></>}
          {mine.length > 0 && <><h2>Started on this device</h2><ul className="list">{mine.map((s) => <li key={s.code}>
            <Link to={`/c/${s.code}`}><strong lang={s.pack.language}>{s.title}</strong><span>{s.organizer}</span></Link></li>)}</ul></>}
        </div>
        <div>
          {NO_SERVER ? <>
            <h2>For a class or club</h2>
            <p>Run your own copy to give your group a code and see where they get stuck. It also works in a room without internet.</p>
            <p><Link to="/demo">See the organizer's page with a simulated class</Link></p>
            <p><a href={CODE} target="_blank" rel="noopener noreferrer">Get it on GitHub</a></p>
            <p>On this page, answers stay in your browser. Nobody else sees them.</p>
          </> : <>
          <form onSubmit={go} className="join">
            <label htmlFor="code">Got a code from someone?</label>
            <div><input id="code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="K7MPQ2" autoComplete="off" autoCapitalize="characters" required />
              <button>Open</button></div>
          </form>
          <p>Answers are kept on your phone and sent when it finds a connection, so a basement classroom is fine.</p>
          <p><Link to="/organize">Run one for your own class or club</Link></p>
          </>}
        </div>
      </section>
      <footer>Flight logs: <a href="https://huggingface.co/datasets/jzx5496/uav-flight-anomaly-dataset" target="_blank" rel="noopener noreferrer">UAV-SEAD</a> by Aykut Kabaoglu, CC BY 4.0. Relay's code and lessons were written with AI assistance. No drone pilot or teacher has reviewed the lessons yet. <a href={CODE} target="_blank" rel="noopener noreferrer">Code and methods</a></footer>
    </main>
  );
}
