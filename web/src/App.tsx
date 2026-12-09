import { useEffect, useState } from "react";
import { AskPage } from "./pages/Ask";
import { DocumentsPage } from "./pages/Documents";
import { EvaluationPage } from "./pages/Evaluation";
import { AdminPage } from "./pages/Admin";
import { savedTheme, storeTheme, type Theme } from "./theme";

type Route = "ask" | "documents" | "evaluation" | "admin";

function currentRoute(): Route {
  const h = window.location.hash.replace(/^#\/?/, "").split("?")[0];
  return (["ask", "documents", "evaluation", "admin"] as Route[]).includes(h as Route)
    ? (h as Route)
    : "ask";
}

const LABELS: Record<Route, string> = {
  ask: "Ask",
  documents: "Documents",
  evaluation: "Evaluation",
  admin: "Admin",
};

export function App() {
  const [route, setRoute] = useState<Route>(currentRoute());
  const [theme, setTheme] = useState<Theme>(savedTheme());
  useEffect(() => {
    const on = () => setRoute(currentRoute());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  useEffect(() => {
    document.title = route === "ask" ? "AskTheRules" : `${LABELS[route]}, AskTheRules`;
  }, [route]);

  const flip = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    storeTheme(next);
    setTheme(next);
  };

  return (
    <div className="shell">
      <header className="rail">
        <a className="wordmark" href="#/ask" aria-label="AskTheRules home">
          <b>AskTheRules</b>
        </a>
        <nav className="nav" aria-label="Main">
          {(Object.keys(LABELS) as Route[]).map((r) => (
            <a key={r} href={`#/${r}`} aria-current={route === r ? "page" : undefined}>
              {LABELS[r]}
            </a>
          ))}
        </nav>
        <div className="rail-foot">
          <button type="button" className="text-link" onClick={flip}>
            {theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          </button>
          <span>Demo University, a fictional corpus</span>
        </div>
      </header>
      <main key={route} className="page">
        {route === "ask" && <AskPage />}
        {route === "documents" && <DocumentsPage />}
        {route === "evaluation" && <EvaluationPage />}
        {route === "admin" && <AdminPage />}
      </main>
      <footer className="page-foot">
        <span>Demo University, a fictional corpus</span>
        <button type="button" className="text-link" onClick={flip}>
          {theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
        </button>
      </footer>
    </div>
  );
}
