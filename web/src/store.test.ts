import { beforeEach, expect, test, vi } from "vitest";
import vectors from "../../packs/expr-vectors.json";
import { evaluate } from "./expr";
import { place, search } from "./online";
import { grade, parseNumber, quizFor, type Pack } from "./pack";

class MemoryStorage {
  [name: string]: unknown;
  getItem(k: string) { return Object.hasOwn(this, k) ? (this[k] as string) : null; }
  setItem(k: string, v: string) { this[k] = v; }
  removeItem(k: string) { delete this[k]; }
}
const pack = {
  id: "p", version: 1, days: [{ id: "one", title: "One", minutes: 1, blocks: [
    { type: "choice", id: "pick", prompt: "", explain: "", answer: "b", options: [{ id: "a", text: "" }, { id: "b", text: "" }] }] }],
} as unknown as Pack;
const pick = pack.days[0]!.blocks[0] as never;

/** A stand-in server that can drop the request, or do the work and lose the reply. */
function server() {
  const s = { mode: "ok" as "ok" | "down" | "lose-reply" | "login-page", joins: new Set<string>(), answers: new Map<string, unknown>(), calls: 0 };
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    s.calls++;
    if (s.mode === "down") throw new TypeError("offline");
    if (s.mode === "login-page") return new Response("<html>Sign in to Wi-Fi</html>", { headers: { "content-type": "text/html" } });
    const body = init.body ? JSON.parse(init.body as string) : null;
    let reply = json({ title: "T", organizer: "O", pack, closed_at: null });
    if (url.endsWith("/join")) { s.joins.add(body.id); reply = json({ id: body.id }); }
    if (url.endsWith("/sync")) {
      const results = body.submissions.map((i: { id: string; answer: string }) => {
        const status = s.answers.has(i.id) ? "duplicate" : "accepted";
        s.answers.set(i.id, i.answer);
        return { id: i.id, status, correct: i.answer === "b" };
      });
      reply = json({ results, solved: [] });
    }
    if (s.mode === "lose-reply") throw new TypeError("connection reset");
    return reply;
  });
  return s;
}

let store: typeof import("./store");
beforeEach(async () => {
  vi.stubGlobal("localStorage", new MemoryStorage());
  vi.resetModules();
  store = await import("./store");
});

test("formulas agree with the Python version", () => {
  for (const [source, variables, expected] of vectors.ok) {
    expect(evaluate(source as string, variables as never), source as string).toBeCloseTo(expected as number, 9);
  }
  for (const [source, variables] of vectors.error) {
    expect(() => evaluate(source as string, variables as never), source as string).toThrow();
  }
});

test("numbers as people type them", () => {
  expect(["3.5", " 3,5 ", "1,234.5", "1,234", "−2", ".5", "1e3"].map(parseNumber)).toEqual([3.5, 3.5, 1234.5, 1234, -2, 0.5, 1000]);
  expect(["", "abc", "1.2.3", "5 V", "1e999"].map(parseNumber)).toEqual([null, null, null, null, null]);
});

test("number tolerance includes its edge", () => {
  const e = { type: "number", answer: 0.3, tolerance: 0.1 } as never;
  expect([grade(e, 0.4), grade(e, 0.2), grade(e, 0.41)]).toEqual([true, true, false]);
});

test("answers given offline wait, then arrive once", async () => {
  const s = server();
  await store.open("ABC");
  s.mode = "down";
  store.join("ABC", "Sam");
  store.submit("ABC", pick, "a");
  store.submit("ABC", pick, "b");
  await store.flush("ABC");
  expect(store.pending("ABC")).toHaveLength(2);
  expect(store.syncState("ABC")).toBe("waiting");
  expect((await store.open("ABC")).results.pick).toMatchObject({ correct: true, attempts: 2 });
  s.mode = "ok";
  await store.flush("ABC");
  expect(store.pending("ABC")).toHaveLength(0);
  expect(store.syncState("ABC")).toBe("saved");
  expect([s.joins.size, s.answers.size]).toEqual([1, 2]);
});

test("a lost reply is retried without a second copy", async () => {
  const s = server();
  await store.open("ABC");
  s.mode = "lose-reply";
  store.join("ABC", "Sam");
  await store.flush("ABC");
  s.mode = "ok";
  await store.flush("ABC");
  s.mode = "lose-reply";
  store.submit("ABC", pick, "b");
  await store.flush("ABC");
  expect(store.pending("ABC")).toHaveLength(1);
  s.mode = "ok";
  await store.flush("ABC");
  expect([s.joins.size, s.answers.size, store.pending("ABC").length]).toEqual([1, 1, 0]);
});

test("a Wi-Fi sign-in page is not mistaken for success", async () => {
  const s = server();
  await store.open("ABC");
  store.join("ABC", "Sam");
  await store.flush("ABC");
  s.mode = "login-page";
  store.submit("ABC", pick, "b");
  await store.flush("ABC");
  expect(store.pending("ABC")).toHaveLength(1);
});

test("an answer given while sending is sent too", async () => {
  const s = server();
  await store.open("ABC");
  store.join("ABC", "Sam");
  const first = store.flush("ABC");
  store.submit("ABC", pick, "a");
  await first;
  await store.flush("ABC");
  expect(s.answers.size).toBe(1);
  expect(store.pending("ABC")).toHaveLength(0);
});

test("more than one batch is sent in full", async () => {
  const s = server();
  await store.open("ABC");
  s.mode = "down";
  store.join("ABC", "Sam");
  for (let i = 0; i < 230; i++) store.submit("ABC", pick, "a");
  await store.flush("ABC");
  s.mode = "ok";
  await store.flush("ABC");
  expect(s.answers.size).toBe(230);
});

const item = (id: string) => ({ type: "number", id, prompt: "", explain: "", answer: 1, tolerance: 0, unit: "" });
const quizPack = { ...pack, quiz: ["x", "y", "z"].map((n) => ({ topic: n, a: item(`${n}-a`), b: item(`${n}-b`) })) } as unknown as Pack;

test("the two quiz forms swap between people", () => {
  const ids = (person: string, phase: "before" | "after") => quizFor(quizPack, person, phase).map((q) => q.id);
  expect(ids("...4", "before")).toEqual(["x-a", "y-a", "z-a"]);
  expect(ids("...4", "after")).toEqual(["x-b", "y-b", "z-b"]);
  expect(ids("...f", "before")).toEqual(ids("...4", "after"));
});

test("quizzes open in order, take one try, and survive being offline", async () => {
  const s = server();
  await store.open("ABC");
  s.mode = "down";
  localStorage.setItem("relay:c:ABC", JSON.stringify({ ...store.load("ABC")!, pack: quizPack }));
  const state = () => (["before", "after"] as const).map((p) => store.quizState(store.load("ABC")!, p));
  expect(state()).toEqual([null, null]);
  store.join("ABC", "Sam");
  expect(state()).toEqual(["open", null]);
  const first = quizFor(quizPack, store.load("ABC")!.me!.id, "before")[0]!.id;
  store.submitQuiz("ABC", "before", { [first]: 1 });
  store.submitQuiz("ABC", "before", { [first]: 2 });
  expect(store.pending("ABC").map((p) => p.answer)).toEqual([1, null, null]);
  expect(store.load("ABC")!.results[first]!.correct).toBe(true);
  expect(state()).toEqual(["taken", null]);
  store.submit("ABC", pick, "b");
  expect(state()).toEqual(["taken", "open"]);
  store.submitQuiz("ABC", "after", {});
  expect(state()).toEqual(["taken", "taken"]);
  expect(store.pending("ABC")).toHaveLength(7);
});

test("a starting quiz is no longer offered once lessons have begun", async () => {
  server();
  await store.open("ABC");
  localStorage.setItem("relay:c:ABC", JSON.stringify({ ...store.load("ABC")!, pack: quizPack }));
  store.join("ABC", "Sam");
  store.submit("ABC", pick, "b");
  expect(store.quizState(store.load("ABC")!, "before")).toBe(null);
  expect(store.quizState(store.load("ABC")!, "after")).toBe(null);
});

test("a reply that confirms nothing does not cause endless resending", async () => {
  server();
  await store.open("ABC");
  store.join("ABC", "Sam");
  await store.flush("ABC");
  let calls = 0;
  vi.stubGlobal("fetch", async () => {
    if (++calls > 5) throw new Error("still going");
    return new Response(JSON.stringify({ results: [], solved: [] }), { headers: { "content-type": "application/json" } });
  });
  store.submit("ABC", pick, "b");
  await store.flush("ABC");
  expect(calls).toBe(1);
  expect(store.pending("ABC")).toHaveLength(1);
});

test("being rate limited keeps answers and the saved copy", async () => {
  server();
  await store.open("ABC");
  store.join("ABC", "Sam");
  await store.flush("ABC");
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ error: "slow_down", message: "Wait" }), { status: 429 }));
  store.submit("ABC", pick, "b");
  await store.flush("ABC");
  expect(store.syncState("ABC")).toBe("waiting");
  expect(store.pending("ABC")).toHaveLength(1);
  expect((await store.open("ABC")).title).toBe("T");
});

test("the public site searches flights the way the server does", () => {
  const f = (flight: string, description: string, losses_air = 0) => ({ flight, description, losses_air, losses_ground: 0, losses_off: 0, failsafes: [] });
  const all = [f("a", "Offboard. Manual control lost", 1), f("b", "Stabilized"), f("c", "Offboard")];
  const ids = (words: string, where = "") => search(all, words, where).flights.map((x) => x.flight);
  expect([ids(""), ids("OFFBOARD"), ids("lost offboard"), ids("offboard", "air"), ids("%")]).toEqual([["a", "b", "c"], ["a", "c"], ["a"], ["a"], []]);
});

test("devices get the same rollout place as on the server", async () => {
  expect(await Promise.all(["a", "device-1", "林"].map((d) => place("surprise-flight", d)))).toEqual([70.63, 26.81, 60.24]);
});
