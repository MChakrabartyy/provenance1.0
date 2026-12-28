import { type FormEvent, useEffect, useState } from "react";
import { ApiError, call, dataChanged, post, type ScenarioResult, type Sensitivities, type Shock, useAction, useLoad } from "../api";
import { NothingYet, PageHead, useBook, useDated } from "../book";
import { Curve } from "../curve";
import { dollars, plain, toFraction, toPercent } from "../format";
import { Bar, Confirm, extent, Failed, Loading, Money, Problem, useTitle } from "../ui";
import { Working } from "../working";

interface Draft {
  market: string;
  volatility: string;
  moves: { kind: "sectors" | "names"; name: string; percent: string }[];
}

const PRESETS: [string, Draft][] = [
  ["Everything falls 10%", { market: "-10", volatility: "0", moves: [] }],
  ["Down 25%, volatility up 20 points", { market: "-25", volatility: "20", moves: [] }],
  ["Only technology falls 20%", { market: "0", volatility: "0", moves: [{ kind: "sectors", name: "Technology", percent: "-20" }] }],
  ["Everything rises 10%", { market: "10", volatility: "0", moves: [] }],
];

function toShock(draft: Draft): Shock | string {
  const market = toFraction(draft.market);
  const volatility = toFraction(draft.volatility);
  if (market === null || volatility === null) return "Moves are percentages, like -10";
  const shock: Shock = { market, volatility, sectors: {}, names: {} };
  for (const move of draft.moves) {
    const percent = toFraction(move.percent);
    if (percent === null) return `The move for ${move.name} is not a percentage`;
    shock[move.kind][move.name] = percent;
  }
  const all = [market, ...Object.values(shock.sectors), ...Object.values(shock.names)].map(Number);
  if (all.some((n) => n < -1)) return "Nothing can fall by more than 100%";
  if (all.some((n) => n > 5)) return "The largest rise you can try is 500%";
  return shock;
}

function fromShock(shock: Shock): Draft {
  const moves = (["sectors", "names"] as const).flatMap((kind) =>
    Object.entries(shock[kind]).map(([name, move]) => ({ kind, name, percent: toPercent(move) })),
  );
  return { market: toPercent(shock.market), volatility: toPercent(shock.volatility), moves };
}

export function WhatIfPage() {
  const { overview, mine } = useBook();
  useTitle("What if");
  const path = useDated("/scenario");
  const [draft, setDraft] = useState<Draft>((PRESETS[0] as [string, Draft])[1]);
  const [result, setResult] = useState<ScenarioResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const shock = toShock(draft);
  const spec = typeof shock === "string" ? null : JSON.stringify(shock);

  useEffect(() => {
    if (!spec || overview.empty) return;
    let current = true;
    const wait = setTimeout(() => {
      post<ScenarioResult>(path, JSON.parse(spec)).then(
        (found) => {
          if (!current) return;
          setResult(found);
          setError(null);
        },
        (problem: ApiError) => current && setError(problem),
      );
    }, 200);
    return () => {
      current = false;
      clearTimeout(wait);
    };
  }, [spec, path, overview.empty]);

  if (overview.empty) return <NothingYet>Import a file, and you can see what a bad day would cost.</NothingYet>;
  return (
    <>
      <PageHead title="What if" />
      <p className="lead">Options are valued again at the new prices, because they do not rise and fall in a straight line.</p>
      <div className="presets">
        {PRESETS.map(([name, preset]) => (
          <button key={name} type="button" className="button quiet" onClick={() => setDraft(preset)}>
            {name}
          </button>
        ))}
      </div>
      <div className="split">
        <Moves draft={draft} change={setDraft} />
        <div className="panel" aria-live="polite">
          {typeof shock === "string" && <Problem text={shock} />}
          {error && <Failed error={error} />}
          {!result && !error && <Loading what="the result" />}
          {result && <Result result={result} />}
        </div>
      </div>
      {result && !error && (
        <section className="panel">
          <h2>At other market moves</h2>
          <p className="legend">
            <span>
              <i className="key net" /> Your portfolio
            </span>
            <span>
              <i className="key straight" /> If your options moved in a straight line
            </span>
          </p>
          <Curve points={result.curve} at={spec ? JSON.parse(spec).market : "0"} />
        </section>
      )}
      <div className="workings">
        <Small />
        {result && !error && (
          <section className="panel">
            <h2>How that was made</h2>
            <Working node={result.working} />
          </section>
        )}
      </div>
      {mine && <Saved shock={typeof shock === "string" ? null : shock} use={(s) => setDraft(fromShock(s))} />}
    </>
  );
}

const SMALL: [keyof Sensitivities, string, string][] = [
  ["delta", "Every share price rises 1%", "Delta"],
  ["gamma", "Exposure your options gain from that rise", "Gamma"],
  ["vega", "Volatility rises 1 point", "Vega"],
  ["theta", "One day passes", "Theta"],
];

/** The Greeks, in dollars and in words. They do not depend on the moves chosen above. */
function Small() {
  const { data, error } = useLoad<Sensitivities>(useDated("/sensitivities"));
  return (
    <section className="panel">
      <h2>What small moves do</h2>
      <p className="hint">To the portfolio as it stands. Open one to see where it comes from.</p>
      {error && <Failed error={error} />}
      {!data && !error && <Loading what="the sensitivities" />}
      {data &&
        SMALL.map(([key, says, name]) => (
          <details key={key} className="small-move">
            <summary>
              <span>
                <span className="opens">{says}</span> <small>{name}</small>
              </span>
              <Money value={data[key].value} plus />
            </summary>
            <Working node={data[key]} />
          </details>
        ))}
    </section>
  );
}

function Moves({ draft, change }: { draft: Draft; change: (draft: Draft) => void }) {
  const { overview } = useBook();
  const used = new Set(draft.moves.map((m) => `${m.kind}:${m.name}`));
  const free = (kind: string, names: string[]) => names.filter((name) => !used.has(`${kind}:${name}`));
  const setMove = (index: number, percent: string) =>
    change({ ...draft, moves: draft.moves.map((m, i) => (i === index ? { ...m, percent } : m)) });
  return (
    <form className="moves panel" onSubmit={(event) => event.preventDefault()}>
      <Move label="Every share price" value={draft.market} onChange={(market) => change({ ...draft, market })} />
      {draft.moves.map((move, i) => (
        <Move
          key={`${move.kind}:${move.name}`}
          label={move.kind === "sectors" ? `${move.name}, instead` : `${move.name} alone`}
          value={move.percent}
          onChange={(percent) => setMove(i, percent)}
          remove={() => change({ ...draft, moves: draft.moves.filter((_, n) => n !== i) })}
        />
      ))}
      <div className="field">
        <label htmlFor="add-move">Move one thing differently</label>
        <select
          id="add-move"
          value=""
          onChange={(event) => {
            const [kind, name] = event.target.value.split(":") as ["sectors" | "names", string];
            change({ ...draft, moves: [...draft.moves, { kind, name, percent: "-20" }] });
          }}
        >
          <option value="">Choose</option>
          <optgroup label="Sectors">
            {free("sectors", overview.sectors.map((s) => s.name)).map((name) => (
              <option key={name} value={`sectors:${name}`}>
                {name}
              </option>
            ))}
          </optgroup>
          <optgroup label="Companies and funds">
            {free("names", overview.names.map((n) => n.name)).map((name) => (
              <option key={name} value={`names:${name}`}>
                {name}
              </option>
            ))}
          </optgroup>
        </select>
      </div>
      <Move
        label="Volatility"
        unit="points"
        value={draft.volatility}
        onChange={(volatility) => change({ ...draft, volatility })}
      />
    </form>
  );
}

function Move(props: { label: string; value: string; unit?: string; onChange: (value: string) => void; remove?: () => void }) {
  const number = Number(props.value) || 0;
  return (
    <div className="move">
      <label>
        <span>{props.label}</span>
        <span className="with-unit">
          <input
            type="text"
            inputMode="text"
            value={props.value}
            onChange={(event) => props.onChange(event.target.value)}
          />
          {props.unit ?? "%"}
        </span>
      </label>
      <input
        type="range"
        min={-60}
        max={60}
        step={1}
        value={Math.max(-60, Math.min(60, number))}
        aria-label={`${props.label}, slider`}
        onChange={(event) => props.onChange(event.target.value)}
      />
      {props.remove && (
        <button type="button" className="link" onClick={props.remove}>
          Remove
        </button>
      )}
    </div>
  );
}

function Result({ result }: { result: ScenarioResult }) {
  const loss = result.result.startsWith("-");
  const rows = result.names.filter((n) => Number(n.result) !== 0);
  const { low, high } = extent(rows.map((n) => n.result));
  return (
    <>
      <p className={loss ? "outcome down" : "outcome"}>{dollars(result.result)}</p>
      <p>
        {result.share_of_worth !== null && `${plain(result.share_of_worth)}% of your net worth, which `}
        {result.share_of_worth === null && "Your net worth "}
        would be {dollars(result.worth_after)}.
      </p>
      {rows.length > 0 && (
        <table className="ledger tight">
          <caption>Where it comes from</caption>
          <tbody>
            {rows.map((n) => (
              <tr key={n.name + n.sector}>
                <th scope="row">{n.name}</th>
                <td className="wide">
                  <Bar value={n.result} low={low} high={high} label={`${n.name}: ${dollars(n.result)}`} />
                </td>
                <td className="number">
                  <Money value={n.result} plus />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {result.left_out.length > 0 && (
        <p className="hint">Left out, because a price is missing: {result.left_out.join(", ")}.</p>
      )}
    </>
  );
}

function Saved({ shock, use }: { shock: Shock | null; use: (shock: Shock) => void }) {
  const { data } = useLoad<{ id: number; name: string; shock: Shock }[]>("/book/scenarios");
  const [name, setName] = useState("");
  const { busy, error, run } = useAction();
  const save = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await post("/book/scenarios", { name, shock });
      setName("");
      dataChanged();
    });
  };
  return (
    <section>
      <h2>Saved</h2>
      {data?.map((s) => (
        <p key={s.id} className="saved">
          <button type="button" className="link" onClick={() => use(s.shock)}>
            {s.name}
          </button>
          <Confirm
            sure="Delete it?"
            onYes={() =>
              void run(async () => {
                await call("DELETE", `/book/scenarios/${s.id}`);
                dataChanged();
              })
            }
          >
            Delete
          </Confirm>
        </p>
      ))}
      <form className="inline" onSubmit={save}>
        <input
          aria-label="Name for these moves"
          placeholder="Name these moves"
          required
          maxLength={80}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <button type="submit" className="button quiet" disabled={busy || !shock}>
          Save
        </button>
      </form>
      <Problem text={error} />
    </section>
  );
}
