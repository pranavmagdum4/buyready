import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { Empty, ErrorBanner, Loading } from "./States.jsx";

const STATUS = {
  within_policy: { label: "Within policy", tone: "good" },
  needs_approval: { label: "Needs approval", tone: "warn" },
};

function Badges({ item }) {
  return (
    <span className="result-badges">
      {item.badges.map((b) => (
        <span key={b} className={`badge badge-${b.toLowerCase()}`}>
          {b}
        </span>
      ))}
    </span>
  );
}

function Price({ item }) {
  return (
    <span className="price">
      {item.currency} {item.unit_price}
      <span className="muted"> / {item.uom}</span>
    </span>
  );
}

function Result({ item, selected, onSelect }) {
  const [why, setWhy] = useState(false);
  return (
    <li className={`result ${selected ? "result-selected" : ""}`}>
      <div className="result-rank" title={`Tier ${item.tier}: ${item.tier_label}`}>
        {item.rank}
      </div>
      <div className="result-body">
        <div className="result-title">
          <strong>{item.short_name || item.description}</strong>
          <Badges item={item} />
        </div>
        {item.short_name && <div className="muted result-desc">{item.description}</div>}
        <div className="result-meta">
          <span>{item.supplier_name}</span>
          <span className="mono">{item.supplier_part_id}</span>
          {item.manufacturer && <span>{item.manufacturer}</span>}
          {item.lead_time_days && <span>{item.lead_time_days}-day lead time</span>}
        </div>
        <button className="link-btn" onClick={() => setWhy(!why)} aria-expanded={why}>
          {why ? "Hide why" : "Why this rank?"}
        </button>
        {why && (
          <ul className="why">
            {item.why.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
      </div>
      <div className="result-side">
        <Price item={item} />
        <button className={`btn btn-small ${selected ? "" : "btn-primary"}`} onClick={() => onSelect(item)}>
          {selected ? "Selected" : "Select"}
        </button>
      </div>
    </li>
  );
}

function Decision({ decision }) {
  if (!decision) return null;
  const status = STATUS[decision.status];
  return (
    <div className={`decision decision-${status.tone}`}>
      <div className="decision-head">
        <span className={`badge badge-${status.tone}`}>{status.label}</span>
        <strong>
          {decision.currency} {decision.line_total}
        </strong>
      </div>
      <div className="decision-reason">{decision.reason}</div>
    </div>
  );
}

function RequestPanel({ selection, onSwitch, onSearchAgain }) {
  const { item, preferred_alternatives: alternatives } = selection;
  const [quantity, setQuantity] = useState(1);
  const [current, setCurrent] = useState(item);
  const [decision, setDecision] = useState(null);
  const [error, setError] = useState(null);
  const [conflict, setConflict] = useState(null);
  const [submitted, setSubmitted] = useState(null);
  const [busy, setBusy] = useState(false);
  const valid = Number.isInteger(quantity) && quantity >= 1 && quantity <= 100000;

  useEffect(() => {
    setCurrent(item);
    setSubmitted(null);
    setConflict(null);
  }, [item]);

  // The decision shown before submission comes from the server, not from arithmetic in the browser.
  useEffect(() => {
    if (!valid) return setDecision(null);
    let live = true;
    const timer = setTimeout(async () => {
      try {
        const body = await api.previewRequest(current.item_id, quantity);
        if (live) {
          setDecision(body.decision);
          setError(null);
        }
      } catch (e) {
        if (!live) return;
        setDecision(null);
        if (e.status === 409) setConflict(e);
        else setError(e);
      }
    }, 200);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [current, quantity, valid]);

  const submit = async () => {
    setBusy(true);
    setError(null);
    setConflict(null);
    try {
      setSubmitted(await api.submitRequest(current.item_id, quantity, current.item_token));
    } catch (e) {
      if (e.status === 409) setConflict(e);
      else setError(e);
    } finally {
      setBusy(false);
    }
  };

  const useCurrent = () => {
    setCurrent(conflict.detail.current.item);
    setDecision(conflict.detail.current.decision);
    setConflict(null);
  };

  return (
    <aside className="panel request">
      <h3>Request</h3>
      <div className="request-item">
        <div>
          <strong>{current.short_name || current.description}</strong> <Badges item={current} />
        </div>
        <div className="muted">
          {current.supplier_name} · <span className="mono">{current.supplier_part_id}</span> · UNSPSC{" "}
          {current.unspsc_code}
        </div>
        <Price item={current} />
      </div>

      {alternatives.length > 0 && !submitted && (
        <div className="banner banner-info alt">
          <div>
            <strong>{alternatives[0].supplier_name}</strong> is the preferred supplier for class {current.unspsc_class}.
            Consider:
          </div>
          <ul>
            {alternatives.map((a) => (
              <li key={a.item_id}>
                <span>
                  {a.short_name || a.description} · {a.currency} {a.unit_price}/{a.uom}{" "}
                  <span className="muted small">({a.match})</span>
                </span>
                <button className="btn btn-small" onClick={() => onSwitch(a)}>
                  Switch
                </button>
              </li>
            ))}
          </ul>
          <div className="muted">You can keep your choice; the selection is logged either way.</div>
        </div>
      )}

      {submitted ? (
        <div className="banner banner-good submitted">
          <div>
            Request #{submitted.request_id} submitted:{" "}
            <strong>{STATUS[submitted.decision.status].label.toLowerCase()}</strong>.
          </div>
          <div>{submitted.decision.reason}.</div>
        </div>
      ) : (
        <>
          <label className="field">
            Quantity ({current.uom})
            <input
              type="number"
              min="1"
              max="100000"
              step="1"
              value={Number.isNaN(quantity) ? "" : quantity}
              onChange={(e) => setQuantity(e.target.value === "" ? NaN : Number(e.target.value))}
            />
          </label>
          {!valid && <p className="tone-bad small">Enter a whole number from 1 to 100,000.</p>}
          <Decision decision={decision} />
          <p className="muted small">
            Shown before you submit. The server recalculates price, total and approval when you submit.
          </p>
          <button className="btn btn-primary" onClick={submit} disabled={!valid || busy || !decision}>
            {busy ? "Submitting…" : "Submit request"}
          </button>
        </>
      )}

      {conflict && (
        <div className="banner banner-error conflict">
          <div>{conflict.message}</div>
          {conflict.code === "changed" && conflict.detail?.current ? (
            <button className="btn btn-small" onClick={useCurrent}>
              Use current details
            </button>
          ) : (
            <button className="btn btn-small" onClick={onSearchAgain}>
              Search again
            </button>
          )}
        </div>
      )}
      <ErrorBanner error={error} />
    </aside>
  );
}

export default function Search() {
  const [query, setQuery] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [selection, setSelection] = useState(null);
  const lastQuery = useRef("");

  const run = async (q = query) => {
    if (!q.trim()) return;
    setLoading(true);
    setError(null);
    setSelection(null);
    lastQuery.current = q;
    try {
      setData(await api.search(q));
    } catch (e) {
      setError(e);
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  const select = async (item) => {
    setError(null);
    try {
      setSelection(await api.select(item.item_id, lastQuery.current, item.rank ?? null));
    } catch (e) {
      setError(e);
    }
  };

  return (
    <div className="stack">
      <section className="panel">
        <h2>Search and request</h2>
        <p className="muted">
          Buy-ready items from the active version of every catalog. Contracted items rank first, then the preferred
          supplier for the item's UNSPSC class, then everything else.
        </p>
        <form
          className="search-form"
          onSubmit={(e) => {
            e.preventDefault();
            run();
          }}
        >
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g. ballpoint pen, copy paper, toner"
            aria-label="Search"
            autoFocus
          />
          <button className="btn btn-primary" disabled={!query.trim() || loading}>
            Search
          </button>
        </form>
      </section>

      <ErrorBanner error={error} />

      {loading ? (
        <Loading label="Searching…" />
      ) : (
        data && (
          <div className={selection ? "buy-layout" : ""}>
            <section className="panel">
              <div className="results-head">
                <strong>
                  {data.total} result{data.total === 1 ? "" : "s"} for “{data.query}”
                </strong>
                {data.total > 0 && (
                  <span className="muted">
                    {data.tiers.Contracted} contracted · {data.tiers["Preferred supplier"]} preferred ·{" "}
                    {data.tiers.Other} other
                  </span>
                )}
              </div>
              {data.total === 0 ? (
                <Empty title="No buy-ready items match">
                  Every word must match. Try fewer or different words. Items with open errors are not searchable
                  until the supplier fixes them.
                </Empty>
              ) : (
                <ol className="results">
                  {data.results.map((item) => (
                    <Result
                      key={item.item_id}
                      item={item}
                      selected={selection?.item.item_id === item.item_id}
                      onSelect={select}
                    />
                  ))}
                </ol>
              )}
              {data.total > data.results.length && (
                <p className="muted small">Showing the top {data.results.length}. Narrow the search to see others.</p>
              )}
            </section>
            {selection && (
              <RequestPanel
                key={selection.item.item_id}
                selection={selection}
                onSwitch={select}
                onSearchAgain={() => run(lastQuery.current)}
              />
            )}
          </div>
        )
      )}
    </div>
  );
}
