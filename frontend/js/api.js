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

const SESSION_TERMINATED_MESSAGE = "Your session has been terminated by the administrator. Please login again.";
let _refreshInFlight = null;
let _handlingTermination = false;

function _nativeAuthBridge() {
  try {
    return (window.GranthakyaAuth && typeof window.GranthakyaAuth.getAccessToken === "function")
      ? window.GranthakyaAuth
      : null;
  } catch {
    return null;
  }
}

const AuthStore = {
  getAccessToken() {
    let tok = localStorage.getItem("eg_access_token");
    if (!tok) {
      const bridge = _nativeAuthBridge();
      if (bridge) {
        const nativeTok = bridge.getAccessToken();
        if (nativeTok) {
          localStorage.setItem("eg_access_token", nativeTok);
          tok = nativeTok;
        }
      }
    }
    return tok;
  },
  getRefreshToken() {
    let tok = localStorage.getItem("eg_refresh_token");
    if (!tok) {
      const bridge = _nativeAuthBridge();
      if (bridge) {
        const nativeTok = bridge.getRefreshToken();
        if (nativeTok) {
          localStorage.setItem("eg_refresh_token", nativeTok);
          tok = nativeTok;
        }
      }
    }
    return tok;
  },
  getUser() {
    try {
      let raw = localStorage.getItem("eg_user");
      if (!raw) {
        const bridge = _nativeAuthBridge();
        if (bridge) {
          raw = bridge.getUserJson();
          if (raw) localStorage.setItem("eg_user", raw);
        }
      }
      return JSON.parse(raw || "null");
    } catch { return null; }
  },
  setSession(tokenData) {
    localStorage.setItem("eg_access_token", tokenData.access_token);
    if (tokenData.refresh_token) localStorage.setItem("eg_refresh_token", tokenData.refresh_token);
    if (tokenData.user) localStorage.setItem("eg_user", JSON.stringify(tokenData.user));
    const bridge = _nativeAuthBridge();
    if (bridge) {
      try {
        bridge.saveSession(
          tokenData.access_token || "",
          tokenData.refresh_token || localStorage.getItem("eg_refresh_token") || "",
          tokenData.user ? JSON.stringify(tokenData.user) : (localStorage.getItem("eg_user") || "")
        );
      } catch {}
    }
  },
  updateTokens(accessToken, refreshToken) {
    if (accessToken) localStorage.setItem("eg_access_token", accessToken);
    if (refreshToken) localStorage.setItem("eg_refresh_token", refreshToken);
    const bridge = _nativeAuthBridge();
    if (bridge) {
      try {
        bridge.saveSession(
          accessToken || localStorage.getItem("eg_access_token") || "",
          refreshToken || localStorage.getItem("eg_refresh_token") || "",
          localStorage.getItem("eg_user") || ""
        );
      } catch {}
    }
  },
  updateUser(user) {
    localStorage.setItem("eg_user", JSON.stringify(user));
    const bridge = _nativeAuthBridge();
    if (bridge) {
      try {
        bridge.saveSession(
          localStorage.getItem("eg_access_token") || "",
          localStorage.getItem("eg_refresh_token") || "",
          JSON.stringify(user)
        );
      } catch {}
    }
  },
  clear() {
    localStorage.removeItem("eg_access_token");
    localStorage.removeItem("eg_refresh_token");
    localStorage.removeItem("eg_user");
    const bridge = _nativeAuthBridge();
    if (bridge) {
      try { bridge.clearSession(); } catch {}
    }
  },
  portalPathForRole(roleCode) {
    if (roleCode === "super_admin" || roleCode === "library_admin") return appUrl("admin/index.html");
    if (roleCode === "librarian" || roleCode === "assistant_librarian") return appUrl("librarian/index.html");
    if (roleCode === "faculty") return appUrl("faculty/index.html");
    if (roleCode === "student") return appUrl("student/index.html");
    return appUrl("opac.html");
  }
};

function handleSessionTerminated(message) {
  if (_handlingTermination) return;
  _handlingTermination = true;
  const msg = message || SESSION_TERMINATED_MESSAGE;
  if (typeof UI !== "undefined" && UI.stopSessionMonitor) {
    try { UI.stopSessionMonitor(); } catch {}
  }
  AuthStore.clear();
  try { sessionStorage.setItem("eg_session_message", msg); } catch {}
  const bridge = _nativeAuthBridge();
  if (bridge && typeof bridge.onSessionTerminated === "function") {
    try { bridge.onSessionTerminated(msg); } catch {}
  }
  const p = window.location.pathname.replace(/\\/g, "/");
  if (!p.endsWith("/login.html") && !p.endsWith("login.html")) {
    window.location.href = appUrl("login.html?reason=terminated");
  } else {
    _handlingTermination = false;
  }
}

async function _performTokenRefresh() {
  if (_refreshInFlight) return _refreshInFlight;
  _refreshInFlight = (async () => {
    const rt = AuthStore.getRefreshToken();
    const csrf = getCookie("eg_csrf_token");
    const headers = { "Content-Type": "application/json" };
    if (csrf) headers["X-CSRF-Token"] = csrf;
    const refRes = await fetch(`${API_BASE}/api/auth/refresh`, {
      method: "POST",
      headers,
      body: JSON.stringify(rt ? { refresh_token: rt } : {}),
      credentials: "include",
    });
    if (refRes.ok) {
      const refData = await refRes.json();
      AuthStore.updateTokens(refData.access_token, refData.refresh_token);
      return { ok: true, access_token: refData.access_token };
    }
    const statusHdr = (refRes.headers.get("X-Session-Status") || "").toLowerCase();
    let detail = "";
    try {
      const errJson = await refRes.json();
      detail = errJson && errJson.detail ? String(errJson.detail) : "";
    } catch {}
    const isTerminated = statusHdr === "terminated" || detail.toLowerCase().includes("terminated by the administrator");
    return { ok: false, terminated: isTerminated, detail };
  })();
  try {
    return await _refreshInFlight;
  } finally {
    _refreshInFlight = null;
  }
}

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

  if (res.status === 401 && !options.skipAuth) {
    const sessStatus = (res.headers.get("X-Session-Status") || "").toLowerCase();
    if (sessStatus === "terminated") {
      let termMsg = SESSION_TERMINATED_MESSAGE;
      try {
        const j = await res.clone().json();
        if (j && j.detail) termMsg = j.detail;
      } catch {}
      handleSessionTerminated(termMsg);
      throw new Error(termMsg);
    }

    if (!options._retried && (AuthStore.getRefreshToken() || getCookie("eg_csrf_token"))) {
      const refResult = await _performTokenRefresh();
      if (refResult.ok) {
        headers.set("Authorization", `Bearer ${refResult.access_token}`);
        res = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: "include", _retried: true });
      } else if (refResult.terminated) {
        handleSessionTerminated(refResult.detail || SESSION_TERMINATED_MESSAGE);
        throw new Error(refResult.detail || SESSION_TERMINATED_MESSAGE);
      } else {
        AuthStore.clear();
      }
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
