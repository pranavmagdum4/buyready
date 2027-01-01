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
  constructor(status, message, code) {
    super(message);
    this.status = status;
    this.code = code;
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
    try {
      const data = await response.json();
      if (typeof data.detail === "string") detail = data.detail;
      else if (data.detail?.message) ({ message: detail, code } = data.detail);
      else if (Array.isArray(data.detail)) detail = data.detail.map((d) => d.msg).join("; ");
    } catch {
      /* not JSON */
    }
    throw new ApiError(response.status, detail, code);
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
  generate: (id) => request(`/catalogs/${id}/suggestions/generate`, { method: "POST", body: {} }),
  accept: (sid) => request(`/suggestions/${sid}/accept`, { method: "POST" }),
  reject: (sid, reason) => request(`/suggestions/${sid}/reject`, { method: "POST", body: { reason } }),
  shown: (ids) => request("/suggestions/shown", { method: "POST", body: { suggestion_ids: ids } }),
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
