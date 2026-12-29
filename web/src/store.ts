// Everything a participant does is written to this device first, then sent.
//   relay:c:<CODE>        the challenge, its pack, who you are, and your results
//   relay:o:<CODE>:<id>   one unsent answer each, so two open tabs cannot overwrite each other
import { api, ApiError, NetworkError } from "./api";
import { exercisesOf, grade, quizFor, type Answer, type Day, type Exercise, type Pack, type Phase } from "./pack";

export type Result = { answer: Answer; correct: boolean; attempts: number };
export type Saved = {
  code: string; title: string; organizer: string; pack: Pack; closed: boolean;
  me?: { id: string; token: string; nickname: string; joined: boolean };
  results: Record<string, Result>;
  skippedQuiz?: boolean;
  rejected: number;
};
type Pending = { id: string; exercise_id: string; answer: Answer; answered_at: string };
export type SyncState = "saved" | "waiting" | "sending" | "gone";

const key = (code: string) => `relay:c:${code}`;
const outPrefix = (code: string) => `relay:o:${code}:`;
const listeners = new Set<() => void>();
let version = 0;

export function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}
export const snapshot = () => version;
function changed() {
  version++;
  listeners.forEach((l) => l());
}
if (typeof window !== "undefined") window.addEventListener("storage", changed);

function hex(bytes: number): string {
  // crypto.randomUUID is missing on plain http://, which is how a local-network install is served.
  return [...crypto.getRandomValues(new Uint8Array(bytes))].map((b) => b.toString(16).padStart(2, "0")).join("");
}
function uuid(): string {
  const h = hex(16);
  const variant = ((parseInt(h[16]!, 16) & 3) | 8).toString(16);
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-4${h.slice(13, 16)}-${variant}${h.slice(17, 20)}-${h.slice(20)}`;
}

/** A random number that keeps this device in the same group while a new feature is rolled out. The server never stores it. */
export function deviceId(): string {
  const old = localStorage.getItem("relay:device");
  if (old) return old;
  const fresh = hex(16);
  localStorage.setItem("relay:device", fresh);
  return fresh;
}

export function load(code: string): Saved | null {
  const text = localStorage.getItem(key(code));
  return text ? (JSON.parse(text) as Saved) : null;
}
function save(saved: Saved) {
  localStorage.setItem(key(saved.code), JSON.stringify(saved));
  changed();
}
export function allSaved(): Saved[] {
  return Object.keys(localStorage).filter((k) => k.startsWith("relay:c:"))
    .map((k) => JSON.parse(localStorage.getItem(k)!) as Saved).filter((s) => s.me);
}
export function pending(code: string): Pending[] {
  return Object.keys(localStorage).filter((k) => k.startsWith(outPrefix(code)))
    .map((k) => JSON.parse(localStorage.getItem(k)!) as Pending)
    .sort((a, b) => a.answered_at.localeCompare(b.answered_at));
}

/** Fetch the challenge and keep it. Offline, the copy already on this device is enough. */
export async function open(code: string): Promise<Saved> {
  try {
    const c = await api<{ title: string; organizer: string; pack: Pack; closed_at: string | null }>(`/challenges/${encodeURIComponent(code)}`);
    const old = load(code);
    const saved: Saved = {
      code, title: c.title, organizer: c.organizer, pack: c.pack, closed: c.closed_at !== null,
      me: old?.me, results: old?.results ?? {}, skippedQuiz: old?.skippedQuiz, rejected: old?.rejected ?? 0,
    };
    save(saved);
    return saved;
  } catch (error) {
    const old = load(code);
    if (old && error instanceof NetworkError) return old;
    throw error;
  }
}

export function join(code: string, nickname: string) {
  save({ ...load(code)!, me: { id: uuid(), token: hex(32), nickname, joined: false } });
  void flush(code);
}

function queue(code: string, exercise_id: string, answer: Answer, answered_at: string) {
  const item: Pending = { id: uuid(), exercise_id, answer, answered_at };
  localStorage.setItem(outPrefix(code) + item.id, JSON.stringify(item));
}

export const isDone = (saved: Saved, day: Day) => exercisesOf(day).every((e) => saved.results[e.id]?.correct);
export const lessonsStarted = (saved: Saved) => saved.pack.days.some((d) => exercisesOf(d).some((e) => saved.results[e.id]));

/** null: this person cannot take it (now or ever). A late "before" quiz would not measure the starting point. */
export function quizState(saved: Saved, phase: Phase): "open" | "taken" | null {
  if (!saved.me || !saved.pack.quiz) return null;
  const taken = (p: Phase) => quizFor(saved.pack, saved.me!.id, p).every((q) => saved.results[q.id]);
  if (taken(phase)) return "taken";
  if (saved.closed) return null;
  if (phase === "before") return lessonsStarted(saved) || saved.skippedQuiz ? null : "open";
  return taken("before") && saved.pack.days.every((d) => isDone(saved, d)) ? "open" : null;
}

export function skipQuiz(code: string) {
  save({ ...load(code)!, skippedQuiz: true });
}

/** One try, all questions at once. An unanswered question is sent as null, "I don't know yet". */
export function submitQuiz(code: string, phase: Phase, answers: Record<string, Answer>) {
  const saved = load(code)!;
  if (quizState(saved, phase) !== "open") return; // a second tab, or a double click
  const now = new Date().toISOString();
  for (const question of quizFor(saved.pack, saved.me!.id, phase)) {
    const answer = answers[question.id] ?? null;
    queue(code, question.id, answer, now);
    saved.results[question.id] = { answer, correct: grade(question, answer), attempts: 1 };
  }
  save(saved);
  void flush(code);
}

export function submit(code: string, exercise: Exercise, answer: Answer): boolean {
  const correct = grade(exercise, answer);
  queue(code, exercise.id, answer, new Date().toISOString()); // first: the answer must not be lost
  const saved = load(code)!;
  const before = saved.results[exercise.id];
  saved.results[exercise.id] = before?.correct ? before : { answer, correct, attempts: (before?.attempts ?? 0) + 1 };
  save(saved);
  void flush(code);
  return correct;
}

const states = new Map<string, SyncState>();
export const syncState = (code: string): SyncState =>
  states.get(code) ?? (pending(code).length || !load(code)?.me?.joined ? "waiting" : "saved");
function setState(code: string, state: SyncState | null) {
  if (state) states.set(code, state);
  else states.delete(code);
  changed();
}

const running = new Map<string, Promise<void>>();
/** Send what is waiting. Safe to call at any time and any number of times. */
export function flush(code: string): Promise<void> {
  const current = running.get(code);
  if (current) return current;
  const run = send(code).finally(() => running.delete(code));
  running.set(code, run);
  return run;
}

async function send(code: string) {
  try {
    for (;;) {
      const saved = load(code);
      if (!saved?.me || states.get(code) === "gone") return;
      const { me } = saved;
      const batch = pending(code).slice(0, 100);
      if (me.joined && !batch.length) return setState(code, null);
      setState(code, "sending");
      if (!me.joined) {
        await api(`/challenges/${code}/join`, { body: { id: me.id, token: me.token, nickname: me.nickname } });
        const now = load(code);
        if (now?.me) save({ ...now, me: { ...now.me, joined: true } });
        continue;
      }
      const reply = await api<{ results: { id: string; status: string; correct?: boolean }[]; solved: string[] }>(
        "/sync", { key: me.token, body: { submissions: batch } });
      const now = load(code);
      if (!now) return;
      // A reply that settles nothing must not start the next round at once: that would never end.
      if (!reply.results.some((r) => batch.some((b) => b.id === r.id))) return setState(code, "waiting");
      for (const result of reply.results) {
        localStorage.removeItem(outPrefix(code) + result.id);
        if (result.status === "rejected") now.rejected++;
        const item = batch.find((b) => b.id === result.id);
        const local = item && now.results[item.exercise_id];
        // If this device and the server ever disagree, the server's grading stands.
        if (local && result.correct !== undefined && JSON.stringify(local.answer) === JSON.stringify(item.answer)) {
          local.correct = result.correct;
        }
      }
      save(now);
    }
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 404 || error.status === 409)) {
      setState(code, "gone");
    } else setState(code, "waiting");
  }
}

export function flushAll() {
  for (const saved of allSaved()) if (!saved.me!.joined || pending(saved.code).length) void flush(saved.code);
}

/** Delete this person's data from the server, then from the device. */
export async function leave(code: string) {
  const saved = load(code);
  if (saved?.me?.joined) {
    try {
      await api("/me", { method: "DELETE", key: saved.me.token });
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) throw error;
    }
  }
  localStorage.removeItem(key(code));
  for (const item of pending(code)) localStorage.removeItem(outPrefix(code) + item.id);
  setState(code, null);
}
