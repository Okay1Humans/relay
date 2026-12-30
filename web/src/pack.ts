import { evaluate } from "./expr";

type Base = { id: string; prompt: string; hint?: string; explain: string };
export type Choice = Base & { type: "choice"; options: { id: string; text: string; feedback?: string }[]; answer: string };
export type NumberExercise = Base & { type: "number"; answer: number; tolerance: number; unit: string };
export type Slider = { name: string; label: string; min: number; max: number; step: number; start: number; unit: string };
export type Output = { name: string; label: string; formula: string; unit: string; decimals: number };
export type Goal = { output: string; min: number; max: number };
export type Explore = Base & { type: "explore"; sliders: Slider[]; outputs: Output[]; goals: Goal[] };
export type Exercise = Choice | NumberExercise | Explore;
export type TraceBlock = {
  type: "trace"; title: string; x_label: string; y_label: string; points: [number, number][]; until?: number; source: string; label?: string; second?: { label: string; points: [number, number][] };
  marks: { at: number; label: string }[]; spans: { start: number; end: number; label: string }[];
};
export type Block = ({ type: "text"; body: string } | TraceBlock | Exercise) & { after?: string };
export type Day = { id: string; title: string; minutes: number; blocks: Block[] };
export type QuizItem = Choice | NumberExercise;
export type QuizPair = { topic: string; a: QuizItem; b: QuizItem };
export type Phase = "before" | "after";
export type Pack = {
  id: string; version: number; title: string; summary: string; language: string; level: string; authors: string[];
  license: string; adapted_from?: string; notes?: string; quiz?: QuizPair[]; days: Day[];
};
/** null is "I don't know yet", which only quizzes accept. */
export type Answer = string | number | Record<string, number> | null;

export const exercisesOf = (day: Day): Exercise[] => day.blocks.filter((b): b is Exercise & { after?: string } => b.type !== "text" && b.type !== "trace");

/** Half of the people get form a first, the others form b. Same split as Pack.quiz_phases on the server. */
export function quizFor(pack: Pack, participantId: string, phase: Phase): QuizItem[] {
  const aFirst = parseInt(participantId.slice(-1), 16) % 2 === 0;
  return (pack.quiz ?? []).map((pair) => ((phase === "before") === aFirst ? pair.a : pair.b));
}

export function outputsOf(exercise: Explore, values: Record<string, number>): Record<string, number> {
  return Object.fromEntries(exercise.outputs.map((o) => [o.name, evaluate(o.formula, values)]));
}

export const goalMet = (goal: Goal, value: number) => value >= goal.min - 1e-9 && value <= goal.max + 1e-9;

/** Instant feedback, which has to work offline. The server grades again and its verdict is the one recorded. */
export function grade(exercise: Exercise, answer: Answer): boolean {
  if (exercise.type === "choice") return answer === exercise.answer;
  if (exercise.type === "number") {
    if (typeof answer !== "number") return false;
    return Math.abs(answer - exercise.answer) <= exercise.tolerance + 1e-9 * Math.max(1, Math.abs(exercise.answer));
  }
  if (typeof answer !== "object" || answer === null) return false;
  const results = outputsOf(exercise, answer);
  return exercise.goals.every((g) => goalMet(g, results[g.output]!));
}

/** Accepts 1234.5, 1,234.5 and the decimal comma in 3,5. */
export function parseNumber(text: string): number | null {
  let t = text.trim().replace(/[−–]/g, "-");
  if (/^[+-]?\d{1,3}(,\d{3})+(\.\d*)?$/.test(t)) t = t.replaceAll(",", "");
  else if (/^[+-]?\d*,\d+$/.test(t)) t = t.replace(",", ".");
  if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(t)) return null;
  const value = Number(t);
  return Math.abs(value) <= 1e300 ? value : null;
}
