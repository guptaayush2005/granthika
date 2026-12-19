/* GRANTHIKA — Student & Faculty Self-Service Portal */

let memberState = { user: null, currentTab: "dashboard" };

const MEMBER_NAV = [
  { id: "dashboard", label: "My Dashboard", icon: "fa-gauge-high" },
  { id: "my_profile", label: "My Profile", icon: "fa-id-badge" },
  { id: "issued", label: "My Books", icon: "fa-book-bookmark" },
  { id: "saved_books", label: "Saved Books", icon: "fa-bookmark" },
  { id: "reading_history", label: "Reading History", icon: "fa-book-open-reader" },
  { id: "fine_timeline", label: "Fine Timeline", icon: "fa-hourglass-half" },
  { id: "catalogue", label: "Search Catalogue", icon: "fa-magnifying-glass" },
  { id: "reservations", label: "Reservations", icon: "fa-clock" },
  { id: "fines", label: "Fines & Payments", icon: "fa-indian-rupee-sign" },
  { id: "donate_book", label: "Donate a Book", icon: "fa-hand-holding-heart" },
  { id: "digital", label: "Digital Library", icon: "fa-tablet-screen-button" },
  { id: "card", label: "Membership Card", icon: "fa-id-card" },
  { id: "settings", label: "Account Settings", icon: "fa-gear" },
];

document.addEventListener("DOMContentLoaded", async () => {
  try {
    memberState.user = await apiFetch("/api/auth/me");
    AuthStore.updateUser(memberState.user);
  } catch (err) {
    if (_handlingTermination) return;
    AuthStore.clear();
    const msg = String((err && err.message) || "");
    if (msg.toLowerCase().includes("terminated by the administrator")) {
      handleSessionTerminated(msg);
      return;
    }
    window.location.href = appUrl("login.html");
    return;
  }

  const u = memberState.user;
  document.getElementById("topUserName").textContent = u.full_name;
  document.getElementById("topUserRole").textContent = u.role_name;
  document.getElementById("topUserAvatar").textContent = u.full_name.split(" ").map((x) => x[0]).slice(0, 2).join("").toUpperCase();

  const navItems = [...MEMBER_NAV];
  if (u.role_code === "faculty" || window.MEMBER_PORTAL_ROLE === "faculty") {
    navItems.push({ id: "recommend", label: "Book Recommendations", icon: "fa-lightbulb" });
  }

  const navEl = document.getElementById("sidebarNav");
  navEl.innerHTML = `<div class="nav-section-label">Personal Library &amp; Services</div>` + navItems.map((n) => `
    <button class="nav-item ${n.id === "dashboard" ? "active" : ""}" data-tab="${n.id}" onclick="switchMemberTab('${n.id}')">
      <i class="fa-solid ${n.icon}"></i><span>${n.label}</span>
    </button>
  `).join("") + `
    <div style="margin-top:12px;padding-top:10px;border-top:1px solid rgba(255,255,255,0.1);">
      <button class="nav-item" onclick="UI.logout()" style="color:#fca5a5;">
        <i class="fa-solid fa-right-from-bracket"></i><span>Logout</span>
      </button>
    </div>
  `;

  document.getElementById("globalSearchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      switchMemberTab("catalogue", e.target.value.trim());
    }
  });

  UI.loadNotifications();
  UI.startSessionMonitor(7000);
  switchMemberTab("dashboard");
});

function switchMemberTab(tabId, queryPreset = "") {
  memberState.currentTab = tabId;
  document.querySelectorAll("#sidebarNav .nav-item").forEach((el) => el.classList.toggle("active", el.dataset.tab === tabId));
  const activeBtn = document.querySelector(`#sidebarNav .nav-item[data-tab="${tabId}"]`);
  document.getElementById("breadcrumbActive").textContent = activeBtn ? activeBtn.textContent.trim() : tabId;
  document.getElementById("sidebar").classList.remove("open");

  if (tabId === "dashboard") renderMemberDashboard();
  else if (tabId === "my_profile") renderMyProfileModule();
  else if (tabId === "saved_books") renderSavedBooksModule();
  else if (tabId === "reading_history") renderReadingHistoryModule();
  else if (tabId === "settings") renderAccountSettingsModule();
  else if (tabId === "fine_timeline") renderMemberFineTimeline();
  else if (tabId === "catalogue") renderMemberCatalogue(queryPreset);
  else if (tabId === "issued") renderMemberIssued();
  else if (tabId === "reservations") renderMemberReservations();
  else if (tabId === "fines") renderMemberFines();
  else if (tabId === "donate_book") renderDonateBookModule();
  else if (tabId === "digital") renderMemberDigital();
  else if (tabId === "card") renderMemberCard();
  else if (tabId === "recommend") renderFacultyRecommendations();
}

async function renderMemberDashboard() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading your personal library summary...");
  try {
    const [issues, reservations, fines, timelineData] = await Promise.all([
      apiFetch("/api/circulation/issues"),
      apiFetch("/api/circulation/reservations"),
      apiFetch("/api/fines"),
      apiFetch("/api/circulation/my-fine-timeline"),
    ]);
    const activeIssues = issues.filter((i) => i.status === "issued" || i.status === "overdue");
    const overdueCount = activeIssues.filter((i) => i.status === "overdue").length;
    const activeRes = reservations.filter((r) => r.status === "waiting" || r.status === "ready");
    const pendingFine = fines.reduce((acc, f) => acc + Number(f.balance_amount || 0), 0);
    const liveAccrued = Number(timelineData.summary?.accrued_live_fine || 0);

    const fineAlertBanner = timelineData.summary?.overdue_loans > 0
      ? `<div class="card" style="margin-bottom:18px;border-left:5px solid var(--danger);background:var(--danger-bg);">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div>
              <strong style="color:var(--danger);font-size:1rem;"><i class="fa-solid fa-triangle-exclamation"></i> Fine Timeline Active!</strong>
              <p style="font-size:0.86rem;margin-top:4px;">You have <strong>${timelineData.summary.overdue_loans}</strong> overdue book(s). Running accrued fine so far: <strong>${UI.fmtMoney(liveAccrued)}</strong> (Rate: ${UI.fmtMoney(timelineData.policy.fine_per_day)}/day).</p>
            </div>
            <button class="btn btn-danger btn-sm" onclick="switchMemberTab('fine_timeline')">Check Full Fine Timeline</button>
          </div>
        </div>`
      : `<div class="card" style="margin-bottom:18px;border-left:5px solid var(--success);">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div>
              <strong style="color:var(--success);font-size:0.95rem;"><i class="fa-solid fa-circle-check"></i> No Active Fine Timeline</strong>
              <p style="font-size:0.84rem;color:var(--text-secondary);margin-top:3px;">All active loans are within due dates. Fine rate if overdue: ${UI.fmtMoney(timelineData.policy.fine_per_day)}/day (max cap ${UI.fmtMoney(timelineData.policy.max_fine_limit)}).</p>
            </div>
            <button class="btn btn-outline btn-sm" onclick="switchMemberTab('fine_timeline')"><i class="fa-solid fa-hourglass-half"></i> View Fine Timeline</button>
          </div>
        </div>`;

    root.innerHTML = `
      <div class="section-header">
        <div>
          <h1>Welcome, ${UI.escape(memberState.user.full_name)}</h1>
          <p>
            Member ID: <strong>${UI.escape(memberState.user.member_code || "Pending")}</strong> &bull; ${UI.escape(memberState.user.role_name)} &bull;
            ${memberState.user.is_permanent_active
              ? '<span class="badge badge-success"><i class="fa-solid fa-infinity"></i> Lifetime Active</span>'
              : `<span class="badge badge-warning"><i class="fa-regular fa-clock"></i> Temporary Access till ${UI.fmtDateTime(memberState.user.access_expires_at)}</span>`}
          </p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-outline" onclick="switchMemberTab('donate_book')"><i class="fa-solid fa-hand-holding-heart"></i> Donate a Book</button>
          <button class="btn btn-gold" onclick="switchMemberTab('fine_timeline')"><i class="fa-solid fa-hourglass-half"></i> Check Fine Timeline</button>
          <button class="btn btn-primary" onclick="switchMemberTab('catalogue')"><i class="fa-solid fa-search"></i> Find &amp; Reserve Books</button>
        </div>
      </div>

      ${fineAlertBanner}

      <div class="kpi-grid">
        <div class="kpi-card"><div><div class="kpi-label">Active Loans</div><div class="kpi-value">${activeIssues.length}</div><div class="kpi-sub">${overdueCount} overdue</div></div><div class="kpi-icon"><i class="fa-solid fa-book"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Running Live Fine</div><div class="kpi-value">${UI.fmtMoney(liveAccrued)}</div><div class="kpi-sub">Assessed unpaid: ${UI.fmtMoney(pendingFine)}</div></div><div class="kpi-icon danger"><i class="fa-solid fa-hourglass-half"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Reservations</div><div class="kpi-value">${activeRes.length}</div><div class="kpi-sub">Active queue items</div></div><div class="kpi-icon gold"><i class="fa-solid fa-bookmark"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Reading History</div><div class="kpi-value">${issues.filter((i) => i.status === "returned").length}</div><div class="kpi-sub">Completed loans</div></div><div class="kpi-icon success"><i class="fa-solid fa-check-double"></i></div></div>
      </div>

      <div class="card">
        <div class="card-header">
          <span class="card-title"><i class="fa-solid fa-clock-rotate-left"></i> Currently Borrowed Books &amp; Due Dates</span>
          <button class="btn btn-sm btn-outline" onclick="switchMemberTab('issued')">Manage All</button>
        </div>
        ${activeIssues.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Issue No</th><th>Book Title</th><th>Accession</th><th>Due Date</th><th>Fine Timeline</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>${activeIssues.map((i) => `
              <tr>
                <td><strong>${UI.escape(i.issue_number)}</strong></td>
                <td>${UI.escape(i.book_title)}</td>
                <td>${UI.escape(i.accession_number)}</td>
                <td>${UI.fmtDate(i.due_date)}</td>
                <td>${i.days_overdue > 0 ? `<span class="badge badge-danger">Fine Active (${i.days_overdue}d &bull; ${UI.fmtMoney(i.estimated_fine)})</span>` : `<span class="badge badge-success">${i.days_remaining}d left</span>`}</td>
                <td>${UI.statusBadge(i.status)}</td>
                <td><button class="btn btn-sm btn-primary" onclick="renewMyBook(${i.id})"><i class="fa-solid fa-rotate"></i> Renew</button></td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("You have no active borrowed books right now.", "fa-book-open")}
      </div>
    `;
  } catch (err) {
    root.innerHTML = UI.emptyHtml(err.message, "fa-triangle-exclamation");
  }
}

async function renderMemberFineTimeline() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Checking live fine timeline & due-date schedule...");
  try {
    const data = await apiFetch("/api/circulation/my-fine-timeline");
    const pol = data.policy;
    const sum = data.summary;

    const cardsHtml = (data.timelines || []).map((t) => {
      const stageBadge = t.timeline_stage === "fine_active"
        ? `<span class="badge badge-danger">FINE TIMELINE STARTED (${t.days_overdue} DAYS OVERDUE)</span>`
        : (t.timeline_stage === "due_soon"
          ? `<span class="badge badge-warning">DUE SOON (${t.days_remaining} DAYS LEFT)</span>`
          : `<span class="badge badge-success">SAFE (${t.days_remaining} DAYS LEFT BEFORE FINE)</span>`);
      const barColor = t.timeline_stage === "fine_active" ? "var(--danger)" : (t.timeline_stage === "due_soon" ? "var(--warning)" : "var(--success)");

      return `
        <div class="card" style="margin-bottom:16px;border-left:5px solid ${barColor};">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
            <div>
              <h3 style="font-size:1.05rem;">${UI.escape(t.book_title)}</h3>
              <small style="color:var(--text-muted);">Issue: <strong>${UI.escape(t.issue_number)}</strong> &bull; Accession: ${UI.escape(t.accession_number)}</small>
            </div>
            ${stageBadge}
          </div>

          <div style="margin-bottom:12px;">
            <div style="display:flex;justify-content:space-between;font-size:0.78rem;color:var(--text-secondary);margin-bottom:4px;">
              <span>Issued: <strong>${UI.fmtDate(t.issue_date)}</strong></span>
              <span>Due Date: <strong>${UI.fmtDate(t.due_date)}</strong></span>
              <span>Fine Starts: <strong>${UI.fmtDate(t.fine_starts_on)}</strong></span>
            </div>
            <div style="height:10px;border-radius:999px;background:var(--bg-surface-2);border:1px solid var(--border-color);overflow:hidden;">
              <div style="height:100%;width:${t.progress_pct}%;background:${barColor};transition:width 0.3s ease;"></div>
            </div>
          </div>

          <div class="form-grid" style="font-size:0.84rem;margin-bottom:12px;">
            <div><strong>Fine Status:</strong> ${t.fine_started ? `<span style="color:var(--danger);font-weight:700;">Yes — Running at ${UI.fmtMoney(pol.fine_per_day)}/day</span>` : `<span style="color:var(--success);font-weight:700;">Not Started Yet</span>`}</div>
            <div><strong>Accrued Live Fine:</strong> <strong style="color:${t.accrued_fine > 0 ? "var(--danger)" : "inherit"};">${UI.fmtMoney(t.accrued_fine)}</strong></div>
            <div><strong>Action:</strong> ${t.can_renew && !t.fine_started ? `<button class="btn btn-sm btn-primary" onclick="renewMyBook(${t.issue_id})"><i class="fa-solid fa-rotate"></i> Renew Now</button>` : (t.can_renew ? `<button class="btn btn-sm btn-outline" onclick="renewMyBook(${t.issue_id})">Renew</button>` : `<span class="badge badge-neutral">Max Renewals Used</span>`)}</div>
          </div>

          <details style="font-size:0.8rem;">
            <summary style="cursor:pointer;font-weight:700;color:var(--royal-500);">Next 5-Day Fine Projection</summary>
            <div class="table-wrap" style="margin-top:8px;"><table class="data-table">
              <thead><tr><th>Date</th><th>Days Overdue</th><th>Projected Fine</th></tr></thead>
              <tbody>${(t.projection || []).map((p) => `
                <tr><td>${UI.fmtDate(p.date)}</td><td>${p.days_overdue}</td><td><strong>${UI.fmtMoney(p.projected_fine)}</strong></td></tr>
              `).join("")}</tbody>
            </table></div>
          </details>
        </div>
      `;
    }).join("");

    root.innerHTML = `
      <div class="section-header">
        <div>
          <h1>Live Fine &amp; Due-Date Timeline</h1>
          <p>Check immediately whether any borrowed book has entered the overdue fine period</p>
        </div>
        <button class="btn btn-outline btn-sm" onclick="renderMemberFineTimeline()"><i class="fa-solid fa-rotate"></i> Refresh Live Status</button>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card"><div><div class="kpi-label">Active Loans</div><div class="kpi-value">${sum.active_loans}</div><div class="kpi-sub">${sum.overdue_loans} in fine period</div></div><div class="kpi-icon"><i class="fa-solid fa-book"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Running Live Fine</div><div class="kpi-value">${UI.fmtMoney(sum.accrued_live_fine)}</div><div class="kpi-sub">Accruing on active overdue</div></div><div class="kpi-icon danger"><i class="fa-solid fa-indian-rupee-sign"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Assessed Unpaid Fines</div><div class="kpi-value">${UI.fmtMoney(sum.assessed_unpaid_fine)}</div><div class="kpi-sub">Returned / pending dues</div></div><div class="kpi-icon gold"><i class="fa-solid fa-receipt"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Category Fine Policy</div><div class="kpi-value">${UI.fmtMoney(pol.fine_per_day)}/day</div><div class="kpi-sub">Max cap: ${UI.fmtMoney(pol.max_fine_limit)}</div></div><div class="kpi-icon info"><i class="fa-solid fa-scale-balanced"></i></div></div>
      </div>

      ${cardsHtml || `<div class="card">${UI.emptyHtml("You have no active borrowed books — zero fine timeline active.", "fa-circle-check")}</div>`}
    `;
  } catch (err) {
    root.innerHTML = UI.emptyHtml(err.message, "fa-triangle-exclamation");
  }
}

async function renderMemberCatalogue(preset = "") {
  const root = document.getElementById("portalMain");
  root.innerHTML = `
    <div class="section-header"><div><h1>Search Library Catalogue</h1><p>Browse available titles, rack locations, and reserve directly</p></div></div>
    <div class="card" style="margin-bottom:18px;">
      <form id="memCatForm" style="display:flex;gap:10px;flex-wrap:wrap;">
        <input id="memCatQ" class="form-control" style="flex:1;min-width:220px;" placeholder="Title, author, ISBN, DDC..." value="${UI.escape(preset)}">
        <label style="display:flex;align-items:center;gap:6px;font-size:0.84rem;"><input id="memCatAvail" type="checkbox"> Available only</label>
        <button type="submit" class="btn btn-primary"><i class="fa-solid fa-search"></i> Search</button>
      </form>
    </div>
    <div id="memCatGrid" class="book-grid"></div>
  `;
  const run = async () => {
    const grid = document.getElementById("memCatGrid");
    grid.innerHTML = UI.loadingHtml("Searching catalogue...");
    const qs = new URLSearchParams();
    const q = document.getElementById("memCatQ").value.trim();
    if (q) qs.set("q", q);
    if (document.getElementById("memCatAvail").checked) qs.set("available_only", "true");
    try {
      const data = await apiFetch(`/api/opac/search?${qs.toString()}`);
      if (!data.items.length) { grid.innerHTML = UI.emptyHtml("No matching books found."); return; }
      grid.innerHTML = data.items.map((b) => `
        <div class="book-card">
          <div class="book-cover-box">
            <span class="badge badge-gold" style="align-self:flex-start;">${UI.escape(b.ddc_number || "BOOK")}</span>
            ${b.is_reference_only ? '<span class="badge badge-danger" style="align-self:flex-start;">Reading-Room Only</span>' : ""}
            <div style="font-weight:700;">${UI.escape(b.title)}</div>
          </div>
          <div class="book-card-body">
            <strong>${UI.escape(b.title)}</strong>
            <span style="font-size:0.8rem;color:var(--text-secondary);">${UI.escape((b.authors || []).join(", ") || "-")}</span>
            <span style="font-size:0.75rem;color:var(--text-muted);">Call: ${UI.escape(b.call_number || "-")} | Rack: ${UI.escape((b.locations || []).join(", ") || "-")}</span>
          </div>
          <div class="book-card-footer">
            <span class="badge ${b.available_copies > 0 ? "badge-success" : "badge-danger"}">${b.available_copies}/${b.total_copies} Avail</span>
            <div style="display:flex;gap:6px;">
              <button class="btn btn-sm btn-outline" onclick="saveBookToPersonal(${b.id})" title="Save to Saved Books"><i class="fa-regular fa-bookmark"></i></button>
              <button class="btn btn-sm btn-outline" onclick="logReadingProgress(${b.id})" title="Log Reading"><i class="fa-solid fa-book-open-reader"></i></button>
              ${b.is_reference_only ? '<span class="badge badge-neutral">Library Use Only</span>' : `<button class="btn btn-sm btn-primary" onclick="reserveTitle(${b.id})">Reserve</button>`}
            </div>
          </div>
        </div>
      `).join("");
    } catch (e) { grid.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
  };
  document.getElementById("memCatForm").onsubmit = (e) => { e.preventDefault(); run(); };
  run();
}

async function saveBookToPersonal(bookId, digitalResourceId = null) {
  try {
    await apiFetch("/api/personal/saved-books", {
      method: "POST",
      body: JSON.stringify({ book_id: bookId || null, digital_resource_id: digitalResourceId || null }),
    });
    UI.toast("Added to your Saved Books!", "success");
  } catch (e) { UI.toast(e.message, "error"); }
}

async function logReadingProgress(bookId, digitalResourceId = null) {
  try {
    await apiFetch("/api/personal/reading-history", {
      method: "POST",
      body: JSON.stringify({
        book_id: bookId || null,
        digital_resource_id: digitalResourceId || null,
        progress_percent: 25,
        status: "reading",
      }),
    });
    UI.toast("Logged to your Reading History!", "success");
  } catch (e) { UI.toast(e.message, "error"); }
}

async function renderMyProfileModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading personal profile...");
  try {
    const p = await apiFetch("/api/personal/profile");
    root.innerHTML = `
      <div class="section-header"><div><h1>My Profile</h1><p>Manage your personal library identity and reading preferences</p></div></div>
      <div class="grid-2">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-user-check"></i> Account Details</span><span class="badge ${p.is_verified ? "badge-success" : "badge-warning"}">${p.is_verified ? "Verified" : "Unverified"}</span></div>
          <form id="myProfileForm" style="display:grid;gap:10px;">
            <div class="form-grid">
              <div class="form-group"><label>Full Name *</label><input id="mpFullName" class="form-control" value="${UI.escape(p.full_name)}" required></div>
              <div class="form-group"><label>Roll No / Enrollment No *</label><input id="mpRoll" class="form-control" value="${UI.escape(p.roll_number || "")}" required></div>
              <div class="form-group"><label>Branch *</label><input id="mpBranch" class="form-control" value="${UI.escape(p.branch_name || "")}" required></div>
              <div class="form-group"><label>Year *</label><input id="mpYear" class="form-control" value="${UI.escape(p.academic_year || "")}" required></div>
              <div class="form-group"><label>Email Address</label><input class="form-control" value="${UI.escape(p.email)}" disabled></div>
              <div class="form-group"><label>Mobile Number</label><input id="mpPhone" class="form-control" value="${UI.escape(p.phone || "")}"></div>
              <div class="form-group"><label>Preferred Language</label><input id="mpLang" class="form-control" value="${UI.escape(p.preferred_language || "English")}"></div>
            </div>
            <div class="form-group"><label>Reading Interests</label><input id="mpInterests" class="form-control" placeholder="e.g. Distributed Systems, Literature, History" value="${UI.escape(p.interests || "")}"></div>
            <div class="form-group"><label>Bio</label><textarea id="mpBio" class="form-control" rows="3">${UI.escape(p.bio || "")}</textarea></div>
            <button type="submit" class="btn btn-primary">Save My Profile</button>
          </form>
        </div>
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-shield-halved"></i> Identity Summary</span></div>
          <div style="display:grid;gap:10px;font-size:0.88rem;">
            <div><strong>Username:</strong> ${UI.escape(p.username)}</div>
            <div><strong>Member Code:</strong> ${UI.escape(p.member_code || "Pending")}</div>
            <div><strong>Roll No:</strong> ${UI.escape(p.roll_number || "-")}</div>
            <div><strong>Branch / Year:</strong> ${UI.escape(p.branch_name || "-")} &bull; ${UI.escape(p.academic_year || "-")}</div>
            <div><strong>Role:</strong> ${UI.escape(p.role_name)}</div>
            <div><strong>Sign-In Provider:</strong> <span class="badge badge-info">${UI.escape(p.auth_provider)}</span></div>
            <div><strong>Annual Reading Goal:</strong> ${p.reading_goal_books} books/year</div>
          </div>
        </div>
      </div>
    `;
    document.getElementById("myProfileForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const updated = await apiFetch("/api/personal/profile", {
          method: "PUT",
          body: JSON.stringify({
            full_name: document.getElementById("mpFullName").value.trim(),
            roll_number: document.getElementById("mpRoll").value.trim(),
            branch_name: document.getElementById("mpBranch").value.trim(),
            academic_year: document.getElementById("mpYear").value.trim(),
            phone: document.getElementById("mpPhone").value.trim(),
            preferred_language: document.getElementById("mpLang").value.trim(),
            interests: document.getElementById("mpInterests").value.trim(),
            bio: document.getElementById("mpBio").value.trim(),
          }),
        });
        document.getElementById("topUserName").textContent = updated.full_name;
        const cu = AuthStore.getUser() || {};
        cu.full_name = updated.full_name;
        cu.phone = updated.phone;
        AuthStore.updateUser(cu);
        UI.toast("Personal profile saved!", "success");
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function renderSavedBooksModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading your Saved Books...");
  try {
    const items = await apiFetch("/api/personal/saved-books");
    root.innerHTML = `
      <div class="section-header">
        <div><h1>Saved Books</h1><p>Private reading shelf visible only to your account</p></div>
        <button class="btn btn-primary" onclick="switchMemberTab('catalogue')"><i class="fa-solid fa-plus"></i> Browse &amp; Save Books</button>
      </div>
      <div class="card">
        ${items.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Title</th><th>Author(s)</th><th>Notes</th><th>Saved On</th><th>Action</th></tr></thead>
            <tbody>${items.map((s) => `
              <tr>
                <td><strong>${UI.escape(s.title)}</strong></td>
                <td>${UI.escape(s.author_names || "-")}</td>
                <td>${UI.escape(s.notes || "-")}</td>
                <td>${UI.fmtDate(s.created_at)}</td>
                <td><button class="btn btn-sm btn-danger" onclick="removeSavedBookItem(${s.id})">Remove</button></td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No saved books yet. Bookmark titles from Catalogue or OPAC!", "fa-bookmark")}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function removeSavedBookItem(id) {
  try {
    await apiFetch(`/api/personal/saved-books/${id}`, { method: "DELETE" });
    UI.toast("Removed from Saved Books", "success");
    renderSavedBooksModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function renderReadingHistoryModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading your Reading History...");
  try {
    const items = await apiFetch("/api/personal/reading-history");
    root.innerHTML = `
      <div class="section-header"><div><h1>Reading History</h1><p>Track books &amp; e-resources you are currently reading or completed</p></div></div>
      <div class="grid-2">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-pen-to-square"></i> Log Reading Entry</span></div>
          <form id="rhAddForm" style="display:grid;gap:10px;">
            <div class="form-group"><label>Book / Resource Title *</label><input id="rhTitle" class="form-control" required></div>
            <div class="form-grid">
              <div class="form-group"><label>Author</label><input id="rhAuthor" class="form-control"></div>
              <div class="form-group"><label>Progress (%)</label><input id="rhPct" type="number" min="0" max="100" value="35" class="form-control"></div>
            </div>
            <div class="form-group"><label>Notes</label><textarea id="rhNotes" class="form-control" rows="2"></textarea></div>
            <button type="submit" class="btn btn-primary">Save Reading Progress</button>
          </form>
        </div>
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-clock-rotate-left"></i> My Reading Log (${items.length})</span></div>
          ${items.length ? `
            <div class="table-wrap"><table class="data-table">
              <thead><tr><th>Title</th><th>Progress</th><th>Status</th><th>Last Read</th><th>Action</th></tr></thead>
              <tbody>${items.map((h) => `
                <tr>
                  <td><strong>${UI.escape(h.title)}</strong><br><small style="color:var(--text-muted);">${UI.escape(h.author_names || "")}</small></td>
                  <td>${h.progress_percent}%</td>
                  <td>${UI.statusBadge(h.status)}</td>
                  <td>${UI.fmtDate(h.last_read_at)}</td>
                  <td><button class="btn btn-sm btn-danger" onclick="deleteReadingEntry(${h.id})"><i class="fa-solid fa-trash"></i></button></td>
                </tr>
              `).join("")}</tbody>
            </table></div>
          ` : UI.emptyHtml("No reading history logged yet.")}
        </div>
      </div>
    `;
    document.getElementById("rhAddForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const pct = Number(document.getElementById("rhPct").value || 0);
        await apiFetch("/api/personal/reading-history", {
          method: "POST",
          body: JSON.stringify({
            title: document.getElementById("rhTitle").value.trim(),
            author_names: document.getElementById("rhAuthor").value.trim() || null,
            progress_percent: pct,
            status: pct >= 100 ? "completed" : "reading",
            notes: document.getElementById("rhNotes").value.trim() || null,
          }),
        });
        UI.toast("Reading progress saved!", "success");
        renderReadingHistoryModule();
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function deleteReadingEntry(id) {
  try {
    await apiFetch(`/api/personal/reading-history/${id}`, { method: "DELETE" });
    UI.toast("Reading history entry deleted", "success");
    renderReadingHistoryModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function renderAccountSettingsModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading account settings...");
  try {
    const p = await apiFetch("/api/personal/profile");
    root.innerHTML = `
      <div class="section-header"><div><h1>Account Settings &amp; Security</h1><p>Customize reading goals, email alerts, and account password</p></div></div>
      <div class="grid-2">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-sliders"></i> Library Preferences</span></div>
          <form id="acctPrefForm" style="display:grid;gap:12px;">
            <div class="form-group"><label>Annual Reading Goal (Books)</label><input id="setGoal" type="number" min="1" max="500" class="form-control" value="${p.reading_goal_books}"></div>
            <label style="display:flex;align-items:center;gap:8px;font-size:0.86rem;">
              <input id="setEmailNotif" type="checkbox" ${p.email_notifications ? "checked" : ""}> Receive email notifications for due dates, OTPs, and reservations
            </label>
            <button type="submit" class="btn btn-primary">Save Preferences</button>
          </form>
        </div>
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-key"></i> Change Password</span></div>
          <form id="acctPwdForm" style="display:grid;gap:10px;">
            <div class="form-group"><label>Current Password</label><input id="setCurrPwd" type="password" class="form-control" required></div>
            <div class="form-group"><label>New Password</label><input id="setNewPwd" type="password" class="form-control" minlength="6" required></div>
            <div class="form-group"><label>Confirm New Password</label><input id="setConfPwd" type="password" class="form-control" minlength="6" required></div>
            <button type="submit" class="btn btn-outline">Update Password</button>
          </form>
        </div>
      </div>
    `;
    document.getElementById("acctPrefForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await apiFetch("/api/personal/profile", {
          method: "PUT",
          body: JSON.stringify({
            reading_goal_books: Number(document.getElementById("setGoal").value || 12),
            email_notifications: document.getElementById("setEmailNotif").checked,
          }),
        });
        UI.toast("Account preferences updated!", "success");
      } catch (err) { UI.toast(err.message, "error"); }
    };
    document.getElementById("acctPwdForm").onsubmit = async (e) => {
      e.preventDefault();
      const np = document.getElementById("setNewPwd").value;
      if (np !== document.getElementById("setConfPwd").value) {
        UI.toast("New password and confirmation do not match", "error");
        return;
      }
      try {
        await apiFetch("/api/auth/profile", {
          method: "PUT",
          body: JSON.stringify({
            current_password: document.getElementById("setCurrPwd").value,
            new_password: np,
          }),
        });
        UI.toast("Password changed cleanly!", "success");
        document.getElementById("acctPwdForm").reset();
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function reserveTitle(bookId) {
  try {
    const res = await apiFetch("/api/circulation/reservations", { method: "POST", body: JSON.stringify({ book_id: bookId }) });
    UI.toast(`Reserved! Ref ${res.reservation_number} (Queue #${res.queue_position})`, "success");
  } catch (e) { UI.toast(e.message, "error"); }
}

async function renderMemberIssued() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading borrowing & reading history...");
  try {
    const rows = await apiFetch("/api/circulation/issues");
    root.innerHTML = `
      <div class="section-header"><div><h1>My Issued Books &amp; Reading History</h1><p>Renew active loans or download official circulation receipts</p></div></div>
      <div class="card">
        ${rows.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Issue No</th><th>Book Title</th><th>Accession</th><th>Issued</th><th>Due Date</th><th>Renewals</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>${rows.map((i) => `
              <tr>
                <td><strong>${UI.escape(i.issue_number)}</strong></td>
                <td>${UI.escape(i.book_title)}</td>
                <td>${UI.escape(i.accession_number)}</td>
                <td>${UI.fmtDate(i.issue_date)}</td>
                <td>${UI.fmtDate(i.due_date)}</td>
                <td>${i.renewal_count}</td>
                <td>${UI.statusBadge(i.status)}</td>
                <td style="display:flex;gap:6px;">
                  ${(i.status === "issued" || i.status === "overdue") ? `<button class="btn btn-sm btn-primary" onclick="renewMyBook(${i.id})">Renew</button>` : ""}
                  <button class="btn btn-sm btn-outline" onclick="downloadWithAuth('/api/circulation/issues/${i.id}/receipt/pdf','${i.issue_number}.pdf')"><i class="fa-solid fa-file-pdf"></i> Receipt</button>
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No circulation history yet.")}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function renewMyBook(issueId) {
  try {
    const res = await apiFetch("/api/circulation/renew", { method: "POST", body: JSON.stringify({ issue_id: issueId }) });
    UI.toast(`Renewed! New due date: ${UI.fmtDate(res.new_due_date)}`, "success");
    switchMemberTab(memberState.currentTab);
  } catch (e) { UI.toast(e.message, "error"); }
}

async function renderMemberReservations() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading your reservations...");
  try {
    const rows = await apiFetch("/api/circulation/reservations");
    root.innerHTML = `
      <div class="section-header"><div><h1>My Book Reservations</h1><p>Track waiting list queue positions and pickup readiness</p></div></div>
      <div class="card">
        ${rows.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Reservation No</th><th>Book Title</th><th>Queue #</th><th>Reserved At</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>${rows.map((r) => `
              <tr>
                <td><strong>${UI.escape(r.reservation_number)}</strong></td>
                <td>${UI.escape(r.book_title)}</td>
                <td>#${r.queue_position}</td>
                <td>${UI.fmtDateTime(r.reserved_at)}</td>
                <td>${UI.statusBadge(r.status)}</td>
                <td>${(r.status === "waiting" || r.status === "ready") ? `<button class="btn btn-sm btn-danger" onclick="cancelMyReservation(${r.id})">Cancel</button>` : "-"}</td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No reservations found.")}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function cancelMyReservation(id) {
  try {
    await apiFetch(`/api/circulation/reservations/${id}/cancel`, { method: "POST" });
    UI.toast("Reservation cancelled", "success");
    renderMemberReservations();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function renderMemberFines() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading fine & payment history...");
  try {
    const rows = await apiFetch("/api/fines");
    root.innerHTML = `
      <div class="section-header"><div><h1>Fines &amp; Payment History</h1><p>View assessed charges, waivers, and download payment receipts</p></div></div>
      <div class="card">
        ${rows.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Fine No</th><th>Type</th><th>Reason</th><th>Amount</th><th>Paid</th><th>Waived</th><th>Balance</th><th>Status</th><th>Receipts</th></tr></thead>
            <tbody>${rows.map((f) => `
              <tr>
                <td><strong>${UI.escape(f.fine_number)}</strong></td>
                <td>${UI.escape(f.fine_type)}</td>
                <td>${UI.escape(f.reason || "-")}</td>
                <td>${UI.fmtMoney(f.amount)}</td>
                <td>${UI.fmtMoney(f.paid_amount)}</td>
                <td>${UI.fmtMoney(f.waived_amount)}</td>
                <td><strong>${UI.fmtMoney(f.balance_amount)}</strong></td>
                <td>${UI.statusBadge(f.status)}</td>
                <td>${(f.payments || []).map((p) => `<button class="btn btn-sm btn-outline" onclick="downloadWithAuth('/api/fines/payments/${p.id}/receipt/pdf','${p.receipt_number}.pdf')">${UI.escape(p.receipt_number)}</button>`).join(" ") || "-"}</td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("Zero fines on your account!", "fa-face-smile")}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function renderMemberDigital() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading digital library repository...");
  try {
    const items = await apiFetch("/api/digital");
    root.innerHTML = `
      <div class="section-header"><div><h1>Digital Library</h1><p>Licensed e-books, institutional PDFs, and academic repositories</p></div></div>
      <div class="book-grid">
        ${items.length ? items.map((d) => `
          <div class="book-card">
            <div class="book-cover-box" style="height:130px;">
              <span class="badge badge-gold" style="align-self:flex-start;">${UI.escape(d.resource_type)}</span>
              <div style="font-weight:700;">${UI.escape(d.title)}</div>
            </div>
            <div class="book-card-body">
              <strong>${UI.escape(d.title)}</strong>
              <span style="font-size:0.8rem;color:var(--text-secondary);">${UI.escape(d.author_names || "-")}</span>
              <span style="font-size:0.75rem;color:var(--text-muted);">License: ${UI.escape(d.license_type.replace(/_/g, " "))}</span>
            </div>
            <div class="book-card-footer">
              ${d.file_path && d.allow_download ? `<button class="btn btn-sm btn-primary" onclick="downloadWithAuth('/api/digital/${d.id}/download','resource_${d.id}.pdf')"><i class="fa-solid fa-download"></i> Download</button>` : ""}
              ${d.external_url ? `<a href="${UI.escape(d.external_url)}" target="_blank" rel="noopener" class="btn btn-sm btn-outline"><i class="fa-solid fa-arrow-up-right-from-square"></i> Open Link</a>` : ""}
            </div>
          </div>
        `).join("") : UI.emptyHtml("No digital resources published yet.")}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function renderMemberCard() {
  const root = document.getElementById("portalMain");
  const mid = memberState.user.member_id;
  if (!mid) { root.innerHTML = UI.emptyHtml("No linked membership profile found for your account.", "fa-id-card"); return; }
  root.innerHTML = UI.loadingHtml("Generating digital membership card...");
  try {
    const card = await apiFetch(`/api/members/${mid}/card`);
    root.innerHTML = `
      <div class="section-header">
        <div><h1>Digital Library Membership Card</h1><p>Present QR or Barcode at the circulation desk for rapid checkout</p></div>
        <button class="btn btn-primary" onclick="downloadWithAuth('/api/members/${mid}/card/pdf','${card.member_code}_card.pdf')"><i class="fa-solid fa-file-pdf"></i> Download Card PDF</button>
      </div>
      <div class="card" style="max-width:620px;background:linear-gradient(135deg,var(--navy-950),var(--navy-800));color:#fff;border:2px solid var(--gold-500);">
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid rgba(255,255,255,0.14);padding-bottom:12px;margin-bottom:16px;">
          <div>
            <div style="font-size:0.74rem;color:var(--gold-400);letter-spacing:0.08em;">GRANTHIKA OFFICIAL PASS</div>
            <h2 style="font-size:1.25rem;margin-top:2px;">${UI.escape(card.full_name)}</h2>
          </div>
          ${UI.statusBadge(card.status)}
        </div>
        <div style="display:grid;grid-template-columns:1fr auto;gap:18px;align-items:center;">
          <div style="display:grid;gap:7px;font-size:0.86rem;">
            <div><strong>Member ID:</strong> ${UI.escape(card.member_code)}</div>
            <div><strong>Category:</strong> ${UI.escape(card.category_name)}</div>
            <div><strong>Department:</strong> ${UI.escape(card.department_name || "-")}</div>
            <div><strong>Enrollment / ID:</strong> ${UI.escape(card.enrollment_number || "-")}</div>
            <div><strong>Borrowing Limit:</strong> ${card.max_books} Books (${card.loan_days} days)</div>
            <div><strong>Valid Until:</strong> ${UI.fmtDate(card.expiry_date)}</div>
          </div>
          <div style="background:#fff;padding:10px;border-radius:10px;text-align:center;">
            <img src="${UI.escape(apiAssetUrl(card.qr_code_url))}" alt="Member QR" style="width:120px;height:120px;display:block;">
            <small style="color:#0a192f;font-weight:700;font-size:0.7rem;">${UI.escape(card.barcode)}</small>
          </div>
        </div>
        <div style="margin-top:14px;background:#fff;padding:8px;border-radius:8px;text-align:center;">
          <img src="${UI.escape(apiAssetUrl(card.barcode_url))}" alt="Member Barcode" style="max-height:54px;">
        </div>
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function renderDonateBookModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading your book donations...");
  try {
    const rows = await apiFetch("/api/donations");
    root.innerHTML = `
      <div class="section-header">
        <div>
          <h1>Donate a Book to GRANTHIKA</h1>
          <p>Contribute textbooks, reference volumes, or study guides to help fellow students</p>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-hand-holding-heart"></i> Submit Book Donation Offer</span></div>
          <form id="stuDonateForm" style="display:grid;gap:10px;">
            <div class="form-group"><label>Book Title *</label><input id="dnTitle" class="form-control" placeholder="e.g. Data Communications and Networking" required></div>
            <div class="form-group"><label>Author(s)</label><input id="dnAuth" class="form-control" placeholder="e.g. Behrouz A. Forouzan"></div>
            <div class="form-grid">
              <div class="form-group"><label>ISBN (optional)</label><input id="dnIsbn" class="form-control"></div>
              <div class="form-group"><label>Publisher</label><input id="dnPub" class="form-control"></div>
              <div class="form-group"><label>Publication Year</label><input id="dnYear" type="number" class="form-control" placeholder="2023"></div>
              <div class="form-group"><label>Book Condition</label>
                <select id="dnCond" class="form-control">
                  <option value="new">Brand New / Unused</option>
                  <option value="good" selected>Good Condition</option>
                  <option value="fair">Fair / Readable</option>
                </select>
              </div>
              <div class="form-group"><label>Quantity (Copies)</label><input id="dnQty" type="number" class="form-control" value="1" min="1" max="50"></div>
            </div>
            <div class="form-group"><label>Additional Notes / Handover Details</label><textarea id="dnNotes" class="form-control" rows="2" placeholder="e.g. Available to drop off at Central Library Desk"></textarea></div>
            <button type="submit" class="btn btn-primary"><i class="fa-solid fa-paper-plane"></i> Submit Book Donation</button>
          </form>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-clock-rotate-left"></i> My Donated Books (${rows.length})</span></div>
          ${rows.length ? `
            <div class="table-wrap"><table class="data-table">
              <thead><tr><th>Ref</th><th>Book Title</th><th>Cond / Qty</th><th>Status</th><th>Library Remark</th></tr></thead>
              <tbody>${rows.map((d) => `
                <tr>
                  <td><strong>${UI.escape(d.donation_number)}</strong><br><small>${UI.fmtDate(d.created_at)}</small></td>
                  <td><strong>${UI.escape(d.title)}</strong><br><small>${UI.escape(d.author_names || "-")}</small></td>
                  <td>${UI.escape(d.book_condition)} &bull; ${d.quantity}</td>
                  <td>${UI.statusBadge(d.status)}</td>
                  <td><small>${UI.escape(d.review_notes || (d.status === "pending" ? "Awaiting librarian review" : "-"))}</small></td>
                </tr>
              `).join("")}</tbody>
            </table></div>
          ` : UI.emptyHtml("You have not submitted any book donations yet.", "fa-hand-holding-heart")}
        </div>
      </div>
    `;

    document.getElementById("stuDonateForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await apiFetch("/api/donations", {
          method: "POST",
          body: JSON.stringify({
            title: document.getElementById("dnTitle").value.trim(),
            author_names: document.getElementById("dnAuth").value.trim() || null,
            isbn: document.getElementById("dnIsbn").value.trim() || null,
            publisher_name: document.getElementById("dnPub").value.trim() || null,
            publication_year: document.getElementById("dnYear").value ? Number(document.getElementById("dnYear").value) : null,
            book_condition: document.getElementById("dnCond").value,
            quantity: Number(document.getElementById("dnQty").value || 1),
            notes: document.getElementById("dnNotes").value.trim() || null,
          }),
        });
        UI.toast(`Thank you! Donation ${res.donation_number} submitted for librarian review.`, "success");
        renderDonateBookModule();
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function renderFacultyRecommendations() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading faculty recommendations...");
  try {
    const reqs = await apiFetch("/api/acquisitions/requests");
    root.innerHTML = `
      <div class="section-header"><div><h1>Faculty Book Recommendations</h1><p>Recommend new textbooks &amp; research titles for procurement</p></div></div>
      <div class="grid-2">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-plus-circle"></i> Submit Purchase Recommendation</span></div>
          <form id="facRecForm" style="display:grid;gap:10px;">
            <div class="form-group"><label>Book Title</label><input id="frTitle" class="form-control" required></div>
            <div class="form-group"><label>Author(s)</label><input id="frAuthor" class="form-control"></div>
            <div class="form-grid">
              <div class="form-group"><label>ISBN</label><input id="frIsbn" class="form-control"></div>
              <div class="form-group"><label>Publisher</label><input id="frPub" class="form-control"></div>
              <div class="form-group"><label>Quantity</label><input id="frQty" type="number" class="form-control" value="3" min="1"></div>
              <div class="form-group"><label>Est. Price</label><input id="frPrice" type="number" step="0.01" class="form-control" value="1200"></div>
            </div>
            <div class="form-group"><label>Academic Justification</label><textarea id="frJust" class="form-control" rows="2" placeholder="Course syllabus / research lab requirement"></textarea></div>
            <button type="submit" class="btn btn-primary">Submit Recommendation</button>
          </form>
        </div>
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-list-check"></i> My Submitted Requests</span></div>
          ${reqs.length ? `
            <div class="table-wrap"><table class="data-table">
              <thead><tr><th>Req No</th><th>Title</th><th>Qty</th><th>Status</th></tr></thead>
              <tbody>${reqs.map((r) => `
                <tr><td><strong>${UI.escape(r.request_number)}</strong></td><td>${UI.escape(r.title)}</td><td>${r.quantity}</td><td>${UI.statusBadge(r.status)}</td></tr>
              `).join("")}</tbody>
            </table></div>
          ` : UI.emptyHtml("No recommendations submitted yet.")}
        </div>
      </div>
    `;
    document.getElementById("facRecForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await apiFetch("/api/acquisitions/requests", {
          method: "POST",
          body: JSON.stringify({
            title: document.getElementById("frTitle").value.trim(),
            author_names: document.getElementById("frAuthor").value.trim() || null,
            isbn: document.getElementById("frIsbn").value.trim() || null,
            publisher_name: document.getElementById("frPub").value.trim() || null,
            quantity: Number(document.getElementById("frQty").value || 1),
            estimated_price: Number(document.getElementById("frPrice").value || 0),
            justification: document.getElementById("frJust").value.trim() || null,
          }),
        });
        UI.toast("Book recommendation submitted!", "success");
        renderFacultyRecommendations();
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}
