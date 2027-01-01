import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { ErrorBanner, Loading } from "./States.jsx";

const GROUPS = [
  ["north_star", "North star"],
  ["input", "Input metrics"],
  ["guardrail", "Guardrails"],
];

function Fraction({ m }) {
  if (!m.numerator) return null;
  return (
    <div className="fraction">
      <span>
        Numerator: {m.numerator.label} <strong>{m.numerator.value}</strong>
      </span>
      <span>
        Denominator: {m.denominator.label} <strong>{m.denominator.value}</strong>
      </span>
    </div>
  );
}

function Breakdown({ m }) {
  const rows = m.breakdown;
  if (!rows?.length) return null;
  const columns = Object.keys(rows[0]);
  return (
    <table className="table table-compact">
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c}>{c.replaceAll("_", " ")}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            {columns.map((c) => (
              <td key={c}>{String(r[c] ?? "")}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function MetricCard({ m }) {
  const empty = m.value === null || m.kind === "planned";
  const tone = m.id === "unreviewed_ai_changes" ? (m.ok ? "tone-good" : "tone-bad") : "";
  return (
    <article className={`metric ${m.kind === "planned" ? "metric-planned" : ""} ${m.kind === "table" || m.wide ? "metric-wide" : ""}`}>
      <div className="metric-head">
        <h3>
          {m.name}
          {m.eval_label && <span className="eval-badge">{m.eval_label}</span>}
        </h3>
        <span className={`metric-value ${empty ? "metric-empty" : ""} ${tone}`}>{m.display}</span>
      </div>
      <p className="metric-def">{m.definition}</p>
      <Fraction m={m} />
      <div className="metric-meta">
        <span>Window: {m.window}</span>
        <span>Source: {m.source}</span>
      </div>
      <Breakdown m={m} />
    </article>
  );
}

function Spend({ s }) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h3>AI spend</h3>
        <span className="muted small">
          {s.window} · prices checked {s.prices_checked_on}
        </span>
      </div>
      <div className="stats stats-spend">
        <div className="stat">
          <span className="stat-label">Model calls</span>
          <span className="stat-value">{s.calls}</span>
          <span className="stat-sub">
            {Object.entries(s.outcomes)
              .map(([k, v]) => `${v} ${k}`)
              .join(" · ") || "none yet"}
          </span>
        </div>
        <div className="stat">
          <span className="stat-label">Tokens</span>
          <span className="stat-value">{(s.input_tokens + s.output_tokens).toLocaleString()}</span>
          <span className="stat-sub">
            {s.input_tokens.toLocaleString()} in · {s.output_tokens.toLocaleString()} out
          </span>
        </div>
        <div className="stat">
          <span className="stat-label">Estimated cost</span>
          <span className="stat-value">${s.estimated_cost_usd}</span>
          <span className="stat-sub">${s.charged_to_budget_usd} charged to the budget</span>
        </div>
        <div className="stat stat-main">
          <span className="stat-label">Budget left</span>
          <span className="stat-value">${s.budget.remaining_usd}</span>
          <span className="stat-sub">
            of ${s.budget.budget_usd} (LLM_BUDGET_USD), all time
          </span>
        </div>
      </div>
      {s.by_model.length > 0 && (
        <table className="table table-compact">
          <thead>
            <tr>
              <th>Model</th>
              <th>Calls</th>
              <th>Input tokens</th>
              <th>Output tokens</th>
              <th>Estimated cost</th>
              <th>Charged to budget</th>
            </tr>
          </thead>
          <tbody>
            {s.by_model.map((m) => (
              <tr key={m.model}>
                <td className="mono">{m.model}</td>
                <td>{m.calls}</td>
                <td>{m.input_tokens}</td>
                <td>{m.output_tokens}</td>
                <td>${m.estimated_cost_usd}</td>
                <td>${m.charged_to_budget_usd}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="muted small">{s.note} The offline baseline is free and is not recorded here.</p>
    </section>
  );
}

export default function Metrics() {
  const [window_, setWindow] = useState("all");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await api.metrics(window_));
    } catch (e) {
      setError(e);
    }
  }, [window_]);

  useEffect(() => {
    load();
  }, [load]);

  if (!data) return error ? <ErrorBanner error={error} onRetry={load} /> : <Loading label="Loading metrics…" />;
  const { data_source: source } = data;

  return (
    <div className="stack">
      {source.demo && (
        <div className="demo-label" role="note">
          <strong>{source.label}</strong>
          <ul>
            {source.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
      )}
      <section className="panel queue-head">
        <div>
          <h2>Metrics</h2>
          <p className="muted">
            Computed from the event log and the current catalog state. A metric with no denominator shows “no data
            yet” instead of 0%.
          </p>
        </div>
        <select value={window_} onChange={(e) => setWindow(e.target.value)} aria-label="Time window">
          <option value="all">All time</option>
          <option value="30d">Last 30 days</option>
          <option value="7d">Last 7 days</option>
        </select>
      </section>
      <ErrorBanner error={error} onRetry={load} />

      {GROUPS.map(([group, title]) => (
        <section key={group} className="metric-group">
          <h3 className="group-title">{title}</h3>
          <div className="metrics">
            {data.metrics
              .filter((m) => m.group === group)
              .map((m) => (
                <MetricCard key={m.id} m={m} />
              ))}
          </div>
        </section>
      ))}

      <Spend s={data.ai_spend} />
    </div>
  );
}
