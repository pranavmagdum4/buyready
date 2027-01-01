// Thin client for the BuyReady API. Every request carries the simulated role (there is no login).

export const ROLES = [
  { id: "supplier_catalog_manager", label: "Supplier catalog manager" },
  { id: "policy_owner", label: "Procurement policy owner" },
  { id: "employee_buyer", label: "Employee buyer" },
];

let currentRole = localStorage.getItem("buyready.role") || "supplier_catalog_manager";

export function getRole() {
  return currentRole;
}

export function setRole(role) {
  currentRole = role;
  localStorage.setItem("buyready.role", role);
}

export class ApiError extends Error {
  constructor(status, message, code, detail) {
    super(message);
    this.status = status;
    this.code = code;
    this.detail = detail; // the structured detail, e.g. a cost preview (428) or the current item (409)
  }
}

async function request(path, { method = "GET", body, form } = {}) {
  const headers = { "X-Actor-Role": currentRole };
  let payload;
  if (form) payload = form;
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(`/api${path}`, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, "Can't reach the BuyReady API. Is the backend running on port 8000?");
  }
  if (!response.ok) {
    let detail = response.statusText;
    let code;
    let structured;
    try {
      const data = await response.json();
      if (typeof data.detail === "string") detail = data.detail;
      else if (data.detail?.message) {
        ({ message: detail, code } = data.detail);
        structured = data.detail;
      }
      else if (Array.isArray(data.detail)) detail = data.detail.map((d) => d.msg).join("; ");
    } catch {
      /* not JSON */
    }
    throw new ApiError(response.status, detail, code, structured);
  }
  const type = response.headers.get("content-type") || "";
  return type.includes("application/json") ? response.json() : response;
}

export const api = {
  catalogs: () => request("/catalogs"),
  catalog: (id) => request(`/catalogs/${id}`),
  issues: (id, params) => request(`/catalogs/${id}/issues?${new URLSearchParams(params)}`),
  createCatalog: (file, name) => {
    const form = new FormData();
    form.append("file", file);
    form.append("name", name);
    return request("/catalogs", { method: "POST", form });
  },
  addVersion: (id, file) => {
    const form = new FormData();
    form.append("file", file);
    return request(`/catalogs/${id}/versions`, { method: "POST", form });
  },
  dismiss: (issueId, reason) => request(`/issues/${issueId}/dismiss`, { method: "POST", body: { reason } }),
  suggestions: (id, params) => request(`/catalogs/${id}/suggestions?${new URLSearchParams(params)}`),
  previewRun: (id) => request(`/catalogs/${id}/suggestions/preview`, { method: "POST", body: {} }),
  // A paid provider needs the confirmed maximum cost; the server refuses if its own estimate is higher.
  generate: (id, confirmMaxCostUsd) =>
    request(`/catalogs/${id}/suggestions/generate`, {
      method: "POST",
      body: confirmMaxCostUsd ? { confirm_max_cost_usd: confirmMaxCostUsd } : {},
    }),
  accept: (sid) => request(`/suggestions/${sid}/accept`, { method: "POST" }),
  reject: (sid, reason) => request(`/suggestions/${sid}/reject`, { method: "POST", body: { reason } }),
  shown: (ids) => request("/suggestions/shown", { method: "POST", body: { suggestion_ids: ids } }),
  policies: () => request("/policies"),
  setPreferred: (cls, supplierId) =>
    request(`/policies/preferred/${cls}`, { method: "PUT", body: { supplier_id: supplierId } }),
  removePreferred: (cls) => request(`/policies/preferred/${cls}`, { method: "DELETE" }),
  setThreshold: (scope, amount) => request(`/policies/thresholds/${scope}`, { method: "PUT", body: { amount } }),
  removeThreshold: (scope) => request(`/policies/thresholds/${scope}`, { method: "DELETE" }),
  search: (q) => request(`/search?${new URLSearchParams({ q })}`),
  select: (itemId, query, rank) => request(`/items/${itemId}/select`, { method: "POST", body: { query, rank } }),
  // Only the item, quantity and the token of what the buyer saw. The server prices and routes it.
  previewRequest: (itemId, quantity) =>
    request("/requests/preview", { method: "POST", body: { item_id: itemId, quantity } }),
  submitRequest: (itemId, quantity, itemToken) =>
    request("/requests", { method: "POST", body: { item_id: itemId, quantity, item_token: itemToken } }),
  requests: () => request("/requests"),
  metrics: (window) => request(`/metrics?${new URLSearchParams({ window })}`),
  // Fetched (not a plain link) so the role header is sent and the download is logged against it.
  downloadCsv: async (id) => {
    const response = await request(`/catalogs/${id}/export.csv`);
    const match = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") || "");
    const url = URL.createObjectURL(await response.blob());
    const link = Object.assign(document.createElement("a"), { href: url, download: match?.[1] || "catalog.csv" });
    link.click();
    URL.revokeObjectURL(url);
  },
};
