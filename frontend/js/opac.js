/* SMART e-GRANTHALAYA — Public OPAC Portal Logic */

let opacHighlightsData = null;

document.addEventListener("DOMContentLoaded", async () => {
  const user = AuthStore.getUser();
  if (user && AuthStore.getAccessToken()) {
    const btn = document.getElementById("opacAuthBtn");
    btn.href = AuthStore.portalPathForRole(user.role_code);
    btn.innerHTML = `<i class="fa-solid fa-gauge-high"></i> ${UI.escape(user.full_name)}`;
  }

  document.getElementById("toggleAdvBtn").onclick = () => {
    document.getElementById("advSearchPanel").classList.toggle("hidden");
  };

  document.querySelectorAll("[data-opac-tab]").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll("[data-opac-tab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const tab = btn.dataset.opacTab;
      if (tab === "results") runOpacSearch();
      else if (tab === "new" && opacHighlightsData) renderBookCards(opacHighlightsData.new_arrivals);
      else if (tab === "popular" && opacHighlightsData) renderBookCards(opacHighlightsData.popular_books);
    };
  });

  document.getElementById("opacSearchForm").onsubmit = (e) => {
    e.preventDefault();
    document.querySelector('[data-opac-tab="results"]').click();
  };

  const params = new URLSearchParams(window.location.search);
  if (params.get("q")) document.getElementById("opacQ").value = params.get("q");

  await loadOpacHighlights();
  await runOpacSearch();

  if (params.get("book_id")) {
    openBookDetailModal(Number(params.get("book_id")));
  }
});

async function loadOpacHighlights() {
  try {
    opacHighlightsData = await apiFetch("/api/opac/highlights", { skipAuth: true });
    const catSel = document.getElementById("opacCategory");
    opacHighlightsData.categories.forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.id;
      opt.textContent = c.name;
      catSel.appendChild(opt);
    });
    const subjSel = document.getElementById("advSubject");
    opacHighlightsData.subjects.forEach((s) => {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = s.name;
      subjSel.appendChild(opt);
    });
  } catch {}
}

async function runOpacSearch() {
  const grid = document.getElementById("opacResultsGrid");
  grid.innerHTML = UI.loadingHtml("Searching library catalogue...");

  const qs = new URLSearchParams();
  const q = document.getElementById("opacQ").value.trim();
  const cat = document.getElementById("opacCategory").value;
  const author = document.getElementById("advAuthor").value.trim();
  const isbn = document.getElementById("advIsbn").value.trim();
  const pub = document.getElementById("advPublisher").value.trim();
  const ddc = document.getElementById("advDdc").value.trim();
  const subj = document.getElementById("advSubject").value;
  const sort = document.getElementById("advSort").value;
  const avail = document.getElementById("advAvailOnly").checked;

  if (q) qs.set("q", q);
  if (cat) qs.set("category_id", cat);
  if (author) qs.set("author", author);
  if (isbn) qs.set("isbn", isbn);
  if (pub) qs.set("publisher", pub);
  if (ddc) qs.set("ddc", ddc);
  if (subj) qs.set("subject_id", subj);
  if (sort) qs.set("sort_by", sort);
  if (avail) qs.set("available_only", "true");

  try {
    const data = await apiFetch(`/api/opac/search?${qs.toString()}`, { skipAuth: true });
    document.getElementById("resCount").textContent = data.count;
    renderBookCards(data.items);
  } catch (err) {
    grid.innerHTML = UI.emptyHtml(err.message, "fa-triangle-exclamation");
  }
}

function renderBookCards(items) {
  const grid = document.getElementById("opacResultsGrid");
  if (!items || !items.length) {
    grid.innerHTML = UI.emptyHtml("No books matched your search criteria.", "fa-book-open");
    return;
  }
  grid.innerHTML = items.map((b) => `
    <div class="book-card">
      <div class="book-cover-box">
        ${b.cover_image_url ? `<img src="${UI.escape(apiAssetUrl(b.cover_image_url))}" alt="${UI.escape(b.title)}">` : `
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span class="badge badge-gold">${UI.escape(b.ddc_number || "000")}</span>
            <span class="badge badge-neutral">${UI.escape(b.material_type)}</span>
          </div>
          <div style="font-weight:700;font-size:1.02rem;line-height:1.3;">${UI.escape(b.title)}</div>
        `}
      </div>
      <div class="book-card-body">
        <strong style="font-size:0.96rem;">${UI.escape(b.title)}</strong>
        <span style="font-size:0.82rem;color:var(--text-secondary);"><i class="fa-solid fa-feather-pointed"></i> ${UI.escape((b.authors || []).join(", ") || "-")}</span>
        <span style="font-size:0.76rem;color:var(--text-muted);">Publisher: ${UI.escape(b.publisher_name || "-")} (${b.publication_year || "-"})</span>
        <span style="font-size:0.76rem;color:var(--text-muted);">ISBN: ${UI.escape(b.isbn13 || b.isbn10 || "-")} | Call: <strong>${UI.escape(b.call_number || "-")}</strong></span>
        <span style="font-size:0.76rem;color:var(--text-muted);">Rack/Shelf: ${UI.escape((b.locations || []).join(", ") || "Central Stack")}</span>
      </div>
      <div class="book-card-footer">
        <span class="badge ${b.available_copies > 0 ? "badge-success" : "badge-danger"}">
          ${b.available_copies > 0 ? `${b.available_copies} Available` : "Checked Out"} (${b.total_copies} total)
        </span>
        <div style="display:flex;gap:6px;">
          <button class="btn btn-sm btn-outline" onclick="openBookDetailModal(${b.id})">Details</button>
          <button class="btn btn-sm btn-outline" onclick="saveBookFromOpac(${b.id})" title="Save to My Library"><i class="fa-regular fa-bookmark"></i></button>
          <button class="btn btn-sm btn-primary" onclick="reserveBookFromOpac(${b.id})">Reserve</button>
        </div>
      </div>
    </div>
  `).join("");
}

async function openBookDetailModal(bookId) {
  UI.openModal('<i class="fa-solid fa-book"></i> Bibliographic Record', UI.loadingHtml("Fetching MARC21 & copy availability..."));
  try {
    const b = await apiFetch(`/api/opac/books/${bookId}`, { skipAuth: true });
    const copiesHtml = (b.copies || []).map((c) => `
      <tr>
        <td><strong>${UI.escape(c.accession_number)}</strong></td>
        <td><code>${UI.escape(c.barcode)}</code></td>
        <td>${UI.escape(c.rack_number || "-")} / ${UI.escape(c.shelf_number || "-")}</td>
        <td>${UI.statusBadge(c.condition_status)}</td>
        <td>${UI.statusBadge(c.availability_status)}</td>
      </tr>
    `).join("") || '<tr><td colspan="5">No physical copies registered.</td></tr>';

    UI.openModal(`<i class="fa-solid fa-book"></i> ${UI.escape(b.title)}`, `
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div style="display:flex;flex-wrap:wrap;gap:8px;">
          <span class="badge badge-gold">DDC: ${UI.escape(b.ddc_number || "-")}</span>
          <span class="badge badge-info">Call No: ${UI.escape(b.call_number || "-")}</span>
          <span class="badge ${b.available_copies > 0 ? "badge-success" : "badge-danger"}">${b.available_copies} of ${b.total_copies} Available</span>
        </div>
        <p style="font-size:0.88rem;color:var(--text-secondary);">${UI.escape(b.description || "No abstract recorded.")}</p>
        <div class="form-grid" style="font-size:0.84rem;">
          <div><strong>Authors:</strong> ${UI.escape((b.authors || []).join(", ") || "-")}</div>
          <div><strong>Publisher:</strong> ${UI.escape(b.publisher_name || "-")} (${b.publication_year || "-"})</div>
          <div><strong>ISBN-13 / ISBN-10:</strong> ${UI.escape(b.isbn13 || "-")} / ${UI.escape(b.isbn10 || "-")}</div>
          <div><strong>Category / Subject:</strong> ${UI.escape(b.category_name || "-")} / ${UI.escape(b.subject_name || "-")}</div>
        </div>
        <h4 style="font-size:0.9rem;">Copy &amp; Rack Availability</h4>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Accession</th><th>Barcode</th><th>Rack / Shelf</th><th>Condition</th><th>Status</th></tr></thead>
            <tbody>${copiesHtml}</tbody>
          </table>
        </div>
        <details style="font-size:0.78rem;background:var(--bg-surface-2);padding:10px;border-radius:8px;border:1px solid var(--border-color);">
          <summary style="cursor:pointer;font-weight:700;">MARC21 &amp; Dublin Core Metadata</summary>
          <pre style="margin-top:8px;overflow:auto;">${UI.escape(JSON.stringify({ MARC21: b.marc21_json, DublinCore: b.dublin_core_json }, null, 2))}</pre>
        </details>
        <div style="display:flex;justify-content:flex-end;gap:10px;flex-wrap:wrap;">
          <button class="btn btn-outline" onclick="UI.closeModal()">Close</button>
          <button class="btn btn-outline" onclick="saveBookFromOpac(${b.id})"><i class="fa-regular fa-bookmark"></i> Save Book</button>
          <button class="btn btn-primary" onclick="reserveBookFromOpac(${b.id})"><i class="fa-solid fa-bookmark"></i> Reserve This Title</button>
        </div>
      </div>
    `);
  } catch (err) {
    UI.openModal("Error", UI.emptyHtml(err.message, "fa-triangle-exclamation"));
  }
}

async function saveBookFromOpac(bookId) {
  if (!AuthStore.getAccessToken()) {
    UI.toast("Please sign in to save books to your personal library.", "info");
    setTimeout(() => { window.location.href = appUrl("login.html"); }, 900);
    return;
  }
  try {
    await apiFetch("/api/personal/saved-books", {
      method: "POST",
      body: JSON.stringify({ book_id: bookId }),
    });
    UI.toast("Saved to your personal library!", "success");
  } catch (err) {
    UI.toast(err.message, "error");
  }
}

async function reserveBookFromOpac(bookId) {
  if (!AuthStore.getAccessToken()) {
    UI.toast("Please sign in as a Student or Faculty member to reserve books.", "info");
    setTimeout(() => { window.location.href = appUrl("login.html"); }, 900);
    return;
  }
  try {
    const res = await apiFetch("/api/circulation/reservations", {
      method: "POST",
      body: JSON.stringify({ book_id: bookId }),
    });
    UI.toast(`Reserved successfully! Ref: ${res.reservation_number} (Queue #${res.queue_position})`, "success");
    UI.closeModal();
  } catch (err) {
    UI.toast(err.message, "error");
  }
}
