import "@fontsource-variable/encode-sans";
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
import { AssistantsPage, FeaturesPage } from "./pages/product";
import { PositionPage, PositionsPage } from "./pages/positions";
import { SettingsPage } from "./pages/settings";
import { WhatIfPage } from "./pages/what-if";
import { listenForPresses } from "./press";
import { SessionProvider, useSession } from "./session";
import { Shell } from "./shell";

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
        <Link className="narrow-hide" to="/features">
          What it does
        </Link>
        <Link className="narrow-hide" to="/assistants">
          AI assistants
        </Link>
        {me && (
          <button type="button" className="link" onClick={() => void post("/auth/logout").finally(check)}>
            Log out
          </button>
        )}
        {me === null && accounts && <Link to="/login">Log in</Link>}
        {me === null && accounts && (
          <Link className="button" to="/signup">
            Sign up
          </Link>
        )}
      </nav>
    </header>
  );
}

/** Goes to the part of a page named after the # in its address, once that part has loaded. */
function useAnchors() {
  const { hash, pathname } = useLocation();
  useEffect(() => {
    if (!hash) return;
    const go = setTimeout(() => document.getElementById(hash.slice(1))?.scrollIntoView(), 150);
    return () => clearTimeout(go);
  }, [hash, pathname]);
}

function Site() {
  useAnchors();
  return (
    <>
      <Header />
      <Outlet />
      <footer className="foot">
        <div>
          <Link className="name" to="/">
            Unsum
          </Link>
          <p>A calculator, not financial advice.</p>
        </div>
        <nav aria-label="Product">
          <h2>Product</h2>
          <Link to="/sample">Sample account</Link>
          <Link to="/features">What it does and does not</Link>
          <Link to="/how">How it is worked out</Link>
          <Link to="/privacy">Privacy</Link>
        </nav>
        <nav aria-label="Developers">
          <h2>Developers</h2>
          <Link to="/assistants">AI assistants (MCP)</Link>
          <Link to="/developers">API guide</Link>
          <a href="https://github.com/MChakrabartyy/provenance1.0">Source code</a>
        </nav>
      </footer>
      <ScrollRestoration />
    </>
  );
}

function App() {
  useAnchors();
  return (
    <>
      <Outlet />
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
      { path: "/signup", element: <SignUpPage /> },
      { path: "/login", element: <LogInPage /> },
      { path: "/recover", element: <RecoverPage /> },
      { path: "/features", element: <FeaturesPage /> },
      { path: "/assistants", element: <AssistantsPage /> },
      { path: "/how", element: <HowPage /> },
      { path: "/developers", element: <DevelopersPage /> },
      { path: "/privacy", element: <PrivacyPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
  {
    element: <App />,
    children: [
      { path: "/sample", element: <BookLayout key="sample" base="/sample" />, children: portfolio },
      {
        path: "/book",
        element: <BookLayout key="book" base="/book" />,
        children: [...portfolio, { path: "import", element: <ImportPage /> }],
      },
      {
        path: "/settings",
        element: (
          <Shell base="/book">
            <SettingsPage />
          </Shell>
        ),
      },
    ],
  },
]);

listenForPresses();

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <SessionProvider>
      <RouterProvider router={router} />
    </SessionProvider>
  </StrictMode>,
);
