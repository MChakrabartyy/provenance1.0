/** Gain or loss at every market move. The distance from the straight line is what the options do to it. */

import { type PointerEvent, useState } from "react";
import type { CurvePoint } from "./api";
import { short, ticks, useWidth } from "./chart";
import { rounded } from "./format";

const HEIGHT = 230;
const TOP = 12;
const BOTTOM = 26;
const RIGHT = 52;

const percent = (move: string) => `${Number(move) > 0 ? "+" : ""}${Math.round(Number(move) * 1000) / 10}%`.replace("-", "\u2212");

export function Curve({ points, at }: { points: CurvePoint[]; at: string }) {
  const { box, width } = useWidth();
  const [over, setOver] = useState<number | null>(null);
  const moves = points.map((p) => Number(p.move));
  const results = points.map((p) => Number(p.result));
  const straights = points.map((p) => Number(p.straight));
  const lines = ticks(Math.min(...results, ...straights), Math.max(...results, ...straights));
  const low = lines[0] ?? 0;
  const high = lines.at(-1) ?? 1;
  const first = moves[0] ?? -1;
  const last = moves.at(-1) ?? 1;
  const x = (move: number) => 2 + ((move - first) / (last - first || 1)) * (width - 2 - RIGHT);
  const y = (value: number) => TOP + (1 - (value - low) / (high - low || 1)) * (HEIGHT - TOP - BOTTOM);
  const path = (series: number[]) =>
    series.map((v, i) => `${i ? "L" : "M"}${x(moves[i] as number).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const chosen = Math.max(0, moves.indexOf(Number(at)));
  const shown = over ?? chosen;
  const point = points[shown];
  const place = x(moves[shown] ?? 0);

  const follow = (event: PointerEvent) => {
    const from = event.clientX - (box.current?.getBoundingClientRect().left ?? 0);
    let best = 0;
    moves.forEach((move, i) => {
      if (Math.abs(x(move) - from) < Math.abs(x(moves[best] as number) - from)) best = i;
    });
    setOver(best);
  };

  return (
    <div className="history" ref={box} onPointerMove={follow} onPointerDown={follow} onPointerLeave={() => setOver(null)}>
      {width > 0 && point && (
        <svg width={width} height={HEIGHT} role="img" aria-label="Gain or loss at each market move">
          {lines.map((line) => (
            <g key={line}>
              <line className={line === 0 ? "grid zero" : "grid"} x1={2} x2={width - RIGHT} y1={y(line)} y2={y(line)} />
              <text x={width} y={y(line) + 4} textAnchor="end">
                {short(line)}
              </text>
            </g>
          ))}
          {[first, first / 2, 0, last / 2, last].map((move, i) => (
            <text key={move} x={x(move)} y={HEIGHT - 4} textAnchor={i === 0 ? "start" : "middle"}>
              {percent(String(move))}
            </text>
          ))}
          <path className="series straight" d={path(straights)} />
          <path className="series net" d={path(results)} />
          <line className="cross" x1={place} x2={place} y1={TOP} y2={HEIGHT - BOTTOM} />
          <circle className="dot net" cx={place} cy={y(results[shown] as number)} r="4.5" />
        </svg>
      )}
      {over !== null && point && (
        <div className="tip" style={{ left: Math.max(0, Math.min(place + 14, width - 190)) }}>
          <strong>Market {percent(point.move)}</strong>
          <span>
            <i className="key net" /> Your portfolio <b>{rounded(point.result)}</b>
          </span>
          <span>
            <i className="key straight" /> Straight line <b>{rounded(point.straight)}</b>
          </span>
        </div>
      )}
      <div className="unseen">
        <table>
          <caption>Gain or loss at each market move</caption>
          <tbody>
            {points.map((p) => (
              <tr key={p.move}>
                <th scope="row">{percent(p.move)}</th>
                <td>{rounded(p.result)}</td>
                <td>{rounded(p.straight)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
