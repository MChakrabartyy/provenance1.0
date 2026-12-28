/** What every portfolio page shares: which portfolio, which date, and the working docked beside it. */

import { createContext, type ReactNode, useContext, useEffect, useRef } from "react";
import { Link, Navigate, Outlet, useSearchParams } from "react-router";
import { type Measure, type Overview, useLoad } from "./api";
import { day } from "./format";
import { useSession } from "./session";
import { Shell } from "./shell";
import { Failed, Loading } from "./ui";
import { TotalWorking } from "./working";

interface Book {
  /** Where pages live: /sample or /book. The API uses the same two names. */
  base: "/sample" | "/book";
  mine: boolean;
  /** The chosen date, or "" for the latest. */
  on: string;
  overview: Overview;
  /** Keeps the chosen date when moving between pages. */
  to: (path: string) => string;
}

const Context = createContext<Book | null>(null);

export function useBook(): Book {
  const book = useContext(Context);
  if (!book) throw new Error("useBook outside a portfolio page");
  return book;
}

/** Adds the chosen date to an API path. */
export function useDated(path: string): string {
  const { base, on } = useBook();
  return `${base}${path}${on ? `?as_of=${on}` : ""}`;
}

/** A number that opens its working beside the page. */
export function Opens({ show, at = [], children }: { show: Measure; at?: string[]; children: ReactNode }) {
  const [params, setParams] = useSearchParams();
  const here = params.get("show") === show && params.get("at") === (at.length ? at.join("~") : null);
  return (
    <button
      type="button"
      className={here ? "opens here" : "opens"}
      aria-expanded={here}
      title="See how this was made"
      onClick={() =>
        setParams(
          (now) => {
            const next = new URLSearchParams(now);
            next.delete("show");
            next.delete("at");
            if (!here) {
              next.set("show", show);
              if (at.length) next.set("at", at.join("~"));
            }
            return next;
          },
          { preventScrollReset: true },
        )
      }
    >
      {children}
    </button>
  );
}

function Docked() {
  const { base, on } = useBook();
  const [params, setParams] = useSearchParams();
  const measure = params.get("show");
  const close = useRef<HTMLButtonElement>(null);
  const shut = () =>
    setParams((now) => {
      const next = new URLSearchParams(now);
      next.delete("show");
      next.delete("at");
      return next;
    });

  useEffect(() => {
    if (!measure) return;
    close.current?.focus({ preventScroll: true });
    const key = (event: KeyboardEvent) => event.key === "Escape" && shut();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [measure]);

  if (!measure) return null;
  return (
    <aside className="dock" aria-label="Working">
      <button type="button" className="link close" ref={close} onClick={shut}>
        Close
      </button>
      <TotalWorking base={base} measure={measure} at={params.get("at")?.split("~") ?? []} on={on} />
    </aside>
  );
}

export function BookLayout({ base }: { base: Book["base"] }) {
  const mine = base === "/book";
  const { me, accounts } = useSession();
  const [params] = useSearchParams();
  const on = params.get("on") ?? "";
  const ready = !mine || Boolean(me);
  const { data, error, reload } = useLoad<Overview>(ready ? `${base}/overview${on ? `?as_of=${on}` : ""}` : null);

  if (mine && me === null) return accounts ? <Navigate to="/login" replace /> : <Navigate to="/sample" replace />;
  const to = (path: string) => `${base}${path}${on ? `?on=${on}` : ""}`;
  return (
    <Shell base={base} on={on} holdings={data?.accounts}>
      {!mine && <p className="sample-note">Sample account. The holdings and prices are invented.</p>}
      {error && <Failed error={error} retry={reload} />}
      {!data && !error && <Loading what="the portfolio" />}
      {data && (
        <Context value={{ base, mine, on, overview: data, to }}>
          <div className={params.get("show") ? "desk open" : "desk"}>
            <main id="main">
              <Outlet />
            </main>
            {!data.empty && <Docked />}
          </div>
        </Context>
      )}
    </Shell>
  );
}

/** Lets the start page show pieces of the sample portfolio. */
export function SampleBook({ overview, children }: { overview: Overview; children: ReactNode }) {
  const to = (path: string) => `/sample${path}`;
  return <Context value={{ base: "/sample", mine: false, on: "", overview, to }}>{children}</Context>;
}

/** A page's title, with its own buttons and the date it describes. */
export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  const { overview, on } = useBook();
  const [params, setParams] = useSearchParams();
  const latest = overview.dates?.at(-1);
  return (
    <div className="page-head">
      <h1>{title}</h1>
      <div className="page-actions">
        {children}
        {!overview.empty && (
          <label className="as-of">
            As of
            <select
              value={on || latest}
              onChange={(event) => {
                const next = new URLSearchParams(params);
                if (event.target.value === latest) next.delete("on");
                else next.set("on", event.target.value);
                setParams(next);
              }}
            >
              {[...overview.dates].reverse().map((date) => (
                <option key={date} value={date}>
                  {day(date)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
    </div>
  );
}

/** Shown on pages that have nothing to work with until a file is imported. */
export function NothingYet({ children }: { children: ReactNode }) {
  return (
    <div className="nothing">
      <p>{children}</p>
      <Link className="button" to="/book/import">
        Import a file
      </Link>
    </div>
  );
}
