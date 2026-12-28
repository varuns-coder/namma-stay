// Namma Stay — Module 2 (Research Team Workspace) & Module 3 (AIT Pilot Research Queue)
import { api, esc, fmtDate } from "./api.js";
import { closeModal, renderEmptyState, showToast, verificationBadge } from "./components.js";
import { icon } from "./icons.js";

const WF_BADGE = {
  DISCOVERED: "badge-neutral",
  DATA_COLLECTED: "badge-info",
  CONTACTED: "badge-warning",
  OWNER_RESPONDED: "badge-info",
  ADMIN_REVIEW: "badge-warning",
  PUBLISHED: "badge-success",
  NO_RESPONSE: "badge-neutral",
  INVALID_CONTACT: "badge-danger",
  DUPLICATE_CANDIDATE: "badge-danger",
  NEEDS_MORE_INFO: "badge-warning",
  REJECTED: "badge-danger",
};

export async function renderResearchWorkspace(root, ctx) {
  if (!ctx.user || !["research", "admin"].includes(ctx.user.role)) {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Research Team Access Required", "Only authorized Research Team members and Administrators can access the Research Workspace. Contact an admin to request the 'research' role.", `<button class="btn btn-primary" data-nav="/login">Go to Login</button>`)}</div>`;
    return;
  }

  let pilot = "ait"; // "ait" | "all"
  let statusFilter = "";
  let q = "";
  let showDiscover = false;

  async function draw() {
    const qs = new URLSearchParams({ pilot });
    if (statusFilter) qs.set("status", statusFilter);
    if (q) qs.set("q", q);

    const [ov, tasksRes] = await Promise.all([
      api.get("/api/research/overview"),
      api.get(`/api/research/tasks?${qs.toString()}`),
    ]);
    const tasks = tasksRes.items || [];
    const localities = (ctx.meta.localities || []).map((l) => l.name);
    const amenities = ctx.meta.amenities || [];
    const wfStatuses = ov.workflow_statuses || [];
    const selectableStatuses = ctx.user.role === "admin" ? wfStatuses : wfStatuses.filter((s) => s !== "PUBLISHED");

    root.innerHTML = `
      <div class="container" style="padding:2rem 0 4rem;">
        <div class="dash-header">
          <div>
            <span class="badge badge-info">${icon("compass")} Research Team Workspace</span>
            <h1 style="margin:0.35rem 0 0;font-size:1.85rem;">Hybrid PG Discovery &amp; Contact Queue</h1>
            <p class="text-sm muted" style="margin:0.2rem 0 0;">Discover genuine PGs from permitted sources, log outreach attempts, and route verified candidates to Admin Review. Research members cannot publish listings directly.</p>
          </div>
          <div style="display:flex;gap:0.5rem;flex-wrap:wrap;">
            <button type="button" class="btn btn-primary btn-sm" id="btn-toggle-discover">${showDiscover ? "Close Form" : "+ Register Discovered PG"}</button>
          </div>
        </div>

        <div class="stat-grid">
          <div class="stat-card"><div class="stat-num">${ov.ait_pilot_count}</div><div class="stat-label">AIT Pilot Candidates (~5 km)</div></div>
          <div class="stat-card"><div class="stat-num">${ov.total_tasks}</div><div class="stat-label">Total Research Records</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--warn);">${ov.follow_ups_due}</div><div class="stat-label">Follow-Ups Due</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--brand);">${ov.contact_attempts_total}</div><div class="stat-label">Logged Contact Attempts</div></div>
        </div>

        <div class="ait-spotlight" style="margin-bottom:1.25rem;padding:1rem 1.2rem;">
          <div>
            <strong style="color:var(--brand);font-size:0.95rem;">Acharya Institute of Technology (Soladevanahalli) Priority Pilot</strong>
            <div class="text-xs muted" style="margin-top:0.2rem;">Target areas: ${(ov.ait_subareas || []).join(" · ")}</div>
          </div>
          <div style="display:flex;gap:0.45rem;flex-wrap:wrap;">
            <button type="button" class="chip ${pilot === "ait" ? "active" : ""}" data-rs-pilot="ait">AIT Pilot (${ov.ait_pilot_count})</button>
            <button type="button" class="chip ${pilot === "all" ? "active" : ""}" data-rs-pilot="all">All Bengaluru (${ov.total_tasks})</button>
          </div>
        </div>

        ${showDiscover ? `
          <section class="detail-section" style="margin-bottom:1.25rem;">
            <h2 style="margin:0 0 0.25rem;">Register Discovered PG Candidate</h2>
            <p class="text-xs muted" style="margin:0 0 0.85rem;">Only record genuinely advertised details from permitted sources. Leave missing rent/contacts blank — never invent values.</p>
            <form id="rs-discover-form" style="display:flex;flex-direction:column;gap:0.7rem;">
              <div class="form-row-3">
                <div class="field"><label>Property Name *</label><input id="rd-name" class="input" required placeholder="e.g. Example Boys PG" /></div>
                <div class="field"><label>Locality *</label>
                  <select id="rd-loc" class="select">
                    ${localities.map((l) => `<option value="${esc(l)}" ${l === "Soladevanahalli" ? "selected" : ""}>${esc(l)}</option>`).join("")}
                  </select>
                </div>
                <div class="field"><label>PG Category</label>
                  <select id="rd-gender" class="select">
                    <option value="not_disclosed">Not disclosed</option>
                    <option value="boys">Boys</option>
                    <option value="girls">Girls</option>
                    <option value="unisex">Unisex</option>
                  </select>
                </div>
              </div>
              <div class="form-row">
                <div class="field"><label>Address (if disclosed)</label><input id="rd-addr" class="input" placeholder="Road / Cross / Landmark, Bengaluru" /></div>
                <div class="field"><label>Official Website (https://...)</label><input id="rd-web" type="url" class="input" placeholder="https://..." /></div>
              </div>
              <div class="form-row-3">
                <div class="field"><label>Source Type *</label>
                  <select id="rd-src-type" class="select">
                    ${(ov.source_types || []).map((st) => `<option value="${esc(st)}">${esc(st.replace(/_/g, " "))}</option>`).join("")}
                  </select>
                </div>
                <div class="field"><label>Source Name *</label><input id="rd-src-name" class="input" value="Official Website" required /></div>
                <div class="field"><label>Source URL</label><input id="rd-src-url" type="url" class="input" placeholder="https://..." /></div>
              </div>
              <div class="form-row-3">
                <div class="field"><label>Public Business Phone (unconfirmed)</label><input id="rd-phone" class="input" placeholder="+91..." /></div>
                <div class="field"><label>Advertised Rent Note (optional)</label><input id="rd-rent-note" class="input" placeholder="e.g. Double from ₹7,500 on website" /></div>
                <div class="field"><label>Follow-Up Date</label><input id="rd-followup" type="date" class="input" /></div>
              </div>
              <div class="form-row-3">
                <div class="field"><label>Lat (optional)</label><input id="rd-lat" class="input" placeholder="13.0857" /></div>
                <div class="field"><label>Lng (optional)</label><input id="rd-lng" class="input" placeholder="77.4824" /></div>
                <div class="field"><label>Initial Status</label>
                  <select id="rd-wf" class="select">
                    <option value="DISCOVERED">DISCOVERED</option>
                    <option value="DATA_COLLECTED">DATA_COLLECTED</option>
                    <option value="NEEDS_MORE_INFO">NEEDS_MORE_INFO</option>
                  </select>
                </div>
              </div>
              <div class="field"><label>Amenities Advertised</label>
                <div style="display:flex;flex-wrap:wrap;gap:0.45rem;">
                  ${amenities.map((a) => `<label class="check-item text-xs"><input type="checkbox" data-rd-am="${esc(a.slug)}" /> ${esc(a.label)}</label>`).join("")}
                </div>
              </div>
              <div class="field"><label>Research Notes</label><textarea id="rd-notes" class="textarea" placeholder="What was observed, what needs owner confirmation, source date..."></textarea></div>
              <div id="rd-dup-warn" class="callout callout-danger" hidden></div>
              <div style="display:flex;gap:0.6rem;flex-wrap:wrap;">
                <button type="submit" class="btn btn-primary btn-sm">Save Discovery Candidate</button>
                <label class="check-item text-xs"><input type="checkbox" id="rd-allow-dup" /> Save as DUPLICATE_CANDIDATE if match detected</label>
              </div>
            </form>
          </section>
        ` : ""}

        <div class="ait-filter-bar">
          <input id="rs-q" class="input" style="max-width:240px;" placeholder="Search name, locality, notes..." value="${esc(q)}" />
          <select id="rs-status" class="select" style="width:auto;">
            <option value="">All Workflow Statuses</option>
            ${wfStatuses.map((s) => `<option value="${esc(s)}" ${statusFilter === s ? "selected" : ""}>${esc(s.replace(/_/g, " "))} (${ov.by_status?.[s] ?? 0})</option>`).join("")}
          </select>
          <strong class="text-sm" style="margin-left:auto;">${tasks.length} task${tasks.length === 1 ? "" : "s"}</strong>
        </div>

        <div class="detail-section" style="overflow-x:auto;">
          <table class="data-table">
            <thead>
              <tr><th>Property &amp; Source</th><th>AIT Dist.</th><th>Workflow Status</th><th>Contacts &amp; Last Outreach</th><th>Actions</th></tr>
            </thead>
            <tbody>
              ${tasks.length ? tasks.map((t) => `
                <tr>
                  <td>
                    <strong>#${t.pg_id} ${esc(t.name)}</strong>
                    <div class="text-xs muted">${esc(t.locality)} · ${esc(t.source_name || "—")}</div>
                    ${t.source_url ? `<a href="${esc(t.source_url)}" target="_blank" rel="noopener noreferrer" class="text-xs">Source ↗</a>` : ""}
                  </td>
                  <td class="text-xs tabular">${t.distance_from_ait_km != null ? `${t.distance_from_ait_km} km` : "—"}</td>
                  <td>
                    <span class="badge ${WF_BADGE[t.workflow_status] || "badge-neutral"}">${esc(t.workflow_status.replace(/_/g, " "))}</span>
                    <div style="margin-top:0.25rem;">${verificationBadge(t.verification_status)}</div>
                  </td>
                  <td class="text-xs">
                    <div>${(t.contacts || []).length} contact(s) · ${t.contact_attempt_count} attempt(s)</div>
                    ${t.last_contact ? `<div class="muted">Last: ${esc(t.last_contact.outcome)} (${esc(t.last_contact.contacted_role)})</div>` : `<div class="muted">No outreach logged yet</div>`}
                    ${t.follow_up_date ? `<div style="color:var(--warn);font-weight:600;">Follow up: ${esc(t.follow_up_date)}</div>` : ""}
                  </td>
                  <td>
                    <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
                      <button type="button" class="btn btn-soft btn-sm" data-open-dossier="${t.pg_id}">Open / Log Contact</button>
                      <select class="select" style="width:auto;font-size:0.78rem;padding:0.28rem 0.45rem;" data-wf-sel="${t.id}">
                        ${selectableStatuses.map((s) => `<option value="${esc(s)}" ${t.workflow_status === s ? "selected" : ""}>${esc(s.replace(/_/g, " "))}</option>`).join("")}
                      </select>
                    </div>
                  </td>
                </tr>
              `).join("") : `<tr><td colspan="5" class="muted">No research records match your filter.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    root.querySelector("#btn-toggle-discover").addEventListener("click", () => { showDiscover = !showDiscover; draw(); });
    root.querySelectorAll("[data-rs-pilot]").forEach((b) => b.addEventListener("click", () => { pilot = b.dataset.rsPilot; draw(); }));
    root.querySelector("#rs-status").addEventListener("change", (e) => { statusFilter = e.target.value; draw(); });
    root.querySelector("#rs-q").addEventListener("keydown", (e) => { if (e.key === "Enter") { q = e.target.value.trim(); draw(); } });
    root.querySelectorAll("[data-wf-sel]").forEach((sel) => sel.addEventListener("change", async () => {
      try {
        await api.patch(`/api/research/tasks/${sel.dataset.wfSel}`, { workflow_status: sel.value });
        showToast(`Status updated to ${sel.value}.`, "success");
        draw();
      } catch (err) { showToast(err.message, "error"); draw(); }
    }));
    root.querySelectorAll("[data-open-dossier]").forEach((b) => b.addEventListener("click", () => openDossierModal(Number(b.dataset.openDossier))));

    root.querySelector("#rs-discover-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const warnEl = root.querySelector("#rd-dup-warn");
      warnEl.hidden = true;
      const payload = {
        name: root.querySelector("#rd-name").value.trim(),
        locality: root.querySelector("#rd-loc").value,
        gender_category: root.querySelector("#rd-gender").value,
        address: root.querySelector("#rd-addr").value.trim(),
        official_website: root.querySelector("#rd-web").value.trim(),
        source_type: root.querySelector("#rd-src-type").value,
        source_name: root.querySelector("#rd-src-name").value.trim(),
        source_url: root.querySelector("#rd-src-url").value.trim(),
        contact_phone: root.querySelector("#rd-phone").value.trim(),
        advertised_rent_note: root.querySelector("#rd-rent-note").value.trim(),
        follow_up_date: root.querySelector("#rd-followup").value,
        lat: root.querySelector("#rd-lat").value.trim(),
        lng: root.querySelector("#rd-lng").value.trim(),
        workflow_status: root.querySelector("#rd-wf").value,
        research_notes: root.querySelector("#rd-notes").value.trim(),
        amenities: [...root.querySelectorAll("[data-rd-am]:checked")].map((x) => x.dataset.rdAm),
        allow_duplicate_flag: root.querySelector("#rd-allow-dup").checked,
      };
      try {
        const res = await api.post("/api/research/discover", payload);
        showToast(res.message, "success");
        showDiscover = false;
        draw();
      } catch (err) {
        warnEl.textContent = err.message;
        warnEl.hidden = false;
      }
    });
  }

  async function openDossierModal(pgId) {
    const d = await api.get(`/api/research/pgs/${pgId}`);
    const modal = document.getElementById("modal-root");
    modal.innerHTML = `
      <div class="modal-backdrop" data-close-modal>
        <div class="modal-box" style="max-width:740px;" role="dialog" aria-modal="true">
          <button type="button" class="modal-close" data-close-modal>&times;</button>
          <h2 style="margin:0 0 0.25rem;">${esc(d.pg.name)}</h2>
          <p class="text-xs muted" style="margin:0 0 0.85rem;">#${d.pg.id} · ${esc(d.pg.locality)}, Bengaluru · Task: <strong>${esc(d.task?.workflow_status || "—")}</strong></p>

          <div class="dossier-grid">
            <div>
              <h4 style="margin:0 0 0.4rem;">Sources (${d.sources.length})</h4>
              ${d.sources.map((s) => `<div class="text-xs" style="margin-bottom:0.35rem;"><strong>${esc(s.source_name)}</strong> (${esc(s.source_type)}) ${s.source_url ? `<a href="${esc(s.source_url)}" target="_blank" rel="noopener noreferrer">↗</a>` : ""}<div class="muted">${fmtDate(s.collected_at)} ${s.advertised_rent_note ? `· ${esc(s.advertised_rent_note)}` : ""}</div></div>`).join("") || `<div class="text-xs muted">No sources logged.</div>`}
              <h4 style="margin:0.8rem 0 0.4rem;">Contacts (${d.contacts.length})</h4>
              ${d.contacts.map((c) => `<div class="text-xs" style="margin-bottom:0.25rem;"><span class="badge badge-neutral">${esc(c.contact_type)}</span> <strong>${esc(c.value)}</strong> <span class="badge ${c.confirmation_status === "confirmed" ? "badge-success" : "badge-warning"}">${esc(c.confirmation_status)}</span></div>`).join("") || `<div class="text-xs muted">No contacts recorded.</div>`}
            </div>
            <div>
              <h4 style="margin:0 0 0.4rem;">Log Contact Attempt</h4>
              <form id="ct-log-form" style="display:flex;flex-direction:column;gap:0.45rem;">
                <div class="form-row">
                  <select id="cl-channel" class="select"><option value="phone">Phone</option><option value="whatsapp">WhatsApp</option><option value="email">Email</option><option value="in_person">In person</option><option value="website">Website form</option></select>
                  <select id="cl-role" class="select"><option value="owner">Owner</option><option value="manager">Manager</option><option value="warden">Warden</option><option value="representative">Representative</option><option value="unknown">Unknown</option></select>
                </div>
                <input id="cl-target" class="input" placeholder="Phone/email contacted" value="${esc(d.contacts?.[0]?.value || "")}" />
                <select id="cl-outcome" class="select"><option value="no_answer">No answer</option><option value="reached">Reached</option><option value="owner_responded">Owner responded</option><option value="callback_requested">Callback requested</option><option value="invalid_number">Invalid number</option></select>
                <textarea id="cl-summary" class="textarea" placeholder="Response summary / what was confirmed..."></textarea>
                <input id="cl-needs" class="input" placeholder="Still needs confirmation (e.g. deposit, meals)" />
                <div class="field"><label class="text-xs">Follow-up reminder date</label><input id="cl-follow" type="date" class="input" /></div>
                <button type="submit" class="btn btn-primary btn-sm">Log Attempt</button>
              </form>
            </div>
          </div>

          <h4 style="margin:1rem 0 0.4rem;">Contact History (${d.contact_history.length})</h4>
          <div style="max-height:180px;overflow-y:auto;">
            ${d.contact_history.length ? d.contact_history.map((h) => `
              <div style="border-top:1px solid var(--border);padding:0.45rem 0;" class="text-xs">
                <strong>${esc(h.outcome.replace(/_/g, " "))}</strong> via ${esc(h.channel)} (${esc(h.contacted_role)}) — ${fmtDate(h.contacted_at)}
                ${h.response_summary ? `<div>${esc(h.response_summary)}</div>` : ""}
                ${h.needs_confirmation ? `<div class="muted">Needs confirmation: ${esc(h.needs_confirmation)}</div>` : ""}
              </div>
            `).join("") : `<div class="text-xs muted">No attempts recorded yet.</div>`}
          </div>
        </div>
      </div>
    `;
    modal.querySelectorAll("[data-close-modal]").forEach((el) => el.addEventListener("click", (e) => { if (e.target === el || el.classList.contains("modal-close")) closeModal(); }));
    modal.querySelector("#ct-log-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api.post(`/api/research/pgs/${pgId}/contacts`, {
          channel: modal.querySelector("#cl-channel").value,
          contacted_role: modal.querySelector("#cl-role").value,
          contact_target: modal.querySelector("#cl-target").value.trim(),
          outcome: modal.querySelector("#cl-outcome").value,
          response_summary: modal.querySelector("#cl-summary").value.trim(),
          needs_confirmation: modal.querySelector("#cl-needs").value.trim(),
          follow_up_date: modal.querySelector("#cl-follow").value,
        });
        showToast("Contact attempt recorded.", "success");
        openDossierModal(pgId);
        draw();
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  await draw();
}
