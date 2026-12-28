/** Net worth and net exposure over time. The gap between the two lines is what the options add or take away. */

import { type PointerEvent, useLayoutEffect, useRef, useState } from "react";
import type { Point } from "./api";
import { day, rounded } from "./format";

const HEIGHT = 248;
const TOP = 12;
const BOTTOM = 26;
const LEFT = 2;
const MONTH = new Intl.DateTimeFormat("en-US", { month: "short", timeZone: "UTC" });

/** Round steps that cover the range in three to five lines. */
export function ticks(low: number, high: number): number[] {
  const rough = (high - low || 1) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * power).find((n) => n >= rough) ?? rough;
  const first = Math.floor(low / step) * step;
  const made: number[] = [];
  for (let at = first; at < high + step; at += step) made.push(at);
  return made;
}

export function short(n: number): string {
  const size = Math.abs(n);
  const sign = n < 0 ? "\u2212" : "";
  if (size >= 1e6) return `${sign}$${(size / 1e6).toFixed(1).replace(".0", "")}M`;
  return size >= 1e3 ? `${sign}$${Math.round(size / 1e3)}k` : `${sign}$${Math.round(size)}`;
}

/** The width a chart has to fill, kept up to date. */
export function useWidth() {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  // Measured before the first paint, so a chart never leaves a gap where it is about to be.
  useLayoutEffect(() => {
    const element = box.current;
    if (!element) return;
    setWidth(element.clientWidth);
    const watch = new ResizeObserver(() => setWidth(element.clientWidth));
    watch.observe(element);
    return () => watch.disconnect();
  }, []);
  return { box, width };
}

export function HistoryChart({ points }: { points: Point[] }) {
  const { box, width } = useWidth();
  const [over, setOver] = useState<number | null>(null);

  const times = points.map((p) => Date.parse(`${p.on}T00:00:00Z`));
  const values = points.map((p) => Number(p.value));
  const nets = points.map((p) => Number(p.net));
  const lines = ticks(Math.min(...values, ...nets), Math.max(...values, ...nets));
  const low = lines[0] ?? 0;
  const high = lines.at(-1) ?? 1;
  const first = times[0] ?? 0;
  const span = (times.at(-1) ?? 1) - first || 1;
  const right = 48;
  const x = (time: number) => LEFT + ((time - first) / span) * (width - LEFT - right);
  const y = (value: number) => TOP + (1 - (value - low) / (high - low || 1)) * (HEIGHT - TOP - BOTTOM);
  const path = (series: number[]) =>
    series.map((v, i) => `${i ? "L" : "M"}${x(times[i] as number).toFixed(1)},${y(v).toFixed(1)}`).join("");

  // One month name for each month that has room.
  const labels: { at: number; text: string }[] = [];
  for (const time of times) {
    const text = MONTH.format(time);
    const last = labels.at(-1);
    if (!last || (x(time) - last.at > 34 && last.text !== text)) labels.push({ at: x(time), text });
  }

  const point = (event: PointerEvent) => {
    const at = event.clientX - (box.current?.getBoundingClientRect().left ?? 0);
    let best = 0;
    times.forEach((time, i) => {
      if (Math.abs(x(time) - at) < Math.abs(x(times[best] as number) - at)) best = i;
    });
    setOver(best);
  };

  const shown = over === null ? null : points[over];
  const place = over === null ? 0 : x(times[over] as number);
  return (
    <div className="history" ref={box} onPointerMove={point} onPointerDown={point} onPointerLeave={() => setOver(null)}>
      {width > 0 && (
        <svg width={width} height={HEIGHT} role="img" aria-label="Net worth and net exposure over time">
          {lines.map((line) => (
            <g key={line}>
              <line className="grid" x1={LEFT} x2={width - right} y1={y(line)} y2={y(line)} />
              <text x={width} y={y(line) + 4} textAnchor="end">
                {short(line)}
              </text>
            </g>
          ))}
          {labels.map((label) => (
            <text key={label.at} x={label.at} y={HEIGHT - 4} textAnchor={label.at < 12 ? "start" : "middle"}>
              {label.text}
            </text>
          ))}
          <path className="series worth" d={path(values)} />
          <path className="series net" d={path(nets)} />
          {over !== null && <line className="cross" x1={place} x2={place} y1={TOP} y2={HEIGHT - BOTTOM} />}
          {[over ?? points.length - 1].map((i) => (
            <g key={i}>
              <circle className="dot worth" cx={x(times[i] as number)} cy={y(values[i] as number)} r="4.5" />
              <circle className="dot net" cx={x(times[i] as number)} cy={y(nets[i] as number)} r="4.5" />
            </g>
          ))}
        </svg>
      )}
      {shown && (
        <div className="tip" style={{ left: Math.max(0, Math.min(place + 14, width - 190)) }}>
          <strong>{day(shown.on)}</strong>
          <span>
            <i className="key worth" /> Net worth <b>{rounded(shown.value)}</b>
          </span>
          <span>
            <i className="key net" /> Net exposure <b>{rounded(shown.net)}</b>
          </span>
        </div>
      )}
      <div className="unseen">
      <table>
        <caption>Net worth and net exposure over time</caption>
        <tbody>
          {points.map((p) => (
            <tr key={p.on}>
              <th scope="row">{day(p.on)}</th>
              <td>{rounded(p.value)}</td>
              <td>{rounded(p.net)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </div>
  );
}
