import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import { call, dataChanged, type Point, type Problem as Issue, type Slice, useAction, useLoad } from "../api";
import { NothingYet, Opens, PageHead, useBook } from "../book";
import { HistoryChart } from "../chart";
import { count, day, dollars, plain, rounded } from "../format";
import { Bar, extent, Money, Problem, useTitle } from "../ui";

export function OverviewPage() {
  const { overview, mine } = useBook();
  useTitle(mine ? "Your portfolio" : "Sample portfolio");
  if (overview.empty) {
    return (
      <>
        <h1>Nothing to add up yet</h1>
        <NothingYet>
          Export your positions or trade history from your broker as a CSV file, and bring it here. One file for each
          account works, and so does one file with several accounts in it.
        </NothingYet>
      </>
    );
  }
  return (
    <>
      <PageHead title="Overview" />
      <Attention />
      <Panels />
    </>
  );
}

/** The panels on their own, so the start page can show them too. */
export function Panels() {
  const { overview } = useBook();
  return (
    <div className="panels">
      <Worth />
      <Exposure />
      <Companies names={overview.names} />
      <Sectors sectors={overview.sectors} />
    </div>
  );
}

function Worth() {
  const { overview, base } = useBook();
  const { data } = useLoad<Point[]>(`${base}/history`);
  const points = data?.filter((p) => p.on <= overview.as_of) ?? [];
  const before = points.filter((p) => p.on < overview.as_of).at(-1);
  const moved = before ? Number(overview.figures.value) - Number(before.value) : 0;
  return (
    <section className="panel worth-panel">
      <h2>Net worth</h2>
      <p className="big">
        <Opens show="value">
          <span className="money">
            {dollars(overview.figures.value).split(".")[0]}
            <span className="cents">.{overview.figures.value.split(".")[1] ?? "00"}</span>
          </span>
        </Opens>
        {before && (
          <span className={moved < 0 ? "since down" : "since"}>
            {moved < 0 ? "" : "+"}
            {rounded(String(moved))} since {day(before.on).replace(/, \d{4}$/, "")}
          </span>
        )}
      </p>
      <p className="legend">
        <span>
          <i className="key worth" /> Net worth
        </span>
        <span>
          <i className="key net" /> Net exposure
        </span>
      </p>
      {points.length > 1 ? (
        <HistoryChart points={points} />
      ) : (
        data && <p className="hint">Import a file from another date and the line between them appears here.</p>
      )}
    </section>
  );
}

/** Long, short and what they make, set out as the sum they are. */
function Exposure() {
  const { overview } = useBook();
  const { figures } = overview;
  const row = (label: string, show: "long" | "short" | "net" | "gross", total = false) => (
    <div className={total ? "total" : undefined}>
      <dt>{label}</dt>
      <dd>
        <Opens show={show}>
          <Money value={figures[show]} />
        </Opens>
      </dd>
    </div>
  );
  const more = Number(figures.net) - Number(figures.value);
  return (
    <section className="panel exposure-panel">
      <h2>Exposure</h2>
      <p className="finding">
        {Math.abs(more) < 1
          ? "Your portfolio moves in step with what it is worth."
          : `Your portfolio moves like ${rounded(figures.net)} of stock, ${rounded(String(Math.abs(more)))} ${more > 0 ? "more" : "less"} than it is worth.`}
      </p>
      <dl className="column">
        {row("Long", "long")}
        {row("Short", "short")}
        {row("Net", "net", true)}
      </dl>
      <dl className="column">
        {row("Gross, long and short together", "gross")}
        <div>
          <dt>Gross for each dollar you have</dt>
          <dd>
            <Opens show="leverage">{plain(figures.leverage)}</Opens>
          </dd>
        </div>
        <div>
          <dt>Cash</dt>
          <dd>
            <Money value={overview.cash} />
          </dd>
        </div>
      </dl>
    </section>
  );
}

function Attention() {
  const { overview, to, mine } = useBook();
  const [all, setAll] = useState(false);
  const { problems, held } = overview;
  if (!held && problems.length === 0) return null;
  const serious = problems.filter((p) => p.excluded);
  const rest = problems.filter((p) => !p.excluded);
  return (
    <section className="attention" aria-label="Needs attention">
      {held > 0 && (
        <p>
          <strong>{count(held, "row")} held back.</strong> {held === 1 ? "It is" : "They are"} not in these totals.{" "}
          <Link to={to("/held")}>{mine ? "Fix or dismiss" : "See why"}</Link>
        </p>
      )}
      {serious.map((p) => (
        <Left key={p.code + p.message} problem={p} />
      ))}
      {rest.length > 0 && !all && (
        <p>
          <button type="button" className="link" onClick={() => setAll(true)}>
            {count(rest.length, "smaller note")}
          </button>
        </p>
      )}
      {all && rest.map((p) => <Left key={p.code + p.message} problem={p} />)}
    </section>
  );
}

/** One problem, with the way to settle it if there is one. */
function Left({ problem }: { problem: Issue }) {
  const { mine, overview } = useBook();
  const [price, setPrice] = useState("");
  const { busy, error, run } = useAction();
  const priced = mine && problem.symbol && ["no_price", "no_share_price", "old_price"].includes(problem.code);
  const save = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await call("PUT", "/book/prices", {
        symbol: problem.symbol,
        price: price.replace(/[$,\s]/g, ""),
        as_of: overview.as_of,
      });
      dataChanged();
    });
  };
  return (
    <div className="issue">
      <p>
        {problem.message}.{" "}
        {mine && problem.code === "no_sector" && <Link to="/settings#sectors">Choose one</Link>}
      </p>
      {priced && (
        <form onSubmit={save} className="inline">
          <input
            aria-label={`Price for ${problem.symbol}`}
            inputMode="decimal"
            placeholder="Price"
            required
            value={price}
            onChange={(event) => setPrice(event.target.value)}
          />
          <button type="submit" className="button quiet" disabled={busy}>
            Set price
          </button>
        </form>
      )}
      <Problem text={error} />
    </div>
  );
}

const FIRST = 8;

/** What the broker shows for each company against what the person carries. */
function Companies({ names }: { names: Slice[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? names : names.slice(0, FIRST);
  const { low, high } = extent(names.flatMap((n) => [n.net, n.value ?? "0"]));
  const place = (value: string) => `${((Number(value) - low) / (high - low || 1)) * 100}%`;
  return (
    <section className="panel companies-panel">
      <div className="title-row">
        <h2>Largest exposures</h2>
        <p className="legend">
          <span>
            <i className="mark-shown" /> Value your broker shows
          </span>
          <span>
            <i className="mark-long" /> Long
          </span>
          <span>
            <i className="mark-short" /> Short
          </span>
        </p>
      </div>
      <table className="ledger companies">
        <thead>
          <tr>
            <th scope="col">Company or fund</th>
            <td className="wide" />
            <th scope="col" className="number">
              Value
            </th>
            <th scope="col" className="number">
              Exposure
            </th>
            <th scope="col" className="number narrow-hide">
              Of net worth
            </th>
          </tr>
        </thead>
        <tbody>
          {shown.map((n) => (
            <tr key={n.name}>
              <th scope="row">
                {n.title ?? n.name}
                {n.title && <small>{n.name}</small>}
              </th>
              <td className="wide">
                <span
                  className="versus"
                  title={`${n.name}: value ${dollars(n.value ?? "0")}, exposure ${dollars(n.net)}`}
                >
                  <span className="bar-zero" style={{ left: place("0") }} />
                  <Bar value={n.net} low={low} high={high} label="" />
                  <span className="tick" style={{ left: place(n.value ?? "0") }} />
                </span>
              </td>
              <td className="number">
                <Money value={n.value ?? null} />
              </td>
              <td className="number">
                <Opens show="net" at={[n.sector ?? "", n.name]}>
                  <Money value={n.net} />
                </Opens>
              </td>
              <td className="number narrow-hide">{n.share_of_worth === null ? "" : `${plain(n.share_of_worth)}%`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {names.length > FIRST && (
        <button type="button" className="link" onClick={() => setAll(!all)}>
          {all ? "Show the largest" : `Show all ${names.length}`}
        </button>
      )}
    </section>
  );
}

function Sectors({ sectors }: { sectors: Slice[] }) {
  const { low, high } = extent(sectors.map((s) => s.net));
  return (
    <section className="panel sectors-panel">
      <h2>Sectors</h2>
      <ul className="sectors">
        {sectors.map((s) => (
          <li key={s.name}>
            <span>{s.name}</span>
            <Opens show="net" at={[s.name]}>
              <Money value={s.net} />
            </Opens>
            <Bar value={s.net} low={low} high={high} label={`${s.name}: net ${dollars(s.net)}`} />
          </li>
        ))}
      </ul>
    </section>
  );
}
