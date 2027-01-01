import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { Empty, ErrorBanner, Loading } from "./States.jsx";

const ISSUE_TYPES = {
  missing_required_field: "Missing or invalid field",
  duplicate_item: "Duplicate",
  uom_mismatch: "Unit of measure",
  unspsc_not_accepted: "UNSPSC code",
  price_outlier: "Price outlier",
  description_quality: "Description",
};

const percent = (rate) => (rate === null || rate === undefined ? "–" : `${(rate * 100).toFixed(1)}%`);

function UploadForm({ catalogId, onUploaded, compact }) {
  const [file, setFile] = useState(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const input = useRef(null);

  const submit = async (event) => {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const result = catalogId ? await api.addVersion(catalogId, file) : await api.createCatalog(file, name);
      sessionStorage.setItem(`buyready.upload.${result.catalog_id}`, JSON.stringify(result));
      setFile(null);
      if (input.current) input.current.value = "";
      await onUploaded(result.catalog_id, result);
    } catch (e) {
      setError(e.status === 422 ? new Error(`File rejected: ${e.message}`) : e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className={compact ? "upload upload-compact" : "upload"} onSubmit={submit}>
      {!catalogId && (
        <label className="field">
          <span>Catalog name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Office supplies 2027" />
        </label>
      )}
      <label className="field">
        <span>{catalogId ? "Corrected CSV (creates a new version)" : "Catalog CSV"}</span>
        <input ref={input} type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] || null)} />
      </label>
      <button className="btn btn-primary" disabled={!file || busy}>
        {busy ? "Uploading…" : catalogId ? "Upload new version" : "Upload catalog"}
      </button>
      <ErrorBanner error={error} />
    </form>
  );
}

function Changes({ result }) {
  const [open, setOpen] = useState(null);
  if (!result?.changes) return null;
  const { counts } = result.changes;
  const groups = [
    ["resolved", "fixed by this upload", "good"],
    ["remaining", "still open", "neutral"],
    ["new", "new in this version", "bad"],
  ];
  return (
    <section className="panel changes">
      <div className="changes-head">
        <h3>
          Version {result.version_number} compared with version {result.version_number - 1}
        </h3>
        <span className="muted">open issues before and after the upload</span>
        {result.carried_over_fixes > 0 && (
          <span className="muted">{result.carried_over_fixes} accepted fixes carried over</span>
        )}
      </div>
      <div className="change-pills">
        {groups.map(([key, label, tone]) => (
          <button
            key={key}
            className={`pill pill-${tone} ${open === key ? "active" : ""}`}
            onClick={() => setOpen(open === key ? null : key)}
            disabled={!counts[key]}
          >
            <strong>{counts[key]}</strong> {label}
          </button>
        ))}
      </div>
      {open && (
        <ul className="change-list">
          {result.changes[open].map((issue) => (
            <li key={issue.fingerprint}>
              <span className="mono">Line {issue.line_number}</span> · {issue.supplier_part_id} · {issue.message}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function IssueRow({ issue, onDismissed }) {
  const [dismissing, setDismissing] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const dismiss = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.dismiss(issue.id, reason);
      await onDismissed();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };

  return (
    <>
      <tr>
        <td className="mono">{issue.line_number}</td>
        <td className="mono">{issue.supplier_part_id}</td>
        <td className="description-cell">{issue.description}</td>
        <td>
          <div className="issue-type">{ISSUE_TYPES[issue.issue_type] || issue.issue_type}</div>
          <div className="issue-message">{issue.message}</div>
        </td>
        <td>
          <span className={`badge badge-${issue.severity}`}>{issue.severity}</span>
        </td>
        <td>
          {issue.status === "open" && issue.dismissible ? (
            !dismissing && (
              <button className="btn btn-small" onClick={() => setDismissing(true)}>
                Dismiss
              </button>
            )
          ) : (
            <span className="muted">{issue.status === "open" ? "Fix in data" : issue.status}</span>
          )}
        </td>
      </tr>
      {dismissing && (
        <tr className="dismiss-row">
          <td colSpan={6}>
            <div className="dismiss-form">
              <input
                autoFocus
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Why is this a false flag? (required)"
                aria-label="Reason for dismissing"
              />
              <button className="btn btn-small btn-primary" disabled={!reason.trim() || busy} onClick={dismiss}>
                {busy ? "Dismissing…" : "Confirm dismiss"}
              </button>
              <button className="btn btn-small btn-ghost" onClick={() => setDismissing(false)}>
                Cancel
              </button>
              <ErrorBanner error={error} />
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

function Issues({ catalogId, onChanged }) {
  const [filters, setFilters] = useState({ issue_type: "", severity: "", status: "open" });
  const [issues, setIssues] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
      setIssues(await api.issues(catalogId, params));
    } catch (e) {
      setError(e);
    }
  }, [catalogId, filters]);

  useEffect(() => {
    setIssues(null);
    load();
  }, [load]);

  const set = (key) => (e) => setFilters({ ...filters, [key]: e.target.value });

  return (
    <section className="panel">
      <div className="panel-head">
        <h3>Issues</h3>
        <div className="filters">
          <select value={filters.issue_type} onChange={set("issue_type")} aria-label="Issue type">
            <option value="">All types</option>
            {Object.entries(ISSUE_TYPES).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <select value={filters.severity} onChange={set("severity")} aria-label="Severity">
            <option value="">All severities</option>
            <option value="error">Errors</option>
            <option value="warning">Warnings</option>
          </select>
          <select value={filters.status} onChange={set("status")} aria-label="Status">
            <option value="open">Open</option>
            <option value="dismissed">Dismissed</option>
            <option value="resolved">Fixed by accepted suggestion</option>
            <option value="all">All statuses</option>
          </select>
        </div>
      </div>
      <ErrorBanner error={error} onRetry={load} />
      {issues === null && !error ? (
        <Loading label="Loading issues…" />
      ) : issues && issues.length === 0 ? (
        <Empty title="No issues match these filters">
          {filters.status === "open" && !filters.issue_type && !filters.severity
            ? "Every item passed the checks."
            : "Try a different type, severity or status."}
        </Empty>
      ) : (
        issues && (
          <table className="table">
            <thead>
              <tr>
                <th>Line</th>
                <th>Part ID</th>
                <th>Description (as uploaded)</th>
                <th>Issue</th>
                <th>Severity</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {issues.map((issue) => (
                <IssueRow
                  key={issue.id}
                  issue={issue}
                  onDismissed={async () => {
                    await Promise.all([load(), onChanged()]);
                  }}
                />
              ))}
            </tbody>
          </table>
        )
      )}
    </section>
  );
}

export default function UploadIssues({ catalogId, catalog, onUploaded, onChanged, pending }) {
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState(null);
  const [lastUpload, setLastUpload] = useState(null);

  useEffect(() => {
    const saved = catalogId && sessionStorage.getItem(`buyready.upload.${catalogId}`);
    setLastUpload(saved ? JSON.parse(saved) : null);
  }, [catalogId, catalog?.active_version_id]);

  if (!catalogId) {
    return (
      <div className="stack">
        <section className="panel">
          <h2>Upload a supplier catalog</h2>
          <p className="muted">
            BuyReady checks every row against the buyer's rules and shows what blocks items from being buy-ready.
            Need the format? <a href="/api/template.csv">Download the CSV template</a>.
          </p>
          <UploadForm catalogId={null} onUploaded={onUploaded} />
        </section>
      </div>
    );
  }
  if (!catalog) return <Loading label="Loading catalog…" />;

  const version = catalog.versions.find((v) => v.id === catalog.active_version_id);
  const stats = catalog.issues;

  const download = async () => {
    setDownloading(true);
    setDownloadError(null);
    try {
      await api.downloadCsv(catalogId);
    } catch (e) {
      setDownloadError(e);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="stack">
      <section className="panel catalog-head">
        <div>
          <h2>{catalog.name}</h2>
          <p className="muted">
            Version {version.version_number} of {catalog.versions.length} · {version.filename} · {version.row_count}{" "}
            rows · {version.currency}
          </p>
        </div>
        <div className="head-actions">
          <button className="btn" onClick={download} disabled={downloading}>
            {downloading ? "Preparing…" : "Download corrected CSV"}
          </button>
        </div>
        <UploadForm catalogId={catalogId} onUploaded={onUploaded} compact />
        <ErrorBanner error={downloadError} />
      </section>

      <section className="stats">
        <div className="stat stat-main">
          <span className="stat-label">Buy-ready rate</span>
          <span className="stat-value">{percent(catalog.buy_ready.rate)}</span>
          <span className="stat-sub">
            {catalog.buy_ready.buy_ready_items} of {catalog.buy_ready.items} items have no open errors
          </span>
        </div>
        <div className="stat">
          <span className="stat-label">Open errors</span>
          <span className="stat-value tone-bad">{stats.open_errors}</span>
          <span className="stat-sub">block buying</span>
        </div>
        <div className="stat">
          <span className="stat-label">Open warnings</span>
          <span className="stat-value tone-warn">{stats.open_warnings}</span>
          <span className="stat-sub">worth a look</span>
        </div>
        <div className="stat">
          <span className="stat-label">Dismissed</span>
          <span className="stat-value">{stats.dismissed}</span>
          <span className="stat-sub">false flags, with reasons</span>
        </div>
        <div className="stat">
          <span className="stat-label">Fixed in BuyReady</span>
          <span className="stat-value tone-good">{stats.resolved}</span>
          <span className="stat-sub">by accepted suggestions, this version</span>
        </div>
      </section>

      {pending > 0 && (
        <a className="banner banner-info" href={`#/catalog/${catalogId}/review`}>
          {pending} AI suggestion{pending === 1 ? "" : "s"} waiting for review. Nothing changes until someone accepts
          it. Open the review queue →
        </a>
      )}

      {lastUpload?.version_id === catalog.active_version_id && <Changes result={lastUpload} />}

      <Issues key={catalog.active_version_id} catalogId={catalogId} onChanged={onChanged} />
    </div>
  );
}
