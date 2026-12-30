import { useId } from "react";

export type Curve = { points: [number, number][]; color: string; width?: number; label?: string };
type Props = {
  curves: Curve[]; from: number; to: number; top?: number;
  marks?: { at: number; label: string }[]; spans?: { start: number; end: number; label: string }[];
  xLabel: string; yLabel: string; describe: string; unknownFrom?: number; tall?: boolean;
};

const nice = (span: number, parts: number) => {
  const raw = span / parts;
  const unit = 10 ** Math.floor(Math.log10(raw));
  return unit * [1, 2, 5, 10].find((m) => m * unit >= raw)!;
};

/** A height curve drawn like a chart recorder would. Used by lessons, the flight list and the front page. */
export function FlightChart({ curves, from, to, top, marks = [], spans = [], xLabel, yLabel, describe, unknownFrom, tall }: Props) {
  const id = useId();
  // Each mark has a line of its own above the curve, so labels never cover each other.
  const [w, left, right, up, down] = [720, 52, 14, marks.length ? 28 + 27 * marks.length : 46, 62];
  const h = (tall ? 270 : 200) + up + down - 40;
  const heights = curves.flatMap((c) => c.points.map((p) => p[1]));
  const low = Math.min(0, Math.floor(Math.min(0, ...heights) * 2) / 2);
  const step = nice((top ?? Math.max(1, ...heights)) - low, 4);
  const high = Math.ceil((top ?? Math.max(1, ...heights)) / step) * step;
  const x = (t: number) => left + ((t - from) / (to - from)) * (w - left - right);
  const y = (m: number) => h - down - ((m - low) / (high - low)) * (h - up - down);
  const tick = nice(to - from, 6);
  const ticks: number[] = [];
  for (let t = Math.ceil(from / tick) * tick; t <= to + 1e-9; t += tick) ticks.push(t);
  const levels: number[] = [];
  for (let m = Math.ceil(low / step) * step; m <= high + 1e-9; m += step) levels.push(m);
  // Labels near the right edge read leftwards.
  const side = (at: number) => (x(at) > w * 0.7 ? "end" : "start");
  return (
    <div className="chartbox"><svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={describe}>
      <defs><pattern id={id} width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="2" height="7" className="hatch" /></pattern></defs>
      {spans.map((s) => <g key={s.label}><rect x={x(s.start)} y={up} width={x(s.end) - x(s.start)} height={h - up - down} className="span" />
        <text x={(x(s.start) + x(s.end)) / 2} y={up + 24} textAnchor="middle" className="spanlabel">{s.label}</text></g>)}
      {unknownFrom !== undefined && <g><rect x={x(unknownFrom)} y={up} width={w - right - x(unknownFrom)} height={h - up - down} fill={`url(#${id})`} />
        <text x={(x(unknownFrom) + w - right) / 2} y={(h + up - down) / 2 + 22} textAnchor="middle" className="unknown">?</text></g>}
      {levels.map((m) => <g key={m}><line x1={left} x2={w - right} y1={y(m)} y2={y(m)} className={m === 0 ? "ground" : "level"} />
        <text x={left - 8} y={y(m) + 5} textAnchor="end">{Number(m.toFixed(2))}</text></g>)}
      {ticks.map((t) => <text key={t} x={x(t)} y={h - down + 24} textAnchor="middle">{Number(t.toFixed(2))}</text>)}
      <text x={w - right} y={h - 4} textAnchor="end">{xLabel}</text>
      <text x={0} y={18}>{yLabel}</text>
      {marks.map((m, i) => <g key={m.label}><line x1={x(m.at)} x2={x(m.at)} y1={34 + 27 * i} y2={h - down} className="mark" />
        <text x={x(m.at) + (side(m.at) === "end" ? -6 : 6)} y={50 + 27 * i} textAnchor={side(m.at)} className="marklabel">{m.label}</text></g>)}
      {curves.map((c, i) => <polyline key={i} points={c.points.map(([t, m]) => `${x(t).toFixed(1)},${y(m).toFixed(1)}`).join(" ")}
        fill="none" stroke={c.color} strokeWidth={c.width ?? 3.5} strokeLinejoin="round" />)}
    </svg></div>
  );
}
