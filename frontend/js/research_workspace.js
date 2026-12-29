// Namma Stay — Module 2 (Research Team Workspace) & Module 3 (AIT Pilot Research Queue)
import { api, esc, fmtDate } from "./api.js";
import { closeModal, foodSummary, genderLabel, ownerConfirmationLabel, pricingBreakdownCard, renderEmptyState, sharingLabel, showToast, verificationBadge } from "./components.js";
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

const OUTREACH_LABELS = {
  not_contacted: "Not contacted",
  contact_attempted: "Contact attempted",
  response_received: "Response received",
  information_received: "Information received",
  unable_to_verify: "Unable to verify",
};

const OUTREACH_BADGE = {
  not_contacted: "badge-neutral",
  contact_attempted: "badge-warning",
  response_received: "badge-info",
  information_received: "badge-success",
  unable_to_verify: "badge-danger",
};

const EVIDENCE_LABELS = {
  missing: "Missing",
  directory_claim: "3rd-party claim",
  official_website: "Official website",
  owner_confirmed: "Owner confirmed",
};

const EVIDENCE_BADGE = {
  missing: "badge-neutral",
  directory_claim: "badge-warning",
  official_website: "badge-info",
  owner_confirmed: "badge-success",
};

const SOURCE_TYPE_LABELS = {
  owner_direct: "Owner direct",
  official_website: "Official website",
  official_document: "Official document",
  directory: "Directory",
  other: "Other",
};

const RESPONDER_ROLE_LABELS = {
  owner: "Owner",
  manager: "Manager",
  warden: "Warden",
  representative: "Representative",
};

export async function renderResearchWorkspace(root, ctx) {
  if (!ctx.user || !["research", "admin"].includes(ctx.user.role)) {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Research Team Access Required", "Only authorized Research Team members and Administrators can access the Research Workspace. Contact an admin to request the 'research' role.", `<button class="btn btn-primary" data-nav="/login">Go to Login</button>`)}</div>`;
    return;
  }

  let activeTab = "queue"; // "queue" | "outreach" | "actions"
  let actionFilter = "";
  let outreachFilter = "";
  let pilot = "ait"; // "ait" | "all"
  let statusFilter = "";
  let q = "";
  let showDiscover = false;

  async function drawOutreach() {
    const qs = new URLSearchParams();
    if (outreachFilter) qs.set("status", outreachFilter);
    const data = await api.get(`/api/research/outreach-tracker${qs.toString() ? `?${qs.toString()}` : ""}`);
    const items = data.items || [];
    const fieldDefs = data.field_defs || [];
    const sum = data.summary || { tracked_count: 0, reference_count: 0, by_outreach_status: {}, field_totals: {}, possible_fields_total: 0 };
    const ft = sum.field_totals || {};

    root.innerHTML = `
      <div class="container" style="padding:2rem 0 4rem;">
        <div class="dash-header">
          <div>
            <span class="badge badge-info">${icon("shield")} Local Outreach Tracker</span>
            <h1 style="margin:0.35rem 0 0;font-size:1.85rem;">AIT Girls PG Owner Outreach Tracker</h1>
            <p class="text-sm muted" style="margin:0.2rem 0 0;">Tracks owner-confirmation progress for <strong>#402–#416</strong> (with <strong>#401</strong> shown as a read-only reference). Manual tracking only — no calls or messages are sent, and no listing status is changed automatically.</p>
          </div>
          <div style="display:flex;gap:0.45rem;flex-wrap:wrap;" role="tablist" aria-label="Research Workspace views">
            <button type="button" role="tab" aria-selected="false" class="btn btn-secondary btn-sm" data-rs-tab="queue">Discovery Queue</button>
            <button type="button" role="tab" aria-selected="true" class="btn btn-primary btn-sm" data-rs-tab="outreach">AIT Girls Outreach Tracker</button>
            <button type="button" role="tab" aria-selected="false" class="btn btn-secondary btn-sm" data-rs-tab="actions">Listing Action Queue</button>
          </div>
        </div>

        <div class="stat-grid">
          <div class="stat-card"><div class="stat-num">${sum.tracked_count}</div><div class="stat-label">Tracked Girls PGs (#402–#416)</div></div>
          <div class="stat-card"><div class="stat-num">${sum.reference_count}</div><div class="stat-label">Reference Record (#401)</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--ok);">${ft.owner_confirmed || 0} / ${sum.possible_fields_total || 0}</div><div class="stat-label">Owner-Confirmed Fields</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--warn);">${ft.directory_claim || 0}</div><div class="stat-label">3rd-Party Claims (Unconfirmed)</div></div>
        </div>

        <div class="callout callout-info" style="margin-bottom:1rem;display:flex;flex-wrap:wrap;gap:0.55rem;align-items:center;">
          <strong class="text-xs">Evidence Legend:</strong>
          <span class="badge badge-success">Owner confirmed</span>
          <span class="badge badge-info">Official website (not owner-confirmed)</span>
          <span class="badge badge-warning">3rd-party claim (unconfirmed)</span>
          <span class="badge badge-neutral">Missing</span>
          <span class="text-xs muted" style="margin-left:auto;">All contact details remain protected &amp; hidden from public users.</span>
        </div>

        <div class="ait-filter-bar">
          <label class="text-xs muted" for="ot-status-filter">Outreach Status:</label>
          <select id="ot-status-filter" class="select" style="width:auto;">
            <option value="">All Statuses</option>
            ${(data.outreach_statuses || []).map((s) => `<option value="${esc(s)}" ${outreachFilter === s ? "selected" : ""}>${esc(OUTREACH_LABELS[s] || s)} (${sum.by_outreach_status?.[s] ?? 0})</option>`).join("")}
          </select>
          <strong class="text-sm" style="margin-left:auto;">${items.length} record${items.length === 1 ? "" : "s"}</strong>
        </div>

        <div class="detail-section" style="overflow-x:auto;">
          <table class="data-table">
            <thead>
              <tr>
                <th>PG &amp; Locality</th>
                <th>Evidence Status</th>
                <th>Outreach Status</th>
                <th>Owner-Confirmation Checklist (9 Fields)</th>
                <th>Completion</th>
                <th>Confirmation Info</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              ${items.map((it) => {
                const cl = it.checklist || {};
                const cnt = it.counts || {};
                const pct = it.completion_pct || 0;
                const chips = fieldDefs.map((fd) => {
                  const ent = cl[fd.key] || { status: "missing", note: "", confirmed_at: null, source: null };
                  const srcMeta = ent.source ? `${SOURCE_TYPE_LABELS[ent.source.type] || ent.source.type}: ${ent.source.reference}` : "";
                  const dtMeta = ent.confirmed_at ? `Confirmed: ${ent.confirmed_at}` : "";
                  const tip = [
                    `${fd.label}: ${EVIDENCE_LABELS[ent.status] || ent.status}`,
                    ent.note || "",
                    dtMeta,
                    srcMeta,
                  ].filter(Boolean).join(" — ");
                  return `<span class="badge ${EVIDENCE_BADGE[ent.status] || "badge-neutral"}" style="font-size:0.68rem;padding:0.12rem 0.4rem;" title="${esc(tip)}">${esc(fd.label)}: ${esc(EVIDENCE_LABELS[ent.status] || ent.status)}${ent.confirmed_at ? ` (${esc(ent.confirmed_at)})` : ""}</span>`;
                }).join("");
                const fieldEvidenceLines = fieldDefs.map((fd) => {
                  const ent = cl[fd.key] || {};
                  if (!ent.confirmed_at && !ent.source) return "";
                  const srcTxt = ent.source ? `${SOURCE_TYPE_LABELS[ent.source.type] || ent.source.type}: ${ent.source.reference}` : "";
                  return `<div class="text-xs muted" style="line-height:1.35;"><strong>${esc(fd.label)}:</strong> ${ent.confirmed_at ? `${esc(ent.confirmed_at)} · ` : ""}${esc(srcTxt)}</div>`;
                }).filter(Boolean).join("");
                return `
                  <tr${it.is_reference ? ` style="background:rgba(15,118,110,0.04);"` : ""}>
                    <td>
                      <div style="display:flex;align-items:center;gap:0.35rem;flex-wrap:wrap;">
                        <strong>#${it.pg_id} ${esc(it.name)}</strong>
                        ${it.is_reference ? `<span class="badge badge-info">Reference (read-only)</span>` : ""}
                      </div>
                      <div class="text-xs muted">${esc(it.locality)}${it.postal_code ? ` · ${esc(it.postal_code)}` : ""}${it.distance_from_ait_km != null ? ` · ~${it.distance_from_ait_km} km` : ""}</div>
                      <div class="text-xs" style="margin-top:0.2rem;">
                        ${it.geo_validated ? `<span class="badge badge-success" style="font-size:0.66rem;">Verified pin</span>` : `<span class="badge badge-warning" style="font-size:0.66rem;">Approx. pin (not verified)</span>`}
                        <span class="text-xs muted" style="margin-left:0.3rem;">${it.protected_contact_count} protected contact(s), hidden</span>
                      </div>
                    </td>
                    <td class="text-xs">
                      <div>${verificationBadge(it.verification_status)}</div>
                      <div class="muted" style="margin-top:0.2rem;">Approval: <strong>${esc(it.approval_status)}</strong></div>
                      <div class="muted">Owner: <strong>${esc(ownerConfirmationLabel(it.owner_confirmation_status))}</strong></div>
                    </td>
                    <td>
                      <span class="badge ${OUTREACH_BADGE[it.outreach_status] || "badge-neutral"}">${esc(OUTREACH_LABELS[it.outreach_status] || it.outreach_status)}</span>
                    </td>
                    <td style="max-width:360px;">
                      <div style="display:flex;flex-wrap:wrap;gap:0.25rem;">${chips}</div>
                      ${fieldEvidenceLines ? `<div style="margin-top:0.35rem;border-top:1px dashed var(--border);padding-top:0.3rem;display:flex;flex-direction:column;gap:0.15rem;">${fieldEvidenceLines}</div>` : ""}
                    </td>
                    <td style="min-width:130px;">
                      <div class="text-xs" style="font-weight:700;">${it.owner_confirmed_count} / ${it.total_fields} owner-confirmed</div>
                      <div role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="Owner confirmation completion for ${esc(it.name)}" style="height:6px;background:var(--border);border-radius:999px;overflow:hidden;margin:0.28rem 0;">
                        <div style="height:100%;width:${pct}%;background:var(--ok);"></div>
                      </div>
                      <div class="text-xs muted">${cnt.official_website || 0} official · ${cnt.directory_claim || 0} 3rd-party · ${cnt.missing || 0} missing</div>
                    </td>
                    <td class="text-xs" style="max-width:220px;">
                      ${it.confirmed_at ? `<div><strong>Confirmed:</strong> ${esc(it.confirmed_at)}</div>` : `<div class="muted">Not confirmed yet</div>`}
                      ${(it.responder_name || it.responder_role) ? `
                        <div style="margin-top:0.2rem;">
                          <strong>Responder:</strong> ${esc(it.responder_name || "Unnamed")}${it.responder_role ? ` (${esc(RESPONDER_ROLE_LABELS[it.responder_role] || it.responder_role)})` : ""}
                          <div class="muted" style="font-size:0.68rem;">Role reported by responder — not independently verified.</div>
                        </div>
                      ` : ""}
                      ${it.source_evidence ? `<div class="muted" style="word-break:break-word;"><strong>Source:</strong> ${esc(it.source_evidence)}</div>` : ""}
                      ${it.confirmation_notes ? `<div style="margin-top:0.2rem;">${esc(it.confirmation_notes)}</div>` : ""}
                    </td>
                    <td>
                      <div style="display:flex;flex-direction:column;gap:0.35rem;">
                        <button type="button" class="btn btn-primary btn-sm" data-nav="/research/preview/${it.pg_id}">Preview</button>
                        ${it.is_reference
                          ? `<span class="text-xs muted" style="text-align:center;">Status locked</span>`
                          : `<button type="button" class="btn btn-soft btn-sm" data-ot-edit="${it.pg_id}">Update</button>`}
                      </div>
                    </td>
                  </tr>
                `;
              }).join("") || `<tr><td colspan="7" class="muted">No outreach records match your filter.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    root.querySelectorAll("[data-rs-tab]").forEach((b) => b.addEventListener("click", () => { activeTab = b.dataset.rsTab; draw(); }));
    root.querySelector("#ot-status-filter")?.addEventListener("change", (e) => { outreachFilter = e.target.value; draw(); });
    root.querySelectorAll("[data-ot-edit]").forEach((b) => {
      b.addEventListener("click", () => {
        const pgId = Number(b.dataset.otEdit);
        const item = items.find((x) => x.pg_id === pgId);
        if (item) openOutreachModal(item, fieldDefs, data.outreach_statuses || [], data.evidence_statuses || [], data.source_types || [], data.responder_roles || []);
      });
    });
  }

  function openOutreachModal(item, fieldDefs, outreachStatuses, evidenceStatuses, sourceTypes, responderRoles) {
    const modal = document.getElementById("modal-root");
    const cl = item.checklist || {};
    modal.innerHTML = `
      <div class="modal-backdrop" data-close-modal>
        <div class="modal-box" style="max-width:860px;" role="dialog" aria-modal="true" aria-labelledby="ot-modal-title">
          <button type="button" class="modal-close" data-close-modal aria-label="Close modal">&times;</button>
          <h2 id="ot-modal-title" style="margin:0 0 0.25rem;">#${item.pg_id} ${esc(item.name)}</h2>
          <p class="text-xs muted" style="margin:0 0 0.85rem;">${esc(item.locality)} · Updating this tracker records outreach progress only — it does <strong>not</strong> approve, publish, or physically verify the PG, and sends no messages.</p>

          <form id="ot-edit-form" style="display:flex;flex-direction:column;gap:0.75rem;">
            <div class="form-row">
              <div class="field">
                <label for="ot-m-status">Outreach Status</label>
                <select id="ot-m-status" class="select">
                  ${outreachStatuses.map((s) => `<option value="${esc(s)}" ${item.outreach_status === s ? "selected" : ""}>${esc(OUTREACH_LABELS[s] || s)}</option>`).join("")}
                </select>
              </div>
              <div class="field">
                <label for="ot-m-date">Overall Date (YYYY-MM-DD, optional)</label>
                <input id="ot-m-date" type="date" class="input" value="${esc((item.confirmed_at || "").slice(0, 10))}" />
              </div>
            </div>

            <div class="form-row">
              <div class="field">
                <label for="ot-m-resp-name">Responder Name (optional — no phone/email)</label>
                <input id="ot-m-resp-name" class="input" maxlength="120" value="${esc(item.responder_name || "")}" placeholder="Name reported by responder" />
              </div>
              <div class="field">
                <label for="ot-m-resp-role">Responder Role (optional)</label>
                <select id="ot-m-resp-role" class="select">
                  <option value="">— Not specified —</option>
                  ${responderRoles.map((r) => `<option value="${esc(r)}" ${item.responder_role === r ? "selected" : ""}>${esc(RESPONDER_ROLE_LABELS[r] || r)}</option>`).join("")}
                </select>
                <div class="text-xs muted" style="margin-top:0.2rem;">Role reported by responder — not independently verified.</div>
              </div>
            </div>

            <div class="field">
              <label for="ot-m-evidence">Overall Source Evidence (optional — never paste private phone numbers or emails)</label>
              <input id="ot-m-evidence" class="input" value="${esc(item.source_evidence || "")}" placeholder="e.g. Official website URL / summary reference" />
            </div>

            <div class="field">
              <label>Owner-Confirmation Checklist (each field requires its own date &amp; source to be marked Owner confirmed)</label>
              <div style="display:flex;flex-direction:column;gap:0.55rem;border:1px solid var(--border);border-radius:10px;padding:0.65rem;">
                ${fieldDefs.map((fd) => {
                  const ent = cl[fd.key] || { status: "missing", note: "", confirmed_at: null, source: null };
                  const src = ent.source || {};
                  return `
                    <div class="ot-checklist-card">
                      <div class="ot-checklist-row">
                        <strong class="text-xs">${esc(fd.label)}</strong>
                        <select class="select" style="font-size:0.78rem;padding:0.28rem 0.45rem;" aria-label="${esc(fd.label)} evidence status" data-ot-field-st="${esc(fd.key)}">
                          ${evidenceStatuses.map((es) => `<option value="${esc(es)}" ${ent.status === es ? "selected" : ""}>${esc(EVIDENCE_LABELS[es] || es)}</option>`).join("")}
                        </select>
                        <input class="input" style="font-size:0.78rem;padding:0.28rem 0.45rem;" aria-label="${esc(fd.label)} note" data-ot-field-note="${esc(fd.key)}" maxlength="300" value="${esc(ent.note || "")}" placeholder="Field note" />
                      </div>
                      <div class="ot-checklist-meta">
                        <input type="date" class="input" style="font-size:0.76rem;padding:0.25rem 0.4rem;" aria-label="${esc(fd.label)} confirmation date" data-ot-field-date="${esc(fd.key)}" value="${esc(ent.confirmed_at || "")}" />
                        <select class="select" style="font-size:0.76rem;padding:0.25rem 0.4rem;" aria-label="${esc(fd.label)} source type" data-ot-field-src-type="${esc(fd.key)}">
                          <option value="">Source type…</option>
                          ${sourceTypes.map((st) => `<option value="${esc(st)}" ${src.type === st ? "selected" : ""}>${esc(SOURCE_TYPE_LABELS[st] || st)}</option>`).join("")}
                        </select>
                        <input class="input" style="font-size:0.76rem;padding:0.25rem 0.4rem;" aria-label="${esc(fd.label)} source reference" data-ot-field-src-ref="${esc(fd.key)}" maxlength="300" value="${esc(src.reference || "")}" placeholder="Source URL or concise description" />
                      </div>
                      ${ent.status === "owner_confirmed" ? `
                        <div class="callout callout-warn text-xs" style="margin-top:0.25rem;padding:0.5rem 0.65rem;flex-direction:column;gap:0.3rem;" data-ot-retain-box="${esc(fd.key)}" hidden>
                          <strong>Note changed on an already owner-confirmed field — choose how to handle existing evidence:</strong>
                          <label class="check-item"><input type="radio" name="ot-ack-${esc(fd.key)}" value="wording_only" /> Wording changed, underlying confirmed fact did not — retain existing date &amp; source (acknowledged in audit diff).</label>
                          <label class="check-item"><input type="radio" name="ot-ack-${esc(fd.key)}" value="fact_changed" /> Underlying fact changed or was re-confirmed — update the confirmation date and source above.</label>
                        </div>
                      ` : ""}
                    </div>
                  `;
                }).join("")}
              </div>
            </div>

            <div class="field">
              <label for="ot-m-notes">Confirmation Notes</label>
              <textarea id="ot-m-notes" class="textarea" maxlength="2000" placeholder="Summary of owner response, discrepancies vs 3rd-party listings, follow-up items...">${esc(item.confirmation_notes || "")}</textarea>
            </div>

            <div id="ot-m-err" class="callout callout-danger" role="alert" hidden></div>

            <div style="display:flex;justify-content:flex-end;gap:0.5rem;">
              <button type="button" class="btn btn-secondary btn-sm" data-close-modal>Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm">Save Tracker Update</button>
            </div>
          </form>
        </div>
      </div>
    `;
    const onKeyDown = (e) => {
      if (e.key === "Escape") {
        cleanupAndClose();
      }
    };
    const cleanupAndClose = () => {
      document.removeEventListener("keydown", onKeyDown);
      closeModal();
    };
    document.addEventListener("keydown", onKeyDown);
    modal.querySelectorAll("[data-close-modal]").forEach((el) => el.addEventListener("click", (e) => { if (e.target === el || el.classList.contains("modal-close") || el.tagName === "BUTTON") cleanupAndClose(); }));
    const syncRetainBoxes = () => {
      for (const fd of fieldDefs) {
        const prev = cl[fd.key] || { status: "missing", note: "", confirmed_at: null, source: null };
        if (prev.status !== "owner_confirmed") continue;
        const box = modal.querySelector(`[data-ot-retain-box="${fd.key}"]`);
        if (!box) continue;
        const st = modal.querySelector(`[data-ot-field-st="${fd.key}"]`).value;
        const note = modal.querySelector(`[data-ot-field-note="${fd.key}"]`).value.trim();
        const confirmedAt = modal.querySelector(`[data-ot-field-date="${fd.key}"]`).value || null;
        const srcType = modal.querySelector(`[data-ot-field-src-type="${fd.key}"]`).value.trim();
        const srcRef = modal.querySelector(`[data-ot-field-src-ref="${fd.key}"]`).value.trim();
        const prevType = prev.source?.type || "";
        const prevRef = prev.source?.reference || "";
        const noteChanged = note !== String(prev.note || "").trim();
        const evidenceSame = confirmedAt === (prev.confirmed_at || null) && srcType === prevType && srcRef === prevRef;
        box.hidden = !(st === "owner_confirmed" && noteChanged && evidenceSame);
      }
    };
    modal.querySelectorAll("[data-ot-field-st], [data-ot-field-note], [data-ot-field-date], [data-ot-field-src-type], [data-ot-field-src-ref]").forEach((el) => {
      el.addEventListener("input", syncRetainBoxes);
      el.addEventListener("change", syncRetainBoxes);
    });
    modal.querySelector("#ot-edit-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = modal.querySelector("#ot-m-err");
      errBox.hidden = true;
      const checklist = {};
      for (const fd of fieldDefs) {
        const prev = cl[fd.key] || { status: "missing", note: "", confirmed_at: null, source: null };
        const st = modal.querySelector(`[data-ot-field-st="${fd.key}"]`).value;
        const note = modal.querySelector(`[data-ot-field-note="${fd.key}"]`).value.trim();
        const confirmedAt = modal.querySelector(`[data-ot-field-date="${fd.key}"]`).value || null;
        const srcType = modal.querySelector(`[data-ot-field-src-type="${fd.key}"]`).value.trim();
        const srcRef = modal.querySelector(`[data-ot-field-src-ref="${fd.key}"]`).value.trim();
        const source = (srcType || srcRef) ? { type: srcType, reference: srcRef } : null;
        if (st === "owner_confirmed" && (!confirmedAt || !srcType || !srcRef)) {
          errBox.textContent = `'${fd.label}' cannot be marked Owner confirmed without its own confirmation date and source evidence (type and reference).`;
          errBox.hidden = false;
          return;
        }
        const entry = { status: st, note, confirmed_at: confirmedAt, source };
        const prevType = prev.source?.type || "";
        const prevRef = prev.source?.reference || "";
        const noteChanged = note !== String(prev.note || "").trim();
        const evidenceSame = confirmedAt === (prev.confirmed_at || null) && srcType === prevType && srcRef === prevRef;
        if (prev.status === "owner_confirmed" && st === "owner_confirmed" && noteChanged && evidenceSame) {
          syncRetainBoxes();
          const chosen = modal.querySelector(`input[name="ot-ack-${fd.key}"]:checked`)?.value;
          if (chosen === "wording_only") {
            entry.retain_evidence_ack = true;
          } else if (chosen === "fact_changed") {
            errBox.textContent = `'${fd.label}' requires an updated confirmation date or source before saving the changed fact.`;
            errBox.hidden = false;
            return;
          } else {
            errBox.textContent = `'${fd.label}' note changed while keeping the same evidence. Choose whether only wording changed or enter updated confirmation date and source.`;
            errBox.hidden = false;
            return;
          }
        }
        checklist[fd.key] = entry;
      }
      try {
        const res = await api.patch(`/api/research/outreach-tracker/${item.pg_id}`, {
          outreach_status: modal.querySelector("#ot-m-status").value,
          confirmed_at: modal.querySelector("#ot-m-date").value || null,
          responder_name: modal.querySelector("#ot-m-resp-name").value.trim() || null,
          responder_role: modal.querySelector("#ot-m-resp-role").value || null,
          source_evidence: modal.querySelector("#ot-m-evidence").value.trim() || null,
          confirmation_notes: modal.querySelector("#ot-m-notes").value.trim(),
          checklist,
        });
        showToast(res.no_op ? `No changes detected for #${item.pg_id}.` : `Outreach tracker saved for #${item.pg_id}.`, res.no_op ? "info" : "success");
        cleanupAndClose();
        draw();
      } catch (err) {
        errBox.textContent = err.message;
        errBox.hidden = false;
        showToast(err.message, "error");
      }
    });
  }

  const ACTION_REC_BADGE = {
    candidate_for_removal_review: "badge-danger",
    retain_with_warning: "badge-warning",
    needs_human_confirmation: "badge-info",
    retain: "badge-success",
  };

  async function drawActionQueue() {
    const qs = new URLSearchParams();
    if (actionFilter) qs.set("recommendation", actionFilter);
    let data;
    try {
      data = await api.get(`/api/research/action-queue${qs.toString() ? `?${qs.toString()}` : ""}`);
    } catch (err) {
      root.innerHTML = `<div class="container" style="padding:2rem 0;"><div class="callout callout-danger" role="alert">${icon("alert")} <span>${esc(err.message)}</span></div></div>`;
      return;
    }
    const items = data.items || [];
    const recs = data.recommendations || [];
    const sum = data.summary || { total: 0, by_recommendation: {} };
    const br = sum.by_recommendation || {};

    root.innerHTML = `
      <div class="container" style="padding:2rem 0 4rem;">
        <div class="dash-header">
          <div>
            <span class="badge badge-info">${icon("shield")} Read-Only Governance Queue</span>
            <h1 style="margin:0.35rem 0 0;font-size:1.85rem;">Listing Action Queue</h1>
            <p class="text-sm muted" style="margin:0.2rem 0 0;">Audit-backed research recommendations for priority approved AIT listings. <strong>Research recommendations are NOT live status changes.</strong></p>
          </div>
          <div style="display:flex;gap:0.45rem;flex-wrap:wrap;" role="tablist" aria-label="Research Workspace views">
            <button type="button" role="tab" aria-selected="false" class="btn btn-secondary btn-sm" data-rs-tab="queue">Discovery Queue</button>
            <button type="button" role="tab" aria-selected="false" class="btn btn-secondary btn-sm" data-rs-tab="outreach">AIT Girls Outreach Tracker</button>
            <button type="button" role="tab" aria-selected="true" class="btn btn-primary btn-sm" data-rs-tab="actions">Listing Action Queue</button>
          </div>
        </div>

        <div class="callout callout-info" style="margin-bottom:1.1rem;">
          ${icon("alert")}
          <span class="text-sm">${esc(data.governance_notice || "Recommendations are internal research flags only. This queue cannot approve, reject, remove, publish, verify, or modify any property record.")}</span>
        </div>

        <div class="stat-grid">
          <div class="stat-card"><div class="stat-num">${sum.total || 0}</div><div class="stat-label">Total Queue Items</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--danger);">${br.candidate_for_removal_review || 0}</div><div class="stat-label">Removal Review Candidates</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--warn);">${br.retain_with_warning || 0}</div><div class="stat-label">Retain With Warning</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--brand);">${br.needs_human_confirmation || 0}</div><div class="stat-label">Needs Human Confirmation</div></div>
        </div>

        <div style="display:flex;gap:0.45rem;flex-wrap:wrap;margin:1rem 0;" aria-label="Filter by recommendation">
          <button type="button" class="chip ${actionFilter === "" ? "active" : ""}" data-aq-filter="">All (${sum.total || 0})</button>
          ${recs.map((r) => `<button type="button" class="chip ${actionFilter === r.key ? "active" : ""}" data-aq-filter="${esc(r.key)}">${esc(r.label)}</button>`).join("")}
        </div>

        <div style="display:flex;flex-direction:column;gap:0.9rem;">
          ${items.length ? items.map((it) => `
            <article class="detail-section" style="margin:0;">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;flex-wrap:wrap;margin-bottom:0.55rem;">
                <div>
                  <div style="display:flex;align-items:center;gap:0.45rem;flex-wrap:wrap;">
                    <span class="badge badge-neutral">P${it.priority_rank}</span>
                    <strong style="font-size:1.05rem;">#${it.pg_id} ${esc(it.name)}</strong>
                    <span class="badge ${ACTION_REC_BADGE[it.recommendation] || "badge-neutral"}" title="Research recommendation only — does not change live PG status">Rec: ${esc(it.recommendation_label)}</span>
                  </div>
                  <div class="text-xs muted" style="margin-top:0.2rem;">${esc(it.locality)} · ${it.distance_from_ait_km != null ? `${it.distance_from_ait_km} km from AIT` : "Dist. N/A"} · ${it.protected_contact_count} protected contact(s), hidden</div>
                </div>
                <div style="display:flex;gap:0.35rem;flex-wrap:wrap;align-items:center;">
                  <button type="button" class="btn btn-secondary btn-sm" data-nav="/research/preview/${it.pg_id}">Preview</button>
                  <button type="button" class="btn btn-primary btn-sm" data-aq-edit="${it.pg_id}">Edit Notes</button>
                </div>
              </div>

              <div style="display:flex;gap:0.35rem;flex-wrap:wrap;align-items:center;margin-bottom:0.6rem;" class="text-xs">
                <span class="muted" style="font-weight:600;">Actual live DB status:</span>
                <span class="badge badge-neutral">Approval: ${esc(it.actual_approval_status)}</span>
                <span class="badge badge-neutral">Verification: ${esc(it.actual_verification_status)}</span>
                <span class="badge badge-neutral">Owner: ${esc(it.actual_owner_confirmation_status)}</span>
              </div>

              <div class="text-sm" style="margin-bottom:0.4rem;"><strong>Evidence summary:</strong> ${esc(it.evidence_summary)}</div>
              <div class="text-sm" style="margin-bottom:0.4rem;"><strong>Unresolved questions:</strong> ${esc(it.unresolved_questions)}</div>
              <div class="text-xs muted" style="margin-bottom:0.45rem;"><strong>Source report:</strong> <code>${esc(it.source_report)}</code></div>

              <div style="background:var(--surface-alt);border:1px solid var(--border);border-radius:10px;padding:0.65rem 0.8rem;" class="text-xs">
                <div><strong>Internal review notes:</strong> ${it.internal_review_notes ? esc(it.internal_review_notes) : `<span class="muted">None recorded yet.</span>`}</div>
                <div style="margin-top:0.25rem;"><strong>Evidence references:</strong> ${it.evidence_references ? esc(it.evidence_references) : `<span class="muted">None recorded yet.</span>`}</div>
                ${it.updated_by_name ? `<div class="muted" style="margin-top:0.25rem;">Last note update by ${esc(it.updated_by_name)} · ${fmtDate(it.updated_at)}</div>` : ""}
              </div>
            </article>
          `).join("") : renderEmptyState("No action queue items match this filter", "Try selecting All to view all priority items.")}
        </div>
      </div>
    `;

    root.querySelectorAll("[data-rs-tab]").forEach((b) => b.addEventListener("click", () => { activeTab = b.dataset.rsTab; draw(); }));
    root.querySelectorAll("[data-aq-filter]").forEach((b) => b.addEventListener("click", () => { actionFilter = b.dataset.aqFilter; drawActionQueue(); }));
    root.querySelectorAll("[data-aq-edit]").forEach((b) => b.addEventListener("click", () => {
      const found = items.find((x) => Number(x.pg_id) === Number(b.dataset.aqEdit));
      if (found) openActionNoteModal(found);
    }));
  }

  function openActionNoteModal(item) {
    const modal = document.getElementById("modal-root");
    const onKey = (e) => { if (e.key === "Escape") { document.removeEventListener("keydown", onKey); closeModal(); } };
    document.addEventListener("keydown", onKey);
    modal.innerHTML = `
      <div class="modal-backdrop" data-close-modal>
        <div class="modal-box" style="max-width:580px;" role="dialog" aria-modal="true" aria-labelledby="aq-modal-title">
          <button type="button" class="modal-close" data-close-modal aria-label="Close">&times;</button>
          <h2 id="aq-modal-title" style="margin:0 0 0.25rem;">Internal Review Notes — #${item.pg_id}</h2>
          <p class="text-xs muted" style="margin:0 0 0.85rem;">${esc(item.name)} · Does <strong>not</strong> change recommendation, approval, verification, pricing, or contact data. Avoid personal phone numbers or emails.</p>
          <form id="aq-note-form" style="display:flex;flex-direction:column;gap:0.75rem;">
            <div class="field">
              <label for="aq-notes">Internal Review Notes</label>
              <textarea id="aq-notes" class="textarea" rows="4" maxlength="1500" placeholder="Add factual internal review observations (no phone/email PII)...">${esc(item.internal_review_notes || "")}</textarea>
            </div>
            <div class="field">
              <label for="aq-refs">Evidence References (URLs or report filenames)</label>
              <textarea id="aq-refs" class="textarea" rows="2" maxlength="1000" placeholder="e.g. https://mlvpg.com · reports/ait_priority_listing_reliability_audit.md">${esc(item.evidence_references || "")}</textarea>
            </div>
            <div style="display:flex;gap:0.5rem;justify-content:flex-end;flex-wrap:wrap;">
              <button type="button" class="btn btn-secondary btn-sm" data-close-modal>Cancel</button>
              <button type="submit" class="btn btn-primary btn-sm">Save Notes</button>
            </div>
          </form>
        </div>
      </div>
    `;
    modal.querySelectorAll("[data-close-modal]").forEach((el) => el.addEventListener("click", (e) => {
      if (e.target === el || el.classList.contains("modal-close") || el.tagName === "BUTTON") {
        document.removeEventListener("keydown", onKey);
        closeModal();
      }
    }));
    modal.querySelector("#aq-note-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api.patch(`/api/research/action-queue/${item.pg_id}`, {
          internal_review_notes: modal.querySelector("#aq-notes").value.trim(),
          evidence_references: modal.querySelector("#aq-refs").value.trim(),
        });
        showToast(res.message || "Saved.", "success");
        document.removeEventListener("keydown", onKey);
        closeModal();
        drawActionQueue();
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  async function draw() {
    if (activeTab === "outreach") {
      return drawOutreach();
    }
    if (activeTab === "actions") {
      return drawActionQueue();
    }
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
          <div style="display:flex;gap:0.5rem;flex-wrap:wrap;" role="tablist" aria-label="Research Workspace views">
            <button type="button" role="tab" aria-selected="true" class="btn btn-primary btn-sm" data-rs-tab="queue">Discovery Queue</button>
            <button type="button" role="tab" aria-selected="false" class="btn btn-secondary btn-sm" data-rs-tab="outreach">AIT Girls Outreach Tracker</button>
            <button type="button" role="tab" aria-selected="false" class="btn btn-secondary btn-sm" data-rs-tab="actions">Listing Action Queue</button>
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
                    <div>${t.contact_count ?? 0} contact(s) · ${t.contact_attempt_count} attempt(s)</div>
                    ${t.last_contact ? `<div class="muted">Last: ${esc(t.last_contact.outcome)} (${esc(t.last_contact.contacted_role)})</div>` : `<div class="muted">No outreach logged yet</div>`}
                    ${t.follow_up_date ? `<div style="color:var(--warn);font-weight:600;">Follow up: ${esc(t.follow_up_date)}</div>` : ""}
                  </td>
                  <td>
                    <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
                      <button type="button" class="btn btn-primary btn-sm" data-nav="/research/preview/${t.pg_id}">Preview</button>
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

    root.querySelectorAll("[data-rs-tab]").forEach((b) => b.addEventListener("click", () => { activeTab = b.dataset.rsTab; draw(); }));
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
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;flex-wrap:wrap;margin-bottom:0.85rem;">
            <div>
              <h2 style="margin:0 0 0.25rem;">${esc(d.pg.name)}</h2>
              <p class="text-xs muted" style="margin:0;">#${d.pg.id} · ${esc(d.pg.locality)}, Bengaluru · Task: <strong>${esc(d.task?.workflow_status || "—")}</strong></p>
            </div>
            <button type="button" class="btn btn-primary btn-sm" data-preview-from-modal="${d.pg.id}">Preview Full Listing</button>
          </div>

          <div class="dossier-grid">
            <div>
              <h4 style="margin:0 0 0.4rem;">Sources (${d.sources.length})</h4>
              ${d.sources.map((s) => `<div class="text-xs" style="margin-bottom:0.35rem;"><strong>${esc(s.source_name)}</strong> (${esc(s.source_type)}) ${s.source_url ? `<a href="${esc(s.source_url)}" target="_blank" rel="noopener noreferrer">↗</a>` : ""}<div class="muted">${fmtDate(s.collected_at)} ${s.advertised_rent_note ? `· ${esc(s.advertised_rent_note)}` : ""}</div></div>`).join("") || `<div class="text-xs muted">No sources logged.</div>`}
              <h4 style="margin:0.8rem 0 0.4rem;">Protected Contacts (${d.contact_count ?? (d.contact_summary || []).length})</h4>
              ${(d.contact_summary || []).map((c) => `<div class="text-xs" style="margin-bottom:0.25rem;"><span class="badge badge-neutral">${esc(c.contact_type)}</span> <span class="muted">hidden (Admin access required)</span> <span class="badge ${c.confirmation_status === "confirmed" ? "badge-success" : "badge-warning"}">${esc(c.confirmation_status)}</span> <span class="badge ${c.consent_to_publish ? "badge-info" : "badge-neutral"}">${c.consent_to_publish ? "Consent OK" : "No public consent"}</span></div>`).join("") || `<div class="text-xs muted">No contacts recorded.</div>`}
            </div>
            <div>
              <h4 style="margin:0 0 0.4rem;">Log Contact Attempt</h4>
              <form id="ct-log-form" style="display:flex;flex-direction:column;gap:0.45rem;">
                <div class="form-row">
                  <select id="cl-channel" class="select"><option value="phone">Phone</option><option value="whatsapp">WhatsApp</option><option value="email">Email</option><option value="in_person">In person</option><option value="website">Website form</option></select>
                  <select id="cl-role" class="select"><option value="owner">Owner</option><option value="manager">Manager</option><option value="warden">Warden</option><option value="representative">Representative</option><option value="unknown">Unknown</option></select>
                </div>
                <input id="cl-target" class="input" placeholder="Channel reference (avoid personal PII)" value="" />
                <select id="cl-outcome" class="select"><option value="no_answer">No answer</option><option value="reached">Reached</option><option value="owner_responded">Owner responded</option><option value="callback_requested">Callback requested</option><option value="invalid_number">Invalid number</option></select>
                <textarea id="cl-summary" class="textarea" placeholder="Response summary / what was confirmed (no phone/email)..."></textarea>
                <input id="cl-needs" class="input" placeholder="Still needs confirmation (e.g. deposit, meals)" />
                <div class="field"><label class="text-xs">Follow-up reminder date</label><input id="cl-follow" type="date" class="input" /></div>
                <button type="submit" class="btn btn-primary btn-sm">Log Attempt</button>
              </form>
            </div>
          </div>

          <h4 style="margin:1rem 0 0.4rem;">Contact History (${d.contact_history_count ?? (d.contact_history || []).length})</h4>
          <div style="max-height:180px;overflow-y:auto;">
            ${(d.contact_history || []).length ? d.contact_history.map((h) => `
              <div style="border-top:1px solid var(--border);padding:0.45rem 0;" class="text-xs">
                <strong>${esc(h.outcome.replace(/_/g, " "))}</strong> via ${esc(h.channel)} (${esc(h.contacted_role)}) — ${fmtDate(h.contacted_at)}
              </div>
            `).join("") : `<div class="text-xs muted">No attempts recorded yet.</div>`}
          </div>
        </div>
      </div>
    `;
    modal.querySelectorAll("[data-close-modal]").forEach((el) => el.addEventListener("click", (e) => { if (e.target === el || el.classList.contains("modal-close")) closeModal(); }));
    modal.querySelector("[data-preview-from-modal]")?.addEventListener("click", () => {
      closeModal();
      ctx.navigate(`/research/preview/${pgId}`);
    });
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

// Authenticated Research Preview — backend RBAC on GET /api/research/pgs/:id is the real security boundary.
// Never renders unconfirmed phone/WhatsApp numbers anywhere in HTML, attributes, tooltips, or logs.
export async function renderResearchPreview(root, ctx, pgId) {
  if (!ctx.user || !["research", "admin"].includes(ctx.user.role)) {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Research Team Access Required", "Only authenticated Research Team members and Administrators can preview pending listings.", `<button class="btn btn-primary" data-nav="/login">Go to Login</button>`)}</div>`;
    return;
  }

  root.innerHTML = `<div class="container" style="padding:2rem 0;"><div class="skeleton" style="height:360px;"></div></div>`;

  let payload;
  try {
    payload = await api.get(`/api/research/pgs/${encodeURIComponent(pgId)}`);
  } catch (err) {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Unable to load Research Preview", err.message, `<button class="btn btn-secondary" data-nav="/research">Back to Research Workspace</button>`)}</div>`;
    return;
  }

  const rawPg = payload.pg;
  // Strip all personal/unconfirmed contact fields before rendering into any UI component
  const pg = {
    ...rawPg,
    contact_phone: null,
    contact_whatsapp: null,
    contact_email: null,
    confirmed_phone: null,
    confirmed_whatsapp: null,
    confirmed_email: null,
    has_confirmed_phone: false,
    has_confirmed_whatsapp: false,
  };

  const sources = Array.isArray(payload.sources) ? payload.sources : [];
  const fieldSources = Array.isArray(pg.field_sources) ? pg.field_sources : [];
  const rooms = Array.isArray(pg.rooms) ? pg.rooms : [];
  const amenities = Array.isArray(pg.amenities) ? pg.amenities : [];
  const meals = [
    pg.meals_breakfast ? "Breakfast" : null,
    pg.meals_lunch ? "Lunch" : null,
    pg.meals_dinner ? "Dinner" : null,
  ].filter(Boolean);
  const diet = [
    pg.veg_available ? "Vegetarian" : null,
    pg.non_veg_available ? "Non-vegetarian" : null,
  ].filter(Boolean);
  const elecMap = {
    included: "Included in rent",
    fixed: pg.electricity_charge_monthly != null ? `Fixed ₹${Number(pg.electricity_charge_monthly).toLocaleString("en-IN")}/mo` : "Fixed",
    metered: "Metered (charged separately based on actual usage)",
    not_disclosed: "Not disclosed",
  };
  const checkedIso = pg.source_last_checked_at || pg.last_updated_at || "";

  root.innerHTML = `
    <div class="container detail-page">
      <div class="callout callout-warn" role="note" style="margin-bottom:1.1rem;display:flex;justify-content:space-between;align-items:center;gap:0.75rem;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:0.5rem;">
          ${icon("shield")}
          <div class="text-sm">
            <strong>RESEARCH PREVIEW — Pending Review · Not Public</strong>
            <div class="text-xs">Visible only to authenticated research/admin accounts. Owner confirmation is unconfirmed; unconfirmed phone and WhatsApp numbers are hidden.</div>
          </div>
        </div>
        <div style="display:flex;gap:0.45rem;flex-wrap:wrap;">
          <button type="button" class="btn btn-secondary btn-sm" data-nav="/research">← Research Workspace</button>
          ${ctx.user.role === "admin" ? `<button type="button" class="btn btn-soft btn-sm" data-nav="/admin">Admin Dashboard</button>` : ""}
        </div>
      </div>

      <div class="detail-header-row">
        <div>
          <div class="detail-badge-row">
            <span class="badge badge-warning">Approval: ${esc(pg.approval_status)}</span>
            ${verificationBadge(pg.verification_status, pg.is_demo)}
            <span class="badge badge-neutral">Owner: ${esc(ownerConfirmationLabel(pg.owner_confirmation_status))}</span>
            <span class="badge badge-neutral">${esc(genderLabel(pg.gender_category))}</span>
            ${payload.task?.workflow_status ? `<span class="badge badge-info">Task: ${esc(payload.task.workflow_status)}</span>` : ""}
          </div>
          <h1 class="detail-title">#${pg.id} ${esc(pg.name)}</h1>
          <div class="detail-address">
            ${icon("pin")} <span>${esc(pg.address || `Address not disclosed · ${pg.locality}, Bengaluru`)}</span>
          </div>
        </div>
        <div class="detail-meta-right">
          <div class="text-xs muted detail-updated" title="${esc(checkedIso)}">
            ${icon("clock")} <span>Source checked: <strong>${fmtDate(checkedIso)}</strong></span>
          </div>
          ${pg.distance_from_ait_km != null ? `<div class="text-xs muted" style="margin-top:0.2rem;">Straight-line from AIT: <strong>~${pg.distance_from_ait_km} km</strong></div>` : ""}
          <div style="margin-top:0.3rem;display:flex;flex-direction:column;align-items:flex-end;gap:0.2rem;">
            ${pg.geo_validated
              ? `<span class="badge badge-success" title="Exact property coordinate verified against an official or validated map source.">Verified coordinate</span>`
              : `<span class="badge badge-warning" title="Coordinate is an approximate locality or landmark pin — not yet door-level verified.">Approximate coordinate (not verified)</span>`}
            ${!pg.geo_validated && pg.geo_validation_note ? `<div class="text-xs muted" style="max-width:340px;text-align:right;">${esc(pg.geo_validation_note)}</div>` : ""}
          </div>
        </div>
      </div>

      <div class="detail-grid">
        <div>
          <section class="detail-section">
            <h2>Official Property Description &amp; Status Notes</h2>
            <p class="detail-body-copy">${esc(pg.description || "Property description not disclosed.")}</p>
            <div class="callout callout-info" style="margin-top:0.9rem;">
              ${icon("alert")}
              <div class="text-xs">
                <strong>Verification &amp; Review Notes:</strong> ${esc(pg.verification_notes || "No verification notes recorded.")}
              </div>
            </div>
            <div class="source-meta-grid">
              <div class="source-meta-item">
                <div class="label">Official Website / Source</div>
                <strong>${esc(pg.source_name || "Not disclosed")}</strong>
                ${pg.official_website ? `<div><a href="${esc(pg.official_website)}" target="_blank" rel="noopener noreferrer" class="text-xs">Open official page ↗</a></div>` : ""}
              </div>
              <div class="source-meta-item">
                <div class="label">Source Checked Timestamp</div>
                <strong title="${esc(checkedIso)}">${fmtDate(checkedIso)}</strong>
                <div class="text-xs muted tabular">${esc(checkedIso || "Not disclosed")}</div>
              </div>
              <div class="source-meta-item">
                <div class="label">Gender Category</div>
                <strong>${esc(genderLabel(pg.gender_category))}</strong>
              </div>
              <div class="source-meta-item">
                <div class="label">Listing / Owner Status</div>
                <strong>${esc(pg.verification_status)} / ${esc(ownerConfirmationLabel(pg.owner_confirmation_status))}</strong>
              </div>
            </div>
          </section>

          <section class="detail-section">
            <div class="detail-sec-head">
              <h2 style="margin:0;">Room-Sharing Options &amp; Source-Listed Prices</h2>
              <span class="text-xs muted">${rooms.length} option${rooms.length === 1 ? "" : "s"}</span>
            </div>
            ${rooms.length ? `
              <p class="text-xs muted" style="margin:0.25rem 0 0.8rem;">All room prices below are source-listed from the official website — <strong>not owner-confirmed</strong>.</p>
              <div class="room-table-wrap">
                <table class="data-table room-table">
                  <thead>
                    <tr><th>Room Type</th><th>Sharing</th><th>AC</th><th>Bathroom</th><th>Monthly Rent</th><th>Source Status</th></tr>
                  </thead>
                  <tbody>
                    ${rooms.map((r) => `
                      <tr>
                        <td data-label="Room Type"><strong>${esc(r.room_type)}</strong>${r.furnishing ? `<div class="text-xs muted">${esc(r.furnishing)}</div>` : ""}</td>
                        <td data-label="Sharing">${esc(sharingLabel(r.sharing_count))}</td>
                        <td data-label="AC">${esc(r.ac_type === "ac" ? "AC" : (r.ac_type === "non_ac" ? "Non-AC" : "Not disclosed"))}</td>
                        <td data-label="Bathroom">${esc(r.bathroom_type === "attached" ? "Attached" : (r.bathroom_type === "common" ? "Common" : (r.bathroom_type === "both" ? "Attached / Common" : "Not disclosed")))}</td>
                        <td data-label="Monthly Rent" class="tabular"><strong>${r.monthly_rent != null ? `${fmtINR(r.monthly_rent)}/mo` : "Not disclosed"}</strong></td>
                        <td data-label="Source Status" class="text-xs muted">${esc(r.availability_status || "Source listed (unconfirmed)")}</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            ` : `<p class="text-sm muted" style="margin:0.5rem 0 0;">${pg.official_website ? "No room pricing found on the official website or confirmed source." : "No room pricing found; official website not available."}</p>`}
          </section>

          <section class="detail-section">
            <h2>Amenities (${amenities.length})</h2>
            ${amenities.length ? `
              <div style="display:flex;flex-wrap:wrap;gap:0.45rem;">
                ${amenities.map((a) => `<span class="badge badge-success">${esc(a.label)} <span class="text-xs" style="opacity:0.75;">(${esc(a.category)})</span></span>`).join("")}
              </div>
            ` : `<p class="text-sm muted" style="margin:0;">Amenities: Not disclosed.</p>`}
          </section>

          <section class="detail-section">
            <h2>Food, Electricity &amp; House Policies</h2>
            <div class="source-meta-grid">
              <div class="source-meta-item">
                <div class="label">Food Plan</div>
                <strong>${esc(foodSummary(pg))}</strong>
                ${meals.length ? `<div class="text-xs muted">Meals: ${esc(meals.join(", "))}</div>` : ""}
                ${diet.length ? `<div class="text-xs muted">Diet: ${esc(diet.join(", "))}</div>` : ""}
                ${pg.kitchen_available ? `<div class="text-xs muted">Self-cook kitchen available</div>` : ""}
              </div>
              <div class="source-meta-item">
                <div class="label">Electricity</div>
                <strong>${esc(elecMap[pg.electricity_charge_type] || "Not disclosed")}</strong>
              </div>
              <div class="source-meta-item">
                <div class="label">Curfew Policy</div>
                <strong>${esc(pg.curfew_policy || "Not disclosed")}</strong>
              </div>
              <div class="source-meta-item">
                <div class="label">Visitor Policy</div>
                <strong>${esc(pg.visitor_policy || "Not disclosed")}</strong>
              </div>
            </div>
            ${pg.food_notes ? `<p class="text-xs muted" style="margin:0.7rem 0 0;"><strong>Food notes:</strong> ${esc(pg.food_notes)}</p>` : ""}
          </section>

          <section class="detail-section">
            <h2>Source Records &amp; Field-Level Provenance</h2>
            <div style="margin-bottom:0.85rem;">
              <strong class="text-xs">Property Sources (${sources.length})</strong>
              ${sources.length ? sources.map((s) => `
                <div class="text-xs" style="border-top:1px solid var(--border);padding:0.4rem 0;">
                  <strong>${esc(s.source_name)}</strong> (${esc(s.source_type)}) — ${fmtDate(s.collected_at)}
                  ${s.source_url ? `· <a href="${esc(s.source_url)}" target="_blank" rel="noopener noreferrer">${esc(s.source_url)} ↗</a>` : ""}
                  ${s.advertised_rent_note ? `<div class="muted">${esc(s.advertised_rent_note)}</div>` : ""}
                </div>
              `).join("") : `<div class="text-xs muted">No property sources logged.</div>`}
            </div>
            ${fieldSources.length ? `
              <details open>
                <summary class="text-xs" style="cursor:pointer;font-weight:600;color:var(--brand);">Field-level source provenance (${fieldSources.length} fields)</summary>
                <div style="overflow-x:auto;margin-top:0.5rem;">
                  <table class="data-table">
                    <thead><tr><th>Field</th><th>Source</th><th>Basis</th><th>Checked</th></tr></thead>
                    <tbody>
                      ${fieldSources.map((fs) => `
                        <tr>
                          <td><code>${esc(fs.field_name)}</code></td>
                          <td class="text-xs">${fs.source_url ? `<a href="${esc(fs.source_url)}" target="_blank" rel="noopener noreferrer">${esc(fs.source_name)}</a>` : esc(fs.source_name)}</td>
                          <td class="text-xs">${esc(String(fs.confidence || "source").replace(/_/g, " "))}</td>
                          <td class="text-xs" title="${esc(fs.fetched_at || "")}">${fmtDate(fs.fetched_at)}</td>
                        </tr>
                      `).join("")}
                    </tbody>
                  </table>
                </div>
              </details>
            ` : ""}
          </section>
        </div>

        <aside>
          ${pricingBreakdownCard(pg, { previewMode: true })}
        </aside>
      </div>
    </div>
  `;
}
