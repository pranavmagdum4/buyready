import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import Diff from "./Diff.jsx";
import { Empty, ErrorBanner, Loading } from "./States.jsx";

const KIND_LABEL = { unspsc: "UNSPSC code", description: "Description" };
const NO_MATCH = {
  unspsc: "No suitable code on the accepted list",
  description: "No clearer description suggested",
};
const CONFIDENCE_LABEL = {
  match_score: {
    name: "Match score",
    help: "Keyword-overlap heuristic from the offline baseline. It ranks suggestions; it is not a probability.",
  },
  model_confidence: {
    name: "Model-reported confidence",
    help: "Self-reported by the model and not calibrated. The evals will measure how far to trust it.",
  },
};

function show(value) {
  return value === "" || value === null || value === undefined ? <span className="muted">(blank)</span> : value;
}

function Confidence({ value, kind, hasValue }) {
  const label = CONFIDENCE_LABEL[kind];
  if (value === null || value === undefined) return null;
  // The baseline's keyword score means nothing when it found no match, so it isn't shown.
  if (!hasValue && kind === "match_score") return null;
  const pct = Math.round(value * 100);
  return (
    <div className="confidence" title={label.help}>
      <div className="confidence-head">
        <span>{label.name}</span>
        <strong>{kind === "match_score" ? value.toFixed(2) : `${pct}%`}</strong>
        {hasValue && value < 0.5 && <span className="badge badge-low">Low confidence</span>}
      </div>
      <div className="bar" aria-hidden="true">
        <span style={{ width: `${pct}%` }} className={value < 0.5 ? "bar-low" : ""} />
      </div>
    </div>
  );
}

function SuggestionCard({ s, onDecided }) {
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const decide = async (action) => {
    setBusy(true);
    setError(null);
    try {
      const result = action === "accept" ? await api.accept(s.id) : await api.reject(s.id, reason);
      await onDecided(s, action, result);
    } catch (e) {
      setError(e.status === 409 ? new Error(`Not applied: ${e.message}`) : e);
      setBusy(false);
      if (e.status === 409) await onDecided(s, "conflict");
    }
  };

  const changed = s.current_value !== s.original_value;
  const label = (value, title) =>
    s.kind === "unspsc" && title ? (
      <>
        {show(value)} <span className="code-title">{title}</span>
      </>
    ) : (
      show(value)
    );

  return (
    <article className={`card card-${s.status}`}>
      <header className="card-head">
        <span className="mono">
          Line {s.item.line_number} · {s.item.supplier_part_id}
        </span>
        <span className="kind">{KIND_LABEL[s.kind]}</span>
        {s.status !== "pending" && <span className={`badge badge-status-${s.status}`}>{s.status.replace("_", " ")}</span>}
      </header>

      {s.kind === "unspsc" && <p className="item-desc">{s.item.description}</p>}

      <dl className="values">
        <dt>Supplier's original</dt>
        <dd>{label(s.original_value)}</dd>
        <dt>Current</dt>
        <dd>{changed ? label(s.current_value, s.current_label) : <span className="muted">same as original</span>}</dd>
        <dt>Suggested</dt>
        <dd className="suggested">
          {s.status === "no_match" ? (
            <span className="no-match">{NO_MATCH[s.kind]}</span>
          ) : s.status === "invalid" ? (
            <span className="no-match">Discarded: {s.invalid_reason}</span>
          ) : (
            <>
              <Diff before={s.based_on_value} after={s.suggested_value} />
              {s.suggested_label && <span className="code-title">{s.suggested_label}</span>}
            </>
          )}
        </dd>
      </dl>

      <Confidence value={s.confidence} kind={s.confidence_kind} hasValue={s.suggested_value !== null} />
      {s.rationale && <p className="rationale">{s.rationale}</p>}
      <p className="provenance">
        {s.provider} · {s.model} · prompt {s.prompt_version}
        {s.reused_from_id && " · reused from an earlier version, same input"}
      </p>

      {s.status === "pending" && s.stale && (
        <div className="banner banner-warn">The item changed after this suggestion was made, so it can't be applied.</div>
      )}
      {s.status === "pending" && !s.stale && (
        <div className="actions">
          {!rejecting ? (
            <>
              <button className="btn btn-primary" disabled={busy} onClick={() => decide("accept")}>
                Accept
              </button>
              <button className="btn" disabled={busy} onClick={() => setRejecting(true)}>
                Reject
              </button>
            </>
          ) : (
            <div className="dismiss-form">
              <input
                autoFocus
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Reason (optional)"
                aria-label="Reason for rejecting"
              />
              <button className="btn btn-small btn-danger" disabled={busy} onClick={() => decide("reject")}>
                Confirm reject
              </button>
              <button className="btn btn-small btn-ghost" onClick={() => setRejecting(false)}>
                Cancel
              </button>
            </div>
          )}
        </div>
      )}
      {(s.status === "accepted" || s.status === "rejected") && (
        <p className="muted decided">
          {s.status === "accepted" ? "Accepted" : "Rejected"} by {s.decided_by?.replaceAll("_", " ")}
          {s.decision_reason && `: “${s.decision_reason}”`}
        </p>
      )}
      <ErrorBanner error={error} />
    </article>
  );
}

function ConfirmRun({ preview, message, onConfirm, onCancel, busy }) {
  const p = preview;
  return (
    <div className="panel confirm" role="dialog" aria-label="Confirm paid run">
      <h3>Confirm a paid model run</h3>
      {message && <p className="muted">{message}</p>}
      <dl className="values">
        <dt>Items to ask about</dt>
        <dd>
          <strong>{p.items_to_request}</strong>
          {p.over_limit > 0 && <span className="muted"> ({p.over_limit} more left for later runs; limit {p.limit})</span>}
          {p.already_answered > 0 && <span className="muted"> · {p.already_answered} already answered, not re-sent</span>}
        </dd>
        <dt>Model</dt>
        <dd className="mono">
          {p.provider} · {p.model}
        </dd>
        <dt>Estimated maximum</dt>
        <dd>
          <strong>${p.estimated_max_cost_usd}</strong>{" "}
          <span className="muted">worst case: every call uses its full output allowance</span>
        </dd>
        <dt>Budget left</dt>
        <dd>
          ${p.remaining_usd} of ${p.budget_usd}
          {!p.within_budget && <span className="tone-bad"> · the run will stop when the budget is reached</span>}
        </dd>
        <dt>Prices</dt>
        <dd className="muted">checked {p.prices_checked_on}</dd>
      </dl>
      <div className="actions">
        <button className="btn btn-primary" onClick={onConfirm} disabled={busy || p.items_to_request === 0}>
          {busy ? "Running…" : `Run for up to $${p.estimated_max_cost_usd}`}
        </button>
        <button className="btn btn-ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
    </div>
  );
}

function RunSummary({ run }) {
  if (!run) return null;
  const { created } = run;
  return (
    <div className="banner banner-info run-summary">
      <div>
        Asked <strong>{run.provider}</strong> ({run.model}) about {run.requested} item{run.requested === 1 ? "" : "s"}:{" "}
        {created.pending} suggestion{created.pending === 1 ? "" : "s"}, {created.no_match} no match, {created.invalid}{" "}
        discarded by validation.
        {run.skipped + run.reused > 0 && ` ${run.skipped + run.reused} already answered for the same input.`}
        {run.not_run_over_limit > 0 && ` ${run.not_run_over_limit} left for the next run (limit reached).`}
      </div>
      {run.paid && (
        <div>
          Estimated cost of this run <strong>${run.run_cost_usd}</strong> (confirmed maximum $
          {run.estimated_max_cost_usd}). Budget left ${run.remaining_usd} of ${run.budget_usd}.
        </div>
      )}
      {run.stopped_on_error && (
        <div className="tone-bad">
          Stopped: {run.stopped_on_error}. {run.not_run_after_error} item{run.not_run_after_error === 1 ? " was" : "s were"}{" "}
          not asked, because every call would fail the same way.
        </div>
      )}
      {run.budget_stopped && (
        <div className="tone-bad">
          Stopped before {run.not_run_budget} call{run.not_run_budget === 1 ? "" : "s"}: the next call's worst-case
          cost would exceed the budget left. Raise LLM_BUDGET_USD to continue.
        </div>
      )}
      {run.errors.length > 0 && (
        <ul className="run-errors">
          {run.errors.map((e) => (
            <li key={`${e.item_id}-${e.kind}`}>
              Line {e.line_number} ({KIND_LABEL[e.kind]}): {e.message}. Nothing was changed; run again to retry.
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function ReviewQueue({ catalogId, onChanged }) {
  const [filters, setFilters] = useState({ status: "open", kind: "", sort: "confidence_desc" });
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [run, setRun] = useState(null);
  const [generating, setGenerating] = useState(false);
  const [notice, setNotice] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
      setData(await api.suggestions(catalogId, params));
    } catch (e) {
      setError(e);
    }
  }, [catalogId, filters]);

  useEffect(() => {
    setData(null);
    load();
  }, [load]);

  // Log suggestion_shown once per suggestion: only the ones never displayed before.
  useEffect(() => {
    const unseen = (data?.suggestions || []).filter((s) => !s.shown_at).map((s) => s.id);
    if (unseen.length) api.shown(unseen).catch(() => {});
  }, [data]);

  const [confirm, setConfirm] = useState(null); // { preview, message } while a paid run awaits a yes

  const run_ = async (maxCost) => {
    setGenerating(true);
    setError(null);
    try {
      setRun(await api.generate(catalogId, maxCost));
      setConfirm(null);
      await Promise.all([load(), onChanged()]);
    } catch (e) {
      // 428: the server's estimate is higher than what was confirmed, so it asks again.
      if (e.status === 428 && e.detail?.preview) setConfirm({ preview: e.detail.preview, message: e.message });
      else setError(e);
    } finally {
      setGenerating(false);
    }
  };

  const generate = async () => {
    setNotice(null);
    setRun(null);
    setError(null);
    try {
      const preview = await api.previewRun(catalogId);
      if (preview.requires_confirmation) setConfirm({ preview, message: null });
      else await run_(null);
    } catch (e) {
      setError(e);
    }
  };

  const onDecided = async (s, action, result) => {
    if (action === "accept") {
      const { buy_ready } = result;
      setNotice(
        `Accepted for line ${s.item.line_number}. Rules re-ran on the whole version: ` +
          `${buy_ready.buy_ready_items} of ${buy_ready.items} items are now buy-ready.`,
      );
    } else if (action === "reject") {
      setNotice(`Rejected for line ${s.item.line_number}. The item is unchanged.`);
    }
    await Promise.all([load(), onChanged()]);
  };

  const set = (key) => (e) => setFilters({ ...filters, [key]: e.target.value });
  const counts = data?.counts || {};

  return (
    <div className="stack">
      <section className="panel queue-head">
        <div>
          <h2>Review queue</h2>
          <p className="muted">
            Suggestions for items with UNSPSC or description issues. The model suggests; code validates; nothing
            changes until you accept.
          </p>
        </div>
        <button className="btn btn-primary" onClick={generate} disabled={generating || confirm !== null}>
          {generating ? "Generating…" : "Generate suggestions"}
        </button>
      </section>

      {confirm && (
        <ConfirmRun
          preview={confirm.preview}
          message={confirm.message}
          busy={generating}
          onConfirm={() => run_(confirm.preview.estimated_max_cost_usd)}
          onCancel={() => setConfirm(null)}
        />
      )}
      <RunSummary run={run} />
      {notice && <div className="banner banner-good">{notice}</div>}
      <ErrorBanner error={error} onRetry={load} />

      <div className="queue-toolbar">
        <div className="queue-counts">
          <span>{counts.pending || 0} pending</span>
          <span>{counts.no_match || 0} no match</span>
          <span>{counts.accepted || 0} accepted</span>
          <span>{counts.rejected || 0} rejected</span>
          <span>{counts.invalid || 0} discarded</span>
        </div>
        <div className="filters">
          <select value={filters.kind} onChange={set("kind")} aria-label="Suggestion type">
            <option value="">All types</option>
            <option value="unspsc">UNSPSC code</option>
            <option value="description">Description</option>
          </select>
          <select value={filters.status} onChange={set("status")} aria-label="Status">
            <option value="open">Open</option>
            <option value="accepted">Accepted</option>
            <option value="rejected">Rejected</option>
            <option value="invalid">Discarded</option>
            <option value="all">All</option>
          </select>
          <select value={filters.sort} onChange={set("sort")} aria-label="Sort">
            <option value="confidence_desc">Confidence: high to low</option>
            <option value="confidence_asc">Confidence: low to high</option>
          </select>
        </div>
      </div>

      {data === null && !error ? (
        <Loading label="Loading suggestions…" />
      ) : data && data.suggestions.length === 0 ? (
        <Empty title={filters.status === "open" ? "Nothing to review" : "No suggestions match these filters"}>
          {filters.status === "open" &&
            "Run Generate suggestions to ask for UNSPSC codes and clearer descriptions for flagged items."}
        </Empty>
      ) : (
        data && (
          <div className="cards">
            {data.suggestions.map((s) => (
              <SuggestionCard key={s.id} s={s} onDecided={onDecided} />
            ))}
          </div>
        )
      )}
    </div>
  );
}
