/** What the product is: everything it does and does not do, and using it from an AI assistant. */

import { type ReactNode, useEffect, useState } from "react";
import { Link } from "react-router";
import { useLoad } from "../api";
import { day, dollars, plain } from "../format";
import { type Answer, callTool, listTools, type Tool } from "../mcp";
import { useSession } from "../session";
import { Failed, Loading, useTitle } from "../ui";

interface Item {
  name: string;
  what: ReactNode;
}

const DOES: { group: string; items: Item[] }[] = [
  {
    group: "Reading your files",
    items: [
      {
        name: "Positions and trades",
        what: "Takes the CSV files brokers export. It matches columns by their names, and you can change any it gets wrong.",
      },
      { name: "A preview first", what: "Shows how it read every line. Nothing is saved until you press Import." },
      {
        name: "Mistakes held back",
        what: "A row whose numbers do not agree stays out of your totals until you fix it, accept it or drop it.",
      },
      { name: "Undo", what: "Any import can be taken back in one step." },
    ],
  },
  {
    group: "Adding it all up",
    items: [
      {
        name: "Real exposure",
        what: "Counts each option as the shares it moves like, and adds it to the shares you hold in every other account.",
      },
      {
        name: "By company, sector and account",
        what: "Long, short, net and gross, with each as a share of your net worth.",
      },
      { name: "History", what: "Net worth against exposure on each date you have imported, up to the last 60." },
      {
        name: "The working",
        what: "Every total opens into the sums behind it, down to the line in the file.",
      },
    ],
  },
  {
    group: "Asking questions",
    items: [
      {
        name: "What if",
        what: "Moves the market, a sector or one company, and values every option again at the new price.",
      },
      {
        name: "Curve and Greeks",
        what: "Shows gain or loss across market moves, and delta, gamma, vega and theta in dollars.",
      },
      { name: "What changed", what: "Splits the change between two dates into what you traded and what the market did." },
      { name: "Limits", what: "You set the rules, such as no company above 20%. Unsum shows where you are past them." },
      {
        name: "Assistants and scripts",
        what: (
          <>
            An <Link to="/assistants">MCP server</Link> for AI assistants and an <Link to="/developers">API</Link> for
            everything else. Both can only read.
          </>
        ),
      },
    ],
  },
];

const DOES_NOT: Item[] = [
  { name: "Log in to your broker", what: "It never asks for a broker password. You bring the file." },
  { name: "Trade", what: "There is no way to place, change or cancel an order." },
  { name: "Advise or predict", what: "It does arithmetic on what you hold. It has no opinion on what you should." },
  {
    name: "Stream prices",
    what: "Prices come from your file. With your own free Tiingo key it can also fetch the last closing price.",
  },
  { name: "Do your taxes", what: "Gains use average cost. It does not track lots, fees, dividends or wash sales." },
  { name: "Cover everything", what: "Bonds and futures are held back, not guessed at. Only US dollars are supported." },
];

export function FeaturesPage() {
  useTitle("What it does");
  return (
    <main id="main" className="page wide">
      <h1>What Unsum does, and what it does not</h1>
      <p className="lead">
        It answers one question: what do I really own, once the options and all the accounts are added together?
      </p>
      {DOES.map(({ group, items }) => (
        <Items key={group} title={group} items={items} />
      ))}
      <Items title="What it does not do" items={DOES_NOT} />
      <Sources />
    </main>
  );
}

function Items({ title, items }: { title: string; items: Item[] }) {
  return (
    <section className="listing">
      <h2>{title}</h2>
      <dl>
        {items.map(({ name, what }) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{what}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

interface Rates {
  on: string;
  rates: Record<string, string>;
}

const TERMS: Record<string, string> = {
  "1M": "1 month",
  "3M": "3 months",
  "6M": "6 months",
  "1Y": "1 year",
  "2Y": "2 years",
  "5Y": "5 years",
};

function Sources() {
  const { data, error, reload } = useLoad<Rates>("/rates");
  return (
    <section className="listing">
      <h2>Where outside data comes from</h2>
      <div>
        <dl>
          <div>
            <dt>US Treasury</dt>
            <dd>Interest rates for valuing options, fetched for the date of each file you import.</dd>
          </div>
          <div>
            <dt>SEC</dt>
            <dd>The industry on a company's filings, to put it in a sector when Unsum does not know it.</dd>
          </div>
          <div>
            <dt>Tiingo</dt>
            <dd>Last closing prices, only if you add your own free key.</dd>
          </div>
        </dl>
        <div className="panel rates">
          {error && <Failed error={error} retry={reload} />}
          {!data && !error && <Loading what="today's Treasury rates" />}
          {data && (
            <>
              <p>
                Treasury rates for {day(data.on)}, from{" "}
                <a href="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve">
                  home.treasury.gov
                </a>
              </p>
              <dl>
                {Object.entries(TERMS).map(
                  ([key, words]) =>
                    data.rates[key] && (
                      <div key={key}>
                        <dt>{words}</dt>
                        <dd>{(Number(data.rates[key]) * 100).toFixed(2)}%</dd>
                      </div>
                    ),
                )}
              </dl>
            </>
          )}
        </div>
      </div>
    </section>
  );
}

interface Try {
  ask: string;
  tool: string;
  with: Record<string, unknown>;
  /** The answer in words, made from what the server sent. */
  say: (answer: any) => string;
}

const TRIES: Try[] = [
  { ask: "What if the market fell 20%?", tool: "what_if", with: { market: -20 }, say: (a) => `You would lose ${dollars(a.result).replace("−", "")}, or ${plain(a.share_of_worth).replace("−", "")}% of your net worth.` },
  { ask: "Am I past any of my limits?", tool: "check_limits", with: {}, say: (a) => { if (a.some((l: { measurable: boolean }) => !l.measurable)) return "It cannot be checked, because net worth is zero or less."; const over = a.reduce((n: number, l: { over: number }) => n + l.over, 0); return over ? `Yes. ${over} readings are over a limit you set.` : "No. Everything is within the limits you set."; } },
  { ask: "Where does my net exposure come from?", tool: "explain_number", with: { measure: "net" }, say: (a) => `${dollars(a.value)} in all. ${a.children[0].label} is the largest part, at ${dollars(a.children[0].value)}.` },
  { ask: "What changed this month?", tool: "what_changed", with: { start: "2026-11-30", end: "2026-12-22" }, say: (a) => `Net exposure went from ${dollars(a.net_before)} to ${dollars(a.net_after)}. What you traded made ${dollars(a.traded)} of that, and the market ${dollars(a.market)}.` },
];

/** Runs a tool on the real MCP server and shows what an assistant would get back. */
export function TryTools() {
  const [chosen, setChosen] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [failed, setFailed] = useState(false);
  const { tool, with: given, say } = TRIES[chosen] as (typeof TRIES)[number];
  useEffect(() => {
    let current = true;
    setFailed(false);
    setAnswer(null);
    callTool(tool, given).then(
      (found) => current && setAnswer(found),
      () => current && setFailed(true),
    );
    return () => {
      current = false;
    };
  }, [tool, given]);
  return (
    <div className="panel tries">
      <div className="presets" role="group" aria-label="Questions to try">
        {TRIES.map(({ ask }, i) => (
          <button
            key={ask}
            type="button"
            className="button quiet"
            aria-pressed={i === chosen}
            onClick={() => setChosen(i)}
          >
            {ask}
          </button>
        ))}
      </div>
      <p className="call">
        <code>
          {tool}({Object.entries(given).map(([k, v]) => `${k}: ${JSON.stringify(v)}`).join(", ")})
        </code>
        {answer && !failed && <span>Answered in {answer.ms} ms</span>}
      </p>
      {failed ? (
        <p>The server did not answer. Try again in a moment.</p>
      ) : (
        <>
          <p className="said" aria-live="polite">
            {answer ? say(JSON.parse(answer.text).answer) : "Asking…"}
          </p>
          <pre tabIndex={0} aria-label="What the server sent">
            <code>{answer?.text}</code>
          </pre>
        </>
      )}
    </div>
  );
}

export function AssistantsPage() {
  useTitle("AI assistants");
  const { accounts } = useSession();
  const [tools, setTools] = useState<Tool[] | null>(null);
  useEffect(() => {
    listTools().then(setTools, () => setTools([]));
  }, []);
  const url = `${window.location.origin}/mcp`;
  return (
    <main id="main" className="page wide">
      <h1>Ask an AI assistant about your portfolio</h1>
      <p className="lead">
        Unsum has an MCP server, the standard way for assistants such as Claude to use a service. The assistant asks,
        Unsum does the arithmetic, and every number can be traced to a line in your file.
      </p>
      <h2 className="spaced">Try it here</h2>
      <p>These buttons call the real server, on the sample account. This is what an assistant gets back.</p>
      <TryTools />

      <section className="listing">
        <h2>Connect the sample</h2>
        <div>
          <p>It needs no account and no key. In Claude, open Customize, then Connectors, then Add custom connector.</p>
          <Copy text={url} />
        </div>
      </section>
      <section className="listing">
        <h2>Connect your own portfolio</h2>
        <div>
          <p>
            {accounts ? (
              <>
                Create a token in <Link to="/settings#tokens">Settings</Link>
              </>
            ) : (
              "Create a token in Settings, once accounts are open here"
            )}
            , and give it to any assistant that lets you set a header. In Claude Code:
          </p>
          <Copy text={`claude mcp add --transport http unsum ${url} --header "Authorization: Bearer YOUR_TOKEN"`} />
          <p className="hint">
            The assistant's maker will see the answers it reads. Delete the token at any time to cut it off.
          </p>
        </div>
      </section>
      <section className="listing">
        <h2>What an assistant can use</h2>
        <div>
          {!tools && <Loading what="the list of tools" />}
          <dl>
            {tools?.map((tool) => (
              <div key={tool.name}>
                <dt>{tool.annotations?.title ?? tool.title ?? tool.name}</dt>
                <dd>
                  {tool.description.replaceAll("`", "")}
                  <code className="params">{tool.name}</code>
                </dd>
              </div>
            ))}
          </dl>
          <p>All of them only read. No tool can import, change or delete anything.</p>
        </div>
      </section>
    </main>
  );
}

function Copy({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="copy">
      <code>{text}</code>
      <button
        type="button"
        className="button quiet"
        onClick={() => void navigator.clipboard.writeText(text).then(() => setCopied(true))}
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}
