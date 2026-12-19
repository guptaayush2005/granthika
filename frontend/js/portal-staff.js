/* GRANTHIKA — Enterprise Staff Portal (Admin & Librarian Suites) */

let staffState = {
  user: null,
  currentTab: "dashboard",
  charts: {},
  metadata: null,
};

function getStaffNav(roleCode) {
  const isAdmin = roleCode === "super_admin" || roleCode === "library_admin";
  const items = [
    { section: "Command", id: "dashboard", label: "Analytics Dashboard", icon: "fa-chart-pie" },
    { section: "Operations", id: "issue_book", label: "Issue Book", icon: "fa-arrow-right-from-bracket" },
    { section: "Operations", id: "submit_book", label: "Submit / Return Book", icon: "fa-rotate-left" },
    { section: "Operations", id: "circulation", label: "Circulation & Queue", icon: "fa-right-left" },
    { section: "Operations", id: "books", label: "Books & Cataloguing", icon: "fa-book" },
    { section: "Operations", id: "donations", label: "Book Donations", icon: "fa-hand-holding-heart" },
    { section: "Operations", id: "members", label: "Membership", icon: "fa-users" },
    { section: "Operations", id: "fines", label: "Fines & Payments", icon: "fa-indian-rupee-sign" },
    { section: "Resources", id: "acquisitions", label: "Acquisition & PO", icon: "fa-cart-flatbed" },
    { section: "Resources", id: "serials", label: "Serials & Journals", icon: "fa-newspaper" },
    { section: "Resources", id: "digital", label: "Digital Library", icon: "fa-tablet-screen-button" },
    { section: "Control", id: "inventory", label: "Barcode & Inventory", icon: "fa-barcode" },
    { section: "Control", id: "reports", label: "Reports & Exports", icon: "fa-file-export" },
  ];
  if (isAdmin) {
    items.push(
      { section: "Governance", id: "users", label: "Users & RBAC", icon: "fa-user-shield" },
      { section: "Governance", id: "audit", label: "Audit Logs", icon: "fa-clipboard-list" },
      { section: "Governance", id: "settings", label: "Library Settings", icon: "fa-gears" }
    );
  }
  return items;
}

document.addEventListener("DOMContentLoaded", async () => {
  const token = AuthStore.getAccessToken();
  const refresh = AuthStore.getRefreshToken();
  if (!token && !refresh) { window.location.href = appUrl("login.html"); return; }
  try {
    staffState.user = await apiFetch("/api/auth/me");
    AuthStore.updateUser(staffState.user);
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

  const u = staffState.user;
  if (!["super_admin", "library_admin", "librarian", "assistant_librarian"].includes(u.role_code)) {
    window.location.href = AuthStore.portalPathForRole(u.role_code);
    return;
  }

  document.getElementById("topUserName").textContent = u.full_name;
  document.getElementById("topUserRole").textContent = u.role_name;
  document.getElementById("topUserAvatar").textContent = u.full_name.split(" ").map((x) => x[0]).slice(0, 2).join("").toUpperCase();

  const navItems = getStaffNav(u.role_code);
  let html = "";
  let lastSection = "";
  for (const item of navItems) {
    if (item.section !== lastSection) {
      html += `<div class="nav-section-label">${item.section}</div>`;
      lastSection = item.section;
    }
    html += `<button class="nav-item ${item.id === "dashboard" ? "active" : ""}" data-tab="${item.id}" onclick="switchStaffTab('${item.id}')"><i class="fa-solid ${item.icon}"></i><span>${item.label}</span></button>`;
  }
  document.getElementById("sidebarNav").innerHTML = html;

  document.getElementById("globalSearchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      const q = e.target.value.trim();
      if (q) switchStaffTab("books", q);
    }
  });

  UI.loadNotifications();
  UI.startSessionMonitor(7000);
  try { staffState.metadata = await apiFetch("/api/catalog/metadata", { skipAuth: true }); } catch {}
  switchStaffTab("dashboard");
});

function switchStaffTab(tabId, preset = "") {
  staffState.currentTab = tabId;
  document.querySelectorAll("#sidebarNav .nav-item").forEach((el) => el.classList.toggle("active", el.dataset.tab === tabId));
  const activeBtn = document.querySelector(`#sidebarNav .nav-item[data-tab="${tabId}"]`);
  document.getElementById("breadcrumbActive").textContent = activeBtn ? activeBtn.textContent.trim() : tabId;
  document.getElementById("sidebar").classList.remove("open");

  const map = {
    dashboard: renderStaffDashboard,
    issue_book: renderIssueBookDesk,
    submit_book: renderSubmitBookDesk,
    circulation: renderCirculationDesk,
    books: () => renderBooksModule(preset),
    donations: renderDonationsModule,
    members: renderMembersModule,
    fines: renderFinesModule,
    acquisitions: renderAcquisitionsModule,
    serials: renderSerialsModule,
    digital: renderDigitalModule,
    inventory: renderInventoryModule,
    reports: renderReportsModule,
    users: renderUsersAdminModule,
    audit: renderAuditModule,
    settings: renderSettingsModule,
  };
  (map[tabId] || renderStaffDashboard)();
}

/* ==================== WHATSAPP OVERDUE ALERT HELPER ==================== */
function escJs(v) {
  return String(v || "").replace(/\\/g, "\\\\").replace(/'/g, "\\'").replace(/\n/g, " ");
}

function sendWhatsAppOverdueAlert(memberName, phone, bookTitle, issueNo, dueDateStr, daysOverdue, estFine) {
  let rawPhone = (phone || "").trim();
  if (!rawPhone) {
    rawPhone = prompt(`Enter WhatsApp phone number (with country code, e.g. 9198...) for ${memberName}:`, "");
    if (!rawPhone) return;
  }
  let digits = rawPhone.replace(/\D/g, "");
  if (digits.length === 10) digits = "91" + digits;
  if (digits.length < 10) {
    UI.toast("Invalid phone number for WhatsApp.", "error");
    return;
  }
  const msg =
    `Hello ${memberName},\n\n` +
    `This is an overdue reminder from GRANTHIKA Library.\n` +
    `Book: *${bookTitle}*\n` +
    `Issue Ref: ${issueNo}\n` +
    `Due Date: ${dueDateStr}\n` +
    `Days Overdue: *${daysOverdue} day(s)*\n` +
    `Estimated Accrued Fine: *₹${Number(estFine || 0).toFixed(2)}*\n\n` +
    `Please return or renew the book at the library desk at the earliest.`;
  const url = `https://wa.me/${digits}?text=${encodeURIComponent(msg)}`;
  window.open(url, "_blank", "noopener");
  UI.toast(`Opened WhatsApp reminder for ${memberName}`, "success");
}

function sendWhatsAppFineAlert(memberName, phone, fineNo, fineType, amount, balance, status, reason) {
  let rawPhone = (phone || "").trim();
  if (!rawPhone) {
    rawPhone = prompt(`Enter WhatsApp phone number (with country code, e.g. 9198...) for ${memberName}:`, "");
    if (!rawPhone) return;
  }
  let digits = rawPhone.replace(/\D/g, "");
  if (digits.length === 10) digits = "91" + digits;
  if (digits.length < 10) {
    UI.toast("Invalid phone number for WhatsApp.", "error");
    return;
  }
  const isSettled = status === "paid" || status === "waived";
  const msg = isSettled
    ? `Hello ${memberName},\n\n` +
      `Your library fine *${fineNo}* (${fineType}) of ₹${Number(amount || 0).toFixed(2)} has been marked as *${status.toUpperCase()}*.\n` +
      `Thank you — GRANTHIKA Library.`
    : `Hello ${memberName},\n\n` +
      `This is a fine payment reminder from GRANTHIKA Library.\n` +
      `Fine Ref: *${fineNo}* (${fineType})\n` +
      `Reason: ${reason || "Library fine"}\n` +
      `Total Fine: ₹${Number(amount || 0).toFixed(2)}\n` +
      `Pending Balance: *₹${Number(balance || 0).toFixed(2)}*\n\n` +
      `Please clear the pending dues at the library counter.`;
  window.open(`https://wa.me/${digits}?text=${encodeURIComponent(msg)}`, "_blank", "noopener");
  UI.toast(`Opened WhatsApp fine alert for ${memberName}`, "success");
}

/* ==================== 1. DASHBOARD & CHARTS ==================== */
async function renderStaffDashboard() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Computing live institutional analytics...");
  try {
    const [data, overdueList] = await Promise.all([
      apiFetch("/api/reports/dashboard"),
      apiFetch("/api/circulation/overdue"),
    ]);
    const k = data.kpis;
    root.innerHTML = `
      <div class="section-header">
        <div>
          <h1>Institutional Library Command Dashboard</h1>
          <p>Live operational metrics synchronized from MySQL transactional records</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-outline btn-sm" onclick="dispatchReminders()"><i class="fa-solid fa-paper-plane"></i> Dispatch Due Alerts</button>
          <button class="btn btn-primary btn-sm" onclick="switchStaffTab('circulation')"><i class="fa-solid fa-barcode"></i> Circulation Desk</button>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card"><div><div class="kpi-label">Total Titles / Copies</div><div class="kpi-value">${k.total_books} / ${k.total_copies}</div><div class="kpi-sub">${k.available_books} available &bull; ${k.issued_books} issued</div></div><div class="kpi-icon"><i class="fa-solid fa-books"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Members</div><div class="kpi-value">${k.active_members} / ${k.total_members}</div><div class="kpi-sub">Active / Total registered</div></div><div class="kpi-icon success"><i class="fa-solid fa-users"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Overdue &amp; Queue</div><div class="kpi-value">${k.overdue_books}</div><div class="kpi-sub">${k.pending_reservations} pending reservations</div></div><div class="kpi-icon danger"><i class="fa-solid fa-triangle-exclamation"></i></div></div>
        <div class="kpi-card"><div><div class="kpi-label">Fine Collection</div><div class="kpi-value">${UI.fmtMoney(k.fine_collected)}</div><div class="kpi-sub">${UI.fmtMoney(k.fine_pending)} pending dues</div></div><div class="kpi-icon gold"><i class="fa-solid fa-indian-rupee-sign"></i></div></div>
      </div>

      <div class="grid-2" style="margin-bottom:20px;">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-chart-column"></i> Monthly Issues vs Returns</span></div>
          <div class="chart-box"><canvas id="chartCirculation"></canvas></div>
        </div>
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-chart-pie"></i> Collection by Category</span></div>
          <div class="chart-box"><canvas id="chartCategories"></canvas></div>
        </div>
      </div>

      <div class="card" style="margin-bottom:20px;border-left:4px solid var(--danger);">
        <div class="card-header">
          <span class="card-title"><i class="fa-solid fa-bell" style="color:var(--danger);"></i> Overdue Books &amp; WhatsApp Reminders (${overdueList.length})</span>
          <button class="btn btn-sm btn-outline" onclick="switchStaffTab('circulation')">Open Circulation Desk</button>
        </div>
        ${overdueList.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Issue No</th><th>Member</th><th>Phone</th><th>Book Title</th><th>Due Date</th><th>Overdue</th><th>Est. Fine</th><th>WhatsApp Alert</th></tr></thead>
            <tbody>${overdueList.map((o) => `
              <tr>
                <td><strong>${UI.escape(o.issue_number)}</strong></td>
                <td><strong>${UI.escape(o.member_name)}</strong><br><small>${UI.escape(o.member_code)}</small></td>
                <td>${UI.escape(o.member_phone || "Not set")}</td>
                <td>${UI.escape(o.book_title)}</td>
                <td>${UI.fmtDate(o.due_date)}</td>
                <td><span class="badge badge-danger">${o.days_overdue} days</span></td>
                <td><strong>${UI.fmtMoney(o.estimated_fine)}</strong></td>
                <td>
                  <button class="btn btn-sm btn-success" style="background:#16a34a;border-color:#16a34a;" onclick="sendWhatsAppOverdueAlert('${UI.escape(o.member_name)}','${UI.escape(o.member_phone || "")}','${UI.escape(o.book_title)}','${UI.escape(o.issue_number)}','${UI.fmtDate(o.due_date)}',${o.days_overdue},${o.estimated_fine})">
                    <i class="fa-brands fa-whatsapp"></i> Send WhatsApp
                  </button>
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No overdue books right now!", "fa-circle-check")}
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-fire"></i> Popular Titles</span></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Title</th><th>Issues</th><th>Available</th></tr></thead>
            <tbody>${(data.popular_books || []).map((b) => `
              <tr><td><strong>${UI.escape(b.title)}</strong></td><td>${b.issue_count}</td><td>${b.available_copies}/${b.total_copies}</td></tr>
            `).join("")}</tbody>
          </table></div>
        </div>
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-building-columns"></i> Department &amp; Acquisition Overview</span></div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:14px;">
            <div style="padding:10px;background:var(--bg-surface-2);border-radius:8px;border:1px solid var(--border-color);"><small>Pending PRs</small><div style="font-size:1.25rem;font-weight:800;">${data.acquisition_stats.pending_requests}</div></div>
            <div style="padding:10px;background:var(--bg-surface-2);border-radius:8px;border:1px solid var(--border-color);"><small>Active POs</small><div style="font-size:1.25rem;font-weight:800;">${data.acquisition_stats.active_orders}</div></div>
            <div style="padding:10px;background:var(--bg-surface-2);border-radius:8px;border:1px solid var(--border-color);"><small>PO Spend</small><div style="font-size:1.1rem;font-weight:800;">${UI.fmtMoney(data.acquisition_stats.total_committed_spend)}</div></div>
          </div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Department</th><th>Members</th></tr></thead>
            <tbody>${(data.department_stats || []).map((d) => `<tr><td>${UI.escape(d.department)}</td><td><strong>${d.members}</strong></td></tr>`).join("")}</tbody>
          </table></div>
        </div>
      </div>
    `;

    Object.values(staffState.charts).forEach((c) => { try { c.destroy(); } catch {} });
    if (window.Chart) {
      staffState.charts.circ = new Chart(document.getElementById("chartCirculation"), {
        type: "bar",
        data: {
          labels: data.monthly_circulation.map((m) => m.month),
          datasets: [
            { label: "Issues", data: data.monthly_circulation.map((m) => m.issues), backgroundColor: "#1d4ed8", borderRadius: 6 },
            { label: "Returns", data: data.monthly_circulation.map((m) => m.returns), backgroundColor: "#c9a227", borderRadius: 6 },
          ],
        },
        options: { responsive: true, maintainAspectRatio: false },
      });

      staffState.charts.cats = new Chart(document.getElementById("chartCategories"), {
        type: "doughnut",
        data: {
          labels: data.category_distribution.map((c) => c.category),
          datasets: [{
            data: data.category_distribution.map((c) => c.count),
            backgroundColor: ["#0a192f", "#1d4ed8", "#c9a227", "#059669", "#0284c7", "#7c3aed"],
          }],
        },
        options: { responsive: true, maintainAspectRatio: false },
      });
    }
  } catch (err) {
    root.innerHTML = UI.emptyHtml(err.message, "fa-triangle-exclamation");
  }
}

async function dispatchReminders() {
  try {
    const res = await apiFetch("/api/notifications/dispatch-reminders", { method: "POST" });
    UI.toast(`Dispatched ${res.reminders_dispatched} reminder alerts`, "success");
    UI.loadNotifications();
  } catch (e) { UI.toast(e.message, "error"); }
}

/* ==================== 2A. DEDICATED ISSUE BOOK DESK ==================== */
let _lastIssuedBanner = null;

async function renderIssueBookDesk() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading Issue Book desk...");
  try {
    const [activeIssues, members, booksData] = await Promise.all([
      apiFetch("/api/circulation/issues?limit=50"),
      apiFetch("/api/members?status=active"),
      apiFetch("/api/books?limit=150"),
    ]);

    const currentlyIssued = activeIssues.filter((i) => i.status === "issued" || i.status === "overdue");
    const memberOpts = members.map((m) => `<option value="${UI.escape(m.member_code)}">${UI.escape(m.full_name)} (${UI.escape(m.member_code)} - ${UI.escape(m.category_name)})</option>`).join("");
    const bookOpts = (booksData.items || []).map((b) => `<option value="${b.id}">${UI.escape(b.title)} ${b.is_reference_only ? "[READING-ROOM ONLY - NON-ISSUABLE]" : `[${b.available_copies}/${b.total_copies} avail]`}</option>`).join("");

    const bannerHtml = _lastIssuedBanner ? `
      <div class="card" style="margin-bottom:18px;border-left:5px solid var(--success);background:var(--success-bg);">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
          <div>
            <strong style="color:var(--success);font-size:1rem;"><i class="fa-solid fa-circle-check"></i> Book Issued Successfully!</strong>
            <p style="font-size:0.86rem;margin-top:4px;">
              <strong>${UI.escape(_lastIssuedBanner.book_title)}</strong> (${UI.escape(_lastIssuedBanner.accession_number)}) issued to
              <strong>${UI.escape(_lastIssuedBanner.member_name)}</strong> (${UI.escape(_lastIssuedBanner.member_code)}) &bull;
              Due Date: <strong>${UI.fmtDate(_lastIssuedBanner.due_date)}</strong> &bull; Ref: <code>${UI.escape(_lastIssuedBanner.issue_number)}</code>
            </p>
          </div>
          <div style="display:flex;gap:8px;">
            <button class="btn btn-sm btn-primary" onclick="downloadWithAuth('/api/circulation/issues/${_lastIssuedBanner.id}/receipt/pdf','${UI.escape(_lastIssuedBanner.issue_number)}.pdf')"><i class="fa-solid fa-file-pdf"></i> Download Receipt</button>
            <button class="btn btn-sm btn-outline" onclick="_lastIssuedBanner=null;renderIssueBookDesk();">Dismiss</button>
          </div>
        </div>
      </div>
    ` : "";

    root.innerHTML = `
      <div class="section-header">
        <div><h1>Issue Book Desk</h1><p>Verify member &amp; book eligibility live — Reading-Room Only books are strictly non-issuable</p></div>
        <button class="btn btn-outline btn-sm" onclick="switchStaffTab('submit_book')"><i class="fa-solid fa-rotate-left"></i> Go to Submit / Return</button>
      </div>

      ${bannerHtml}

      <div class="card" style="margin-bottom:20px;">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-arrow-right-from-bracket"></i> Issue Book to Member</span></div>
        <form id="dedicatedIssueForm" style="display:grid;gap:16px;">
          <div class="grid-2">
            <div style="display:grid;gap:10px;padding:14px;background:var(--bg-surface-2);border-radius:10px;border:1px solid var(--border-color);">
              <div class="form-group">
                <label>1. Quick Select Member</label>
                <select id="issQuickMem" class="form-control"><option value="">-- Select active member --</option>${memberOpts}</select>
              </div>
              <div class="form-group">
                <label>Or Enter Member Code / Barcode *</label>
                <div style="display:flex;gap:6px;">
                  <input id="issMemberCode" class="form-control" placeholder="e.g. MEM-STU-0001 or MBR000002" required>
                  <button type="button" class="btn btn-outline btn-sm" onclick="previewIssueMember()">Verify</button>
                </div>
              </div>
              <div id="issMemberPreview" style="font-size:0.83rem;color:var(--text-secondary);">Select or scan a member to check borrowing limit.</div>
            </div>

            <div style="display:grid;gap:10px;padding:14px;background:var(--bg-surface-2);border-radius:10px;border:1px solid var(--border-color);">
              <div class="form-group">
                <label>2. Quick Pick Book (loads available copy)</label>
                <select id="issQuickBook" class="form-control"><option value="">-- Select book title --</option>${bookOpts}</select>
              </div>
              <div class="form-group">
                <label>Or Scan Copy Barcode / Accession No *</label>
                <div style="display:flex;gap:6px;">
                  <input id="issCopyCode" class="form-control" placeholder="e.g. BK00000201 or ACC-2026-0003" required>
                  <button type="button" class="btn btn-outline btn-sm" onclick="previewIssueCopy()">Verify</button>
                </div>
              </div>
              <div id="issCopyPreview" style="font-size:0.83rem;color:var(--text-secondary);">Scan or pick a book copy to verify issuable status.</div>
            </div>
          </div>

          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;">
            <div class="form-group" style="flex:1;min-width:220px;"><label>Remarks (optional)</label><input id="issBookRemarks" class="form-control" placeholder="e.g. Semester textbook loan"></div>
            <button type="submit" id="confirmIssueBtn" class="btn btn-primary btn-lg"><i class="fa-solid fa-check"></i> Confirm &amp; Issue Book</button>
          </div>
        </form>
      </div>

      <div class="card">
        <div class="card-header">
          <span class="card-title"><i class="fa-solid fa-book-open-reader"></i> Currently Issued Books (${currentlyIssued.length})</span>
          <span class="badge badge-info">Visible Live</span>
        </div>
        ${currentlyIssued.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Issue No</th><th>Issued To (Member)</th><th>Book Title</th><th>Copy / Barcode</th><th>Issued On</th><th>Due Date</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>${currentlyIssued.map((i) => `
              <tr>
                <td><strong>${UI.escape(i.issue_number)}</strong></td>
                <td><strong>${UI.escape(i.member_name)}</strong><br><small>${UI.escape(i.member_code)} &bull; ${UI.escape(i.member_phone || "-")}</small></td>
                <td>${UI.escape(i.book_title)}</td>
                <td>${UI.escape(i.accession_number)}<br><code>${UI.escape(i.barcode)}</code></td>
                <td>${UI.fmtDate(i.issue_date)}</td>
                <td>${UI.fmtDate(i.due_date)} ${i.days_overdue > 0 ? `<br><small style="color:var(--danger);font-weight:700;">${i.days_overdue}d overdue (${UI.fmtMoney(i.estimated_fine)})</small>` : ""}</td>
                <td>${UI.statusBadge(i.status)}</td>
                <td style="display:flex;gap:5px;flex-wrap:wrap;">
                  ${i.status === "overdue" ? `<button class="btn btn-sm btn-success" style="background:#16a34a;border-color:#16a34a;" onclick="sendWhatsAppOverdueAlert('${escJs(i.member_name)}','${escJs(i.member_phone)}','${escJs(i.book_title)}','${escJs(i.issue_number)}','${UI.fmtDate(i.due_date)}',${i.days_overdue},${i.estimated_fine})"><i class="fa-brands fa-whatsapp"></i></button>` : ""}
                  <button class="btn btn-sm btn-outline" onclick="downloadWithAuth('/api/circulation/issues/${i.id}/receipt/pdf','${UI.escape(i.issue_number)}.pdf')"><i class="fa-solid fa-file-pdf"></i> Receipt</button>
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No books are currently issued out.", "fa-book-open")}
      </div>
    `;

    document.getElementById("issQuickMem").onchange = (e) => {
      if (e.target.value) {
        document.getElementById("issMemberCode").value = e.target.value;
        previewIssueMember();
      }
    };

    document.getElementById("issQuickBook").onchange = async (e) => {
      const bid = e.target.value;
      if (!bid) return;
      try {
        const detail = await apiFetch(`/api/opac/books/${bid}`);
        const availCopy = (detail.copies || []).find((c) => c.availability_status === "available") || (detail.copies || [])[0];
        if (availCopy) {
          document.getElementById("issCopyCode").value = availCopy.barcode;
          previewIssueCopy();
        } else {
          document.getElementById("issCopyCode").value = "";
          document.getElementById("issCopyPreview").innerHTML = `<span class="badge badge-danger">No physical copies registered for this book.</span>`;
        }
      } catch (err) { UI.toast(err.message, "error"); }
    };

    document.getElementById("dedicatedIssueForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await apiFetch("/api/circulation/issue", {
          method: "POST",
          body: JSON.stringify({
            member_identifier: document.getElementById("issMemberCode").value.trim(),
            copy_identifier: document.getElementById("issCopyCode").value.trim(),
            remarks: document.getElementById("issBookRemarks").value.trim() || null,
          }),
        });
        _lastIssuedBanner = res;
        UI.toast(`Issued '${res.book_title}' to ${res.member_name}!`, "success");
        renderIssueBookDesk();
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function previewIssueMember() {
  const val = document.getElementById("issMemberCode").value.trim();
  const box = document.getElementById("issMemberPreview");
  if (!val) return;
  box.innerHTML = "Checking member...";
  try {
    const m = await apiFetch(`/api/circulation/member-lookup/${encodeURIComponent(val)}`);
    box.innerHTML = `
      <div style="padding:10px;border-radius:8px;background:var(--bg-surface);border:1px solid ${m.can_borrow ? "var(--success)" : "var(--danger)"};">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <strong>${UI.escape(m.full_name)}</strong>
          ${m.can_borrow ? '<span class="badge badge-success">Eligible</span>' : '<span class="badge badge-danger">Blocked</span>'}
        </div>
        <div style="font-size:0.78rem;margin-top:4px;">
          ${UI.escape(m.category_name)} &bull; Active Loans: <strong>${m.active_loans}/${m.max_books}</strong> &bull;
          Unpaid Fines: <strong>${UI.fmtMoney(m.unpaid_fines)}</strong> &bull; Valid: ${UI.fmtDate(m.expiry_date)}
        </div>
        ${m.block_reason ? `<div style="color:var(--danger);font-weight:700;font-size:0.78rem;margin-top:4px;">${UI.escape(m.block_reason)}</div>` : ""}
      </div>
    `;
  } catch (err) {
    box.innerHTML = `<span style="color:var(--danger);">${UI.escape(err.message)}</span>`;
  }
}

async function previewIssueCopy() {
  const val = document.getElementById("issCopyCode").value.trim();
  const box = document.getElementById("issCopyPreview");
  const btn = document.getElementById("confirmIssueBtn");
  if (!val) return;
  box.innerHTML = "Checking copy...";
  try {
    const c = await apiFetch(`/api/circulation/copy-lookup/${encodeURIComponent(val)}`);
    if (btn) btn.disabled = !c.issuable;
    box.innerHTML = `
      <div style="padding:10px;border-radius:8px;background:var(--bg-surface);border:1px solid ${c.issuable ? "var(--success)" : "var(--danger)"};">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
          <strong>${UI.escape(c.title)}</strong>
          ${c.is_reference_only ? '<span class="badge badge-danger">NON-ISSUABLE (Reading Only)</span>' : (c.issuable ? '<span class="badge badge-success">Issuable</span>' : `<span class="badge badge-danger">${UI.escape(c.availability_status)}</span>`)}
        </div>
        <div style="font-size:0.78rem;margin-top:4px;">
          Accession: <strong>${UI.escape(c.accession_number)}</strong> &bull; Rack/Shelf: <strong>${UI.escape(c.rack_number || "-")}/${UI.escape(c.shelf_number || "-")}</strong>
        </div>
        ${c.block_reason ? `<div style="color:var(--danger);font-weight:700;font-size:0.78rem;margin-top:4px;"><i class="fa-solid fa-ban"></i> ${UI.escape(c.block_reason)}</div>` : ""}
      </div>
    `;
  } catch (err) {
    if (btn) btn.disabled = false;
    box.innerHTML = `<span style="color:var(--danger);">${UI.escape(err.message)}</span>`;
  }
}

/* ==================== 2B. DEDICATED SUBMIT / RETURN BOOK DESK ==================== */
let _lastReturnedBanner = null;

async function renderSubmitBookDesk() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading Book Submit / Return desk...");
  try {
    const issues = await apiFetch("/api/circulation/issues?limit=100");
    const activeLoans = issues.filter((i) => i.status === "issued" || i.status === "overdue");
    const returnedLoans = issues.filter((i) => i.status === "returned" || i.status === "lost").slice(0, 15);

    const bannerHtml = _lastReturnedBanner ? `
      <div class="card" style="margin-bottom:18px;border-left:5px solid var(--royal-600);background:var(--info-bg);">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
          <div>
            <strong style="color:var(--royal-600);font-size:1rem;"><i class="fa-solid fa-box-archive"></i> Book Submitted / Returned (${UI.escape(_lastReturnedBanner.return_number)})</strong>
            <p style="font-size:0.86rem;margin-top:4px;">
              Issue: <code>${UI.escape(_lastReturnedBanner.issue_number)}</code> &bull; Overdue: <strong>${_lastReturnedBanner.days_overdue} day(s)</strong> &bull;
              Assessed Fine: <strong>${UI.fmtMoney(_lastReturnedBanner.total_fine)}</strong> &bull; Copy Status: ${UI.statusBadge(_lastReturnedBanner.copy_status)}
            </p>
          </div>
          <button class="btn btn-sm btn-outline" onclick="_lastReturnedBanner=null;renderSubmitBookDesk();">Dismiss</button>
        </div>
      </div>
    ` : "";

    root.innerHTML = `
      <div class="section-header">
        <div><h1>Submit / Return Book Desk</h1><p>Scan barcode or click any active loan below to process book submission and calculate fines</p></div>
        <button class="btn btn-primary btn-sm" onclick="switchStaffTab('issue_book')"><i class="fa-solid fa-arrow-right-from-bracket"></i> Go to Issue Book</button>
      </div>

      ${bannerHtml}

      <div class="card" style="margin-bottom:20px;">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-rotate-left"></i> Process Book Submission</span></div>
        <form id="dedicatedSubmitForm" class="form-grid" style="align-items:end;">
          <div class="form-group"><label>Copy Barcode / Accession / Issue No *</label><input id="subIdent" class="form-control" placeholder="e.g. BK00000101 or ISS-2026-0001" required></div>
          <div class="form-group"><label>Book Condition</label>
            <select id="subCond" class="form-control"><option value="good">Good</option><option value="damaged">Damaged</option><option value="lost">Lost</option></select>
          </div>
          <div class="form-group"><label>Damage / Lost Charge</label><input id="subCharge" type="number" step="0.01" class="form-control" value="0"></div>
          <div class="form-group"><button type="submit" class="btn btn-gold btn-lg"><i class="fa-solid fa-check-double"></i> Submit / Return Book</button></div>
        </form>
      </div>

      <div class="card" style="margin-bottom:20px;">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-list-check"></i> Active Issued Books Pending Return (${activeLoans.length})</span></div>
        ${activeLoans.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Issue No</th><th>Member</th><th>Book Title</th><th>Barcode</th><th>Due Date</th><th>Overdue / Est. Fine</th><th>Actions</th></tr></thead>
            <tbody>${activeLoans.map((i) => `
              <tr>
                <td><strong>${UI.escape(i.issue_number)}</strong></td>
                <td><strong>${UI.escape(i.member_name)}</strong><br><small>${UI.escape(i.member_code)}</small></td>
                <td>${UI.escape(i.book_title)}</td>
                <td><code>${UI.escape(i.barcode)}</code></td>
                <td>${UI.fmtDate(i.due_date)}</td>
                <td>${i.days_overdue > 0 ? `<span class="badge badge-danger">${i.days_overdue}d &bull; ${UI.fmtMoney(i.estimated_fine)}</span>` : `<span class="badge badge-success">On Time</span>`}</td>
                <td style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button class="btn btn-sm btn-primary" onclick="document.getElementById('subIdent').value='${escJs(i.barcode)}';document.getElementById('subIdent').focus();">Select to Submit</button>
                  ${i.status === "overdue" ? `<button class="btn btn-sm btn-success" style="background:#16a34a;border-color:#16a34a;" onclick="sendWhatsAppOverdueAlert('${escJs(i.member_name)}','${escJs(i.member_phone)}','${escJs(i.book_title)}','${escJs(i.issue_number)}','${UI.fmtDate(i.due_date)}',${i.days_overdue},${i.estimated_fine})"><i class="fa-brands fa-whatsapp"></i></button>` : ""}
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("All issued books have been returned!", "fa-circle-check")}
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-clock-rotate-left"></i> Recently Submitted / Returned Books</span></div>
        ${returnedLoans.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Issue No</th><th>Member</th><th>Book Title</th><th>Issued</th><th>Returned</th><th>Status</th></tr></thead>
            <tbody>${returnedLoans.map((i) => `
              <tr><td><strong>${UI.escape(i.issue_number)}</strong></td><td>${UI.escape(i.member_name)}</td><td>${UI.escape(i.book_title)}</td><td>${UI.fmtDate(i.issue_date)}</td><td>${UI.fmtDate(i.return_date)}</td><td>${UI.statusBadge(i.status)}</td></tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No recent returns yet.")}
      </div>
    `;

    document.getElementById("dedicatedSubmitForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await apiFetch("/api/circulation/return", {
          method: "POST",
          body: JSON.stringify({
            issue_or_copy_identifier: document.getElementById("subIdent").value.trim(),
            condition_on_return: document.getElementById("subCond").value,
            damage_charge: Number(document.getElementById("subCharge").value || 0),
          }),
        });
        _lastReturnedBanner = res;
        UI.toast(`Book returned (${res.return_number})! Fine: ${UI.fmtMoney(res.total_fine)}`, "success");
        renderSubmitBookDesk();
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

/* ==================== 2C. CIRCULATION & QUEUE ==================== */
async function renderCirculationDesk() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading circulation desk...");
  try {
    const [issues, reservations, overdueList] = await Promise.all([
      apiFetch("/api/circulation/issues?limit=100"),
      apiFetch("/api/circulation/reservations"),
      apiFetch("/api/circulation/overdue"),
    ]);
    root.innerHTML = `
      <div class="section-header"><div><h1>Circulation Desk</h1><p>Barcode-enabled Issue, Return, Renewal, Reservation, Overdue WhatsApp Alerts &amp; Receipts</p></div></div>
      <div class="grid-2" style="margin-bottom:20px;">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-arrow-right-from-bracket"></i> Issue Book</span></div>
          <form id="issueBookForm" style="display:grid;gap:10px;">
            <div class="form-group"><label>Member Barcode / Code / ID</label><input id="issMember" class="form-control" placeholder="e.g. MBR000002 or MEM-STU-0001" required></div>
            <div class="form-group"><label>Copy Barcode / Accession No</label><input id="issCopy" class="form-control" placeholder="e.g. BK00000201 or ACC-2026-0003" required></div>
            <div class="form-group"><label>Remarks (optional)</label><input id="issRemarks" class="form-control"></div>
            <button type="submit" class="btn btn-primary"><i class="fa-solid fa-check"></i> Issue Book</button>
          </form>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-rotate-left"></i> Return Book</span></div>
          <form id="returnBookForm" style="display:grid;gap:10px;">
            <div class="form-group"><label>Copy Barcode / Accession / Issue No</label><input id="retIdent" class="form-control" placeholder="e.g. BK00000101 or ISS-2026-0001" required></div>
            <div class="form-grid">
              <div class="form-group"><label>Return Condition</label>
                <select id="retCondition" class="form-control"><option value="good">Good</option><option value="damaged">Damaged</option><option value="lost">Lost</option></select>
              </div>
              <div class="form-group"><label>Damage / Lost Charge</label><input id="retCharge" type="number" step="0.01" class="form-control" value="0"></div>
            </div>
            <button type="submit" class="btn btn-gold"><i class="fa-solid fa-box-archive"></i> Process Return &amp; Calculate Fine</button>
          </form>
        </div>
      </div>

      ${overdueList.length ? `
        <div class="card" style="margin-bottom:20px;border-left:4px solid var(--danger);">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-triangle-exclamation" style="color:var(--danger);"></i> Overdue Borrowers — Quick WhatsApp Alert (${overdueList.length})</span></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Member</th><th>Phone</th><th>Book</th><th>Days Overdue</th><th>Est. Fine</th><th>Action</th></tr></thead>
            <tbody>${overdueList.map((o) => `
              <tr>
                <td><strong>${UI.escape(o.member_name)}</strong> (${UI.escape(o.member_code)})</td>
                <td>${UI.escape(o.member_phone || "-")}</td>
                <td>${UI.escape(o.book_title)}</td>
                <td><span class="badge badge-danger">${o.days_overdue} days</span></td>
                <td><strong>${UI.fmtMoney(o.estimated_fine)}</strong></td>
                <td style="display:flex;gap:6px;">
                  <button class="btn btn-sm btn-success" style="background:#16a34a;border-color:#16a34a;" onclick="sendWhatsAppOverdueAlert('${UI.escape(o.member_name)}','${UI.escape(o.member_phone || "")}','${UI.escape(o.book_title)}','${UI.escape(o.issue_number)}','${UI.fmtDate(o.due_date)}',${o.days_overdue},${o.estimated_fine})">
                    <i class="fa-brands fa-whatsapp"></i> WhatsApp
                  </button>
                  <button class="btn btn-sm btn-primary" onclick="quickFillReturn('${UI.escape(o.barcode)}')">Return</button>
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        </div>
      ` : ""}

      <div class="card" style="margin-bottom:20px;">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-list"></i> Active &amp; Recent Loans</span></div>
        ${issues.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Issue No</th><th>Member</th><th>Book</th><th>Barcode</th><th>Due Date</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>${issues.map((i) => `
              <tr>
                <td><strong>${UI.escape(i.issue_number)}</strong></td>
                <td>${UI.escape(i.member_name)} <small>(${UI.escape(i.member_code)})</small></td>
                <td>${UI.escape(i.book_title)}</td>
                <td><code>${UI.escape(i.barcode)}</code></td>
                <td>${UI.fmtDate(i.due_date)} ${i.days_overdue > 0 ? `<br><small style="color:var(--danger);font-weight:700;">${i.days_overdue}d overdue (${UI.fmtMoney(i.estimated_fine)})</small>` : ""}</td>
                <td>${UI.statusBadge(i.status)}</td>
                <td style="display:flex;gap:5px;flex-wrap:wrap;">
                  ${i.status === "overdue" ? `<button class="btn btn-sm btn-success" style="background:#16a34a;border-color:#16a34a;" title="Send WhatsApp Overdue Alert" onclick="sendWhatsAppOverdueAlert('${UI.escape(i.member_name)}','${UI.escape(i.member_phone || "")}','${UI.escape(i.book_title)}','${UI.escape(i.issue_number)}','${UI.fmtDate(i.due_date)}',${i.days_overdue},${i.estimated_fine})"><i class="fa-brands fa-whatsapp"></i></button>` : ""}
                  ${(i.status === "issued" || i.status === "overdue") ? `
                    <button class="btn btn-sm btn-outline" onclick="staffRenewIssue(${i.id})">Renew</button>
                    <button class="btn btn-sm btn-primary" onclick="quickFillReturn('${UI.escape(i.barcode)}')">Return</button>
                  ` : ""}
                  <button class="btn btn-sm btn-outline" onclick="downloadWithAuth('/api/circulation/issues/${i.id}/receipt/pdf','${i.issue_number}.pdf')"><i class="fa-solid fa-file-pdf"></i></button>
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No circulation transactions recorded.")}
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-bookmark"></i> Reservation Queue</span></div>
        ${reservations.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Ref</th><th>Book</th><th>Member</th><th>Queue #</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>${reservations.map((r) => `
              <tr>
                <td><strong>${UI.escape(r.reservation_number)}</strong></td>
                <td>${UI.escape(r.book_title)}</td>
                <td>${UI.escape(r.member_name)} (${UI.escape(r.member_code)})</td>
                <td>#${r.queue_position}</td>
                <td>${UI.statusBadge(r.status)}</td>
                <td>${(r.status === "waiting" || r.status === "ready") ? `<button class="btn btn-sm btn-danger" onclick="staffCancelRes(${r.id})">Cancel</button>` : "-"}</td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No reservations in queue.")}
      </div>
    `;

    document.getElementById("issueBookForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await apiFetch("/api/circulation/issue", {
          method: "POST",
          body: JSON.stringify({
            member_identifier: document.getElementById("issMember").value.trim(),
            copy_identifier: document.getElementById("issCopy").value.trim(),
            remarks: document.getElementById("issRemarks").value.trim() || null,
          }),
        });
        UI.toast(`Issued! Receipt ${res.issue_number} | Due ${UI.fmtDate(res.due_date)}`, "success");
        renderCirculationDesk();
      } catch (err) { UI.toast(err.message, "error"); }
    };

    document.getElementById("returnBookForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await apiFetch("/api/circulation/return", {
          method: "POST",
          body: JSON.stringify({
            issue_or_copy_identifier: document.getElementById("retIdent").value.trim(),
            condition_on_return: document.getElementById("retCondition").value,
            damage_charge: Number(document.getElementById("retCharge").value || 0),
          }),
        });
        UI.toast(`Returned (${res.return_number}). Overdue: ${res.days_overdue}d | Fine: ${UI.fmtMoney(res.total_fine)}`, "success");
        renderCirculationDesk();
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function quickFillReturn(barcode) {
  document.getElementById("retIdent").value = barcode;
  document.getElementById("retIdent").focus();
}

async function staffRenewIssue(id) {
  try {
    const r = await apiFetch("/api/circulation/renew", { method: "POST", body: JSON.stringify({ issue_id: id }) });
    UI.toast(`Renewed until ${UI.fmtDate(r.new_due_date)}`, "success");
    renderCirculationDesk();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function staffCancelRes(id) {
  try {
    await apiFetch(`/api/circulation/reservations/${id}/cancel`, { method: "POST" });
    UI.toast("Reservation cancelled", "success");
    renderCirculationDesk();
  } catch (e) { UI.toast(e.message, "error"); }
}

/* ==================== 3. BOOKS & CATALOGUING ==================== */
async function renderBooksModule(preset = "") {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading bibliographic catalogue...");
  try {
    const qs = preset ? `?q=${encodeURIComponent(preset)}` : "";
    const data = await apiFetch(`/api/books${qs}`);
    root.innerHTML = `
      <div class="section-header">
        <div><h1>Books &amp; MARC21 Cataloguing</h1><p>Bibliographic records, bulk CSV/Excel upload, barcode/ISBN scanner &amp; copy management</p></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-gold" onclick="openBookScanModal()"><i class="fa-solid fa-barcode"></i> Scan Book / ISBN</button>
          <button class="btn btn-outline" onclick="openBulkBooksImportModal()"><i class="fa-solid fa-file-csv"></i> Bulk CSV/Excel Import</button>
          <button class="btn btn-primary" onclick="openAddBookModal()"><i class="fa-solid fa-plus"></i> Add New Book</button>
        </div>
      </div>
      <div class="card" style="margin-bottom:16px;">
        <form id="bookSearchForm" style="display:flex;gap:10px;flex-wrap:wrap;">
          <input id="bookSearchQ" class="form-control" style="flex:1;min-width:220px;" value="${UI.escape(preset)}" placeholder="Search title, ISBN, author, call number...">
          <button type="submit" class="btn btn-primary"><i class="fa-solid fa-search"></i> Search</button>
        </form>
      </div>
      <div class="card">
        ${data.items.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Title &amp; Authors</th><th>ISBN-13</th><th>DDC / Call No</th><th>Category</th><th>Copies</th><th>Actions</th></tr></thead>
            <tbody>${data.items.map((b) => `
              <tr>
                <td><strong>${UI.escape(b.title)}</strong> ${b.is_reference_only ? '<span class="badge badge-danger">Reading Only (Non-Issuable)</span>' : '<span class="badge badge-info">Issuable</span>'}<br><small style="color:var(--text-muted);">${UI.escape((b.authors || []).join(", ") || "-")}</small></td>
                <td>${UI.escape(b.isbn13 || b.isbn10 || "-")}</td>
                <td>${UI.escape(b.ddc_number || "-")} / <strong>${UI.escape(b.call_number || "-")}</strong></td>
                <td>${UI.escape(b.category_name || "-")}</td>
                <td><span class="badge ${b.available_copies > 0 ? "badge-success" : "badge-danger"}">${b.available_copies}/${b.total_copies}</span></td>
                <td style="display:flex;gap:5px;flex-wrap:wrap;">
                  <button class="btn btn-sm btn-outline" onclick="toggleReferenceOnly(${b.id}, ${!b.is_reference_only})">${b.is_reference_only ? "Allow Issue" : "Reading Only"}</button>
                  <button class="btn btn-sm btn-outline" onclick="openCopiesModal(${b.id})">Copies</button>
                  <button class="btn btn-sm btn-outline" onclick="openCoverModal(${b.id})">Cover</button>
                  <button class="btn btn-sm btn-danger" onclick="deleteBookRecord(${b.id})"><i class="fa-solid fa-trash"></i></button>
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No books found.")}
      </div>
    `;
    document.getElementById("bookSearchForm").onsubmit = (e) => {
      e.preventDefault();
      renderBooksModule(document.getElementById("bookSearchQ").value.trim());
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function openBulkBooksImportModal() {
  UI.openModal('<i class="fa-solid fa-file-csv"></i> Bulk Import Books (CSV / Excel)', `
    <div style="display:grid;gap:12px;">
      <p style="font-size:0.84rem;color:var(--text-secondary);">
        Upload a <code>.csv</code>, <code>.xlsx</code>, or <code>.xls</code> file. Required column: <strong>title</strong>.
        Optional columns: <code>subtitle</code>, <code>isbn13</code>, <code>authors</code> (semicolon/comma separated), <code>publisher</code>, <code>publication_year</code>, <code>edition</code>, <code>category</code>, <code>subject</code>, <code>ddc_number</code>, <code>call_number</code>, <code>price</code>, <code>copies</code>, <code>rack_number</code>, <code>shelf_number</code>.
      </p>
      <div>
        <button type="button" class="btn btn-sm btn-outline" onclick="downloadWithAuth('/api/books/import/template','books_import_template.csv')">
          <i class="fa-solid fa-download"></i> Download Sample CSV Template
        </button>
      </div>
      <form id="bulkBooksForm" style="display:grid;gap:12px;">
        <input id="bulkBooksFile" type="file" accept=".csv,.xlsx,.xls" class="form-control" required>
        <button type="submit" id="bulkBooksSubmitBtn" class="btn btn-primary"><i class="fa-solid fa-cloud-arrow-up"></i> Upload &amp; Import Catalogue</button>
      </form>
    </div>
  `);
  document.getElementById("bulkBooksForm").onsubmit = async (e) => {
    e.preventDefault();
    const btn = document.getElementById("bulkBooksSubmitBtn");
    btn.disabled = true;
    const fd = new FormData();
    fd.append("file", document.getElementById("bulkBooksFile").files[0]);
    try {
      const res = await apiFetch("/api/books/import", { method: "POST", body: fd });
      UI.closeModal();
      UI.toast(`Imported ${res.imported_books} books & ${res.imported_copies} copies (${res.skipped} skipped)`, "success");
      renderBooksModule();
    } catch (err) {
      UI.toast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  };
}

let _bookScanStream = null;
function stopBookCameraScan() {
  if (_bookScanStream) {
    _bookScanStream.getTracks().forEach((t) => t.stop());
    _bookScanStream = null;
  }
}

function openBookScanModal() {
  UI.openModal('<i class="fa-solid fa-barcode"></i> Book Barcode / QR / ISBN Scanner', `
    <div style="display:grid;gap:14px;">
      <p style="font-size:0.84rem;color:var(--text-secondary);">
        Use a USB/Handheld barcode scanner (auto-submits on Enter), type a Copy Barcode / Accession No / ISBN-13, or start Camera Scan.
      </p>
      <form id="bookScanForm" style="display:flex;gap:8px;flex-wrap:wrap;">
        <input id="bookScanInput" class="form-control" style="flex:1;min-width:220px;" placeholder="Scan or enter Barcode (BK00000101), Accession, or ISBN..." autofocus required>
        <button type="submit" class="btn btn-primary"><i class="fa-solid fa-magnifying-glass"></i> Lookup</button>
        <button type="button" class="btn btn-gold" id="startCamScanBtn"><i class="fa-solid fa-camera"></i> Camera Scan</button>
      </form>
      <div id="camScanWrap" class="hidden" style="text-align:center;background:#000;border-radius:10px;padding:8px;">
        <video id="camScanVideo" style="max-width:100%;max-height:240px;border-radius:8px;" autoplay muted playsinline></video>
        <div style="margin-top:6px;"><button type="button" class="btn btn-sm btn-danger" onclick="stopBookCameraScan(); document.getElementById('camScanWrap').classList.add('hidden');">Stop Camera</button></div>
      </div>
      <div id="bookScanResult" style="min-height:60px;"></div>
    </div>
  `);

  const modalCloseBtn = document.querySelector("#globalModalBackdrop .icon-btn");
  if (modalCloseBtn) modalCloseBtn.addEventListener("click", stopBookCameraScan, { once: true });

  const lookupCode = async (code) => {
    const box = document.getElementById("bookScanResult");
    box.innerHTML = UI.loadingHtml(`Scanning '${code}'...`);
    try {
      const res = await apiFetch(`/api/books/scan/${encodeURIComponent(code)}`);
      const b = res.book;
      const mc = res.matched_copy;
      box.innerHTML = `
        <div class="card" style="background:var(--bg-surface-2);">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
            <div>
              <span class="badge badge-gold">${res.match_type === "copy" ? "Matched Copy" : "Matched ISBN"}</span>
              <h3 style="margin-top:6px;">${UI.escape(b.title)}</h3>
              <small style="color:var(--text-secondary);">${UI.escape((b.authors || []).join(", ") || "-")} &bull; ISBN: ${UI.escape(b.isbn13 || b.isbn10 || "-")}</small>
            </div>
            <span class="badge ${b.available_copies > 0 ? "badge-success" : "badge-danger"}">${b.available_copies}/${b.total_copies} Available</span>
          </div>
          ${mc ? `
            <div style="padding:10px;border-radius:8px;background:var(--bg-surface);border:1px solid var(--border-color);margin-bottom:10px;font-size:0.84rem;">
              <strong>Scanned Copy:</strong> ${UI.escape(mc.accession_number)} (<code>${UI.escape(mc.barcode)}</code>) &bull;
              Rack/Shelf: <strong>${UI.escape(mc.rack_number || "-")}/${UI.escape(mc.shelf_number || "-")}</strong> &bull;
              ${UI.statusBadge(mc.availability_status)}
            </div>
          ` : ""}
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-sm btn-outline" onclick="stopBookCameraScan(); openCopiesModal(${b.id});">Manage Copies</button>
            <button class="btn btn-sm btn-primary" onclick="stopBookCameraScan(); UI.closeModal(); switchStaffTab('circulation');">Go to Circulation Desk</button>
          </div>
        </div>
      `;
    } catch (err) {
      box.innerHTML = UI.emptyHtml(err.message, "fa-triangle-exclamation");
    }
  };

  document.getElementById("bookScanForm").onsubmit = (e) => {
    e.preventDefault();
    lookupCode(document.getElementById("bookScanInput").value.trim());
  };

  document.getElementById("startCamScanBtn").onclick = async () => {
    if (!("BarcodeDetector" in window)) {
      UI.toast("Camera BarcodeDetector is supported in Chrome/Edge on HTTPS or localhost. Use the scanner input box above.", "info");
      return;
    }
    try {
      const detector = new BarcodeDetector({ formats: ["code_128", "ean_13", "ean_8", "qr_code", "code_39"] });
      _bookScanStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      const wrap = document.getElementById("camScanWrap");
      const video = document.getElementById("camScanVideo");
      wrap.classList.remove("hidden");
      video.srcObject = _bookScanStream;
      const tick = async () => {
        if (!_bookScanStream) return;
        try {
          const codes = await detector.detect(video);
          if (codes.length) {
            const val = codes[0].rawValue;
            document.getElementById("bookScanInput").value = val;
            stopBookCameraScan();
            wrap.classList.add("hidden");
            lookupCode(val);
            return;
          }
        } catch {}
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    } catch (err) {
      UI.toast(`Camera access error: ${err.message}`, "error");
    }
  };
}

function openAddBookModal() {
  const cats = (staffState.metadata?.categories || []).map((c) => `<option value="${c.id}">${UI.escape(c.name)}</option>`).join("");
  const subjs = (staffState.metadata?.subjects || []).map((s) => `<option value="${s.id}">${UI.escape(s.name)}</option>`).join("");
  UI.openModal('<i class="fa-solid fa-book-medical"></i> Catalogue New Book', `
    <form id="addBookForm" style="display:grid;gap:10px;">
      <div class="form-grid">
        <div class="form-group"><label>Book Title *</label><input id="bkTitle" class="form-control" required></div>
        <div class="form-group"><label>Subtitle</label><input id="bkSub" class="form-control"></div>
        <div class="form-group"><label>ISBN-13</label><input id="bkIsbn13" class="form-control" onblur="checkDupIsbn(this.value)"></div>
        <div class="form-group"><label>Authors (comma separated)</label><input id="bkAuthors" class="form-control" placeholder="e.g. Thomas H. Cormen"></div>
        <div class="form-group"><label>Publisher</label><input id="bkPub" class="form-control"></div>
        <div class="form-group"><label>Year</label><input id="bkYear" type="number" class="form-control" value="2025"></div>
        <div class="form-group"><label>Category</label><select id="bkCat" class="form-control">${cats}</select></div>
        <div class="form-group"><label>Subject</label><select id="bkSubj" class="form-control">${subjs}</select></div>
        <div class="form-group"><label>DDC Number</label><input id="bkDdc" class="form-control" placeholder="e.g. 005.1"></div>
        <div class="form-group"><label>Call Number</label><input id="bkCall" class="form-control" placeholder="e.g. 005.1 COR"></div>
        <div class="form-group"><label>Price</label><input id="bkPrice" type="number" step="0.01" class="form-control" value="850"></div>
        <div class="form-group"><label>Initial Copies</label><input id="bkCopies" type="number" class="form-control" value="2" min="1" max="20"></div>
        <div class="form-group"><label>Rack</label><input id="bkRack" class="form-control" value="R-CS-01"></div>
        <div class="form-group"><label>Shelf</label><input id="bkShelf" class="form-control" value="S-01"></div>
      </div>
      <label style="display:flex;align-items:center;gap:8px;font-size:0.84rem;padding:8px 10px;background:var(--bg-surface-2);border-radius:8px;border:1px solid var(--border-color);">
        <input id="bkRefOnly" type="checkbox">
        <span><strong>Reading-Room Only (Non-Issuable):</strong> Sirf library me hi padhne ke liye (cannot be issued/checked out)</span>
      </label>
      <div id="dupWarnBox" style="font-size:0.8rem;color:var(--warning);"></div>
      <div style="display:flex;justify-content:flex-end;gap:10px;">
        <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Save &amp; Generate Barcodes</button>
      </div>
    </form>
  `);
  document.getElementById("addBookForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/books", {
        method: "POST",
        body: JSON.stringify({
          title: document.getElementById("bkTitle").value.trim(),
          subtitle: document.getElementById("bkSub").value.trim() || null,
          isbn13: document.getElementById("bkIsbn13").value.trim() || null,
          author_names: document.getElementById("bkAuthors").value.split(",").map((x) => x.trim()).filter(Boolean),
          publisher_name: document.getElementById("bkPub").value.trim() || null,
          publication_year: Number(document.getElementById("bkYear").value || 2025),
          category_id: Number(document.getElementById("bkCat").value) || null,
          subject_id: Number(document.getElementById("bkSubj").value) || null,
          ddc_number: document.getElementById("bkDdc").value.trim() || null,
          call_number: document.getElementById("bkCall").value.trim() || null,
          price: Number(document.getElementById("bkPrice").value || 0),
          initial_copies: Number(document.getElementById("bkCopies").value || 1),
          rack_number: document.getElementById("bkRack").value.trim(),
          shelf_number: document.getElementById("bkShelf").value.trim(),
          is_reference_only: document.getElementById("bkRefOnly").checked,
          material_type: document.getElementById("bkRefOnly").checked ? "reference" : "book",
        }),
      });
      UI.closeModal();
      UI.toast("Book catalogued with MARC21/DC metadata & barcodes!", "success");
      renderBooksModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

async function checkDupIsbn(isbn) {
  if (!isbn.trim()) return;
  try {
    const dups = await apiFetch(`/api/books/duplicates/check?isbn13=${encodeURIComponent(isbn.trim())}`);
    document.getElementById("dupWarnBox").textContent = dups.length ? `Duplicate Alert: "${dups[0].title}" already exists!` : "";
  } catch {}
}

async function openCopiesModal(bookId) {
  UI.openModal("Item Copies & Barcodes", UI.loadingHtml("Loading copies..."));
  try {
    const b = await apiFetch(`/api/opac/books/${bookId}`);
    UI.openModal(`Copies: ${UI.escape(b.title)}`, `
      <div class="table-wrap" style="margin-bottom:14px;"><table class="data-table">
        <thead><tr><th>Accession</th><th>Barcode</th><th>Rack/Shelf</th><th>Status</th><th>Code</th></tr></thead>
        <tbody>${(b.copies || []).map((c) => `
          <tr>
            <td><strong>${UI.escape(c.accession_number)}</strong></td>
            <td><code>${UI.escape(c.barcode)}</code></td>
            <td>${UI.escape(c.rack_number || "-")}/${UI.escape(c.shelf_number || "-")}</td>
            <td>${UI.statusBadge(c.availability_status)}</td>
            <td><button class="btn btn-sm btn-outline" onclick="genCopyLabel(${c.id})">Barcode/QR</button></td>
          </tr>
        `).join("")}</tbody>
      </table></div>
      <form id="addCopyForm" style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;">
        <div class="form-group"><label>Rack</label><input id="cpRack" class="form-control" value="R-CS-01"></div>
        <div class="form-group"><label>Shelf</label><input id="cpShelf" class="form-control" value="S-01"></div>
        <div class="form-group"><label>RFID Tag (optional)</label><input id="cpRfid" class="form-control"></div>
        <button type="submit" class="btn btn-primary">+ Add Copy</button>
      </form>
    `);
    document.getElementById("addCopyForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await apiFetch(`/api/books/${bookId}/copies`, {
          method: "POST",
          body: JSON.stringify({
            rack_number: document.getElementById("cpRack").value.trim(),
            shelf_number: document.getElementById("cpShelf").value.trim(),
            rfid_tag: document.getElementById("cpRfid").value.trim() || null,
          }),
        });
        UI.toast("New copy accessioned", "success");
        openCopiesModal(bookId);
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { UI.toast(e.message, "error"); }
}

async function genCopyLabel(copyId) {
  try {
    const res = await apiFetch(`/api/inventory/barcode/generate/copy/${copyId}`, { method: "POST" });
    UI.openModal(`Barcode & QR Label: ${UI.escape(res.accession_number)}`, `
      <div style="text-align:center;display:grid;gap:14px;">
        <div><img src="${UI.escape(apiAssetUrl(res.barcode_url))}" style="max-width:280px;border:1px solid var(--border-color);padding:8px;background:#fff;"></div>
        <div><img src="${UI.escape(apiAssetUrl(res.qr_code_url))}" style="width:140px;border:1px solid var(--border-color);padding:8px;background:#fff;"></div>
        <p><strong>Barcode:</strong> ${UI.escape(res.barcode)} | <strong>Accession:</strong> ${UI.escape(res.accession_number)}</p>
      </div>
    `);
  } catch (e) { UI.toast(e.message, "error"); }
}

function openCoverModal(bookId) {
  UI.openModal("Upload Book Cover", `
    <form id="coverForm" style="display:grid;gap:12px;">
      <input id="coverFile" type="file" accept="image/*" class="form-control" required>
      <button type="submit" class="btn btn-primary">Upload Cover Image</button>
    </form>
  `);
  document.getElementById("coverForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append("file", document.getElementById("coverFile").files[0]);
    try {
      await apiFetch(`/api/books/${bookId}/cover`, { method: "POST", body: fd });
      UI.closeModal();
      UI.toast("Cover image uploaded", "success");
      renderBooksModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

async function deleteBookRecord(id) {
  if (!confirm("Delete this bibliographic record permanently?")) return;
  try {
    await apiFetch(`/api/books/${id}`, { method: "DELETE" });
    UI.toast("Book deleted", "success");
    renderBooksModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function toggleReferenceOnly(bookId, newValue) {
  try {
    await apiFetch(`/api/books/${bookId}/reference-only?is_reference_only=${newValue}`, { method: "PUT" });
    UI.toast(newValue ? "Marked as Reading-Room Only (Non-Issuable)" : "Marked as Issuable", "success");
    renderBooksModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

/* ==================== 3B. STUDENT BOOK DONATIONS ==================== */
async function renderDonationsModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading student & faculty book donations...");
  try {
    const rows = await apiFetch("/api/donations");
    root.innerHTML = `
      <div class="section-header">
        <div><h1>Student &amp; Member Book Donations</h1><p>Review book donation offers and accession accepted copies straight into GRANTHIKA catalogue</p></div>
      </div>
      <div class="card">
        ${rows.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Donation No</th><th>Donor</th><th>Book Title &amp; Authors</th><th>ISBN / Cond</th><th>Qty</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>${rows.map((d) => `
              <tr>
                <td><strong>${UI.escape(d.donation_number)}</strong><br><small>${UI.fmtDate(d.created_at)}</small></td>
                <td><strong>${UI.escape(d.donor_name || "-")}</strong><br><small>${UI.escape(d.member_code || d.donor_email || "")}</small></td>
                <td><strong>${UI.escape(d.title)}</strong><br><small>${UI.escape(d.author_names || "-")}</small></td>
                <td>${UI.escape(d.isbn || "-")} &bull; ${UI.statusBadge(d.book_condition)}</td>
                <td>${d.quantity}</td>
                <td>${UI.statusBadge(d.status)}</td>
                <td style="display:flex;gap:6px;flex-wrap:wrap;">
                  ${d.status === "pending" ? `
                    <button class="btn btn-sm btn-success" onclick="openAcceptDonationModal(${d.id}, '${escJs(d.title)}')">Accept &amp; Add</button>
                    <button class="btn btn-sm btn-danger" onclick="rejectDonation(${d.id})">Reject</button>
                  ` : (d.review_notes ? `<small>${UI.escape(d.review_notes)}</small>` : "-")}
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No book donation requests submitted yet.", "fa-hand-holding-heart")}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function openAcceptDonationModal(donId, title) {
  UI.openModal(`Accept Book Donation: ${UI.escape(title)}`, `
    <form id="accDonForm" style="display:grid;gap:12px;">
      <div class="form-grid">
        <div class="form-group"><label>Rack Number</label><input id="donRack" class="form-control" value="R-DON-01" required></div>
        <div class="form-group"><label>Shelf Number</label><input id="donShelf" class="form-control" value="S-01" required></div>
      </div>
      <label style="display:flex;align-items:center;gap:8px;font-size:0.84rem;">
        <input id="donRefOnly" type="checkbox"> Mark as Reading-Room Only (Non-Issuable)
      </label>
      <div class="form-group"><label>Acceptance Note</label><input id="donNote" class="form-control" value="Accepted and accessioned into library stock"></div>
      <button type="submit" class="btn btn-success"><i class="fa-solid fa-check"></i> Accept &amp; Generate Barcodes</button>
    </form>
  `);
  document.getElementById("accDonForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch(`/api/donations/${donId}/decision`, {
        method: "POST",
        body: JSON.stringify({
          approve: true,
          rack_number: document.getElementById("donRack").value.trim(),
          shelf_number: document.getElementById("donShelf").value.trim(),
          is_reference_only: document.getElementById("donRefOnly").checked,
          review_notes: document.getElementById("donNote").value.trim() || null,
        }),
      });
      UI.closeModal();
      UI.toast(`Accepted & added ${res.accessioned_copies.length} copy(ies) to catalogue!`, "success");
      renderDonationsModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

async function rejectDonation(donId) {
  const reason = prompt("Reason for declining donation (optional):", "Not needed in current collection");
  if (reason === null) return;
  try {
    await apiFetch(`/api/donations/${donId}/decision`, {
      method: "POST",
      body: JSON.stringify({ approve: false, review_notes: reason }),
    });
    UI.toast("Donation updated", "info");
    renderDonationsModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

/* ==================== 4. MEMBERSHIP & BULK IMPORT (SEPARATE STUDENT / FACULTY) ==================== */
let _activeMemberTab = "student";

async function renderMembersModule(tabOverride = null) {
  if (tabOverride) _activeMemberTab = tabOverride;
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading membership directory...");
  try {
    const [allMembers, cats] = await Promise.all([apiFetch("/api/members"), apiFetch("/api/members/categories")]);
    window._memberCats = cats;

    const students = allMembers.filter((m) => ["UG_STUDENT", "PG_STUDENT"].includes(m.category_code));
    const faculty = allMembers.filter((m) => m.category_code === "FACULTY");
    const others = allMembers.filter((m) => !["UG_STUDENT", "PG_STUDENT", "FACULTY"].includes(m.category_code));

    const viewMap = { student: students, faculty, other: others, all: allMembers };
    const rows = viewMap[_activeMemberTab] || students;

    const idHeader = _activeMemberTab === "faculty" ? "Faculty ID / Dept" : (_activeMemberTab === "student" ? "Enrollment / Course" : "ID / Course");

    root.innerHTML = `
      <div class="section-header">
        <div><h1>Membership Management</h1><p>Separate Student &amp; Faculty directories, QR/Barcode cards, renewals &amp; bulk CSV/Excel import</p></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-outline" onclick="openBulkImportModal()"><i class="fa-solid fa-file-excel"></i> Bulk CSV/Excel Import</button>
          <button class="btn btn-gold" onclick="openAddMemberModal('FACULTY')"><i class="fa-solid fa-chalkboard-user"></i> + Register Faculty</button>
          <button class="btn btn-primary" onclick="openAddMemberModal('UG_STUDENT')"><i class="fa-solid fa-graduation-cap"></i> + Register Student</button>
        </div>
      </div>

      <div class="tabs">
        <button class="tab-btn ${_activeMemberTab === "student" ? "active" : ""}" onclick="renderMembersModule('student')"><i class="fa-solid fa-graduation-cap"></i> Students (${students.length})</button>
        <button class="tab-btn ${_activeMemberTab === "faculty" ? "active" : ""}" onclick="renderMembersModule('faculty')"><i class="fa-solid fa-chalkboard-user"></i> Faculty (${faculty.length})</button>
        <button class="tab-btn ${_activeMemberTab === "other" ? "active" : ""}" onclick="renderMembersModule('other')"><i class="fa-solid fa-user-tie"></i> Staff &amp; Guests (${others.length})</button>
        <button class="tab-btn ${_activeMemberTab === "all" ? "active" : ""}" onclick="renderMembersModule('all')"><i class="fa-solid fa-users"></i> All Members (${allMembers.length})</button>
      </div>

      <div class="card">
        ${rows.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Member Code</th><th>Full Name</th><th>${idHeader}</th><th>Category / Limit</th><th>Email</th><th>Expiry</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>${rows.map((m) => `
              <tr>
                <td><strong>${UI.escape(m.member_code)}</strong><br><small><code>${UI.escape(m.barcode)}</code></small></td>
                <td><strong>${UI.escape(m.full_name)}</strong><br><small style="color:var(--text-muted);">${UI.escape(m.phone || "")}</small></td>
                <td>${UI.escape(m.enrollment_number || "-")}<br><small style="color:var(--text-muted);">${UI.escape(m.designation || m.course || m.department_name || "-")}</small></td>
                <td>${UI.escape(m.category_name)}<br><small>${m.max_books} books / ${m.loan_days}d</small></td>
                <td>${UI.escape(m.email)}</td>
                <td>${UI.fmtDate(m.expiry_date)}</td>
                <td>${UI.statusBadge(m.status)}</td>
                <td style="display:flex;gap:5px;flex-wrap:wrap;">
                  <button class="btn btn-sm btn-outline" onclick="viewStaffMemberCard(${m.id})">Card</button>
                  <button class="btn btn-sm btn-primary" onclick="renewStaffMember(${m.id})">Renew</button>
                  <button class="btn btn-sm btn-danger" onclick="toggleMemberStatus(${m.id},'${m.status === "active" ? "suspended" : "active"}')">${m.status === "active" ? "Suspend" : "Activate"}</button>
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml(`No records in this membership group.`)}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function openAddMemberModal(defaultCatCode = "UG_STUDENT") {
  const catOpts = (window._memberCats || []).map((c) => `<option value="${c.id}" ${c.code === defaultCatCode ? "selected" : ""}>${UI.escape(c.name)} (${c.max_books} books)</option>`).join("");
  const isFac = defaultCatCode === "FACULTY";
  UI.openModal(`<i class="fa-solid fa-user-plus"></i> Register ${isFac ? "Faculty" : "Student / Library"} Member`, `
    <form id="addMemberForm" style="display:grid;gap:10px;">
      <div class="form-grid">
        <div class="form-group"><label>Full Name *</label><input id="memName" class="form-control" required></div>
        <div class="form-group"><label>Email *</label><input id="memEmail" type="email" class="form-control" required></div>
        <div class="form-group"><label>Category</label><select id="memCat" class="form-control">${catOpts}</select></div>
        <div class="form-group"><label>${isFac ? "Faculty / Employee ID" : "Enrollment Number"}</label><input id="memEnroll" class="form-control"></div>
        <div class="form-group"><label>${isFac ? "Department / Discipline" : "Course / Semester"}</label><input id="memCourse" class="form-control"></div>
        <div class="form-group"><label>${isFac ? "Designation" : "Year / Batch"}</label><input id="memDesig" class="form-control" placeholder="${isFac ? "e.g. Assistant Professor" : "e.g. 2nd Year"}"></div>
        <div class="form-group"><label>Phone</label><input id="memPhone" class="form-control"></div>
      </div>
      <label style="display:flex;align-items:center;gap:8px;font-size:0.84rem;"><input id="memCreateAcc" type="checkbox" checked> Also create Portal Login Account (default password: Library@123)</label>
      <div style="display:flex;justify-content:flex-end;gap:10px;">
        <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Register &amp; Generate ID Card</button>
      </div>
    </form>
  `);
  document.getElementById("addMemberForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/members", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("memName").value.trim(),
          email: document.getElementById("memEmail").value.trim(),
          category_id: Number(document.getElementById("memCat").value),
          enrollment_number: document.getElementById("memEnroll").value.trim() || null,
          course: document.getElementById("memCourse").value.trim() || null,
          designation: document.getElementById("memDesig").value.trim() || null,
          phone: document.getElementById("memPhone").value.trim() || null,
          create_user_account: document.getElementById("memCreateAcc").checked,
        }),
      });
      UI.closeModal();
      UI.toast("Member registered with QR & Barcode!", "success");
      renderMembersModule(isFac ? "faculty" : "student");
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

function openBulkImportModal() {
  const defaultTarget = _activeMemberTab === "faculty" ? "FACULTY" : "UG_STUDENT";
  UI.openModal('<i class="fa-solid fa-file-excel"></i> Bulk Import Members (Student / Faculty CSV &amp; Excel)', `
    <div style="display:grid;gap:14px;">
      <div class="form-group">
        <label>Select Member Type to Import *</label>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;">
          <label class="card" style="padding:10px 12px;cursor:pointer;display:flex;align-items:center;gap:8px;margin:0;">
            <input type="radio" name="impTargetType" value="UG_STUDENT" ${defaultTarget === "UG_STUDENT" ? "checked" : ""}>
            <span><i class="fa-solid fa-graduation-cap" style="color:var(--royal-600);"></i> <strong>Student (UG)</strong></span>
          </label>
          <label class="card" style="padding:10px 12px;cursor:pointer;display:flex;align-items:center;gap:8px;margin:0;">
            <input type="radio" name="impTargetType" value="PG_STUDENT">
            <span><i class="fa-solid fa-user-graduate" style="color:var(--royal-600);"></i> <strong>Student (PG)</strong></span>
          </label>
          <label class="card" style="padding:10px 12px;cursor:pointer;display:flex;align-items:center;gap:8px;margin:0;">
            <input type="radio" name="impTargetType" value="FACULTY" ${defaultTarget === "FACULTY" ? "checked" : ""}>
            <span><i class="fa-solid fa-chalkboard-user" style="color:var(--gold-600);"></i> <strong>Faculty</strong></span>
          </label>
          <label class="card" style="padding:10px 12px;cursor:pointer;display:flex;align-items:center;gap:8px;margin:0;">
            <input type="radio" name="impTargetType" value="STAFF">
            <span><i class="fa-solid fa-user-tie"></i> <strong>Staff</strong></span>
          </label>
        </div>
      </div>

      <label style="display:flex;align-items:center;gap:8px;font-size:0.84rem;">
        <input id="impOverrideCat" type="checkbox" checked>
        Apply selected Member Type to all rows in the file (uncheck to use CSV <code>category_code</code> column)
      </label>

      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button type="button" class="btn btn-sm btn-outline" onclick="downloadWithAuth('/api/members/import/template?member_type=student','students_import_template.csv')">
          <i class="fa-solid fa-download"></i> Student CSV Sample
        </button>
        <button type="button" class="btn btn-sm btn-outline" onclick="downloadWithAuth('/api/members/import/template?member_type=faculty','faculty_import_template.csv')">
          <i class="fa-solid fa-download"></i> Faculty CSV Sample
        </button>
      </div>

      <p style="font-size:0.8rem;color:var(--text-secondary);">
        Required columns: <strong>full_name</strong>, <strong>email</strong>. Optional: <code>enrollment_number</code> (or Faculty ID), <code>course</code> (or Department), <code>designation</code>, <code>phone</code>.
      </p>

      <form id="bulkMemForm" style="display:grid;gap:12px;">
        <input id="bulkMemFile" type="file" accept=".csv,.xlsx,.xls" class="form-control" required>
        <button type="submit" id="bulkMemSubmitBtn" class="btn btn-primary"><i class="fa-solid fa-cloud-arrow-up"></i> Upload &amp; Import Members</button>
      </form>
    </div>
  `);
  document.getElementById("bulkMemForm").onsubmit = async (e) => {
    e.preventDefault();
    const btn = document.getElementById("bulkMemSubmitBtn");
    btn.disabled = true;
    const selectedCode = document.querySelector('input[name="impTargetType"]:checked')?.value || "UG_STUDENT";
    const overrideCat = document.getElementById("impOverrideCat").checked;
    const fd = new FormData();
    fd.append("file", document.getElementById("bulkMemFile").files[0]);
    fd.append("default_category_code", selectedCode);
    fd.append("override_category", overrideCat ? "true" : "false");
    try {
      const res = await apiFetch("/api/members/import", { method: "POST", body: fd });
      UI.closeModal();
      UI.toast(`Imported ${res.imported} ${selectedCode === "FACULTY" ? "Faculty" : "Members"} (${res.skipped} skipped)`, "success");
      renderMembersModule(selectedCode === "FACULTY" ? "faculty" : (selectedCode.includes("STUDENT") ? "student" : "other"));
    } catch (err) {
      UI.toast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  };
}

async function viewStaffMemberCard(id) {
  try {
    const c = await apiFetch(`/api/members/${id}/card`);
    UI.openModal(`Membership Card: ${UI.escape(c.member_code)}`, `
      <div style="text-align:center;display:grid;gap:12px;">
        <h3>${UI.escape(c.full_name)}</h3>
        <p>${UI.escape(c.category_name)} &bull; Valid until ${UI.fmtDate(c.expiry_date)}</p>
        <div><img src="${UI.escape(apiAssetUrl(c.qr_code_url))}" style="width:140px;background:#fff;padding:6px;border:1px solid var(--border-color);"></div>
        <div><img src="${UI.escape(apiAssetUrl(c.barcode_url))}" style="max-height:56px;background:#fff;padding:6px;border:1px solid var(--border-color);"></div>
        <button class="btn btn-primary" onclick="downloadWithAuth('/api/members/${id}/card/pdf','${c.member_code}_card.pdf')"><i class="fa-solid fa-file-pdf"></i> Download PDF Card</button>
      </div>
    `);
  } catch (e) { UI.toast(e.message, "error"); }
}

async function renewStaffMember(id) {
  try {
    await apiFetch(`/api/members/${id}/renew?months=12`, { method: "POST" });
    UI.toast("Membership renewed for 12 months", "success");
    renderMembersModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function toggleMemberStatus(id, status) {
  try {
    await apiFetch(`/api/members/${id}/status?new_status=${status}`, { method: "POST" });
    UI.toast(`Member status updated to ${status}`, "success");
    renderMembersModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

/* ==================== 5. FINES & WAIVERS ==================== */
async function renderFinesModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading fine ledger...");
  try {
    const rows = await apiFetch("/api/fines");
    root.innerHTML = `
      <div class="section-header"><div><h1>Fine Management &amp; Waivers</h1><p>Collect overdue/damage payments, issue receipts, and approve fine waivers</p></div></div>
      <div class="card">
        ${rows.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Fine No</th><th>Member</th><th>Type</th><th>Amount</th><th>Paid</th><th>Waived</th><th>Balance</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>${rows.map((f) => `
              <tr>
                <td><strong>${UI.escape(f.fine_number)}</strong></td>
                <td>${UI.escape(f.member_name)} <small>(${UI.escape(f.member_code)})</small><br><small style="color:var(--text-muted);">${UI.escape(f.member_phone || "No phone")}</small></td>
                <td>${UI.escape(f.fine_type)}</td>
                <td>${UI.fmtMoney(f.amount)}</td>
                <td>${UI.fmtMoney(f.paid_amount)}</td>
                <td>${UI.fmtMoney(f.waived_amount)}</td>
                <td><strong>${UI.fmtMoney(f.balance_amount)}</strong></td>
                <td>${UI.statusBadge(f.status)}</td>
                <td style="display:flex;gap:5px;flex-wrap:wrap;">
                  ${(f.status === "unpaid" || f.status === "partial") ? `
                    <button class="btn btn-sm btn-primary" onclick="openPayFineModal(${f.id}, ${f.balance_amount})">Collect</button>
                    <button class="btn btn-sm btn-outline" onclick="openWaiveFineModal(${f.id}, ${f.balance_amount})">Waive</button>
                  ` : ""}
                  <button class="btn btn-sm btn-success" style="background:#16a34a;border-color:#16a34a;" title="Send WhatsApp Fine Alert" onclick="sendWhatsAppFineAlert('${UI.escape(f.member_name)}','${UI.escape(f.member_phone || "")}','${UI.escape(f.fine_number)}','${UI.escape(f.fine_type)}',${f.amount},${f.balance_amount},'${UI.escape(f.status)}','${UI.escape(f.reason || "")}')">
                    <i class="fa-brands fa-whatsapp"></i> WhatsApp
                  </button>
                  ${(f.payments || []).map((p) => `<button class="btn btn-sm btn-outline" onclick="downloadWithAuth('/api/fines/payments/${p.id}/receipt/pdf','${p.receipt_number}.pdf')">PDF</button>`).join("")}
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No fine records found.")}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function openPayFineModal(fineId, balance) {
  UI.openModal("Collect Fine Payment", `
    <form id="payFineForm" style="display:grid;gap:10px;">
      <div class="form-group"><label>Amount (Balance: ${UI.fmtMoney(balance)})</label><input id="pfAmt" type="number" step="0.01" class="form-control" value="${balance}" max="${balance}" required></div>
      <div class="form-group"><label>Payment Method</label><select id="pfMethod" class="form-control"><option value="cash">Cash</option><option value="upi">UPI</option><option value="card">Card</option><option value="online">Online</option></select></div>
      <div class="form-group"><label>Transaction Reference</label><input id="pfRef" class="form-control"></div>
      <button type="submit" class="btn btn-primary">Record Payment &amp; Issue Receipt</button>
    </form>
  `);
  document.getElementById("payFineForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch(`/api/fines/${fineId}/pay`, {
        method: "POST",
        body: JSON.stringify({
          amount: Number(document.getElementById("pfAmt").value),
          payment_method: document.getElementById("pfMethod").value,
          transaction_ref: document.getElementById("pfRef").value.trim() || null,
        }),
      });
      UI.closeModal();
      UI.toast(`Payment recorded! Receipt: ${res.receipt_number}`, "success");
      renderFinesModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

function openWaiveFineModal(fineId, balance) {
  UI.openModal("Approve Fine Waiver", `
    <form id="waiveFineForm" style="display:grid;gap:10px;">
      <div class="form-group"><label>Waive Amount</label><input id="wfAmt" type="number" step="0.01" class="form-control" value="${balance}" max="${balance}" required></div>
      <div class="form-group"><label>Approval Reason *</label><input id="wfReason" class="form-control" placeholder="e.g. Medical emergency / Dean approval" required></div>
      <button type="submit" class="btn btn-gold">Approve Waiver</button>
    </form>
  `);
  document.getElementById("waiveFineForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch(`/api/fines/${fineId}/waive`, {
        method: "POST",
        body: JSON.stringify({
          waive_amount: Number(document.getElementById("wfAmt").value),
          waiver_reason: document.getElementById("wfReason").value.trim(),
        }),
      });
      UI.closeModal();
      UI.toast("Fine waiver approved", "success");
      renderFinesModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

/* ==================== 6. ACQUISITIONS & PROCUREMENT ==================== */
async function renderAcquisitionsModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading procurement pipeline...");
  try {
    const [reqs, pos, sups, invs] = await Promise.all([
      apiFetch("/api/acquisitions/requests"),
      apiFetch("/api/acquisitions/orders"),
      apiFetch("/api/acquisitions/suppliers"),
      apiFetch("/api/acquisitions/invoices"),
    ]);
    root.innerHTML = `
      <div class="section-header">
        <div><h1>Acquisition &amp; Procurement</h1><p>Workflow: REQUEST &rarr; APPROVAL &rarr; PURCHASE &rarr; RECEIVING &rarr; ACCESSIONING</p></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-outline" onclick="openAddSupplierModal()">+ Supplier</button>
          <button class="btn btn-primary" onclick="openCreatePOModal()">+ Create Purchase Order</button>
        </div>
      </div>

      <div class="card" style="margin-bottom:18px;">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-clipboard-check"></i> Purchase Requests &amp; Faculty Recommendations</span></div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Req No</th><th>Title</th><th>Qty</th><th>Est. Price</th><th>Status</th><th>Decision</th></tr></thead>
          <tbody>${reqs.map((r) => `
            <tr>
              <td><strong>${UI.escape(r.request_number)}</strong></td>
              <td>${UI.escape(r.title)}</td>
              <td>${r.quantity}</td>
              <td>${UI.fmtMoney(r.estimated_price)}</td>
              <td>${UI.statusBadge(r.status)}</td>
              <td style="display:flex;gap:5px;">
                ${r.status === "requested" ? `
                  <button class="btn btn-sm btn-success" onclick="decidePR(${r.id}, true)">Approve</button>
                  <button class="btn btn-sm btn-danger" onclick="decidePR(${r.id}, false)">Reject</button>
                ` : "-"}
              </td>
            </tr>
          `).join("") || '<tr><td colspan="6">No purchase requests.</td></tr>'}</tbody>
        </table></div>
      </div>

      <div class="card" style="margin-bottom:18px;">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-truck-ramp-box"></i> Purchase Orders (Receiving &amp; Accessioning)</span></div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>PO No</th><th>Supplier</th><th>Budget Head</th><th>Amount</th><th>Status</th><th>Workflow Action</th></tr></thead>
          <tbody>${pos.map((o) => `
            <tr>
              <td><strong>${UI.escape(o.po_number)}</strong></td>
              <td>${UI.escape(o.supplier_name)}</td>
              <td>${UI.escape(o.budget_head)}</td>
              <td>${UI.fmtMoney(o.total_amount)}</td>
              <td>${UI.statusBadge(o.status)}</td>
              <td style="display:flex;gap:6px;">
                ${o.status === "ordered" ? `<button class="btn btn-sm btn-outline" onclick="receivePO(${o.id})">Mark Received</button>` : ""}
                ${(o.status === "received" || o.status === "ordered") ? `<button class="btn btn-sm btn-primary" onclick="accessionPO(${o.id})">Accession Copies</button>` : ""}
              </td>
            </tr>
          `).join("") || '<tr><td colspan="6">No purchase orders.</td></tr>'}</tbody>
        </table></div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-building"></i> Registered Suppliers (${sups.length})</span></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Code</th><th>Name</th><th>Contact</th></tr></thead>
            <tbody>${sups.map((s) => `<tr><td>${UI.escape(s.code)}</td><td><strong>${UI.escape(s.name)}</strong></td><td>${UI.escape(s.email || s.phone || "-")}</td></tr>`).join("")}</tbody>
          </table></div>
        </div>
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-file-invoice-dollar"></i> Invoices (${invs.length})</span></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Invoice</th><th>Total</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>${invs.map((inv) => `
              <tr>
                <td><strong>${UI.escape(inv.invoice_number)}</strong></td>
                <td>${UI.fmtMoney(inv.total_amount)}</td>
                <td>${UI.statusBadge(inv.payment_status)}</td>
                <td>${inv.payment_status !== "paid" ? `<button class="btn btn-sm btn-success" onclick="payInvoice(${inv.id})">Mark Paid</button>` : "Settled"}</td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        </div>
      </div>
    `;
    window._suppliers = sups;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function decidePR(id, approve) {
  try {
    await apiFetch(`/api/acquisitions/requests/${id}/decision`, { method: "POST", body: JSON.stringify({ approve }) });
    UI.toast(`Purchase request ${approve ? "approved" : "rejected"}`, "success");
    renderAcquisitionsModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function receivePO(id) {
  try {
    await apiFetch(`/api/acquisitions/orders/${id}/receive`, { method: "POST" });
    UI.toast("PO marked as received", "success");
    renderAcquisitionsModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function accessionPO(id) {
  try {
    const res = await apiFetch(`/api/acquisitions/orders/${id}/accession`, { method: "POST" });
    UI.toast(`Accessioned ${res.accessioned_copies.length} copies into catalogue!`, "success");
    renderAcquisitionsModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function payInvoice(id) {
  try {
    await apiFetch(`/api/acquisitions/invoices/${id}/pay`, { method: "POST" });
    UI.toast("Invoice marked paid", "success");
    renderAcquisitionsModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

function openAddSupplierModal() {
  UI.openModal("Add Book Supplier", `
    <form id="supForm" style="display:grid;gap:10px;">
      <div class="form-group"><label>Supplier Name *</label><input id="supName" class="form-control" required></div>
      <div class="form-group"><label>Contact Person</label><input id="supPerson" class="form-control"></div>
      <div class="form-group"><label>Email</label><input id="supEmail" type="email" class="form-control"></div>
      <div class="form-group"><label>Phone</label><input id="supPhone" class="form-control"></div>
      <button type="submit" class="btn btn-primary">Save Supplier</button>
    </form>
  `);
  document.getElementById("supForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/acquisitions/suppliers", {
        method: "POST",
        body: JSON.stringify({
          name: document.getElementById("supName").value.trim(),
          contact_person: document.getElementById("supPerson").value.trim() || null,
          email: document.getElementById("supEmail").value.trim() || null,
          phone: document.getElementById("supPhone").value.trim() || null,
        }),
      });
      UI.closeModal();
      UI.toast("Supplier registered", "success");
      renderAcquisitionsModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

function openCreatePOModal() {
  const opts = (window._suppliers || []).map((s) => `<option value="${s.id}">${UI.escape(s.name)}</option>`).join("");
  UI.openModal("Create Purchase Order", `
    <form id="poForm" style="display:grid;gap:10px;">
      <div class="form-group"><label>Supplier</label><select id="poSup" class="form-control">${opts}</select></div>
      <div class="form-group"><label>Book Title *</label><input id="poTitle" class="form-control" required></div>
      <div class="form-grid">
        <div class="form-group"><label>Authors</label><input id="poAuth" class="form-control"></div>
        <div class="form-group"><label>ISBN</label><input id="poIsbn" class="form-control"></div>
        <div class="form-group"><label>Quantity</label><input id="poQty" type="number" class="form-control" value="2" min="1"></div>
        <div class="form-group"><label>Unit Price</label><input id="poPrice" type="number" step="0.01" class="form-control" value="1000"></div>
      </div>
      <div class="form-group"><label>Budget Head</label><input id="poBudget" class="form-control" value="General Book Grant"></div>
      <button type="submit" class="btn btn-primary">Issue Purchase Order</button>
    </form>
  `);
  document.getElementById("poForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/acquisitions/orders", {
        method: "POST",
        body: JSON.stringify({
          supplier_id: Number(document.getElementById("poSup").value),
          budget_head: document.getElementById("poBudget").value.trim(),
          items: [{
            title: document.getElementById("poTitle").value.trim(),
            author_names: document.getElementById("poAuth").value.trim() || null,
            isbn: document.getElementById("poIsbn").value.trim() || null,
            quantity: Number(document.getElementById("poQty").value),
            unit_price: Number(document.getElementById("poPrice").value),
          }],
        }),
      });
      UI.closeModal();
      UI.toast("Purchase Order issued", "success");
      renderAcquisitionsModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

/* ==================== 7. SERIALS MANAGEMENT ==================== */
async function renderSerialsModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading serials & periodicals...");
  try {
    const rows = await apiFetch("/api/serials");
    root.innerHTML = `
      <div class="section-header">
        <div><h1>Serials, Journals &amp; Periodicals</h1><p>Track ISSN subscriptions, issue receipts, missing issues &amp; renewal alerts</p></div>
        <button class="btn btn-primary" onclick="openAddSerialModal()"><i class="fa-solid fa-plus"></i> Add Subscription</button>
      </div>
      <div class="card">
        ${rows.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Title</th><th>Type / ISSN</th><th>Frequency</th><th>Subscription</th><th>Missing</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>${rows.map((j) => `
              <tr>
                <td><strong>${UI.escape(j.title)}</strong><br><small>Rack: ${UI.escape(j.rack_location || "-")}</small></td>
                <td>${UI.escape(j.serial_type)} &bull; ${UI.escape(j.issn || "-")}</td>
                <td>${UI.escape(j.frequency)}</td>
                <td>${UI.escape(j.subscription_number || "-")}<br><small>Ends: ${UI.fmtDate(j.subscription_end)} ${j.renewal_due_soon ? '<span class="badge badge-warning">Renew Soon</span>' : ""}</small></td>
                <td>${j.missing_issues > 0 ? `<span class="badge badge-danger">${j.missing_issues} Missing</span>` : "0"}</td>
                <td>${UI.statusBadge(j.status)}</td>
                <td><button class="btn btn-sm btn-outline" onclick="openSerialIssuesModal(${j.id}, '${UI.escape(j.title)}')">Issues (${j.issues.length})</button></td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No serial subscriptions found.")}
      </div>
    `;
    window._serials = rows;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function openAddSerialModal() {
  UI.openModal("New Serial Subscription", `
    <form id="serialForm" style="display:grid;gap:10px;">
      <div class="form-grid">
        <div class="form-group"><label>Title *</label><input id="serTitle" class="form-control" required></div>
        <div class="form-group"><label>ISSN</label><input id="serIssn" class="form-control"></div>
        <div class="form-group"><label>Type</label><select id="serType" class="form-control"><option value="journal">Journal</option><option value="magazine">Magazine</option><option value="newspaper">Newspaper</option></select></div>
        <div class="form-group"><label>Frequency</label><select id="serFreq" class="form-control"><option value="monthly">Monthly</option><option value="weekly">Weekly</option><option value="quarterly">Quarterly</option><option value="daily">Daily</option></select></div>
        <div class="form-group"><label>Annual Cost</label><input id="serCost" type="number" step="0.01" class="form-control" value="12000"></div>
        <div class="form-group"><label>Rack Location</label><input id="serRack" class="form-control" value="PER-RACK-01"></div>
      </div>
      <button type="submit" class="btn btn-primary">Save Serial</button>
    </form>
  `);
  document.getElementById("serialForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/serials", {
        method: "POST",
        body: JSON.stringify({
          title: document.getElementById("serTitle").value.trim(),
          issn: document.getElementById("serIssn").value.trim() || null,
          serial_type: document.getElementById("serType").value,
          frequency: document.getElementById("serFreq").value,
          annual_cost: Number(document.getElementById("serCost").value || 0),
          rack_location: document.getElementById("serRack").value.trim(),
        }),
      });
      UI.closeModal();
      UI.toast("Serial subscription added", "success");
      renderSerialsModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

function openSerialIssuesModal(jid, title) {
  const j = (window._serials || []).find((x) => x.id === jid);
  const rows = (j?.issues || []).map((i) => `
    <tr>
      <td>${UI.escape(i.volume || "-")}</td>
      <td>${UI.escape(i.issue_number)}</td>
      <td>${UI.fmtDate(i.received_date)}</td>
      <td>${UI.statusBadge(i.status)}</td>
      <td>
        <button class="btn btn-sm btn-success" onclick="setIssueStat(${i.id},'received',${jid},'${UI.escape(title)}')">Received</button>
        <button class="btn btn-sm btn-danger" onclick="setIssueStat(${i.id},'missing',${jid},'${UI.escape(title)}')">Missing</button>
      </td>
    </tr>
  `).join("");
  UI.openModal(`Issues: ${title}`, `
    <div class="table-wrap" style="margin-bottom:14px;"><table class="data-table">
      <thead><tr><th>Volume</th><th>Issue</th><th>Received</th><th>Status</th><th>Action</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="5">No issues logged.</td></tr>'}</tbody>
    </table></div>
    <form id="addJIssueForm" style="display:flex;gap:8px;flex-wrap:wrap;">
      <input id="jiVol" class="form-control" placeholder="Volume (e.g. Vol. 70)" style="flex:1;">
      <input id="jiNum" class="form-control" placeholder="Issue No (e.g. Issue 1)" style="flex:1;" required>
      <select id="jiStat" class="form-control" style="width:130px;"><option value="received">Received</option><option value="expected">Expected</option></select>
      <button type="submit" class="btn btn-primary">+ Log Issue</button>
    </form>
  `);
  document.getElementById("addJIssueForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch(`/api/serials/${jid}/issues`, {
        method: "POST",
        body: JSON.stringify({
          volume: document.getElementById("jiVol").value.trim() || null,
          issue_number: document.getElementById("jiNum").value.trim(),
          status: document.getElementById("jiStat").value,
        }),
      });
      UI.toast("Serial issue recorded", "success");
      UI.closeModal();
      renderSerialsModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

async function setIssueStat(issueId, st) {
  try {
    await apiFetch(`/api/serials/issues/${issueId}/status?status=${st}`, { method: "PUT" });
    UI.toast(`Issue marked ${st}`, "success");
    UI.closeModal();
    renderSerialsModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

/* ==================== 8. DIGITAL LIBRARY ==================== */
async function renderDigitalModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading digital library...");
  try {
    const items = await apiFetch("/api/digital");
    root.innerHTML = `
      <div class="section-header">
        <div><h1>Digital Library Repository</h1><p>Manage institutional PDFs, e-books, copyright licenses &amp; external academic links</p></div>
        <button class="btn btn-primary" onclick="openUploadDigitalModal()"><i class="fa-solid fa-cloud-arrow-up"></i> Add Digital Resource</button>
      </div>
      <div class="card">
        ${items.length ? `
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Title</th><th>Type</th><th>Authors</th><th>License</th><th>Downloads</th><th>Access</th></tr></thead>
            <tbody>${items.map((d) => `
              <tr>
                <td><strong>${UI.escape(d.title)}</strong></td>
                <td>${UI.escape(d.resource_type)}</td>
                <td>${UI.escape(d.author_names || "-")}</td>
                <td><span class="badge badge-gold">${UI.escape(d.license_type.replace(/_/g, " "))}</span></td>
                <td>${d.download_count}</td>
                <td>
                  ${d.file_path ? `<button class="btn btn-sm btn-primary" onclick="downloadWithAuth('/api/digital/${d.id}/download','resource_${d.id}.pdf')">Download</button>` : ""}
                  ${d.external_url ? `<a href="${UI.escape(d.external_url)}" target="_blank" rel="noopener" class="btn btn-sm btn-outline">Open URL</a>` : ""}
                </td>
              </tr>
            `).join("")}</tbody>
          </table></div>
        ` : UI.emptyHtml("No digital resources uploaded.")}
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function openUploadDigitalModal() {
  UI.openModal("Upload E-Book / Digital Resource", `
    <form id="digForm" style="display:grid;gap:10px;">
      <div class="form-grid">
        <div class="form-group"><label>Title *</label><input id="dgTitle" class="form-control" required></div>
        <div class="form-group"><label>Type</label><select id="dgType" class="form-control"><option value="ebook">E-Book</option><option value="pdf">PDF Document</option><option value="thesis">Thesis</option><option value="external_link">External Link</option></select></div>
        <div class="form-group"><label>Author(s)</label><input id="dgAuth" class="form-control"></div>
        <div class="form-group"><label>License</label><select id="dgLic" class="form-control"><option value="institutional_license">Institutional License</option><option value="open_access">Open Access</option><option value="copyright_restricted">Copyright Restricted</option><option value="public_domain">Public Domain</option></select></div>
      </div>
      <div class="form-group"><label>Upload Document (PDF/EPUB/DOCX)</label><input id="dgFile" type="file" accept=".pdf,.epub,.docx,.txt" class="form-control"></div>
      <div class="form-group"><label>Or External Resource URL</label><input id="dgUrl" type="url" class="form-control" placeholder="https://..."></div>
      <label style="display:flex;align-items:center;gap:8px;font-size:0.84rem;"><input id="dgDl" type="checkbox" checked> Allow Authorized Download</label>
      <button type="submit" class="btn btn-primary">Publish Resource</button>
    </form>
  `);
  document.getElementById("digForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append("title", document.getElementById("dgTitle").value.trim());
    fd.append("resource_type", document.getElementById("dgType").value);
    fd.append("author_names", document.getElementById("dgAuth").value.trim());
    fd.append("license_type", document.getElementById("dgLic").value);
    fd.append("allow_download", document.getElementById("dgDl").checked ? "true" : "false");
    const url = document.getElementById("dgUrl").value.trim();
    if (url) fd.append("external_url", url);
    const f = document.getElementById("dgFile").files[0];
    if (f) fd.append("file", f);
    try {
      await apiFetch("/api/digital", { method: "POST", body: fd });
      UI.closeModal();
      UI.toast("Digital resource published", "success");
      renderDigitalModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

/* ==================== 9. BARCODE, RFID & INVENTORY ==================== */
async function renderInventoryModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading barcode & inventory controls...");
  try {
    const [vers, racks] = await Promise.all([
      apiFetch("/api/inventory/verifications"),
      apiFetch("/api/inventory/rack-summary"),
    ]);
    root.innerHTML = `
      <div class="section-header">
        <div><h1>Barcode / RFID &amp; Inventory Verification</h1><p>Instant barcode lookup, rack-wise stock distribution &amp; physical stock reconciliation</p></div>
        <button class="btn btn-primary" onclick="openStartAuditModal()"><i class="fa-solid fa-clipboard-list"></i> Start Stock Audit</button>
      </div>

      <div class="grid-2" style="margin-bottom:18px;">
        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-barcode"></i> Barcode / RFID Live Scanner</span></div>
          <form id="scanForm" style="display:flex;gap:8px;margin-bottom:12px;">
            <input id="scanCodeInput" class="form-control" placeholder="Scan or enter barcode / accession / RFID..." required>
            <button type="submit" class="btn btn-primary">Lookup</button>
          </form>
          <div id="scanResultBox" style="font-size:0.85rem;color:var(--text-secondary);">Ready for barcode/RFID input.</div>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title"><i class="fa-solid fa-boxes-stacked"></i> Rack &amp; Shelf Stock Summary</span></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Rack / Shelf</th><th>Total</th><th>Avail</th><th>Issued</th><th>Damaged/Lost</th></tr></thead>
            <tbody>${racks.map((r) => `
              <tr><td><strong>${UI.escape(r.rack_shelf)}</strong></td><td>${r.total}</td><td>${r.available}</td><td>${r.issued}</td><td>${r.damaged_lost}</td></tr>
            `).join("")}</tbody>
          </table></div>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-list-check"></i> Physical Stock Verifications</span></div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Audit Code</th><th>Title</th><th>Rack Filter</th><th>Expected / Verified / Missing</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>${vers.map((v) => `
            <tr>
              <td><strong>${UI.escape(v.verification_code)}</strong></td>
              <td>${UI.escape(v.title)}</td>
              <td>${UI.escape(v.rack_filter || "All")}</td>
              <td>${v.total_expected} / ${v.total_verified} / ${v.total_missing}</td>
              <td>${UI.statusBadge(v.status)}</td>
              <td style="display:flex;gap:6px;">
                <button class="btn btn-sm btn-primary" onclick="openAuditScanModal(${v.id})">Verify Items</button>
                ${v.status === "in_progress" ? `<button class="btn btn-sm btn-gold" onclick="reconcileAudit(${v.id})">Reconcile</button>` : ""}
              </td>
            </tr>
          `).join("") || '<tr><td colspan="6">No audits started yet.</td></tr>'}</tbody>
        </table></div>
      </div>
    `;

    document.getElementById("scanForm").onsubmit = async (e) => {
      e.preventDefault();
      const box = document.getElementById("scanResultBox");
      try {
        const res = await apiFetch(`/api/inventory/barcode/scan/${encodeURIComponent(document.getElementById("scanCodeInput").value.trim())}`);
        box.innerHTML = `<div class="badge badge-success" style="margin-bottom:6px;">${UI.escape(res.entity_type)}</div><pre style="font-size:0.78rem;background:var(--bg-surface-2);padding:10px;border-radius:8px;overflow:auto;">${UI.escape(JSON.stringify(res, null, 2))}</pre>`;
      } catch (err) { box.innerHTML = `<span style="color:var(--danger);">${UI.escape(err.message)}</span>`; }
    };
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function openStartAuditModal() {
  UI.openModal("Start Physical Stock Verification", `
    <form id="startAudForm" style="display:grid;gap:10px;">
      <div class="form-group"><label>Audit Title *</label><input id="audTitle" class="form-control" required placeholder="e.g. Annual Wing A Verification"></div>
      <div class="form-group"><label>Rack Filter (optional prefix)</label><input id="audRack" class="form-control" placeholder="e.g. R-CS"></div>
      <button type="submit" class="btn btn-primary">Initialize Verification Session</button>
    </form>
  `);
  document.getElementById("startAudForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/inventory/verifications", {
        method: "POST",
        body: JSON.stringify({
          title: document.getElementById("audTitle").value.trim(),
          rack_filter: document.getElementById("audRack").value.trim() || null,
        }),
      });
      UI.closeModal();
      UI.toast("Verification session started", "success");
      renderInventoryModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

async function openAuditScanModal(verId) {
  try {
    const v = await apiFetch(`/api/inventory/verifications/${verId}`);
    UI.openModal(`Stock Audit: ${UI.escape(v.verification_code)}`, `
      <form id="audScanForm" style="display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap;">
        <input id="asCode" class="form-control" style="flex:1;" placeholder="Scan barcode or accession number..." required>
        <select id="asStat" class="form-control" style="width:130px;"><option value="found">Found</option><option value="damaged">Damaged</option><option value="lost">Lost</option></select>
        <button type="submit" class="btn btn-primary">Verify</button>
      </form>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>Accession</th><th>Barcode</th><th>Title</th><th>Rack</th><th>Found Status</th></tr></thead>
        <tbody>${(v.items || []).map((it) => `
          <tr><td>${UI.escape(it.accession_number)}</td><td><code>${UI.escape(it.barcode)}</code></td><td>${UI.escape(it.book_title)}</td><td>${UI.escape(it.rack_number || "-")}</td><td>${UI.statusBadge(it.found_status)}</td></tr>
        `).join("")}</tbody>
      </table></div>
    `);
    document.getElementById("audScanForm").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await apiFetch(`/api/inventory/verifications/${verId}/scan`, {
          method: "POST",
          body: JSON.stringify({
            barcode_or_accession: document.getElementById("asCode").value.trim(),
            found_status: document.getElementById("asStat").value,
          }),
        });
        UI.toast("Item verified", "success");
        openAuditScanModal(verId);
      } catch (err) { UI.toast(err.message, "error"); }
    };
  } catch (e) { UI.toast(e.message, "error"); }
}

async function reconcileAudit(verId) {
  try {
    await apiFetch(`/api/inventory/verifications/${verId}/reconcile`, { method: "POST" });
    UI.toast("Inventory reconciled", "success");
    renderInventoryModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

/* ==================== 10. REPORTS & EXPORTS ==================== */
async function renderReportsModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = `
    <div class="section-header"><div><h1>Reports &amp; Export Center</h1><p>Generate and export institutional reports in PDF, Excel (.xlsx), CSV, or Print format</p></div></div>
    <div class="card" style="margin-bottom:18px;">
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
        <select id="repType" class="form-control" style="max-width:260px;">
          <option value="inventory">Book Inventory Report</option>
          <option value="circulation">Issue &amp; Return Report</option>
          <option value="overdue">Overdue Books Report</option>
          <option value="fines">Fine Collection Report</option>
          <option value="membership">Membership Directory</option>
          <option value="acquisition">Acquisition &amp; Procurement</option>
          <option value="lost_damaged">Lost &amp; Damaged Books</option>
        </select>
        <button class="btn btn-primary" onclick="loadReportPreview()"><i class="fa-solid fa-table"></i> Generate View</button>
        <button class="btn btn-outline" onclick="exportRep('pdf')"><i class="fa-solid fa-file-pdf"></i> PDF</button>
        <button class="btn btn-outline" onclick="exportRep('excel')"><i class="fa-solid fa-file-excel"></i> Excel</button>
        <button class="btn btn-outline" onclick="exportRep('csv')"><i class="fa-solid fa-file-csv"></i> CSV</button>
        <button class="btn btn-outline" onclick="window.print()"><i class="fa-solid fa-print"></i> Print</button>
      </div>
    </div>
    <div id="reportPreviewCard" class="card"></div>
  `;
  loadReportPreview();
}

async function loadReportPreview() {
  const type = document.getElementById("repType").value;
  const box = document.getElementById("reportPreviewCard");
  box.innerHTML = UI.loadingHtml("Building report...");
  try {
    const rep = await apiFetch(`/api/reports/${type}?export_format=json`);
    box.innerHTML = `
      <div class="card-header"><span class="card-title"><i class="fa-solid fa-chart-simple"></i> ${UI.escape(rep.title)} (${rep.count} rows)</span></div>
      <div class="table-wrap"><table class="data-table">
        <thead><tr>${rep.headers.map((h) => `<th>${UI.escape(h)}</th>`).join("")}</tr></thead>
        <tbody>${rep.rows.map((r) => `<tr>${r.map((c) => `<td>${UI.escape(c)}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${rep.headers.length}">No records found.</td></tr>`}</tbody>
      </table></div>
    `;
  } catch (e) { box.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function exportRep(fmt) {
  const type = document.getElementById("repType").value;
  const ext = fmt === "excel" ? "xlsx" : fmt;
  downloadWithAuth(`/api/reports/${type}?export_format=${fmt}`, `${type}_report.${ext}`).catch((e) => UI.toast(e.message, "error"));
}

/* ==================== 11. ADMIN RBAC, AUDIT LOGS & SETTINGS ==================== */
function renderUserValidityBadge(u) {
  if (u.is_permanent_active) {
    return '<span class="badge badge-success"><i class="fa-solid fa-infinity"></i> Permanent</span>';
  }
  if (!u.access_expires_at) {
    return '<span class="badge badge-warning">24h on 1st Sign-In</span>';
  }
  const iso = String(u.access_expires_at).endsWith("Z") ? u.access_expires_at : `${u.access_expires_at}Z`;
  const ms = new Date(iso).getTime() - Date.now();
  if (ms <= 0) {
    return '<span class="badge badge-danger">24h / Trial Expired</span>';
  }
  const totalMins = Math.floor(ms / 60000);
  const hrs = Math.floor(totalMins / 60);
  const mins = totalMins % 60;
  if (hrs <= 48) {
    return `<span class="badge badge-warning">${hrs}h ${mins}m left</span>`;
  }
  return `<span class="badge badge-info">Till ${UI.fmtDate(iso)}</span>`;
}

async function renderUsersAdminModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading users & RBAC matrix...");
  try {
    const [users, roles] = await Promise.all([apiFetch("/api/admin/users"), apiFetch("/api/admin/roles")]);
    root.innerHTML = `
      <div class="section-header">
        <div><h1>User Management &amp; RBAC</h1><p>Approve self-registrations, manage 24h trial / timeline activation, and inspect role permissions</p></div>
        <button class="btn btn-primary" onclick="openCreateUserModal()"><i class="fa-solid fa-user-plus"></i> Create User</button>
      </div>
      <div class="card" style="margin-bottom:18px;">
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Username</th><th>Full Name</th><th>Roll No / Branch / Year</th><th>Email</th><th>Role</th><th>Approval</th><th>Access Validity</th><th>Sessions</th><th>Active</th><th>Actions</th></tr></thead>
          <tbody>${users.map((u) => `
            <tr>
              <td><strong>${UI.escape(u.username)}</strong></td>
              <td>${UI.escape(u.full_name)}</td>
              <td><small>${UI.escape(u.roll_number || "-")}<br>${UI.escape(u.branch_name || "-")} &bull; ${UI.escape(u.academic_year || "-")}</small></td>
              <td>${UI.escape(u.email)}</td>
              <td><span class="badge badge-info">${UI.escape(u.role_name)}</span></td>
              <td>${u.is_approved ? '<span class="badge badge-success">Approved</span>' : '<span class="badge badge-warning">Pending</span>'}</td>
              <td>${renderUserValidityBadge(u)}</td>
              <td>${u.active_sessions_count > 0 ? `<span class="badge badge-success"><i class="fa-solid fa-signal"></i> ${u.active_sessions_count} active</span>` : '<span class="badge badge-neutral">Offline</span>'}</td>
              <td>${u.is_active ? '<span class="badge badge-success">Active</span>' : '<span class="badge badge-danger">Disabled</span>'}</td>
              <td style="display:flex;gap:5px;flex-wrap:wrap;">
                <button class="btn btn-sm btn-primary" onclick="openActivateTimelineModal(${u.id}, '${UI.escape(u.full_name)}')"><i class="fa-solid fa-bolt"></i> ${u.is_permanent_active ? "Timeline" : "Activate"}</button>
                <button class="btn btn-sm btn-danger" onclick="terminateUserSession(${u.id}, '${escJs(u.full_name)}')" title="Force terminate all active sessions immediately"><i class="fa-solid fa-power-off"></i> Terminate Session</button>
                ${!u.is_approved ? `<button class="btn btn-sm btn-success" onclick="approveUser(${u.id})">Approve</button>` : ""}
                <button class="btn btn-sm btn-outline" onclick="toggleUserActive(${u.id})">${u.is_active ? "Disable" : "Enable"}</button>
              </td>
            </tr>
          `).join("")}</tbody>
        </table></div>
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title"><i class="fa-solid fa-key"></i> Role Permission Matrix (7 System Roles)</span></div>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Role</th><th>Code</th><th>Assigned Permissions</th></tr></thead>
          <tbody>${roles.map((r) => `
            <tr><td><strong>${UI.escape(r.name)}</strong></td><td><code>${UI.escape(r.code)}</code></td><td>${(r.permissions || []).map((p) => `<span class="badge badge-neutral" style="margin:2px;">${UI.escape(p)}</span>`).join("")}</td></tr>
          `).join("")}</tbody>
        </table></div>
      </div>
    `;
    window._rolesList = roles;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

function openCreateUserModal() {
  const opts = (window._rolesList || []).map((r) => `<option value="${r.code}">${UI.escape(r.name)}</option>`).join("");
  UI.openModal("Create Institutional User", `
    <form id="newUserForm" style="display:grid;gap:10px;">
      <div class="form-grid">
        <div class="form-group"><label>Full Name *</label><input id="nuName" class="form-control" required></div>
        <div class="form-group"><label>Username *</label><input id="nuUser" class="form-control" required></div>
        <div class="form-group"><label>Email *</label><input id="nuEmail" type="email" class="form-control" required></div>
        <div class="form-group"><label>Password *</label><input id="nuPass" type="password" class="form-control" minlength="6" required></div>
        <div class="form-group"><label>Role</label><select id="nuRole" class="form-control">${opts}</select></div>
      </div>
      <button type="submit" class="btn btn-primary">Create Account</button>
    </form>
  `);
  document.getElementById("newUserForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/admin/users", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("nuName").value.trim(),
          username: document.getElementById("nuUser").value.trim(),
          email: document.getElementById("nuEmail").value.trim(),
          password: document.getElementById("nuPass").value,
          role_code: document.getElementById("nuRole").value,
        }),
      });
      UI.closeModal();
      UI.toast("User created", "success");
      renderUsersAdminModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

async function approveUser(id) {
  try {
    await apiFetch(`/api/admin/users/${id}/approve?approve=true`, { method: "PUT" });
    UI.toast("User approved", "success");
    renderUsersAdminModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

function openActivateTimelineModal(userId, fullName) {
  UI.openModal(`<i class="fa-solid fa-bolt"></i> Activate Account: ${UI.escape(fullName)}`, `
    <form id="activateTimelineForm" style="display:grid;gap:12px;">
      <p style="font-size:0.86rem;color:var(--text-secondary);">
        Choose how long this member's ID &amp; password should remain valid, or select <strong>Permanent (Always Active)</strong> for lifetime access.
      </p>
      <div class="form-group">
        <label>Activation Timeline *</label>
        <select id="actTimelinePreset" class="form-control" onchange="toggleCustomTimelineFields()">
          <option value="permanent">Permanent / Always Active (Humesha ke liye)</option>
          <option value="hours:24">24 Hours (1 Day Trial)</option>
          <option value="days:7">7 Days (1 Week)</option>
          <option value="days:30">30 Days (1 Month)</option>
          <option value="days:180">180 Days (6 Months)</option>
          <option value="days:365">365 Days (1 Year)</option>
          <option value="custom">Custom Hours / Days...</option>
        </select>
      </div>
      <div id="customTimelineBox" class="form-grid hidden">
        <div class="form-group">
          <label>Unit</label>
          <select id="actCustomUnit" class="form-control">
            <option value="days">Days</option>
            <option value="hours">Hours</option>
          </select>
        </div>
        <div class="form-group">
          <label>Duration Value</label>
          <input id="actCustomVal" type="number" min="1" max="3650" value="30" class="form-control">
        </div>
      </div>
      <div style="display:flex;justify-content:flex-end;gap:8px;">
        <button type="button" class="btn btn-outline" onclick="UI.closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary"><i class="fa-solid fa-circle-check"></i> Confirm &amp; Activate</button>
      </div>
    </form>
  `);
  window.toggleCustomTimelineFields = () => {
    const val = document.getElementById("actTimelinePreset").value;
    document.getElementById("customTimelineBox").classList.toggle("hidden", val !== "custom");
  };
  document.getElementById("activateTimelineForm").onsubmit = async (e) => {
    e.preventDefault();
    const preset = document.getElementById("actTimelinePreset").value;
    let payload = { mode: "permanent" };
    if (preset === "custom") {
      payload = {
        mode: document.getElementById("actCustomUnit").value,
        duration_value: Number(document.getElementById("actCustomVal").value || 30),
      };
    } else if (preset !== "permanent") {
      const [mode, val] = preset.split(":");
      payload = { mode, duration_value: Number(val) };
    }
    try {
      const res = await apiFetch(`/api/admin/users/${userId}/activate`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      UI.closeModal();
      UI.toast(res.message || "User activated!", "success");
      renderUsersAdminModule();
    } catch (err) { UI.toast(err.message, "error"); }
  };
}

async function toggleUserActive(id) {
  try {
    await apiFetch(`/api/admin/users/${id}/toggle-active`, { method: "PUT" });
    UI.toast("User status updated", "success");
    renderUsersAdminModule();
  } catch (e) { UI.toast(e.message, "error"); }
}

async function terminateUserSession(id, fullName) {
  if (!confirm(`Force terminate all active sessions for ${fullName}? They will be logged out immediately.`)) {
    return;
  }
  try {
    const res = await apiFetch(`/api/admin/users/${id}/terminate-session`, { method: "POST" });
    UI.toast(res.message || "Session terminated immediately", "success");
    renderUsersAdminModule();
  } catch (e) {
    UI.toast(e.message, "error");
  }
}

async function renderAuditModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading security audit trail...");
  try {
    const logs = await apiFetch("/api/admin/audit-logs?limit=150");
    root.innerHTML = `
      <div class="section-header"><div><h1>System Security Audit Logs</h1><p>Immutable log of logins, catalog changes, circulation, fine waivers, and approvals</p></div></div>
      <div class="card">
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Timestamp</th><th>User</th><th>Role</th><th>Module</th><th>Action</th><th>Entity</th><th>Status</th></tr></thead>
          <tbody>${logs.map((l) => `
            <tr>
              <td>${UI.fmtDateTime(l.created_at)}</td>
              <td>${UI.escape(l.username || "-")}</td>
              <td>${UI.escape(l.role_code || "-")}</td>
              <td>${UI.escape(l.module)}</td>
              <td><code>${UI.escape(l.action)}</code></td>
              <td>${UI.escape(l.entity_type || "")} ${UI.escape(l.entity_id || "")}</td>
              <td>${UI.statusBadge(l.status)}</td>
            </tr>
          `).join("")}</tbody>
        </table></div>
      </div>
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function renderSettingsModule() {
  const root = document.getElementById("portalMain");
  root.innerHTML = UI.loadingHtml("Loading institutional configuration...");
  try {
    const settings = await apiFetch("/api/admin/settings");
    root.innerHTML = `
      <div class="section-header"><div><h1>Library Settings &amp; Policies</h1><p>Configure fine rules, security policies, and SMTP parameters</p></div></div>
      <div class="card" style="margin-bottom:18px;">
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Key</th><th>Group</th><th>Description</th><th>Value</th><th>Save</th></tr></thead>
          <tbody>${settings.map((s) => `
            <tr>
              <td><code>${UI.escape(s.setting_key)}</code></td>
              <td>${UI.escape(s.setting_group)}</td>
              <td>${UI.escape(s.description || "-")}</td>
              <td><input id="set_${UI.escape(s.setting_key)}" class="form-control" value="${UI.escape(s.setting_value)}"></td>
              <td><button class="btn btn-sm btn-primary" onclick="saveSetting('${UI.escape(s.setting_key)}')">Save</button></td>
            </tr>
          `).join("")}</tbody>
        </table></div>
      </div>

      ${staffState.user?.role_code === "super_admin" ? `
        <div class="grid-2">
          <div class="card" style="border:1px solid var(--gold-500);">
            <div class="card-header"><span class="card-title"><i class="fa-solid fa-database"></i> Populate Fresh Real Library Data</span></div>
            <p style="font-size:0.86rem;margin-bottom:12px;">Populate 22 genuine Open Library textbooks (with covers &amp; ISBNs), journals, open-access e-books, multi-branch members, and all 7 portal demo accounts.</p>
            <button class="btn btn-primary" onclick="triggerSeedFresh()"><i class="fa-solid fa-wand-magic-sparkles"></i> Load Fresh Real Data</button>
          </div>
          <div class="card" style="border:1px solid var(--danger);background:var(--danger-bg);">
            <div class="card-header"><span class="card-title" style="color:var(--danger);"><i class="fa-solid fa-broom"></i> Clean Reset Database (Super Admin Only)</span></div>
            <p style="font-size:0.86rem;margin-bottom:12px;">Remove all students, faculty, members, books, issues, fines, and sample records while preserving Super Admin login and institutional configuration.</p>
            <button class="btn btn-danger" onclick="triggerCleanReset()"><i class="fa-solid fa-trash-can"></i> Clear All Operational &amp; Demo Data</button>
          </div>
        </div>
      ` : ""}
    `;
  } catch (e) { root.innerHTML = UI.emptyHtml(e.message, "fa-triangle-exclamation"); }
}

async function triggerSeedFresh() {
  const txt = window.prompt("Type SEED_REAL_DATA to populate fresh Open Library books, journals, e-books, and demo accounts:");
  if (txt !== "SEED_REAL_DATA") return;
  try {
    const res = await apiFetch("/api/admin/system/seed-fresh", {
      method: "POST",
      body: JSON.stringify({ confirm: "SEED_REAL_DATA" }),
    });
    UI.toast(res.message, "success");
    switchStaffTab("dashboard");
  } catch (e) { UI.toast(e.message, "error"); }
}

async function triggerCleanReset() {
  const txt = window.prompt("Type CLEAR_ALL_DATA to permanently delete all books, students, faculty, members, and circulation records (Super Admin account will remain):");
  if (txt !== "CLEAR_ALL_DATA") return;
  try {
    const res = await apiFetch("/api/admin/system/clean-reset", {
      method: "POST",
      body: JSON.stringify({ confirm: "CLEAR_ALL_DATA" }),
    });
    UI.toast(res.message, "success");
    switchStaffTab("dashboard");
  } catch (e) { UI.toast(e.message, "error"); }
}

async function saveSetting(key) {
  try {
    const val = document.getElementById(`set_${key}`).value;
    await apiFetch(`/api/admin/settings/${encodeURIComponent(key)}`, { method: "PUT", body: JSON.stringify({ setting_value: val }) });
    UI.toast(`Updated setting '${key}'`, "success");
  } catch (e) { UI.toast(e.message, "error"); }
}
