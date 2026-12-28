/** The frame around the app: a sidebar on a computer, a bar of tabs along the bottom on a phone. */

import type { ReactNode } from "react";
import { Link, NavLink } from "react-router";
import { type Account, post } from "./api";
import { rounded } from "./format";
import { useSession } from "./session";

const PAGES = [
  ["", "Overview", "M4 20V10m5.3 10V4m5.4 16v-8M20 20V7"],
  ["/positions", "Positions", "M4 6h16M4 12h16M4 18h10"],
  ["/what-if", "What if", "M4 7h9m5 0h2M4 17h3m5 0h8M15.5 4.5v5M9.5 14.5v5"],
  ["/limits", "Limits", "M4 18a8 8 0 1 1 16 0M12 18l4-6"],
  ["/changes", "Changes", "M7 20V5M3.5 8.5 7 5l3.5 3.5M17 4v15m-3.5-3.5L17 19l3.5-3.5"],
  ["/files", "Files", "M6 3h8l4 4v14H6zM14 3v4h4M9 13h6M9 17h6"],
] as const;

function Icon({ path }: { path: string }) {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" className="icon">
      <path d={path} />
    </svg>
  );
}

function Pages({ base, query }: { base: string; query: string }) {
  return PAGES.map(([path, name, icon]) => (
    <NavLink key={path} to={`${base}${path}${query}`} end={path === ""}>
      <Icon path={icon} />
      <span>{name}</span>
    </NavLink>
  ));
}

export function Shell({
  base,
  on = "",
  holdings = [],
  children,
}: {
  base: "/sample" | "/book";
  on?: string;
  holdings?: Account[];
  children: ReactNode;
}) {
  const { me, accounts, check } = useSession();
  const query = on ? `?on=${on}` : "";
  const sample = base === "/sample";
  return (
    <div className="shell">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="side">
        <Link className="name" to="/">
          Unsum
        </Link>
        <nav className="pages" aria-label="Portfolio">
          <Pages base={base} query={query} />
        </nav>
        {holdings.length > 0 && (
          <section className="accounts" aria-label="Accounts">
            <h2>Accounts</h2>
            <ul>
              {holdings.map((a) => (
                <li key={a.name}>
                  <Link to={`${base}/positions?account=${encodeURIComponent(a.name)}${on ? `&on=${on}` : ""}`}>
                    <span>{a.name}</span>
                    <span>{rounded(a.value)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
        <div className="who">
          {sample ? (
            <>
              <p>
                <strong>Sample account</strong> The holdings and prices are invented.
              </p>
              {accounts && (
                <Link className="button quiet" to={me ? "/book" : "/signup"}>
                  {me ? "Your portfolio" : "Use your own files"}
                </Link>
              )}
            </>
          ) : (
            <>
              <p className="email">{me?.email}</p>
              <p className="who-links">
                <Link to="/settings">Settings</Link>
                <Link to="/sample">Sample</Link>
                <button type="button" className="link" onClick={() => void post("/auth/logout").finally(check)}>
                  Log out
                </button>
              </p>
            </>
          )}
        </div>
      </header>
      <div className="stage">{children}</div>
      <nav className="tabs" aria-label="Portfolio pages">
        <Pages base={base} query={query} />
      </nav>
    </div>
  );
}
