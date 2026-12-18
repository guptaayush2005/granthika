/* SMART e-GRANTHALAYA — Fetch API Client & Session Manager */

const API_BASE = (() => {
  const { protocol, port } = window.location;
  if (protocol === "file:") return "http://127.0.0.1:8000";
  if (port && port !== "8000") return "http://127.0.0.1:8000";
  return "";
})();

function apiAssetUrl(path) {
  if (!path) return "";
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${API_BASE}${path.startsWith("/") ? "" : "/"}${path}`;
}

function appUrl(relFromFrontendRoot) {
  const clean = relFromFrontendRoot.replace(/^\/+/, "");
  const p = window.location.pathname.replace(/\\/g, "/");
  const inSubPortal = /\/(admin|librarian|student|faculty)\//.test(p);
  return (inSubPortal ? "../" : "./") + clean;
}

const AuthStore = {
  getAccessToken() { return localStorage.getItem("eg_access_token"); },
  getRefreshToken() { return localStorage.getItem("eg_refresh_token"); },
  getUser() {
    try { return JSON.parse(localStorage.getItem("eg_user") || "null"); } catch { return null; }
  },
  setSession(tokenData) {
    localStorage.setItem("eg_access_token", tokenData.access_token);
    if (tokenData.refresh_token) localStorage.setItem("eg_refresh_token", tokenData.refresh_token);
    if (tokenData.user) localStorage.setItem("eg_user", JSON.stringify(tokenData.user));
  },
  updateUser(user) {
    localStorage.setItem("eg_user", JSON.stringify(user));
  },
  clear() {
    localStorage.removeItem("eg_access_token");
    localStorage.removeItem("eg_refresh_token");
    localStorage.removeItem("eg_user");
  },
  portalPathForRole(roleCode) {
    if (roleCode === "super_admin" || roleCode === "library_admin") return appUrl("admin/index.html");
    if (roleCode === "librarian" || roleCode === "assistant_librarian") return appUrl("librarian/index.html");
    if (roleCode === "faculty") return appUrl("faculty/index.html");
    if (roleCode === "student") return appUrl("student/index.html");
    return appUrl("opac.html");
  }
};

function getCookie(name) {
  const match = document.cookie.match(new RegExp("(?:^|; )" + name.replace(/[.$?*|{}()[\]\\/+^]/g, "\\$&") + "=([^;]*)"));
  return match ? decodeURIComponent(match[1]) : "";
}

async function apiFetch(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = AuthStore.getAccessToken();
  if (token && !options.skipAuth) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const method = (options.method || "GET").toUpperCase();
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCookie("eg_csrf_token");
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: "include" });
  } catch (networkErr) {
    throw new Error("Backend server (http://127.0.0.1:8000) is not running. Start it with start_app.ps1 or uvicorn.");
  }

  if (res.status === 401 && !options._retried && AuthStore.getRefreshToken() && !options.skipAuth) {
    const refRes = await fetch(`${API_BASE}/api/auth/refresh?refresh_token=${encodeURIComponent(AuthStore.getRefreshToken())}`, {
      method: "POST",
      credentials: "include",
    });
    if (refRes.ok) {
      const refData = await refRes.json();
      localStorage.setItem("eg_access_token", refData.access_token);
      headers.set("Authorization", `Bearer ${refData.access_token}`);
      res = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: "include", _retried: true });
    } else {
      AuthStore.clear();
    }
  }

  if (options.rawResponse) return res;

  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const msg = (data && data.detail) ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

async function downloadWithAuth(path, filename) {
  const res = await apiFetch(path, { rawResponse: true });
  if (!res.ok) {
    let errMsg = `Download failed (${res.status})`;
    try { const j = await res.json(); if (j.detail) errMsg = j.detail; } catch {}
    throw new Error(errMsg);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
