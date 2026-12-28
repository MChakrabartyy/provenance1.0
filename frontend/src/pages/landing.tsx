import { useEffect, useState } from "react";
import { Link } from "react-router";
import {
  get,
  type HeldRow,
  type Overview,
  type Position,
  type PositionDetail,
  post,
  type ScenarioResult,
  useLoad,
} from "../api";
import { SampleBook } from "../book";
import { dollars, plain } from "../format";
import { useSession } from "../session";
import { Bar, extent, Loading, Money, useTitle } from "../ui";
import { SourceLine, Working } from "../working";
import { Panels } from "./overview";
import { TryTools } from "./product";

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
        <h1>See your real exposure across every brokerage account</h1>
        <div>
          <p>
            Unsum reads the CSV files your brokers export, counts each option as the shares it behaves like, and shows
            the arithmetic behind every total.
          </p>
          <div className="buttons">
            {accounts && (
              <Link className="button" to={me ? "/book" : "/signup"}>
                {me ? "Your portfolio" : "Create a free account"}
              </Link>
            )}
            <Link className={accounts ? "button quiet" : "button"} to="/sample">
              Open the sample account
            </Link>
          </div>
        </div>
      </section>
      <Preview />
      <section className="pair">
        <div>
          <h2>
            A ${SHOWN} option position can move like ${CARRIED} of stock
          </h2>
          <p>
            Your broker lists these six NVIDIA calls at their own price. When NVIDIA moves, they gain and lose like 287
            shares. Unsum adds up that second number across accounts, where one large bet is easy to miss.
          </p>
          <p>Press any line to open it. It ends at the row in the file it came from.</p>
        </div>
        <Example />
      </section>
      <Crash />
      <HeldBack />
      <section className="pair">
        <div>
          <h2>Ask your AI assistant</h2>
          <p>
            Connect one to Unsum and ask in your own words. Unsum does the arithmetic, so the answer matches what you see
            here, and you can still open every number.
          </p>
          <p>
            These buttons call the real server. <Link to="/assistants">How to connect</Link>
          </p>
        </div>
        <TryTools />
      </section>
      <section className="facts">
        <div>
          <h3>What it does not do</h3>
          <p>
            It does not trade, give advice, stream prices or work out your tax.{" "}
            <Link to="/features">The full list, both ways</Link>
          </p>
        </div>
        <div>
          <h3>No broker login</h3>
          <p>
            You export a file and Unsum reads it. You can download or delete everything it holds.{" "}
            <Link to="/privacy">What is stored</Link>
          </p>
        </div>
        <div>
          <h3>Free, with an API</h3>
          <p>
            Read your exposure from a spreadsheet or a script with a read-only token.{" "}
            <Link to="/developers">API guide</Link>
          </p>
        </div>
      </section>
    </main>
  );
}

/** The real overview on the sample account. The whole picture is one link to it. */
function Preview() {
  const { data } = useLoad<Overview>("/sample/overview");
  return (
    <div className="preview">
      <Link to="/sample" aria-label="Open the sample account">
        <div className="frame" inert>
          {data ? (
            <SampleBook overview={data}>
              <Panels />
            </SampleBook>
          ) : (
            <Loading what="the sample account" />
          )}
        </div>
      </Link>
      <p>A sample account. Its holdings and prices are invented.</p>
    </div>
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
    <div className="example panel">
      {failed && <p>The example could not be loaded. The sample account has it too.</p>}
      {!detail && !failed && <Loading what="the example" />}
      {detail?.working.exposure && <Working node={detail.working.exposure} at={["delta"]} />}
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
    <section className="pair">
      <div>
        <h2>Try a bad day before it happens</h2>
        <p>
          Move the market, one sector or one company. Every option is valued again at the new price, so you see what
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
      </div>
      <div className="panel">
        {result && (
          <>
            <p className="working-total" aria-live="polite">
              <span>What the sample account would lose, with its largest losses and gains</span>
              <strong className="down">{dollars(result.result)}</strong>
            </p>
            <table className="ledger">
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
          </>
        )}
      </div>
    </section>
  );
}

function HeldBack() {
  const { data } = useLoad<HeldRow[]>("/sample/held");
  const row = data?.find((r) => r.rule === "value_mismatch");
  return (
    <section className="pair">
      <div>
        <h2>Mistakes in a file stay out of your totals</h2>
        <p>
          This row counts 60 Walmart shares after a 3-for-1 split, at the price from before it. Unsum holds the row back
          and asks you, instead of quietly picking a side.
        </p>
      </div>
      <div className="panel">
        {row && (
          <>
            <p className="held-reason">{row.reason}.</p>
            <SourceLine line={{ row: row.id, file: row.file, line: row.line, text: row.text }} />
          </>
        )}
      </div>
    </section>
  );
}
