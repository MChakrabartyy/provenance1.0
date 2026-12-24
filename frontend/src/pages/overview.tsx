import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import { call, dataChanged, type Problem as Issue, type Slice, useAction } from "../api";
import { NothingYet, Opens, useBook } from "../book";
import { count, day, dollars, plain } from "../format";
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
  const { figures } = overview;
  return (
    <>
      <h1 className="statement">
        {dollars(figures.value)} that moves like <Opens show="net">{dollars(figures.net)}</Opens>
      </h1>
      <Attention />
      <Figures />
      <Companies names={overview.names} />
      <Sectors sectors={overview.sectors} />
    </>
  );
}

/** Long, short and what they make, set out as the sum they are. */
function Figures() {
  const { overview } = useBook();
  const { figures } = overview;
  return (
    <section className="figures" aria-label="Totals">
      <dl className="column">
        <div>
          <dt>Long exposure</dt>
          <dd>
            <Opens show="long">
              <Money value={figures.long} />
            </Opens>
          </dd>
        </div>
        <div>
          <dt>Short exposure</dt>
          <dd>
            <Opens show="short">
              <Money value={figures.short} />
            </Opens>
          </dd>
        </div>
        <div className="total">
          <dt>Net exposure</dt>
          <dd>
            <Opens show="net">
              <Money value={figures.net} />
            </Opens>
          </dd>
        </div>
      </dl>
      <dl className="column">
        <div>
          <dt>Net worth, with {dollars(overview.cash)} in cash</dt>
          <dd>
            <Opens show="value">
              <Money value={figures.value} />
            </Opens>
          </dd>
        </div>
        <div>
          <dt>Gross exposure, long and short together</dt>
          <dd>
            <Opens show="gross">
              <Money value={figures.gross} />
            </Opens>
          </dd>
        </div>
        <div className="total">
          <dt>Gross exposure for each dollar you have</dt>
          <dd>
            <Opens show="leverage">{plain(figures.leverage)}</Opens>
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
  const { mine } = useBook();
  const [price, setPrice] = useState("");
  const { busy, error, run } = useAction();
  const priced = mine && problem.symbol && ["no_price", "no_share_price", "old_price"].includes(problem.code);
  const save = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await call("PUT", "/book/prices", { symbol: problem.symbol, price: price.replace(/[$,\s]/g, "") });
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
    <section>
      <h2>Companies and funds</h2>
      <p className="legend">
        <span>
          <i className="mark-shown" /> What your broker shows
        </span>
        <span>
          <i className="mark-long" /> What you carry
        </span>
        <span>
          <i className="mark-short" /> What you carry, short
        </span>
      </p>
      <table className="ledger companies">
        <thead>
          <tr>
            <th scope="col">Name</th>
            <td className="wide" />
            <th scope="col" className="number">
              Broker shows
            </th>
            <th scope="col" className="number">
              You carry
            </th>
            <th scope="col" className="number narrow-hide">
              Of net worth
            </th>
          </tr>
        </thead>
        <tbody>
          {shown.map((n) => (
            <tr key={n.name}>
              <th scope="row">{n.name}</th>
              <td className="wide">
                <span
                  className="versus"
                  title={`${n.name}: broker shows ${dollars(n.value ?? "0")}, you carry ${dollars(n.net)}`}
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
                <CompanyNet slice={n} />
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

function CompanyNet({ slice }: { slice: Slice }) {
  return (
    <Opens show="net" at={[slice.sector ?? "", slice.name]}>
      <Money value={slice.net} />
    </Opens>
  );
}

function Sectors({ sectors }: { sectors: Slice[] }) {
  const { overview } = useBook();
  const { low, high } = extent(sectors.map((s) => s.net));
  return (
    <section>
      <h2>Sectors</h2>
      <table className="ledger">
        <thead>
          <tr>
            <th scope="col">Sector</th>
            <td className="wide" />
            <th scope="col" className="number narrow-hide">
              Long
            </th>
            <th scope="col" className="number narrow-hide">
              Short
            </th>
            <th scope="col" className="number">
              Net
            </th>
          </tr>
        </thead>
        <tbody>
          {sectors.map((s) => (
            <tr key={s.name}>
              <th scope="row">{s.name}</th>
              <td className="wide">
                <Bar value={s.net} low={low} high={high} label={`${s.name}: net ${dollars(s.net)}`} />
              </td>
              <td className="number narrow-hide">
                <Money value={s.long} />
              </td>
              <td className="number narrow-hide">
                <Money value={s.short} />
              </td>
              <td className="number">
                <Opens show="net" at={[s.name]}>
                  <Money value={s.net} />
                </Opens>
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">Net exposure on {day(overview.as_of)}</th>
            <td className="wide" />
            <td className="number narrow-hide">
              <Money value={overview.figures.long} />
            </td>
            <td className="number narrow-hide">
              <Money value={overview.figures.short} />
            </td>
            <td className="number">
              <Money value={overview.figures.net} />
            </td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}
