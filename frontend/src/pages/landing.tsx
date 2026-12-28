/** The start page. It is made of the sample account's real figures, which are built into the site. */

import { type CSSProperties, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router";
import type { Node, Slice } from "../api";
import { SampleBook } from "../book";
import { dollars, rounded, show } from "../format";
import questions from "../questions.json";
import { sample } from "../sample";
import { useSession } from "../session";
import { Bar, extent, useTitle } from "../ui";
import { Raw, SourceLine } from "../working";
import { Panels } from "./overview";
import { SAY } from "./product";

export function LandingPage() {
  useTitle("Unsum");
  return (
    <main id="main" className="landing">
      <Hero />
      <Ranking />
      <Market />
      <Account />
      <HeldBack />
      <Assistants />
      <Start />
    </main>
  );
}

function Actions() {
  const { me, accounts } = useSession();
  return (
    <div className="buttons">
      <Link className="button" to="/sample">
        Open the sample account
      </Link>
      {accounts && (
        <Link className="button quiet" to={me ? "/book" : "/signup"}>
          {me ? "Your portfolio" : "Create a free account"}
        </Link>
      )}
    </div>
  );
}

const { example } = sample;
const sum = example.working.exposure as Node;

function Hero() {
  return (
    <section className="hero">
      <h1>
        {rounded(example.value ?? "0")} of options can move like {rounded(sum.value)} of stock
      </h1>
      <p>Unsum adds up every brokerage account you have, and shows the sum behind each number.</p>
      <Actions />
      <Sum />
    </section>
  );
}

/** The arithmetic behind the headline. Every term is a key, and pressing it shows where the term came from. */
function Sum() {
  const [open, setOpen] = useState(0);
  const terms = sum.children;
  const term = terms[open] as Node;
  return (
    <div className="sum">
      <div className="terms" role="group" aria-label="The sum behind the headline. Press a number to see its source.">
        {terms.map((t, i) => (
          <button
            key={t.key}
            type="button"
            className="term"
            aria-expanded={i === open}
            aria-controls="source"
            onClick={() => setOpen(i)}
          >
            <strong>{show(t.value, t.unit)}</strong>
            <span>{t.label}</span>
          </button>
        ))}
        <p className="made">
          <strong>{dollars(sum.value)}</strong>
          <span>What it moves like</span>
        </p>
      </div>
      <div className="slip" id="source" aria-live="polite" style={{ "--at": open } as CSSProperties}>
        <Source key={term.key} term={term} />
      </div>
      <p className="hint">Six NVIDIA calls in the sample account. Its holdings and prices are invented.</p>
    </div>
  );
}

function Source({ term }: { term: Node }) {
  const [line] = term.lines;
  if (line) return <SourceLine line={line} />;
  if (term.children.length === 0) return <p>Fixed by the option contract. One contract covers 100 shares.</p>;
  return (
    <>
      <p>{term.note}. Black-Scholes works it out from:</p>
      <dl>
        {term.children.map((child) => (
          <div key={child.key}>
            <dt>{child.label}</dt>
            <dd>{show(child.value, child.unit)}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

const SHOWN = 8;
const size = (amount: string | null | undefined) => Math.abs(Number(amount ?? 0));

/** The same companies in the order a broker would put them, and in the order they matter. Rows travel between the two. */
function Ranking() {
  const [carried, setCarried] = useState(true);
  const amount = (n: Slice) => (carried ? n.net : (n.value ?? "0"));
  const rows = [...sample.overview.names].sort((a, b) => size(amount(b)) - size(amount(a))).slice(0, SHOWN);
  const { low, high } = extent(sample.overview.names.flatMap((n) => [n.net, n.value ?? "0"]));

  const list = useRef<HTMLOListElement>(null);
  const places = useRef(new Map<string, number>());
  useLayoutEffect(() => {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const before = places.current;
    places.current = new Map();
    for (const row of list.current?.children ?? []) {
      const { offsetTop, dataset } = row as HTMLElement;
      const name = dataset.name as string;
      places.current.set(name, offsetTop);
      if (before.size === 0) continue;
      const from = before.get(name);
      if (from === undefined) row.animate({ opacity: [0, 1] }, 260);
      else if (from !== offsetTop && !still) {
        row.animate(
          { transform: [`translateY(${from - offsetTop}px)`, "none"] },
          { duration: 420, easing: "cubic-bezier(0.2, 0, 0, 1)" },
        );
      }
    }
  }, [carried]);

  return (
    <section className="ranking">
      <h2>NVIDIA looks like the third largest holding. It is the largest bet.</h2>
      <div className="choices" role="group" aria-label="Order by">
        <button type="button" className="choice" aria-pressed={!carried} onClick={() => setCarried(false)}>
          What brokers show
        </button>
        <button type="button" className="choice" aria-pressed={carried} onClick={() => setCarried(true)}>
          With options counted
        </button>
      </div>
      <ol ref={list}>
        {rows.map((n) => (
          <li key={n.name} data-name={n.name} className={n.name === example.name ? "here" : undefined}>
            <span>{n.title ?? n.name}</span>
            <Bar value={amount(n)} low={low} high={high} label="" />
            <span className={Number(amount(n)) < 0 ? "number down" : "number"}>{rounded(amount(n))}</span>
          </li>
        ))}
      </ol>
      <p>Tesla goes below zero because the account holds puts on it, so it gains when Tesla falls.</p>
    </section>
  );
}

const { curve, moves } = sample;
const LARGEST = 6;
const FALL = curve.findIndex((p) => Number(p.move) === -0.2);
const titles = new Map(sample.overview.names.map((n) => [n.name, n.title ?? n.name]));

/** Drag the market, and every holding is worth something else. The figures were worked out for each step. */
function Market() {
  const [at, setAt] = useState(FALL);
  const point = curve[at] ?? curve[0];
  if (!point) return null;
  const move = Math.round(Number(point.move) * 100);
  const softer = Number(point.result) - Number(point.straight);
  const rows = Object.entries(moves[point.move] ?? {})
    .sort(([, a], [, b]) => size(b) - size(a))
    .slice(0, LARGEST);
  return (
    <section className="market">
      <div>
        <h2>
          {move === 0 ? "If the market stood still" : `If the market ${move < 0 ? "fell" : "rose"} ${Math.abs(move)}%`}
        </h2>
        <p className={Number(point.result) < 0 ? "outcome down" : "outcome"} aria-live="polite">
          {rounded(point.result)}
        </p>
        <MoveCurve at={at} />
        <input
          type="range"
          aria-label="Market move"
          aria-valuetext={`${move}%`}
          min={0}
          max={curve.length - 1}
          value={at}
          onChange={(event) => setAt(Number(event.target.value))}
        />
        <p className="scale" aria-hidden="true">
          <span>{"\u2212"}30%</span>
          <span>0</span>
          <span>+30%</span>
        </p>
        <p className="aside">
          {Math.abs(softer) < 1
            ? "The dashed line carries today's exposure on in a straight line. The gap to the solid one is what the options do."
            : `Today's exposure in a straight line, dashed, would say ${rounded(point.straight)}. The options make it ${rounded(String(Math.abs(softer)))} better.`}
        </p>
        <dl>
          {rows.map(([name, result]) => (
            <div key={name}>
              <dt>{titles.get(name)}</dt>
              <dd className={Number(result) < 0 ? "down" : undefined}>
                {Number(result) > 0 && "+"}
                {rounded(result)}
              </dd>
            </div>
          ))}
        </dl>
        <p className="aside">One AMD option is left out, because the files give no price for AMD shares.</p>
      </div>
    </section>
  );
}

const WIDE = 1000;
const TALL = 260;

function MoveCurve({ at }: { at: number }) {
  const { low, high } = extent(curve.flatMap((p) => [p.result, p.straight]));
  const x = (i: number) => (i / (curve.length - 1)) * WIDE;
  const y = (amount: string | number) => (1 - (Number(amount) - low) / (high - low)) * TALL;
  const path = (key: "result" | "straight") =>
    curve.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
  const result = curve[at]?.result ?? "0";
  // Drawn by its own units and stretched, so it is there before anything has been measured.
  return (
    <div className="move-curve">
      <svg viewBox={`0 0 ${WIDE} ${TALL}`} preserveAspectRatio="none" aria-hidden="true">
        <line x1={0} x2={WIDE} y1={y(0)} y2={y(0)} className="zero" />
        <path d={path("straight")} className="straight" />
        <path d={path("result")} className="solid" />
      </svg>
      <span
        className="drop-line"
        style={{
          left: `${(x(at) / WIDE) * 100}%`,
          top: `${(Math.min(y(0), y(result)) / TALL) * 100}%`,
          height: `${(Math.abs(y(0) - y(result)) / TALL) * 100}%`,
        }}
      />
      <span className="spot" style={{ left: `${(x(at) / WIDE) * 100}%`, top: `${(y(result) / TALL) * 100}%` }} />
    </div>
  );
}

/** The real overview page, on the sample account. The whole picture is one link to it. */
function Account() {
  return (
    <section className="account">
      <h2>Four accounts, added into one</h2>
      <Link to="/sample" aria-label="Open the sample account">
        <div className="screen" inert>
          <SampleBook overview={sample.overview}>
            <Panels />
          </SampleBook>
        </div>
      </Link>
    </section>
  );
}

function HeldBack() {
  const { held } = sample;
  const { quantity = "", price = "", value = "" } = held.fields;
  const real = Number(quantity) * Number(price.replace(/[$,]/g, ""));
  return (
    <section className="held-back">
      <h2>This line in a broker's file is wrong, so it stays out of your totals</h2>
      <figure>
        <figcaption>
          {held.file}, line {held.line}
        </figcaption>
        <Raw text={held.text} />
      </figure>
      <dl className="column">
        <div>
          <dt>
            {quantity} shares at {price}
          </dt>
          <dd>{dollars(real.toFixed(2))}</dd>
        </div>
        <div>
          <dt>What the file says it is worth</dt>
          <dd className="down">{value}</dd>
        </div>
      </dl>
      <p>
        Walmart split 3 for 1 in the sample, and the file mixes the new share count with the old price. You fix the line,
        accept it or drop it.
      </p>
    </section>
  );
}

function Assistants() {
  return (
    <section className="asked">
      <h2>Your AI assistant can ask it too</h2>
      <dl>
        {questions.map(({ ask, tool }, i) => (
          <div key={ask}>
            <dt>{ask}</dt>
            <dd>{SAY[tool]?.(sample.answers[i])}</dd>
          </div>
        ))}
      </dl>
      <p>
        These are the answers its MCP server gives about the sample account. It can read a portfolio and never change one.{" "}
        <Link to="/assistants">Ask it yourself, or connect it</Link>
      </p>
    </section>
  );
}

function Start() {
  return (
    <section className="start">
      <h2>It starts with one CSV file</h2>
      <p>
        Unsum is free. It never asks for a broker password, never trades and never gives advice.{" "}
        <Link to="/features">Everything it does and does not do</Link>
      </p>
      <Actions />
    </section>
  );
}
