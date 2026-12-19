/* SMART e-GRANTHALAYA — Reusable UI Components, Theme, Notifications & Modals */

const UI = {
  initTheme() {
    const saved = localStorage.getItem("eg_theme") || "light";
    document.documentElement.setAttribute("data-theme", saved);
    this.syncThemeIcons(saved);
  },

  toggleTheme() {
    const curr = document.documentElement.getAttribute("data-theme") || "light";
    const next = curr === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("eg_theme", next);
    this.syncThemeIcons(next);
  },

  syncThemeIcons(theme) {
    document.querySelectorAll("[data-theme-icon]").forEach((el) => {
      el.className = theme === "dark" ? "fa-solid fa-sun" : "fa-solid fa-moon";
    });
  },

  toast(message, type = "info") {
    let stack = document.getElementById("toastStack");
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "toastStack";
      stack.className = "toast-stack";
      document.body.appendChild(stack);
    }
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    const icon = type === "success" ? "fa-circle-check" : type === "error" ? "fa-triangle-exclamation" : "fa-circle-info";
    el.innerHTML = `<i class="fa-solid ${icon}"></i><span>${this.escape(message)}</span>`;
    stack.appendChild(el);
    setTimeout(() => { el.remove(); }, 4200);
  },

  escape(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  },

  fmtDate(dt) {
    if (!dt) return "-";
    const d = new Date(dt);
    return isNaN(d.getTime()) ? String(dt) : d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
  },

  fmtDateTime(dt) {
    if (!dt) return "-";
    const d = new Date(dt);
    return isNaN(d.getTime()) ? String(dt) : d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  },

  fmtMoney(val) {
    const n = Number(val || 0);
    return `₹${n.toFixed(2)}`;
  },

  statusBadge(status) {
    const s = String(status || "").toLowerCase();
    const map = {
      active: "badge-success", available: "badge-success", paid: "badge-success",
      approved: "badge-success", received: "badge-success", accessioned: "badge-success",
      returned: "badge-success", good: "badge-success", found: "badge-success", reconciled: "badge-success",
      issued: "badge-info", ordered: "badge-info", waiting: "badge-warning",
      pending: "badge-warning", requested: "badge-warning", partial: "badge-warning",
      ready: "badge-gold", expected: "badge-info", in_progress: "badge-info",
      overdue: "badge-danger", unpaid: "badge-danger", damaged: "badge-danger",
      lost: "badge-danger", suspended: "badge-danger", cancelled: "badge-danger",
      rejected: "badge-danger", missing: "badge-danger", expired: "badge-danger",
    };
    return `<span class="badge ${map[s] || "badge-neutral"}">${this.escape(s.replace(/_/g, " "))}</span>`;
  },

  openModal(title, bodyHtml) {
    let backdrop = document.getElementById("globalModalBackdrop");
    if (!backdrop) {
      backdrop = document.createElement("div");
      backdrop.id = "globalModalBackdrop";
      backdrop.className = "modal-backdrop";
      backdrop.innerHTML = `
        <div class="modal-dialog">
          <div class="modal-header">
            <h3 id="globalModalTitle" class="card-title"></h3>
            <button class="icon-btn" onclick="UI.closeModal()" title="Close"><i class="fa-solid fa-xmark"></i></button>
          </div>
          <div id="globalModalBody"></div>
        </div>`;
      backdrop.addEventListener("click", (e) => { if (e.target === backdrop) UI.closeModal(); });
      document.body.appendChild(backdrop);
    }
    document.getElementById("globalModalTitle").innerHTML = title;
    document.getElementById("globalModalBody").innerHTML = bodyHtml;
    backdrop.classList.add("open");
  },

  closeModal() {
    const b = document.getElementById("globalModalBackdrop");
    if (b) b.classList.remove("open");
  },

  loadingHtml(msg = "Loading institutional records...") {
    return `<div class="empty-state"><div class="spinner"></div><p style="margin-top:10px">${this.escape(msg)}</p></div>`;
  },

  emptyHtml(msg = "No records found.", icon = "fa-folder-open") {
    return `<div class="empty-state"><i class="fa-solid ${icon}"></i><p>${this.escape(msg)}</p></div>`;
  },

  async loadNotifications() {
    const dot = document.getElementById("notifCountDot");
    const listEl = document.getElementById("notifList");
    if (!AuthStore.getAccessToken()) return;
    try {
      const data = await apiFetch("/api/notifications");
      if (dot) {
        dot.textContent = data.unread_count;
        dot.classList.toggle("hidden", data.unread_count === 0);
      }
      if (listEl) {
        if (!data.items.length) {
          listEl.innerHTML = this.emptyHtml("All caught up! No notifications.", "fa-bell-slash");
          return;
        }
        listEl.innerHTML = data.items.slice(0, 15).map((n) => `
          <div style="padding:10px 0; border-bottom:1px solid var(--border-color); opacity:${n.is_read ? 0.65 : 1};">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <strong style="font-size:0.84rem;">${this.escape(n.title)}</strong>
              ${!n.is_read ? `<button class="btn btn-sm btn-outline" onclick="UI.markNotifRead(${n.id})">Read</button>` : ""}
            </div>
            <p style="font-size:0.78rem;color:var(--text-secondary);margin-top:4px;">${this.escape(n.message)}</p>
            <small style="font-size:0.7rem;color:var(--text-muted);">${this.fmtDateTime(n.created_at)}</small>
          </div>
        `).join("");
      }
    } catch {}
  },

  async markNotifRead(id) {
    try {
      await apiFetch(`/api/notifications/${id}/read`, { method: "POST" });
      await this.loadNotifications();
    } catch (e) { this.toast(e.message, "error"); }
  },

  async markAllNotifsRead() {
    try {
      await apiFetch("/api/notifications/read-all", { method: "POST" });
      await this.loadNotifications();
      this.toast("All notifications marked as read", "success");
    } catch (e) { this.toast(e.message, "error"); }
  },

  openProfileModal() {
    const user = AuthStore.getUser();
    if (!user) return;
    this.openModal('<i class="fa-solid fa-user-shield"></i> User Profile & Security', `
      <form id="profileForm" class="form-grid">
        <div class="form-group"><label>Username</label><input class="form-control" value="${this.escape(user.username)}" disabled></div>
        <div class="form-group"><label>Role</label><input class="form-control" value="${this.escape(user.role_name)}" disabled></div>
        <div class="form-group"><label>Full Name</label><input id="profFullName" class="form-control" value="${this.escape(user.full_name)}" required></div>
        <div class="form-group"><label>Phone</label><input id="profPhone" class="form-control" value="${this.escape(user.phone || "")}"></div>
        <div class="form-group"><label>Current Password (to change)</label><input id="profCurrPwd" type="password" class="form-control"></div>
        <div class="form-group"><label>New Password</label><input id="profNewPwd" type="password" class="form-control" minlength="6"></div>
        <div style="grid-column:1/-1;display:flex;justify-content:flex-end;gap:10px;margin-top:8px;">
          <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Profile</button>
        </div>
      </form>
    `);
    document.getElementById("profileForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const body = {
          full_name: document.getElementById("profFullName").value,
          phone: document.getElementById("profPhone").value,
        };
        const np = document.getElementById("profNewPwd").value;
        if (np) {
          body.current_password = document.getElementById("profCurrPwd").value;
          body.new_password = np;
        }
        const updated = await apiFetch("/api/auth/profile", { method: "PUT", body: JSON.stringify(body) });
        AuthStore.updateUser(updated);
        const nameEl = document.getElementById("topUserName");
        if (nameEl) nameEl.textContent = updated.full_name;
        this.closeModal();
        this.toast("Profile updated successfully", "success");
      } catch (err) { this.toast(err.message, "error"); }
    };
  },

  async initAndroidDownloadButtons() {
    const btns = document.querySelectorAll("[data-android-download-btn]");
    if (!btns.length || typeof apiFetch !== "function") return;
    try {
      const info = await apiFetch("/api/app/android-info", { skipAuth: true });
      const meta = `v${info.version}${info.size_label ? ` • ${info.size_label}` : ""}`;
      btns.forEach((btn) => {
        btn.href = apiAssetUrl(info.download_url || "/api/app/android-download");
        const metaEl = btn.querySelector("[data-apk-meta]");
        if (metaEl) metaEl.textContent = meta;
      });
    } catch {}
  },

  _sessionTimer: null,
  _sessionListenersBound: false,

  async checkSessionAlive() {
    if (!AuthStore.getAccessToken() && !AuthStore.getRefreshToken()) return;
    try {
      await apiFetch("/api/auth/session-status");
    } catch (err) {
      const msg = String((err && err.message) || "");
      if (msg.toLowerCase().includes("terminated by the administrator")) {
        handleSessionTerminated(msg);
      }
    }
  },

  startSessionMonitor(intervalMs = 7000) {
    this.stopSessionMonitor();
    this._sessionTimer = setInterval(() => {
      if (document.visibilityState === "visible") {
        this.checkSessionAlive();
      }
    }, intervalMs);
    if (!this._sessionListenersBound) {
      this._sessionListenersBound = true;
      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") this.checkSessionAlive();
      });
      window.addEventListener("focus", () => this.checkSessionAlive());
      window.addEventListener("granthakya:resume", () => this.checkSessionAlive());
    }
  },

  stopSessionMonitor() {
    if (this._sessionTimer) {
      clearInterval(this._sessionTimer);
      this._sessionTimer = null;
    }
  },

  async logout() {
    this.stopSessionMonitor();
    try { await apiFetch("/api/auth/logout", { method: "POST" }); } catch {}
    AuthStore.clear();
    window.location.href = appUrl("login.html");
  }
};

document.addEventListener("DOMContentLoaded", () => {
  UI.initTheme();
  UI.initAndroidDownloadButtons();
  const sidebar = document.getElementById("sidebar");
  if (sidebar) {
    const backdrop = document.createElement("div");
    backdrop.id = "sidebarBackdrop";
    backdrop.className = "sidebar-backdrop";
    backdrop.onclick = () => {
      sidebar.classList.remove("open");
      backdrop.classList.remove("open");
    };
    document.body.appendChild(backdrop);

    const obs = new MutationObserver(() => {
      backdrop.classList.toggle("open", sidebar.classList.contains("open"));
    });
    obs.observe(sidebar, { attributes: true, attributeFilter: ["class"] });
  }
});
