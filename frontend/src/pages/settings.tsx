import { type FormEvent, type ReactNode, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { call, dataChanged, get, type Me, post, useAction, useLoad } from "../api";
import { day, toFraction, toPercent } from "../format";
import { useSession } from "../session";
import { Confirm, Field, Loading, Once, Problem, useTitle } from "../ui";

export function SettingsPage() {
  useTitle("Settings");
  const { me } = useSession();
  if (me === undefined) return <Loading what="settings" />;
  if (me === null) return <Navigate to="/login" replace />;
  return (
    <main id="main" className="page">
      <h1>Settings</h1>
      <p className="lead">{me.email}</p>
      <LiveData me={me} />
      <Sectors />
      <Assumptions me={me} />
      <Tokens />
      <Security />
      <YourData />
    </main>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="setting">
      <h2>{title}</h2>
      <div>{children}</div>
    </section>
  );
}

type Report = Record<"rates" | "sectors" | "prices", { ok: boolean; detail: string }>;

function LiveData({ me }: { me: Me }) {
  const { check } = useSession();
  const [key, setKey] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const { busy, error, run } = useAction();
  const saveKey = (tiingo_key: string) =>
    run(async () => {
      await call("PATCH", "/book/preferences", { tiingo_key });
      setKey("");
      await check();
    });
  return (
    <Section id="data" title="Fresh data">
      <p>
        Unsum works from the prices in your files, and fetches the Treasury rates for their dates by itself. It can also
        look up sectors in SEC filings, and get the latest closing prices if you have your own free key from{" "}
        <a href="https://www.tiingo.com" rel="noreferrer" target="_blank">
          Tiingo
        </a>
        .
      </p>
      {me.has_tiingo_key ? (
        <p>
          Your Tiingo key is saved and encrypted.{" "}
          <Confirm sure="Remove the key?" onYes={() => void saveKey("")}>
            Remove it
          </Confirm>
        </p>
      ) : (
        <form
          className="inline"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            void saveKey(key);
          }}
        >
          <Field
            label="Tiingo key"
            type="password"
            autoComplete="off"
            required
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          <button type="submit" className="button quiet" disabled={busy}>
            Save key
          </button>
        </form>
      )}
      <button
        type="button"
        className="button"
        disabled={busy}
        onClick={() =>
          void run(async () => {
            setReport(await post<Report>("/book/refresh"));
            dataChanged();
          })
        }
      >
        {busy ? "Fetching" : "Fetch now"}
      </button>
      {report && (
        <ul className="report" aria-live="polite">
          {(["rates", "sectors", "prices"] as const).map((step) => (
            <li key={step} className={report[step].ok ? "ok" : "not"}>
              {report[step].ok ? "Done" : "Not done"}: {report[step].detail}.
            </li>
          ))}
        </ul>
      )}
      <Problem text={error} />
    </Section>
  );
}

function Sectors() {
  const { data: unsorted } = useLoad<string[]>("/book/unsorted");
  const { data } = useLoad<{ choices: string[]; chosen: Record<string, string> }>("/book/sectors");
  const [symbol, setSymbol] = useState("");
  const { error, run } = useAction();
  const choose = (name: string, sector: string) =>
    void run(async () => {
      await call("PUT", `/book/sectors/${encodeURIComponent(name)}`, { sector });
      setSymbol("");
      dataChanged();
    });
  if (!data || !unsorted) return null;
  const shown = [...unsorted, ...Object.keys(data.chosen).filter((name) => !unsorted.includes(name))];
  const options = data.choices.map((sector) => <option key={sector}>{sector}</option>);
  return (
    <Section id="sectors" title="Sectors">
      <p>
        {unsorted.length > 0
          ? `Unsum does not know the sector for ${unsorted.join(", ")}.`
          : "Everything you hold has a sector. You can still put a company in a different one."}
      </p>
      {shown.map((name) => (
        <label key={name} className="sector-row">
          <span>{name}</span>
          <select value={data.chosen[name] ?? ""} onChange={(event) => choose(name, event.target.value)}>
            <option value="" disabled>
              Choose
            </option>
            {options}
          </select>
        </label>
      ))}
      <div className="sector-row">
        <input
          aria-label="Another symbol"
          placeholder="Another symbol"
          maxLength={20}
          value={symbol}
          onChange={(event) => setSymbol(event.target.value.toUpperCase())}
        />
        <select
          aria-label={`Sector for ${symbol || "that symbol"}`}
          value=""
          disabled={!symbol.trim()}
          onChange={(event) => choose(symbol.trim(), event.target.value)}
        >
          <option value="" disabled>
            Choose
          </option>
          {options}
        </select>
      </div>
      <Problem text={error} />
    </Section>
  );
}

function Assumptions({ me }: { me: Me }) {
  const { check } = useSession();
  const [volatility, setVolatility] = useState(toPercent(me.default_volatility));
  const [rate, setRate] = useState(toPercent(me.default_rate));
  const [saved, setSaved] = useState(false);
  const { busy, error, run, setError } = useAction();
  const save = (event: FormEvent) => {
    event.preventDefault();
    const default_volatility = toFraction(volatility);
    const default_rate = toFraction(rate);
    if (default_volatility === null || default_rate === null) {
      setError("Both need to be percentages, like 30");
      return;
    }
    void run(async () => {
      await call("PATCH", "/book/preferences", {
        default_volatility: Number(default_volatility).toFixed(4),
        default_rate: Number(default_rate).toFixed(4),
      });
      await check();
      setSaved(true);
    });
  };
  return (
    <Section id="assumptions" title="Assumptions">
      <p>
        Used only when there is nothing better: an option whose price says nothing about its volatility, or a date with
        no Treasury rate. A number that rests on one of these says so in its working.
      </p>
      <form className="inline" onSubmit={save} onChange={() => setSaved(false)}>
        <Field
          label="Volatility, % a year"
          inputMode="decimal"
          required
          value={volatility}
          onChange={(event) => setVolatility(event.target.value)}
        />
        <Field
          label="Interest rate, %"
          inputMode="decimal"
          required
          value={rate}
          onChange={(event) => setRate(event.target.value)}
        />
        <button type="submit" className="button quiet" disabled={busy}>
          {saved ? "Saved" : "Save"}
        </button>
      </form>
      <Problem text={error} />
    </Section>
  );
}

interface Token {
  id: number;
  name: string;
  hint: string;
  created_at: string;
  used_at: string | null;
}

function Tokens() {
  const { data } = useLoad<Token[]>("/auth/tokens");
  const [name, setName] = useState("");
  const [made, setMade] = useState<string | null>(null);
  const { busy, error, run } = useAction();
  return (
    <Section id="tokens" title="API tokens">
      <p>
        For reading your portfolio from a script or a spreadsheet. A token can read and cannot change anything.{" "}
        <Link to="/developers">API guide</Link>
      </p>
      {data?.map((token) => (
        <p key={token.id} className="saved">
          <span>
            {token.name}, ending {token.hint}. {token.used_at ? `Last used ${day(token.used_at)}` : "Never used"}
          </span>
          <Confirm
            sure="Anything using it stops working. Delete it?"
            onYes={() =>
              void run(async () => {
                await call("DELETE", `/auth/tokens/${token.id}`);
                dataChanged();
              })
            }
          >
            Delete
          </Confirm>
        </p>
      ))}
      {made && (
        <>
          <p>Copy it now. It is not shown again.</p>
          <Once text={made} label="New API token" />
        </>
      )}
      <form
        className="inline"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          void run(async () => {
            setMade((await post<{ token: string }>("/auth/tokens", { name })).token);
            setName("");
            dataChanged();
          });
        }}
      >
        <Field
          label="What it is for"
          required
          maxLength={60}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <button type="submit" className="button quiet" disabled={busy}>
          Create token
        </button>
      </form>
      <Problem text={error} />
    </Section>
  );
}

function Security() {
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [changed, setChanged] = useState(false);
  const [code, setCode] = useState<string | null>(null);
  const [confirm, setConfirm] = useState("");
  const change = useAction();
  const renew = useAction();
  return (
    <Section id="security" title="Password">
      <form
        className="inline"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          void change.run(async () => {
            await post("/auth/password", { current, password });
            setCurrent("");
            setPassword("");
            setChanged(true);
          });
        }}
      >
        <Field
          label="Current password"
          type="password"
          autoComplete="current-password"
          required
          value={current}
          onChange={(event) => setCurrent(event.target.value)}
        />
        <Field
          label="New password"
          type="password"
          autoComplete="new-password"
          minLength={10}
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <button type="submit" className="button quiet" disabled={change.busy}>
          Change password
        </button>
      </form>
      {changed && <p role="status">Changed. Every other device has been logged out.</p>}
      <Problem text={change.error} />
      <h3>Recovery code</h3>
      {code ? (
        <>
          <p>Your old code no longer works. Keep this one.</p>
          <Once text={code} label="Recovery code" />
        </>
      ) : (
        <form
          className="inline"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            void renew.run(async () => {
              const made = await post<{ recovery_code: string }>("/auth/recovery-code", { password: confirm });
              setCode(made.recovery_code);
              setConfirm("");
            });
          }}
        >
          <Field
            label="Your password"
            type="password"
            autoComplete="current-password"
            required
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
          />
          <button type="submit" className="button quiet" disabled={renew.busy}>
            Get a new code
          </button>
        </form>
      )}
      <Problem text={renew.error} />
    </Section>
  );
}

function YourData() {
  const { check } = useSession();
  const go = useNavigate();
  const [password, setPassword] = useState("");
  const save = useAction();
  const remove = useAction();
  const download = () =>
    void save.run(async () => {
      const all = await get<unknown>("/book/export");
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([JSON.stringify(all, null, 2)], { type: "application/json" }));
      link.download = "unsum-export.json";
      link.click();
      URL.revokeObjectURL(link.href);
    });
  return (
    <Section id="your-data" title="Your data">
      <button type="button" className="button quiet" disabled={save.busy} onClick={download}>
        Download everything
      </button>
      <Problem text={save.error} />
      <h3>Delete your account</h3>
      <p>This removes your account and everything you imported, straight away. It cannot be undone.</p>
      <form
        className="inline"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          void remove.run(async () => {
            await post("/auth/delete", { password });
            await check();
            go("/");
          });
        }}
      >
        <Field
          label="Your password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <button type="submit" className="button danger" disabled={remove.busy}>
          Delete my account
        </button>
      </form>
      <Problem text={remove.error} />
    </Section>
  );
}
