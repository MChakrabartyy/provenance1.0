import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { type Position, type PositionDetail, useLoad } from "../api";
import { NothingYet, PageHead, useBook, useDated } from "../book";
import { day, dollars, plain, show } from "../format";
import { Failed, Loading, Money, Pick, useTitle } from "../ui";
import { Lines, Working } from "../working";

type Column = "symbol" | "quantity" | "value" | "exposure" | "gain";

export function PositionsPage() {
  const { overview, to } = useBook();
  useTitle("Positions");
  const { data, error, reload } = useLoad<Position[]>(useDated("/positions"));
  const [search, setSearch] = useState("");
  const [params, setParams] = useSearchParams();
  const account = params.get("account") ?? "";
  const setAccount = (name: string) => {
    const next = new URLSearchParams(params);
    if (name) next.set("account", name);
    else next.delete("account");
    setParams(next, { replace: true });
  };
  const [sort, setSort] = useState<Column>("exposure");
  const csv = useDated("/positions.csv");

  if (overview.empty) return <NothingYet>Your positions appear here once you import a file.</NothingYet>;
  if (error) return <Failed error={error} retry={reload} />;
  if (!data) return <Loading what="positions" />;

  const accounts = [...new Set(data.map((p) => p.account))].sort();
  const wanted = search.trim().toLowerCase();
  const shown = data
    .filter((p) => !account || p.account === account)
    .filter((p) => !wanted || `${p.symbol} ${p.title ?? ""} ${p.sector}`.toLowerCase().includes(wanted))
    .sort((a, b) =>
      sort === "symbol"
        ? a.symbol.localeCompare(b.symbol)
        : Math.abs(Number(b[sort] ?? 0)) - Math.abs(Number(a[sort] ?? 0)),
    );
  const head = (column: Column, label: string, className = "number") => (
    <th scope="col" className={className} aria-sort={sort === column ? "descending" : undefined}>
      <button type="button" className={sort === column ? "sort on" : "sort"} onClick={() => setSort(column)}>
        {label}
      </button>
    </th>
  );
  return (
    <>
      <PageHead title="Positions">
        <a className="button quiet" href={`/api${csv}`} download>
          Download CSV
        </a>
      </PageHead>
      <div className="filters">
        <div className="field">
          <label htmlFor="search">Find</label>
          <input id="search" type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
        <Pick label="Account" value={account} onChange={(event) => setAccount(event.target.value)}>
          <option value="">All accounts</option>
          {accounts.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </Pick>
      </div>
      {shown.length === 0 ? (
        <p>No position matches that.</p>
      ) : (
        <div className="panel">
        <table className="ledger positions">
          <thead>
            <tr>
              {head("symbol", "Position", "")}
              {head("quantity", "Quantity", "number narrow-hide")}
              <th scope="col" className="number narrow-hide">
                Price
              </th>
              {head("value", "Value")}
              {head("exposure", "Exposure")}
              {head("gain", "Gain", "number narrow-hide")}
              <th scope="col" className="number narrow-hide">
                Gain %
              </th>
              <th scope="col" className="number narrow-hide">
                Of net worth
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((p) => (
              <tr key={p.id}>
                <th scope="row">
                  <Link to={to(`/positions/${p.id}`)}>{p.kind === "stock" ? (p.title ?? p.symbol) : p.symbol}</Link>
                  <small>
                    {p.kind === "stock" && p.title ? `${p.symbol}, ` : ""}
                    {p.account}
                  </small>
                </th>
                <td className="number narrow-hide">{p.kind === "cash" ? "" : show(p.quantity, "quantity")}</td>
                <td className="number narrow-hide">{p.price === null ? "" : dollars(p.price)}</td>
                <td className="number">
                  <Money value={p.value} />
                </td>
                <td className="number">{p.kind === "cash" ? "" : <Money value={p.exposure} />}</td>
                <td className="number narrow-hide">{p.gain === null ? "" : <Money value={p.gain} plus />}</td>
                <td className="number narrow-hide">{p.gain_percent === null ? "" : `${plain(p.gain_percent)}%`}</td>
                <td className="number narrow-hide">{p.share_of_worth === null ? "" : `${plain(p.share_of_worth)}%`}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
      <p className="hint">
        Exposure is what a position moves like. For shares it is their value. For options it is the value of the shares
        they behave like. <Link to="/how#options">How that is worked out</Link>
      </p>
    </>
  );
}

export function PositionPage() {
  const { id = "" } = useParams();
  const { to } = useBook();
  const { data, error, reload } = useLoad<PositionDetail>(useDated(`/positions/${encodeURIComponent(id)}`));
  useTitle(data?.symbol ?? "Position");
  if (error) return <Failed error={error} retry={reload} />;
  if (!data) return <Loading what="the position" />;
  const { working } = data;
  return (
    <>
      <p className="back">
        <Link to={to("/positions")}>All positions</Link>
      </p>
      <h1>{data.kind === "stock" ? (data.title ?? data.symbol) : data.symbol}</h1>
      <p className="lead">
        {data.kind === "stock" && data.title ? `${data.symbol}, ` : ""}
        {data.account} account, {data.sector}
        {data.price && data.price_date && `, ${dollars(data.price)} on ${day(data.price_date)}`}
      </p>
      {data.problems.map((p) => (
        <p key={p.message} className="notice">
          {p.message}.
        </p>
      ))}
      <div className="workings">
        {working.exposure && (
          <section className="panel">
            <h2>What it moves like</h2>
            <Working node={working.exposure} at={["delta"]} />
          </section>
        )}
        {working.value && (
          <section className="panel">
            <h2>What it is worth</h2>
            <Working node={working.value} />
          </section>
        )}
        {working.gain && (
          <section className="panel">
            <h2>What you have made on it</h2>
            <Working node={working.gain} />
            {data.realized && Number(data.realized) !== 0 && (
              <p>
                You have also taken {dollars(data.realized)} in profit or loss by closing part of it, at average cost.
              </p>
            )}
          </section>
        )}
      </div>
      <Lines lines={data.lines} />
    </>
  );
}
