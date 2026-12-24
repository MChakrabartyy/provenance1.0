import "@fontsource-variable/archivo/wdth.css";
import "./styles.css";
import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link, Outlet, RouterProvider, ScrollRestoration, useLocation } from "react-router";
import { post } from "./api";
import { BookLayout } from "./book";
import { LogInPage, RecoverPage, SignUpPage } from "./pages/account";
import { ChangesPage } from "./pages/changes";
import { FilePage, FilesPage, HeldPage } from "./pages/files";
import { DevelopersPage, HowPage, NotFoundPage, PrivacyPage } from "./pages/guides";
import { ImportPage } from "./pages/import";
import { LandingPage } from "./pages/landing";
import { LimitsPage } from "./pages/limits";
import { OverviewPage } from "./pages/overview";
import { PositionPage, PositionsPage } from "./pages/positions";
import { SettingsPage } from "./pages/settings";
import { WhatIfPage } from "./pages/what-if";
import { SessionProvider, useSession } from "./session";

function Header() {
  const { me, accounts, check } = useSession();
  return (
    <header className="top">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <Link className="name" to="/">
        Unsum
      </Link>
      <nav aria-label="Site">
        <Link to="/sample">Sample</Link>
        {me && <Link to="/book">Your portfolio</Link>}
        <Link to="/how">How it works</Link>
        {me && <Link to="/settings">Settings</Link>}
        {me && (
          <button type="button" className="link" onClick={() => void post("/auth/logout").finally(check)}>
            Log out
          </button>
        )}
        {me === null && accounts && <Link to="/login">Log in</Link>}
      </nav>
    </header>
  );
}

function Site() {
  const { hash, pathname } = useLocation();
  useEffect(() => {
    if (!hash) return;
    const go = setTimeout(() => document.getElementById(hash.slice(1))?.scrollIntoView(), 150);
    return () => clearTimeout(go);
  }, [hash, pathname]);
  return (
    <>
      <Header />
      <Outlet />
      <footer className="foot">
        <p>Unsum is a calculator, not financial advice.</p>
        <nav aria-label="More">
          <Link to="/how">How it is worked out</Link>
          <Link to="/developers">API</Link>
          <Link to="/privacy">Privacy</Link>
          <a href="https://github.com/MChakrabartyy/provenance1.0">Source</a>
        </nav>
      </footer>
      <ScrollRestoration />
    </>
  );
}

const portfolio = [
  { index: true, element: <OverviewPage /> },
  { path: "positions", element: <PositionsPage /> },
  { path: "positions/:id", element: <PositionPage /> },
  { path: "what-if", element: <WhatIfPage /> },
  { path: "limits", element: <LimitsPage /> },
  { path: "changes", element: <ChangesPage /> },
  { path: "files", element: <FilesPage /> },
  { path: "files/:id", element: <FilePage /> },
  { path: "held", element: <HeldPage /> },
];

const router = createBrowserRouter([
  {
    element: <Site />,
    children: [
      { path: "/", element: <LandingPage /> },
      { path: "/sample", element: <BookLayout key="sample" base="/sample" />, children: portfolio },
      {
        path: "/book",
        element: <BookLayout key="book" base="/book" />,
        children: [...portfolio, { path: "import", element: <ImportPage /> }],
      },
      { path: "/signup", element: <SignUpPage /> },
      { path: "/login", element: <LogInPage /> },
      { path: "/recover", element: <RecoverPage /> },
      { path: "/settings", element: <SettingsPage /> },
      { path: "/how", element: <HowPage /> },
      { path: "/developers", element: <DevelopersPage /> },
      { path: "/privacy", element: <PrivacyPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <SessionProvider>
      <RouterProvider router={router} />
    </SessionProvider>
  </StrictMode>,
);
