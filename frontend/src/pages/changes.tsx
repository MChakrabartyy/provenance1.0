import { useSearchParams } from "react-router";
import { type Changes, useLoad } from "../api";
import { NothingYet, useBook } from "../book";
import { day, dollars, show } from "../format";
import { Bar, extent, Failed, Loading, Money, Pick, useTitle } from "../ui";

export function ChangesPage() {
  const { overview, base } = useBook();
  useTitle("Changes");
  const [params, setParams] = useSearchParams();
  const dates = overview.dates ?? [];
  const end = params.get("to") ?? dates.at(-1) ?? "";
  const start = params.get("from") ?? dates.filter((d) => d < end).at(-1) ?? "";
  const ready = start !== "" && start < end;
  const { data, error, reload } = useLoad<Changes>(ready ? `${base}/changes?start=${start}&end=${end}` : null);

  if (overview.empty) return <NothingYet>Import files from two dates to see what changed between them.</NothingYet>;
  if (dates.length < 2) {
    return (
      <>
        <h1>What changed</h1>
        <p>
          There is only one date so far, {day(dates[0] ?? "")}. Import a file from another date and this page shows how
          much came from your trades and how much from the market.
        </p>
      </>
    );
  }
  const choose = (key: string) => (event: { target: { value: string } }) => {
    const next = new URLSearchParams(params);
    next.set(key, event.target.value);
    setParams(next, { replace: true });
  };
  const options = dates.map((d) => (
    <option key={d} value={d}>
      {day(d)}
    </option>
  ));
  return (
    <>
      <h1>What changed</h1>
      <div className="filters">
        <Pick label="From" value={start} onChange={choose("from")}>
          {options}
        </Pick>
        <Pick label="To" value={end} onChange={choose("to")}>
          {options}
        </Pick>
      </div>
      {!ready && <p>Choose a first date that comes before the second.</p>}
      {ready && error && <Failed error={error} retry={reload} />}
      {ready && !error && !data && <Loading what="the changes" />}
      {ready && data && <Split data={data} />}
    </>
  );
}

function Split({ data }: { data: Changes }) {
  const { low, high } = extent(data.changes.map((c) => c.total));
  return (
    <>
      <dl className="column sum panel">
        <div>
          <dt>Net exposure on {day(data.start)}</dt>
          <dd>
            <Money value={data.net_before} />
          </dd>
        </div>
        <div>
          <dt>From what you traded</dt>
          <dd>
            <Money value={data.traded} plus />
          </dd>
        </div>
        <div>
          <dt>From the market</dt>
          <dd>
            <Money value={data.market} plus />
          </dd>
        </div>
        {Number(data.not_compared) !== 0 && (
          <div>
            <dt>Could not be split, a price is missing</dt>
            <dd>
              <Money value={data.not_compared} plus />
            </dd>
          </div>
        )}
        <div className="total">
          <dt>Net exposure on {day(data.end)}</dt>
          <dd>
            <Money value={data.net_after} />
          </dd>
        </div>
      </dl>
      <section className="panel">
        <h2>By position</h2>
        <table className="ledger">
          <thead>
            <tr>
              <th scope="col">Position</th>
              <td className="wide" />
              <th scope="col" className="number narrow-hide">
                Quantity
              </th>
              <th scope="col" className="number narrow-hide">
                Traded
              </th>
              <th scope="col" className="number narrow-hide">
                Market
              </th>
              <th scope="col" className="number">
                Change
              </th>
            </tr>
          </thead>
          <tbody>
            {data.changes.map((c) => (
              <tr key={c.account + c.symbol}>
                <th scope="row">
                  {c.symbol}
                  <small>{c.account}</small>
                </th>
                <td className="wide">
                  <Bar value={c.total} low={low} high={high} label={`${c.symbol}: ${dollars(c.total)}`} />
                </td>
                <td className="number narrow-hide">
                  {c.quantity_before === c.quantity_after
                    ? show(c.quantity_after, "quantity")
                    : `${show(c.quantity_before, "quantity")} to ${show(c.quantity_after, "quantity")}`}
                </td>
                <td className="number narrow-hide">
                  <Money value={c.traded} plus />
                </td>
                <td className="number narrow-hide">
                  <Money value={c.market} plus />
                </td>
                <td className="number">
                  <Money value={c.total} plus />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <p className="hint">
        The traded part is the change in quantity at the first date's exposure. The rest is the market, which for
        options includes the change in how closely they follow their shares.
        {data.skipped.length > 0 && ` Not compared, because a price is missing: ${data.skipped.join(", ")}.`}
      </p>
    </>
  );
}
