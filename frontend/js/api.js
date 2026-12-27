// Namma Stay API Client

export async function apiRequest(path, options = {}) {
  const opts = {
    credentials: "same-origin",
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    },
    ...options,
  };
  if (opts.body && typeof opts.body !== "string") {
    opts.body = JSON.stringify(opts.body);
  }

  let resp;
  try {
    resp = await fetch(path, opts);
  } catch (err) {
    throw new Error("Network error: could not reach Namma Stay server.");
  }

  let data = {};
  const text = await resp.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { error: text };
    }
  }

  if (!resp.ok) {
    const error = new Error(data.error || `Request failed (${resp.status})`);
    error.status = resp.status;
    error.data = data;
    throw error;
  }
  return data;
}

export const api = {
  get: (path) => apiRequest(path),
  post: (path, body) => apiRequest(path, { method: "POST", body }),
  put: (path, body) => apiRequest(path, { method: "PUT", body }),
  patch: (path, body) => apiRequest(path, { method: "PATCH", body }),
  del: (path) => apiRequest(path, { method: "DELETE" }),
};

export function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function fmtINR(val) {
  if (val === null || val === undefined || val === "") return "Not disclosed";
  return `₹${Number(val).toLocaleString("en-IN")}`;
}

export function fmtDate(iso) {
  if (!iso) return "Not disclosed";
  try {
    const d = new Date(iso);
    return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  } catch {
    return iso.slice(0, 10);
  }
}

export function relativeDays(iso) {
  if (!iso) return "";
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  if (diff <= 0) return "Updated today";
  if (diff === 1) return "Updated yesterday";
  if (diff < 30) return `Updated ${diff}d ago`;
  return `Updated ${Math.floor(diff / 30)}mo ago`;
}
