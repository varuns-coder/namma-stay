// Namma Stay — Module 5: Upgraded Admin Review, Verification, Update Requests & Duplicate Merge Dashboard
import { api, esc, fmtDate } from "./api.js";
import { closeModal, ownerConfirmationLabel, renderEmptyState, showToast, verificationBadge } from "./components.js";

const VERIFIABLE_FIELDS = ["address", "coordinates", "monthly_rent", "security_deposit", "food", "amenities", "contact_phone", "photos"];

export async function renderAdminPortal(root, ctx) {
  if (!ctx.user || ctx.user.role !== "admin") {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Admin Access Required", "Log in with an Administrator account to review submissions, verify fields, approve owner updates, merge duplicates, and manage roles.", `<button class="btn btn-primary" data-nav="/login">Go to Login</button>`)}</div>`;
    return;
  }

  let activeTab = "listings";

  async function openReviewDossier(pgId) {
    const d = await api.get(`/api/admin/pgs/${pgId}/review-dossier`);
    const p = d.pg;
    const modal = document.getElementById("modal-root");
    modal.innerHTML = `
      <div class="modal-backdrop" data-close-modal>
        <div class="modal-box" style="max-width:860px;max-height:90vh;overflow-y:auto;" role="dialog" aria-modal="true">
          <button type="button" class="modal-close" data-close-modal>&times;</button>
          <div style="display:flex;gap:0.4rem;flex-wrap:wrap;margin-bottom:0.35rem;">
            <span class="badge ${p.approval_status === "approved" ? "badge-success" : "badge-warning"}">${esc(p.approval_status)}</span>
            ${verificationBadge(p.verification_status, p.is_demo)}
            ${p.submission_ref ? `<code class="text-xs">${esc(p.submission_ref)}</code>` : ""}
          </div>
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;flex-wrap:wrap;margin-bottom:0.9rem;">
            <div>
              <h2 style="margin:0 0 0.2rem;">#${p.id} ${esc(p.name)}</h2>
              <p class="text-xs muted" style="margin:0;">${esc(p.address || "Address not disclosed")} · ${esc(p.locality)}, Bengaluru</p>
            </div>
            <button type="button" class="btn btn-primary btn-sm" data-adm-preview="${p.id}">Research Preview</button>
          </div>

          ${d.duplicates.length ? `<div class="callout callout-danger" style="margin-bottom:0.85rem;">Possible duplicate(s): ${d.duplicates.map((x) => `<strong>#${x.id} ${esc(x.name)}</strong> (${esc(x.reason)})`).join(", ")}</div>` : ""}

          <div class="dossier-grid">
            <div>
              <h4 style="margin:0 0 0.4rem;">Research Sources (${d.sources.length})</h4>
              ${d.sources.map((s) => `<div class="text-xs" style="margin-bottom:0.3rem;"><strong>${esc(s.source_name)}</strong> (${esc(s.source_type)}) ${s.source_url ? `<a href="${esc(s.source_url)}" target="_blank" rel="noopener noreferrer">↗</a>` : ""}<div class="muted">${fmtDate(s.collected_at)}</div></div>`).join("") || `<div class="text-xs muted">None logged.</div>`}

              <h4 style="margin:0.85rem 0 0.4rem;">Contacts (${d.contacts.length})</h4>
              ${d.contacts.map((ct) => `
                <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;margin-bottom:0.3rem;" class="text-xs">
                  <span><strong>${esc(ct.contact_type)}:</strong> ${esc(ct.value)} <span class="badge ${ct.confirmation_status === "confirmed" ? "badge-success" : "badge-warning"}">${esc(ct.confirmation_status)}</span></span>
                  <span>
                    <button class="btn btn-soft btn-sm" style="padding:0.15rem 0.45rem;" data-dos-ct="${ct.id}" data-st="confirmed">Confirm</button>
                    <button class="btn btn-danger btn-sm" style="padding:0.15rem 0.45rem;" data-dos-ct="${ct.id}" data-st="rejected">Reject</button>
                  </span>
                </div>
              `).join("") || `<div class="text-xs muted">No contacts queued.</div>`}

              <h4 style="margin:0.85rem 0 0.4rem;">Submitted Images (${d.images.length})</h4>
              <div style="display:flex;gap:0.5rem;flex-wrap:wrap;">
                ${d.images.map((im) => `<div style="width:92px;"><img src="${esc(im.image_url)}" style="width:92px;height:64px;object-fit:cover;border-radius:8px;border:1px solid var(--border);" /><div class="text-xs muted">${esc(im.category)} · ${esc(im.rights_status)}</div></div>`).join("") || `<span class="text-xs muted">No submitted photos.</span>`}
              </div>
            </div>

            <div>
              <h4 style="margin:0 0 0.4rem;">Field-Level Verification</h4>
              <div style="display:flex;flex-direction:column;gap:0.3rem;">
                ${VERIFIABLE_FIELDS.map((fn) => {
                  const cur = d.field_verifications.find((x) => x.field_name === fn);
                  return `
                    <div style="display:flex;justify-content:space-between;align-items:center;border:1px solid var(--border);border-radius:8px;padding:0.3rem 0.5rem;" class="text-xs">
                      <span><strong>${esc(fn)}</strong> ${cur ? `<span class="badge ${cur.verification_status === "verified" ? "badge-success" : "badge-warning"}">${esc(cur.verification_status)}</span>` : ""}</span>
                      <span style="display:flex;gap:0.25rem;">
                        <button class="btn btn-soft btn-sm" style="padding:0.12rem 0.4rem;" data-dos-fv="${fn}" data-st="verified">Verify</button>
                        <button class="btn btn-ghost btn-sm" style="padding:0.12rem 0.4rem;" data-dos-fv="${fn}" data-st="needs_update">Flag</button>
                      </span>
                    </div>`;
                }).join("")}
              </div>

              <div class="field" style="margin-top:0.85rem;">
                <label class="text-xs">Admin Review / Request Info Note</label>
                <textarea id="dos-note" class="textarea" placeholder="Add verification evidence or missing information requested..."></textarea>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:0.35rem;margin-top:0.6rem;">
                <button class="btn btn-soft btn-sm" data-dos-act="approve">Approve Listing</button>
                <button class="btn btn-secondary btn-sm" data-dos-act="owner_confirm">Owner Confirmed</button>
                <button class="btn btn-primary btn-sm" data-dos-act="verify">Physically Verify</button>
                <button class="btn btn-secondary btn-sm" data-dos-act="request_info">Request Info</button>
                <button class="btn btn-danger btn-sm" data-dos-act="reject">Reject</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
    modal.querySelectorAll("[data-close-modal]").forEach((el) => el.addEventListener("click", (e) => { if (e.target === el || el.classList.contains("modal-close")) closeModal(); }));
    modal.querySelector("[data-adm-preview]")?.addEventListener("click", () => {
      closeModal();
      ctx.navigate(`/research/preview/${pgId}`);
    });
    modal.querySelectorAll("[data-dos-ct]").forEach((b) => b.addEventListener("click", async () => {
      await api.patch(`/api/admin/contacts/${b.dataset.dosCt}`, { confirmation_status: b.dataset.st });
      showToast(`Contact marked ${b.dataset.st}.`, "success");
      openReviewDossier(pgId);
    }));
    modal.querySelectorAll("[data-dos-fv]").forEach((b) => b.addEventListener("click", async () => {
      await api.post(`/api/admin/pgs/${pgId}/field-verifications`, { field_name: b.dataset.dosFv, verification_status: b.dataset.st });
      showToast(`Field '${b.dataset.dosFv}' updated.`, "success");
      openReviewDossier(pgId);
    }));
    modal.querySelectorAll("[data-dos-act]").forEach((b) => b.addEventListener("click", async () => {
      const note = modal.querySelector("#dos-note").value.trim();
      const act = b.dataset.dosAct;
      const body = {};
      if (note) body.verification_notes = note;
      if (act === "approve") body.approval_status = "approved";
      if (act === "owner_confirm") { body.approval_status = "approved"; body.verification_status = "owner_confirmed"; body.owner_confirmation_status = "owner_confirmed"; }
      if (act === "verify") { body.approval_status = "approved"; body.verification_status = "physically_verified"; }
      if (act === "request_info") { body.verification_status = "needs_update"; body.request_info = true; }
      if (act === "reject") { body.approval_status = "rejected"; body.verification_status = "rejected"; }
      await api.patch(`/api/admin/pgs/${pgId}`, body);
      showToast("Review decision saved.", "success");
      closeModal();
      draw();
    }));
  }

  async function draw() {
    const [ov, pgsRes, updRes, dupRes, revRes, repRes, usrRes, ctRes, ingRes, logRes] = await Promise.all([
      api.get("/api/admin/overview"),
      api.get("/api/admin/pgs"),
      api.get("/api/admin/update-requests"),
      api.get("/api/admin/duplicates"),
      api.get("/api/admin/reviews"),
      api.get("/api/admin/reports"),
      api.get("/api/admin/users"),
      api.get("/api/admin/contacts"),
      api.get("/api/admin/ingestion-runs"),
      api.get("/api/admin/audit-logs"),
    ]);
    const st = ov.stats;
    let bodyHtml = "";

    if (activeTab === "listings") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>PG Listing &amp; Source</th><th>Approval</th><th>Status</th><th>Owner Conf.</th><th>Actions</th></tr></thead>
            <tbody>
              ${pgsRes.items.slice(0, 120).map((p) => `
                <tr>
                  <td>
                    <strong>#${p.id} ${esc(p.name)}</strong> ${p.submission_ref ? `<code class="text-xs">${esc(p.submission_ref)}</code>` : ""}
                    <div class="text-xs muted">${esc(p.locality)} · ${esc(p.source_name || "Unknown")}</div>
                  </td>
                  <td><span class="badge ${p.approval_status === "approved" ? "badge-success" : (p.approval_status === "pending" ? "badge-warning" : "badge-danger")}">${esc(p.approval_status)}</span></td>
                  <td>${verificationBadge(p.verification_status, p.is_demo)}</td>
                  <td class="text-xs">${esc(ownerConfirmationLabel(p.owner_confirmation_status))}</td>
                  <td style="display:flex;flex-wrap:wrap;gap:0.3rem;">
                    <button class="btn btn-primary btn-sm" data-open-adm-dos="${p.id}">Review Dossier</button>
                    <button class="btn btn-soft btn-sm" data-adm-pg="${p.id}" data-act="approve">Approve</button>
                    <button class="btn btn-danger btn-sm" data-adm-pg="${p.id}" data-act="reject">Reject</button>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "updates") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <h3 style="margin:0 0 0.4rem;">Owner Update Requests (${updRes.items.length})</h3>
          <table class="data-table">
            <thead><tr><th>Ref &amp; Property</th><th>Previous vs Proposed</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${updRes.items.length ? updRes.items.map((u) => `
                <tr>
                  <td><code>${esc(u.reference_code)}</code><br/><strong>${esc(u.pg_name)}</strong><div class="text-xs muted">By ${esc(u.owner_name || "Owner")}</div></td>
                  <td class="text-xs" style="max-width:340px;">
                    <div><strong>Proposed:</strong> ${esc(JSON.stringify(u.changes).slice(0, 220))}</div>
                    <div class="muted"><strong>Previous:</strong> ${esc(JSON.stringify(u.previous_snapshot).slice(0, 220))}</div>
                  </td>
                  <td><span class="badge ${u.status === "approved" ? "badge-success" : (u.status === "pending" ? "badge-warning" : "badge-danger")}">${esc(u.status)}</span></td>
                  <td style="display:flex;gap:0.3rem;flex-wrap:wrap;">
                    ${u.status === "pending" ? `
                      <button class="btn btn-soft btn-sm" data-adm-ur="${u.id}" data-st="approved">Approve &amp; Apply</button>
                      <button class="btn btn-secondary btn-sm" data-adm-ur="${u.id}" data-st="changes_requested">Request Info</button>
                      <button class="btn btn-danger btn-sm" data-adm-ur="${u.id}" data-st="rejected">Reject</button>
                    ` : `<span class="text-xs muted">Reviewed ${fmtDate(u.reviewed_at)}</span>`}
                  </td>
                </tr>
              `).join("") : `<tr><td colspan="4" class="muted">No owner update requests queued.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "duplicates") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <h3 style="margin:0 0 0.4rem;">Duplicate Candidate Scanner (${dupRes.pairs.length})</h3>
          <table class="data-table">
            <thead><tr><th>Record A (Keep)</th><th>Record B (Duplicate)</th><th>Reason</th><th>Action</th></tr></thead>
            <tbody>
              ${dupRes.pairs.length ? dupRes.pairs.map((pair) => `
                <tr>
                  <td><strong>#${pair.a.id} ${esc(pair.a.name)}</strong><div class="text-xs muted">${esc(pair.a.locality)} (${esc(pair.a.approval_status)})</div></td>
                  <td><strong>#${pair.b.id} ${esc(pair.b.name)}</strong><div class="text-xs muted">${esc(pair.b.locality)} (${esc(pair.b.approval_status)})</div></td>
                  <td class="text-xs">${esc(pair.reason)}</td>
                  <td><button class="btn btn-secondary btn-sm" data-merge-src="${pair.b.id}" data-merge-tgt="${pair.a.id}">Merge B into A</button></td>
                </tr>
              `).join("") : `<tr><td colspan="4" class="muted">No likely duplicates detected.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "contacts") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>Property</th><th>Type</th><th>Value</th><th>Consent</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${ctRes.items.map((ct) => `
                <tr>
                  <td><strong>#${ct.pg_id} ${esc(ct.pg_name)}</strong></td>
                  <td><span class="badge badge-neutral">${esc(ct.contact_type)}</span></td>
                  <td class="tabular">${esc(ct.value)}</td>
                  <td class="text-xs">${ct.consent_to_publish ? "Public OK" : "Check / Private"}</td>
                  <td><span class="badge ${ct.confirmation_status === "confirmed" ? "badge-success" : "badge-warning"}">${esc(ct.confirmation_status)}</span></td>
                  <td style="display:flex;gap:0.3rem;">
                    <button class="btn btn-soft btn-sm" data-adm-ct="${ct.id}" data-st="confirmed">Confirm</button>
                    <button class="btn btn-danger btn-sm" data-adm-ct="${ct.id}" data-st="rejected">Reject</button>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "users") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <h3 style="margin:0 0 0.4rem;">Users, Owners &amp; Research Team</h3>
          <table class="data-table">
            <thead><tr><th>Name</th><th>Email / Phone</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${usrRes.items.map((u) => `
                <tr>
                  <td><strong>${esc(u.name)}</strong></td>
                  <td class="text-xs">${esc(u.email || "—")} ${esc(u.phone || "")}</td>
                  <td>
                    <select class="select" style="width:auto;font-size:0.78rem;padding:0.25rem 0.4rem;" data-adm-role="${u.id}" ${u.id === ctx.user.id ? "disabled" : ""}>
                      ${["user", "owner", "research", "admin"].map((r) => `<option value="${r}" ${u.role === r ? "selected" : ""}>${r}</option>`).join("")}
                    </select>
                  </td>
                  <td><span class="badge ${u.status === "active" ? "badge-success" : "badge-danger"}">${esc(u.status)}</span></td>
                  <td>${u.id !== ctx.user.id ? `<button class="btn btn-secondary btn-sm" data-adm-usr="${u.id}" data-st="${u.status === "suspended" ? "active" : "suspended"}">${u.status === "suspended" ? "Reactivate" : "Suspend"}</button>` : `<span class="text-xs muted">You</span>`}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "reviews") {
      bodyHtml = `<div class="detail-section" style="overflow-x:auto;"><table class="data-table"><thead><tr><th>PG</th><th>Reviewer</th><th>Rating</th><th>Comment</th><th>Status</th><th>Actions</th></tr></thead><tbody>${revRes.items.map((r) => `<tr><td>${esc(r.pg_name)}</td><td>${esc(r.reviewer_name)}</td><td>${r.overall_rating}/5</td><td>${esc(r.comment)}</td><td>${esc(r.status)}</td><td><button class="btn btn-soft btn-sm" data-adm-rev="${r.id}" data-st="approved">Approve</button> <button class="btn btn-danger btn-sm" data-adm-rev="${r.id}" data-st="rejected">Reject</button></td></tr>`).join("") || `<tr><td colspan="6" class="muted">No reviews.</td></tr>`}</tbody></table></div>`;
    } else if (activeTab === "reports") {
      bodyHtml = `<div class="detail-section" style="overflow-x:auto;"><table class="data-table"><thead><tr><th>Target</th><th>Reason</th><th>Status</th><th>Actions</th></tr></thead><tbody>${repRes.items.map((r) => `<tr><td>${esc(r.target_type)} #${r.target_id}</td><td>${esc(r.reason)}</td><td>${esc(r.status)}</td><td><button class="btn btn-soft btn-sm" data-adm-rep="${r.id}" data-st="resolved">Resolve</button></td></tr>`).join("") || `<tr><td colspan="4" class="muted">No reports.</td></tr>`}</tbody></table></div>`;
    } else if (activeTab === "ingestion") {
      bodyHtml = `<div class="detail-section" style="overflow-x:auto;"><table class="data-table"><thead><tr><th>Run</th><th>Source</th><th>Status</th><th>Imported</th><th>Dupes</th><th>When</th></tr></thead><tbody>${ingRes.items.map((r) => `<tr><td>#${r.id}</td><td>${esc(r.source_name)}</td><td>${esc(r.status)}</td><td>${r.imported_count}</td><td>${r.skipped_duplicates}</td><td class="text-xs">${fmtDate(r.started_at)}</td></tr>`).join("")}</tbody></table></div>`;
    } else {
      bodyHtml = `<div class="detail-section" style="overflow-x:auto;"><table class="data-table"><thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Details</th></tr></thead><tbody>${logRes.items.map((l) => `<tr><td class="text-xs">${fmtDate(l.created_at)}</td><td>${esc(l.actor_name || "System")}</td><td><code>${esc(l.action)}</code></td><td class="text-xs muted">${esc(l.details || "")}</td></tr>`).join("")}</tbody></table></div>`;
    }

    root.innerHTML = `
      <div class="container" style="padding:2rem 0 4rem;">
        <div class="dash-header">
          <div>
            <h1 style="margin:0;font-size:1.85rem;">Admin Review &amp; Verification Dashboard</h1>
            <p class="text-sm muted" style="margin:0.2rem 0 0;">Review owner submissions, compare research sources, verify individual fields, merge duplicates, and manage team roles.</p>
          </div>
          <button type="button" class="btn btn-soft btn-sm" data-nav="/research">Open Research Workspace →</button>
        </div>

        <div class="stat-grid">
          <div class="stat-card"><div class="stat-num">${st.total_discovered ?? 0}</div><div class="stat-label">Discovered / Research Queue</div></div>
          <div class="stat-card"><div class="stat-num">${st.owner_submissions_count ?? 0}</div><div class="stat-label">Owner Submissions</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--ok);">${st.published_pgs ?? 0}</div><div class="stat-label">Published PGs</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--warn);">${st.pending_approvals}</div><div class="stat-label">Pending Approvals</div></div>
          <div class="stat-card"><div class="stat-num">${st.owner_confirmed ?? 0}</div><div class="stat-label">Owner Confirmed</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--ok);">${st.physically_verified ?? 0}</div><div class="stat-label">Physically Verified</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--danger);">${st.needs_update ?? 0}</div><div class="stat-label">Needs Update</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--danger);">${dupRes.pairs.length}</div><div class="stat-label">Duplicate Candidates</div></div>
        </div>

        <div class="dash-tabs">
          ${[
            ["listings", "Listings & Review"],
            ["updates", `Update Requests (${st.pending_update_requests || 0})`],
            ["duplicates", `Duplicates (${dupRes.pairs.length})`],
            ["contacts", `Contacts (${st.unconfirmed_contacts || 0} unconf.)`],
            ["users", "Users & Roles"],
            ["reviews", `Reviews (${st.pending_reviews})`],
            ["reports", `Reports (${st.reported_open})`],
            ["ingestion", "Ingestion Logs"],
            ["logs", "Audit Logs"],
          ].map(([k, lbl]) => `<button type="button" class="chip ${activeTab === k ? "active" : ""}" data-adm-tab="${k}">${lbl}</button>`).join("")}
        </div>

        ${bodyHtml}
      </div>
    `;

    root.querySelectorAll("[data-adm-tab]").forEach((b) => b.addEventListener("click", () => { activeTab = b.dataset.admTab; draw(); }));
    root.querySelectorAll("[data-open-adm-dos]").forEach((b) => b.addEventListener("click", () => openReviewDossier(Number(b.dataset.openAdmDos))));
    root.querySelectorAll("[data-adm-pg]").forEach((b) => b.addEventListener("click", async () => {
      const body = b.dataset.act === "approve" ? { approval_status: "approved" } : { approval_status: "rejected", verification_status: "rejected" };
      await api.patch(`/api/admin/pgs/${b.dataset.admPg}`, body);
      showToast("Listing updated.", "success");
      draw();
    }));
    root.querySelectorAll("[data-adm-ur]").forEach((b) => b.addEventListener("click", async () => {
      await api.patch(`/api/admin/update-requests/${b.dataset.admUr}`, { status: b.dataset.st });
      showToast(`Update request ${b.dataset.st}.`, "success");
      draw();
    }));
    root.querySelectorAll("[data-merge-src]").forEach((b) => b.addEventListener("click", async () => {
      const res = await api.post("/api/admin/pgs/merge", { source_pg_id: Number(b.dataset.mergeSrc), target_pg_id: Number(b.dataset.mergeTgt) });
      showToast(res.message, "success");
      draw();
    }));
    root.querySelectorAll("[data-adm-ct]").forEach((b) => b.addEventListener("click", async () => {
      await api.patch(`/api/admin/contacts/${b.dataset.admCt}`, { confirmation_status: b.dataset.st });
      showToast("Contact status updated.", "success");
      draw();
    }));
    root.querySelectorAll("[data-adm-role]").forEach((sel) => sel.addEventListener("change", async () => {
      await api.patch(`/api/admin/users/${sel.dataset.admRole}`, { role: sel.value });
      showToast(`Role updated to ${sel.value}.`, "success");
      draw();
    }));
    root.querySelectorAll("[data-adm-usr]").forEach((b) => b.addEventListener("click", async () => {
      await api.patch(`/api/admin/users/${b.dataset.admUsr}`, { status: b.dataset.st });
      showToast("User status updated.", "success");
      draw();
    }));
    root.querySelectorAll("[data-adm-rev]").forEach((b) => b.addEventListener("click", async () => {
      await api.patch(`/api/admin/reviews/${b.dataset.admRev}`, { status: b.dataset.st });
      draw();
    }));
    root.querySelectorAll("[data-adm-rep]").forEach((b) => b.addEventListener("click", async () => {
      await api.patch(`/api/admin/reports/${b.dataset.admRep}`, { status: b.dataset.st });
      draw();
    }));
  }

  await draw();
}
