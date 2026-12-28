/** The pages that explain: how numbers are made, the API, and what is stored. */

import { Link } from "react-router";
import { useLoad } from "../api";
import { Failed, Loading, useTitle } from "../ui";

export function HowPage() {
  useTitle("How it is worked out");
  return (
    <main id="main" className="page prose">
      <h1>How it is worked out</h1>
      <p className="lead">
        Every number in Unsum opens into its working. This page is the same thing in words, with the choices behind it.
      </p>

      <h2 id="exposure">Exposure</h2>
      <p>
        Exposure is how much stock a position moves like. If your net exposure is $300,000 and everything rises 1%, you
        make about $3,000.
      </p>
      <Sum lines={["Quantity", "× Price"]} result="Exposure of a share or fund" />
      <p>
        A position you have sold short counts as negative. <strong>Net</strong> exposure adds long and short together,
        so they offset. <strong>Gross</strong> exposure ignores the direction, so it shows how much you have in play.
        Cash counts towards your net worth and has no exposure.
      </p>

      <h2 id="options">Options</h2>
      <p>
        An option costs less than the shares it controls and still moves with them. Delta says how closely: a call with
        a delta of 0.48 gains about 48 cents when the share gains a dollar.
      </p>
      <Sum lines={["Contracts", "× 100 shares each", "× Delta", "× Share price"]} result="Exposure of an option" />
      <p>
        Delta comes from the Black-Scholes model, which needs a volatility. Unsum does not pick one. It finds the
        volatility that makes the model agree with the option's own price in your file. If that price has too little time
        value to say, Unsum uses the volatility in your settings and marks the number as assumed.
      </p>
      <p>
        The model treats options as if they could only be used on their last day, and leaves out dividends. For most
        listed options the difference is small. It is larger for options deep in the money on shares that pay a high
        dividend.
      </p>

      <h2 id="rates">Interest rates</h2>
      <p>
        Options use the Treasury rate nearest to the time they have left. Unsum fetches it for the date of each file you
        import. If the Treasury has none within ten days, Unsum uses the rate in your settings and marks it as assumed.
      </p>

      <h2 id="gain">Gain</h2>
      <Sum lines={["Price now", "− Average cost"]} result="Gain per share, times quantity" />
      <p>
        For accounts built from trades, buying more moves the average, and selling takes profit or loss against it.
        This is not a tax calculation: it does not track lots, fees or wash sales.
      </p>

      <h2 id="what-if">What if</h2>
      <p>
        Shares change by the move you choose. Options are valued again with the new share price and volatility, and the
        result is the difference. A move for one company replaces the move for its sector, which replaces the move for
        the market. Time does not pass, and nothing is traded along the way.
      </p>

      <h2 id="changes">What changed</h2>
      <Sum lines={["Change in quantity", "× Exposure per share at the first date"]} result="The part you traded" />
      <p>Everything else is the market. The two always add up to the whole change.</p>

      <h2 id="rows">Rows that are held back</h2>
      <p>A row is kept out of every total, and shown to you, when:</p>
      <ul>
        <li>its quantity and price do not make the value printed next to them</li>
        <li>its symbol is not a share, fund or option, which includes bonds</li>
        <li>something it needs is missing, or is not a number or a date</li>
        <li>it is a transfer, split or assignment, where the file does not give a price</li>
        <li>it is dated in the future, or trades an option that had already expired</li>
      </ul>

      <h2 id="limits-of-it">What it does not do</h2>
      <p>
        Unsum works in US dollars and expects 100 shares in each option contract. It has no view on whether anything is
        a good idea, and it is not financial advice. <Link to="/features">The full list</Link>
      </p>
    </main>
  );
}

function Sum({ lines, result }: { lines: string[]; result: string }) {
  return (
    <div className="sum-words">
      {lines.map((line) => (
        <span key={line}>{line}</span>
      ))}
      <strong>{result}</strong>
    </div>
  );
}

interface Operation {
  summary?: string;
  tags?: string[];
  parameters?: { name: string; in: string; required?: boolean; description?: string }[];
}

interface OpenApi {
  paths: Record<string, Record<string, Operation>>;
}

export function DevelopersPage() {
  useTitle("API");
  const { data, error, reload } = useLoad<OpenApi>("/openapi.json");
  const groups = new Map<string, { method: string; path: string; operation: Operation }[]>();
  for (const [path, methods] of Object.entries(data?.paths ?? {})) {
    for (const [method, operation] of Object.entries(methods)) {
      const tag = operation.tags?.[0] ?? "Service";
      if (tag === "Account") continue;
      groups.set(tag, [...(groups.get(tag) ?? []), { method: method.toUpperCase(), path, operation }]);
    }
  }
  const origin = window.location.origin;
  return (
    <main id="main" className="page prose">
      <h1>API</h1>
      <p className="lead">Everything on the site comes from this API, and you can use it too.</p>
      <h2>Try it on the sample</h2>
      <p>The sample portfolio needs no key.</p>
      <pre>
        <code>{`curl "${origin}/api/sample/working?measure=net&depth=2"`}</code>
      </pre>
      <h2>Read your own</h2>
      <p>
        Create a token in <Link to="/settings#tokens">Settings</Link> and send it with each request. A token can read
        your portfolio. It cannot import, edit or delete anything, and it cannot reach your account.
      </p>
      <pre>
        <code>{`curl -H "Authorization: Bearer YOUR_TOKEN" \\\n  "${origin}/api/book/overview"`}</code>
      </pre>
      <h2>What comes back</h2>
      <p>
        JSON. Amounts are strings, so no digit is lost, and dates are written 2026-12-22. An error has a{" "}
        <code>detail</code> that says what went wrong. A working is a tree: each part has a <code>value</code>, an{" "}
        <code>op</code> that says how it was made from its <code>children</code>, and the <code>lines</code> of your
        files it came from.
      </p>
      {error && <Failed error={error} retry={reload} />}
      {!data && !error && <Loading what="the list of requests" />}
      {[...groups].map(([tag, list]) => (
        <section key={tag}>
          <h2>{tag}</h2>
          {tag === "Changing your portfolio" && <p>These need you to be logged in on the site. Tokens cannot use them.</p>}
          <dl className="endpoints">
            {list.map(({ method, path, operation }) => (
              <div key={method + path}>
                <dt>
                  <code>
                    <b>{method}</b> {path}
                  </code>
                </dt>
                <dd>
                  {operation.summary}
                  {operation.parameters?.some((p) => p.in === "query") && (
                    <span className="params">
                      Takes{" "}
                      {operation.parameters
                        .filter((p) => p.in === "query")
                        .map((p) => p.name)
                        .join(", ")}
                    </span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
      <p>
        The full description, for generating a client, is at <a href="/api/openapi.json">/api/openapi.json</a>.
      </p>
    </main>
  );
}

export function PrivacyPage() {
  useTitle("Privacy");
  return (
    <main id="main" className="page prose">
      <h1>What Unsum stores</h1>
      <p className="lead">Only what it needs to show you your own numbers.</p>
      <h2>If you only look at the sample</h2>
      <p>
        Nothing. There are no cookies, no analytics and no ads. Your internet address is held in memory for up to 15
        minutes to stop floods of requests, and is never saved.
      </p>
      <h2>If you have an account</h2>
      <ul>
        <li>Your email, which is used to log you in and for nothing else</li>
        <li>Your password and recovery code, scrambled so that they cannot be read back</li>
        <li>
          The lines of the files you import, as they were written. These can include account numbers if your broker puts
          them in. You can remove that column before importing
        </li>
        <li>The prices, sectors, limits and scenarios you enter</li>
        <li>Your Tiingo key, if you add one, encrypted</li>
      </ul>
      <p>One cookie keeps you logged in for up to 30 days. Logging out removes it.</p>
      <p>
        To stop password guessing and misuse, sign-ups and failed logins are counted against your internet address and
        email, and imports and updates against your account. The counts are scrambled before they are stored, and
        cleared after a day.
      </p>
      <h2>Who else sees it</h2>
      <p>
        When you press Fetch in Settings, the symbols you hold are sent to Tiingo with your key, and symbols with no
        sector are looked up at the SEC. An AI assistant you give a token to can read your portfolio, and so can the
        company that runs it. Importing a file asks the Treasury for that date's interest rates, and tells it nothing
        about you. Quantities and amounts are never sent. The site and its database run on hosting
        companies, which can keep their own short-term access logs.
      </p>
      <h2>Taking it back</h2>
      <p>
        In <Link to="/settings#your-data">Settings</Link> you can download everything or delete your account. Deleting
        removes it from the database straight away. The database host's own backups can keep a copy for a short time.
      </p>
    </main>
  );
}

export function NotFoundPage() {
  useTitle("Not found");
  return (
    <main id="main" className="page narrow">
      <h1>There is nothing at this address</h1>
      <p>
        <Link to="/">Start page</Link> or <Link to="/sample">the sample portfolio</Link>
      </p>
    </main>
  );
}
