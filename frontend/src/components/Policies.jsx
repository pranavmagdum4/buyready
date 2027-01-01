import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { Empty, ErrorBanner, Loading } from "./States.jsx";

function ClassSelect({ classes, value, onChange }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} aria-label="UNSPSC class">
      <option value="">Choose a class…</option>
      {classes.map((c) => (
        <option key={c.unspsc_class} value={c.unspsc_class}>
          {c.unspsc_class} · {c.examples.join(", ")}
        </option>
      ))}
    </select>
  );
}

export default function Policies({ role }) {
  const [policy, setPolicy] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [globalAmount, setGlobalAmount] = useState("");
  const [pref, setPref] = useState({ cls: "", supplier: "" });
  const [override, setOverride] = useState({ cls: "", amount: "" });
  const canEdit = role === "policy_owner";

  const load = useCallback(async () => {
    try {
      const body = await api.policies();
      setPolicy(body);
      setGlobalAmount(body.thresholds.global);
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (fn, message) => {
    setError(null);
    setNotice(null);
    try {
      await fn();
      setNotice(message);
      await load();
      return true;
    } catch (e) {
      setError(e);
      return false;
    }
  };

  if (!policy) return error ? <ErrorBanner error={error} onRetry={load} /> : <Loading label="Loading policy…" />;

  return (
    <div className="stack">
      <section className="panel">
        <h2>Buying policy</h2>
        <p className="muted">
          A preferred supplier per UNSPSC class and spend thresholds. A line total above its threshold needs
          approval; exactly at the threshold is within policy. A class threshold replaces the global one for that
          class. {policy.currency_note}
        </p>
        {!canEdit && (
          <div className="banner banner-warn">
            Read-only. Switch the role to Procurement policy owner to change policy.
          </div>
        )}
      </section>

      {notice && <div className="banner banner-good">{notice}</div>}
      <ErrorBanner error={error} />

      <div className="policy-grid">
        <section className="panel">
          <h3>Spend thresholds</h3>
          <form
            className="inline-form"
            onSubmit={(e) => {
              e.preventDefault();
              act(() => api.setThreshold("global", globalAmount.trim()), "Global threshold saved.");
            }}
          >
            <label className="field">
              Global threshold (per request line)
              <input value={globalAmount} onChange={(e) => setGlobalAmount(e.target.value)} disabled={!canEdit} />
            </label>
            {canEdit && <button className="btn btn-primary">Save</button>}
          </form>

          <h4>Class overrides</h4>
          {policy.thresholds.per_class.length === 0 ? (
            <p className="muted small">None. Every class uses the global threshold.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>UNSPSC class</th>
                  <th>Threshold</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {policy.thresholds.per_class.map((t) => (
                  <tr key={t.unspsc_class}>
                    <td className="mono">{t.unspsc_class}</td>
                    <td>{t.amount}</td>
                    <td>
                      {canEdit && (
                        <button
                          className="btn btn-small btn-ghost"
                          onClick={() => act(() => api.removeThreshold(t.unspsc_class), "Override removed.")}
                        >
                          Remove
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {canEdit && (
            <form
              className="inline-form"
              onSubmit={async (e) => {
                e.preventDefault();
                const ok = await act(() => api.setThreshold(override.cls, override.amount.trim()), "Override saved.");
                if (ok) setOverride({ cls: "", amount: "" });
              }}
            >
              <ClassSelect classes={policy.classes} value={override.cls} onChange={(cls) => setOverride({ ...override, cls })} />
              <input
                placeholder="Amount, e.g. 250.00"
                value={override.amount}
                onChange={(e) => setOverride({ ...override, amount: e.target.value })}
                aria-label="Override amount"
              />
              <button className="btn" disabled={!override.cls || !override.amount.trim()}>
                Add override
              </button>
            </form>
          )}
        </section>

        <section className="panel">
          <h3>Preferred suppliers</h3>
          {policy.preferred.length === 0 ? (
            <Empty title="No preferred suppliers yet">Search ranks contracted items first either way.</Empty>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>UNSPSC class</th>
                  <th>Preferred supplier</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {policy.preferred.map((p) => (
                  <tr key={p.unspsc_class}>
                    <td className="mono">{p.unspsc_class}</td>
                    <td>
                      {p.supplier_name || <span className="muted">not in an active catalog</span>}{" "}
                      <span className="mono muted">{p.supplier_id}</span>
                    </td>
                    <td>
                      {canEdit && (
                        <button
                          className="btn btn-small btn-ghost"
                          onClick={() => act(() => api.removePreferred(p.unspsc_class), "Preferred supplier removed.")}
                        >
                          Remove
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {canEdit && (
            <form
              className="inline-form"
              onSubmit={async (e) => {
                e.preventDefault();
                const ok = await act(() => api.setPreferred(pref.cls, pref.supplier), "Preferred supplier saved.");
                if (ok) setPref({ cls: "", supplier: "" });
              }}
            >
              <ClassSelect classes={policy.classes} value={pref.cls} onChange={(cls) => setPref({ ...pref, cls })} />
              <select value={pref.supplier} onChange={(e) => setPref({ ...pref, supplier: e.target.value })} aria-label="Supplier">
                <option value="">Choose a supplier…</option>
                {policy.suppliers.map((s) => (
                  <option key={s.supplier_id} value={s.supplier_id}>
                    {s.supplier_name} ({s.supplier_id})
                  </option>
                ))}
              </select>
              <button className="btn" disabled={!pref.cls || !pref.supplier}>
                Set preferred
              </button>
            </form>
          )}
        </section>
      </div>
    </div>
  );
}
