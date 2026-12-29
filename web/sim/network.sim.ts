// Simulated students on a bad network. Run it with: python bench/simulate.py (in server/)
//
// Real: src/store.ts, src/api.ts, the server and PostgreSQL. Simulated: the student, the
// browser's storage, and the network between them. Faults come from the scenario number, so
// a failing scenario can be run again (timing between overlapping requests can still vary).
import { AsyncLocalStorage } from "node:async_hooks";
import { writeFileSync } from "node:fs";
import { beforeAll, expect, test, vi } from "vitest";
import { exercisesOf, grade, quizFor, type Answer, type Exercise, type Pack } from "../src/pack";

type Store = typeof import("../src/store");
type Tab = { store: Store; alive: boolean };
type Fault = "drop" | "lose reply" | "deliver twice" | "error before" | "error after" | "sign-in page" | "too many requests";
const FAULTS: Fault[] = ["drop", "lose reply", "deliver twice", "error before", "error after", "sign-in page", "too many requests"];
const URL_ = process.env.SIM_URL!;
const realFetch = globalThis.fetch;
const inTab = new AsyncLocalStorage<Tab>();
const wait = (ms: number) => new Promise<void>((done) => setTimeout(done, ms));

function random(seed: number) { // mulberry32
  let a = seed * 0x9e3779b9;
  const next = () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  return { next, chance: (p: number) => next() < p, int: (n: number) => Math.floor(next() * n), pick: <T>(list: T[]) => list[Math.floor(next() * list.length)]! };
}

class MemoryStorage {
  [name: string]: unknown;
  getItem(k: string) { return Object.hasOwn(this, k) ? (this[k] as string) : null; }
  setItem(k: string, v: string) { this[k] = v; }
  removeItem(k: string) { delete this[k]; }
}

const number = (id: string, answer: number) => ({ type: "number", id, prompt: "?", explain: "!", answer, tolerance: 0.5 });
const PACK = {
  format: 1, id: "simulation", version: 1, title: "Simulation", summary: "Made up.", language: "en", level: "beginner",
  topics: ["test"], authors: ["Simulator"], license: "CC0-1.0",
  quiz: ["x", "y", "z"].map((n, i) => ({ topic: n, a: number(`${n}-a`, i), b: number(`${n}-b`, i + 10) })),
  days: ["one", "two", "three"].map((day, i) => ({ id: day, title: day, minutes: 1, blocks: [
    { type: "choice", id: `${day}-choice`, prompt: "?", explain: "!", answer: "b", options: [{ id: "a", text: "A" }, { id: "b", text: "B" }] },
    number(`${day}-number`, i * 1.5),
    { type: "explore", id: `${day}-explore`, prompt: "?", explain: "!", sliders: [{ name: "v", label: "V", min: 0, max: 4, step: 1, start: 0 }],
      outputs: [{ name: "w", label: "W", formula: "v * 2" }], goals: [{ output: "w", min: 6, max: 8 }] },
  ] })),
} as unknown as Pack;

let organizer = "";
async function call<T>(path: string, body?: unknown): Promise<T> {
  const response = await realFetch(`${URL_}/api${path}`, { method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", ...(organizer && { Authorization: `Bearer ${organizer}` }) },
    body: body === undefined ? undefined : JSON.stringify(body) });
  if (!response.ok) throw new Error(`${path}: ${response.status} ${await response.text()}`);
  return (response.headers.get("content-type")!.includes("csv") ? response.text() : response.json()) as T;
}
beforeAll(async () => {
  organizer = (await call<{ key: string }>("/organizers", { name: "Simulator" })).key;
  await call("/packs", PACK);
});

const totals = { scenarios: 0, answers: 0, requests: 0, reloads: 0, two_tabs: 0, faults: Object.fromEntries(FAULTS.map((f) => [f, 0])) as Record<Fault, number>, lost: 0, duplicated: 0 };
type Sabotage = "server lies" | "ids change";

/** One student's whole challenge. Returns what they answered and what the server ended up with. */
async function scenario(seed: number, sabotage?: Sabotage) {
  const r = random(seed);
  const challenge = await call<{ id: number; code: string }>("/challenges", { pack_id: PACK.id, pack_version: 1, title: `Scenario ${seed}`, is_test: true });
  const code = challenge.code;
  let weather: "good" | "bad" | "offline" = "good";
  const onTheWay = new Set<Promise<unknown>>();

  vi.stubGlobal("localStorage", new MemoryStorage());
  vi.stubGlobal("crypto", { getRandomValues: (list: Uint8Array) => list.map(() => r.int(256)) });
  vi.stubGlobal("fetch", async (path: string, init: RequestInit) => {
    const tab = inTab.getStore()!;
    const never = new Promise<Response>(() => {});
    totals.requests++;
    const fault = weather === "offline" ? "drop" : weather === "bad" && r.chance(0.6) ? r.pick(FAULTS) : null;
    const [there, back] = [r.next() * 3, r.next() * 3];
    if (fault) totals.faults[fault]++;
    const deliver = () => {
      const { signal: _, ...rest } = init; // closing a page does not take back what was sent
      if (sabotage === "ids change" && path.endsWith("/sync")) {
        const body = JSON.parse(rest.body as string);
        const ids = body.submissions.map((item: { id: string }) => item.id);
        for (const item of body.submissions) item.id = [8, 4, 4, 4, 12].map((n) => Array.from({ length: n }, () => r.int(16).toString(16)).join("")).join("-");
        rest.body = JSON.stringify(body);
        const renamed = realFetch(URL_ + path, rest).then(async (reply) => {
          const data = await reply.json();
          data.results.forEach((result: { id: string }, i: number) => { result.id = ids[i]; });
          return Response.json(data);
        });
        onTheWay.add(renamed);
        void renamed.finally(() => onTheWay.delete(renamed)).catch(() => {});
        return renamed;
      }
      const sent = realFetch(URL_ + path, rest);
      onTheWay.add(sent);
      void sent.finally(() => onTheWay.delete(sent)).catch(() => {});
      return sent;
    };
    const respond = async (): Promise<Response> => {
      await wait(there);
      if (sabotage === "server lies" && path.endsWith("/sync") && r.chance(0.3)) {
        const { submissions } = JSON.parse(init.body as string) as { submissions: { id: string }[] };
        return Response.json({ results: submissions.map((s) => ({ id: s.id, status: "accepted" })) });
      }
      if (fault === "drop") throw new TypeError("offline");
      if (fault === "error before") return new Response("Bad gateway", { status: 502 });
      if (fault === "too many requests") return Response.json({ error: "slow_down", message: "Wait" }, { status: 429 });
      if (fault === "sign-in page") return new Response("<html>Sign in to Wi-Fi</html>", { headers: { "content-type": "text/html" } });
      const [reply] = await Promise.all(fault === "deliver twice" ? [deliver(), deliver()] : [deliver()]);
      await wait(back);
      if (fault === "lose reply") throw new TypeError("connection reset");
      if (fault === "error after") return new Response("Gateway timeout", { status: 504 });
      return reply!;
    };
    try {
      const reply = await respond();
      return tab.alive ? reply : never;
    } catch (error) {
      if (!tab.alive) return never;
      throw error;
    }
  });

  const openTab = async (): Promise<Tab> => {
    vi.resetModules();
    return { store: await import("../src/store"), alive: true };
  };
  const using = <T>(tab: Tab, action: (s: Store) => T) => inTab.run(tab, () => action(tab.store));
  const tabs = [await openTab()];
  await using(tabs[0]!, (s) => s.open(code));
  weather = r.pick(["good", "bad", "offline"]);
  using(tabs[0]!, (s) => s.join(code, `Student ${seed}`));
  if (r.chance(0.4)) {
    tabs.push(await openTab());
    totals.two_tabs++;
  }

  const answered: { exercise: string; answer: Answer; correct: boolean }[] = [];
  const guess = (e: Exercise): Answer => e.type === "choice" ? r.pick(["a", "b"]) : e.type === "number" ? e.answer + r.pick([0, 0.25, 3]) : { v: r.int(5) };
  const quiz = (phase: "before" | "after") => using(r.pick(tabs), (s) => {
    const me = s.load(code)!.me!.id;
    if (s.quizState(s.load(code)!, phase) !== "open") return;
    const picked = Object.fromEntries(quizFor(PACK, me, phase).map((q) => [q.id, r.chance(0.2) ? null : guess(q)]));
    s.submitQuiz(code, phase, picked);
    for (const q of quizFor(PACK, me, phase)) answered.push({ exercise: q.id, answer: picked[q.id]!, correct: grade(q, picked[q.id]!) });
  });
  if (r.chance(0.7)) quiz("before");

  const lessons = PACK.days.flatMap(exercisesOf);
  for (let step = 0, steps = 15 + r.int(30); step < steps; step++) {
    const tab = r.pick(tabs);
    const roll = r.next();
    if (roll < 0.6) {
      const e = r.pick(lessons);
      const answer = guess(e);
      answered.push({ exercise: e.id, answer, correct: using(tab, (s) => s.submit(code, e, answer)) });
    } else if (roll < 0.75) weather = r.pick(["good", "bad", "bad", "offline"]);
    else if (roll < 0.85) void using(tab, (s) => s.flush(code));
    else if (roll < 0.92) { // the page is closed at any moment, even while sending, and opened again
      tab.alive = false;
      tabs[tabs.indexOf(tab)] = await openTab();
      totals.reloads++;
    } else await wait(r.next() * 8);
  }
  quiz("after");

  weather = "good"; // the internet comes back
  for (let i = 0; i < 100; i++) {
    await Promise.all(tabs.map((tab) => using(tab, (s) => s.flush(code))));
    if (!tabs[0]!.store.pending(code).length && tabs[0]!.store.load(code)!.me!.joined) break;
  }
  await Promise.allSettled([...onTheWay]);

  const saved = tabs[0]!.store.load(code)!;
  const csv = await call<string>(`/organizer/challenges/${challenge.id}/answers.csv`);
  const board = await call<{ days: { id: string; completed: number }[]; totals: { joined: number } }>(`/organizer/challenges/${challenge.id}`);
  const received = csv.replace("\ufeff", "").trim().split(/\r?\n/).slice(1).map((line) => {
    const cells = [...line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^,]*))/g)].map((m) => m[1]?.replaceAll('""', '"') ?? m[2]!);
    return [cells[2], JSON.stringify(JSON.parse(cells[4]!)), cells[5]].join(" ");
  });
  const sent = answered.map((a) => [a.exercise, JSON.stringify(a.answer), a.correct ? "True" : "False"].join(" "));
  const right = new Set(answered.filter((a) => a.correct).map((a) => a.exercise));
  tabs.forEach((tab) => { tab.alive = false; });
  return {
    sent, received, waiting: tabs[0]!.store.pending(code).length, refused: saved.rejected, joined: board.totals.joined,
    days: board.days.filter((d) => d.completed).map((d) => d.id),
    expectedDays: PACK.days.filter((d) => exercisesOf(d).every((e) => right.has(e.id))).map((d) => d.id),
  };
}

/** How many entries of `a` are missing from `b`, counting repeats. */
function missing(a: string[], b: string[]) {
  const left = [...b];
  return a.filter((x) => { const i = left.indexOf(x); if (i >= 0) left.splice(i, 1); return i < 0; }).length;
}

test("the checks notice a lost answer and a doubled one", async () => {
  let [lost, doubled] = [0, 0];
  for (let seed = 1_000_001; seed <= 1_000_024; seed += 2) {
    const lies = await scenario(seed, "server lies");
    const ids = await scenario(seed + 1, "ids change");
    lost += missing(lies.sent, lies.received);
    doubled += missing(ids.received, ids.sent);
  }
  expect(lost).toBeGreaterThan(0);
  expect(doubled).toBeGreaterThan(0);
});

test("every answer arrives exactly once", async () => {
  Object.assign(totals, { answers: 0, requests: 0, reloads: 0, two_tabs: 0 }); // drop the sabotaged runs
  for (const f of FAULTS) totals.faults[f] = 0;
  const first = Number(process.env.SIM_FIRST), count = Number(process.env.SIM_COUNT);
  for (let seed = first; seed < first + count; seed++) {
    const end = await scenario(seed);
    totals.scenarios++;
    totals.answers += end.sent.length;
    totals.lost += missing(end.sent, end.received);
    totals.duplicated += missing(end.received, end.sent);
    const where = `scenario ${seed}: python bench/simulate.py --first ${seed} --scenarios 1`;
    expect([...end.received].sort(), where).toEqual([...end.sent].sort());
    expect([...end.days].sort(), where).toEqual([...end.expectedDays].sort());
    expect({ waiting: end.waiting, refused: end.refused, joined: end.joined }, where).toEqual({ waiting: 0, refused: 0, joined: 1 });
  }
  console.log(JSON.stringify(totals, null, 2));
  if (process.env.SIM_OUT) writeFileSync(process.env.SIM_OUT, JSON.stringify({ when: new Date().toISOString(), first_scenario: first, ...totals }, null, 2) + "\n");
});
