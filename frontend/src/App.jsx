import { useCallback, useEffect, useState } from "react";
import { api, getRole, ROLES, setRole } from "./api.js";
import UploadIssues from "./components/UploadIssues.jsx";
import ReviewQueue from "./components/ReviewQueue.jsx";
import { ErrorBanner, Loading } from "./components/States.jsx";

// Routes: #/new, #/catalog/<id>/issues, #/catalog/<id>/review
function parseHash() {
  const match = /^#\/catalog\/(\d+)\/(issues|review)/.exec(window.location.hash);
  return match ? { catalogId: Number(match[1]), screen: match[2] } : { catalogId: null, screen: "issues" };
}

function go(catalogId, screen = "issues") {
  window.location.hash = catalogId ? `#/catalog/${catalogId}/${screen}` : "#/new";
}

export default function App() {
  const [route, setRoute] = useState(parseHash);
  const [role, setRoleState] = useState(getRole);
  const [catalogs, setCatalogs] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [pending, setPending] = useState(0);
  const [error, setError] = useState(null);

  useEffect(() => {
    const onHash = () => setRoute(parseHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const loadCatalogs = useCallback(async () => {
    setError(null);
    try {
      const list = await api.catalogs();
      setCatalogs(list);
      // With no catalog chosen, open the most recent one.
      if (!window.location.hash && list.length) go(list[list.length - 1].id);
    } catch (e) {
      setError(e);
    }
  }, []);

  const refreshCatalog = useCallback(async () => {
    if (!route.catalogId) return setCatalog(null);
    try {
      const [detail, queue] = await Promise.all([
        api.catalog(route.catalogId),
        api.suggestions(route.catalogId, { status: "pending" }),
      ]);
      setCatalog(detail);
      setPending(queue.counts.pending || 0);
    } catch (e) {
      setError(e);
    }
  }, [route.catalogId]);

  useEffect(() => {
    loadCatalogs();
  }, [loadCatalogs]);

  useEffect(() => {
    setCatalog(null);
    refreshCatalog();
  }, [refreshCatalog]);

  const onUploaded = async (catalogId) => {
    await loadCatalogs();
    if (catalogId === route.catalogId) await refreshCatalog();
    else go(catalogId);
  };

  const changeRole = (value) => {
    setRole(value);
    setRoleState(value);
  };

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">BR</span>
          <span className="brand-name">BuyReady</span>
        </div>

        <label className="catalog-picker">
          <span className="sr-only">Catalog</span>
          <select
            value={route.catalogId ?? "new"}
            onChange={(e) => (e.target.value === "new" ? go(null) : go(Number(e.target.value), route.screen))}
          >
            {(catalogs || []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
            <option value="new">+ New catalog</option>
          </select>
        </label>

        {route.catalogId && (
          <nav className="tabs" aria-label="Screens">
            <a className={route.screen === "issues" ? "tab active" : "tab"} href={`#/catalog/${route.catalogId}/issues`}>
              Upload &amp; issues
            </a>
            <a className={route.screen === "review" ? "tab active" : "tab"} href={`#/catalog/${route.catalogId}/review`}>
              Review queue {pending > 0 && <span className="count">{pending}</span>}
            </a>
          </nav>
        )}

        <label className="role-picker" title="Roles are simulated for the demo. There is no login.">
          <span className="role-label">Acting as</span>
          <select value={role} onChange={(e) => changeRole(e.target.value)}>
            {ROLES.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label}
              </option>
            ))}
          </select>
          <span className="role-note">simulated · no login</span>
        </label>
      </header>

      <main className="content">
        <ErrorBanner error={error} onRetry={loadCatalogs} />
        {catalogs === null && !error ? (
          <Loading label="Loading catalogs…" />
        ) : route.screen === "review" && route.catalogId ? (
          <ReviewQueue catalogId={route.catalogId} onChanged={refreshCatalog} />
        ) : (
          <UploadIssues
            catalogId={route.catalogId}
            catalog={catalog}
            onUploaded={onUploaded}
            onChanged={refreshCatalog}
            pending={pending}
          />
        )}
      </main>
    </div>
  );
}
