import { useEffect, useState } from "react";
import { Link } from "react-router";
import { get, type HeldRow, type Position, type PositionDetail, post, type ScenarioResult, useLoad } from "../api";
import { dollars, plain } from "../format";
import { useSession } from "../session";
import { Bar, extent, Loading, Money, useTitle } from "../ui";
import { SourceLine, Working } from "../working";

// The backend tests check that the sample still holds this position at these two amounts.
const EXAMPLE = "NVDA Mar 19 2027 180 call";
const SHOWN = "7,560";
const CARRIED = "49,326";

export function LandingPage() {
  useTitle("Unsum");
  const { me, accounts } = useSession();
  return (
    <main id="main" className="landing">
      <section className="hero">
        <div>
          <h1>
            Your broker shows ${SHOWN}. You are carrying <mark>${CARRIED}</mark>.
          </h1>
          <p>
            Same six NVDA calls, two honest numbers. The first is their price. The second is how much NVDA stock they
            move like. Unsum reads the files your brokers export, adds up the second kind across every account, and
            opens any total into the sum behind it.
          </p>
          <div className="buttons">
            <Link className="button" to="/sample">
              Open the sample portfolio
            </Link>
            {accounts && (
              <Link className="button quiet" to={me ? "/book" : "/signup"}>
                {me ? "Your portfolio" : "Start your own"}
              </Link>
            )}
          </div>
        </div>
        <Example />
      </section>
      <Crash />
      <HeldBack />
      <section className="plain">
        <h2>What it costs, and what it keeps</h2>
        <p>
          It is free. Prices come from your own files, so there is no data feed to pay for. Unsum never asks for a broker
          login, never places a trade and never tells you what to buy. You can take out everything it holds about you,
          or delete it, from Settings. <Link to="/privacy">What is stored</Link>
        </p>
      </section>
    </main>
  );
}

function Example() {
  const [detail, setDetail] = useState<PositionDetail | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    get<Position[]>("/sample/positions")
      .then((all) => all.find((p) => p.symbol === EXAMPLE))
      .then((found) => (found ? get<PositionDetail>(`/sample/positions/${found.id}`) : Promise.reject()))
      .then(setDetail, () => setFailed(true));
  }, []);
  return (
    <div className="example">
      {failed && <p>The example could not be loaded. The sample portfolio has it too.</p>}
      {!detail && !failed && <Loading what="the example" />}
      {detail?.working.exposure && <Working node={detail.working.exposure} at={["delta"]} />}
      {detail && <p className="hint">Press any line. This is the real calculation, on a made-up portfolio.</p>}
    </div>
  );
}

const DROPS = ["-0.05", "-0.10", "-0.20", "-0.30"];

function Crash() {
  const [drop, setDrop] = useState("-0.20");
  const [result, setResult] = useState<ScenarioResult | null>(null);
  useEffect(() => {
    let current = true;
    post<ScenarioResult>("/sample/scenario", { market: drop }).then(
      (found) => current && setResult(found),
      () => {},
    );
    return () => {
      current = false;
    };
  }, [drop]);
  const rows = result?.names.filter((n) => Math.abs(Number(n.result)) >= 1) ?? [];
  const shown = rows.length > 7 ? [...rows.slice(0, 5), ...rows.slice(-2)] : rows;
  const { low, high } = extent(rows.map((n) => n.result));
  return (
    <section className="crash">
      <div>
        <h2>Find out what a bad day costs before it happens</h2>
        <p>
          Move the market, one sector or one company. Unsum values every option again at the new price, so you see what
          your puts would really give back.
        </p>
        <div className="presets" role="group" aria-label="How far the market falls">
          {DROPS.map((d) => (
            <button
              key={d}
              type="button"
              className="button quiet"
              aria-pressed={drop === d}
              onClick={() => setDrop(d)}
            >
              Down {plain(d.slice(3).replace(/^0/, ""))}%
            </button>
          ))}
        </div>
        {result && (
          <p className="outcome down" aria-live="polite">
            {dollars(result.result)}
          </p>
        )}
      </div>
      {result && (
        <table className="ledger tight">
          <caption>Largest losses and gains in the sample</caption>
          <tbody>
            {shown.map((n) => (
              <tr key={n.name}>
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
    </section>
  );
}

function HeldBack() {
  const { data } = useLoad<HeldRow[]>("/sample/held");
  const row = data?.find((r) => r.rule === "value_mismatch");
  return (
    <section className="held-back">
      <h2>It will not guess</h2>
      <p>
        Broker files have mistakes in them. When a row does not agree with itself, Unsum keeps it out of the totals and
        shows it to you, instead of quietly picking a side.
      </p>
      {row && (
        <>
          <SourceLine line={{ row: row.id, file: row.file, line: row.line, text: row.text }} />
          <p className="held-reason">{row.reason}.</p>
        </>
      )}
    </section>
  );
}
