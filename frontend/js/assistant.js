// Floating Database-Grounded AI PG Assistant Widget
import { api, esc, fmtINR } from "./api.js";
import { icon } from "./icons.js";

export function initAssistant({ getContext, onOpenPg, onApplyFilters, onOpenCompare }) {
  const root = document.getElementById("ai-assistant-root");
  if (!root) return;

  let isOpen = false;
  let busy = false;
  let messages = [
    {
      role: "bot",
      text: "Hi! I'm the **Namma Stay AI Assistant**. I answer strictly from our live PG database — I never invent prices, amenities, availability, or reviews.\n\nAsk me to find PGs, explain monthly costs, or compare your shortlisted stays.",
      recommended_pgs: [],
      suggested_filters: {},
    },
  ];
  let quickReplies = [
    "PGs near Acharya Institute of Technology",
    "Girls PG near AIT Soladevanahalli",
    "PGs near Manyata Tech Park",
    "How Namma Stay works",
  ];

  function formatRichText(text) {
    return esc(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>");
  }

  function render() {
    const ctx = getContext ? getContext() : {};
    const contextHint = ctx.pgName
      ? `Context: ${ctx.pgName}`
      : (ctx.compareIds?.length ? `${ctx.compareIds.length} PG(s) in Compare` : "Grounded on live Bengaluru DB");

    root.innerHTML = `
      ${isOpen ? `
        <section class="ai-panel" role="dialog" aria-label="Namma Stay AI Assistant">
          <div class="ai-panel-head">
            <div>
              <strong style="display:flex;align-items:center;gap:0.4rem;">${icon("spark")} Namma Stay Assistant</strong>
              <small>${esc(contextHint)}</small>
            </div>
            <button type="button" id="ai-close" style="background:rgba(255,255,255,0.16);border:none;color:#fff;width:30px;height:30px;border-radius:50%;font-size:1.15rem;" aria-label="Close assistant">&times;</button>
          </div>
          <div class="ai-messages" id="ai-messages">
            ${messages.map((m) => `
              <div class="ai-msg ${m.role === "user" ? "ai-msg-user" : "ai-msg-bot"}">
                <div>${formatRichText(m.text)}</div>
                ${m.recommended_pgs && m.recommended_pgs.length ? `
                  <div class="ai-rec-list">
                    ${m.recommended_pgs.map((p) => `
                      <div class="ai-rec-card" data-ai-pg="${esc(p.slug)}">
                        <strong>${esc(p.name)}</strong>
                        <div class="text-xs muted">${esc(p.locality)} · Base ${fmtINR(p.pricing?.min_rent)}/mo · Est. ${p.pricing?.estimated_monthly_total != null ? fmtINR(p.pricing.estimated_monthly_total) + "/mo" + (p.pricing.is_partial ? " (partial)" : "") : "Not disclosed"}</div>
                      </div>
                    `).join("")}
                  </div>
                ` : ""}
                ${m.suggested_filters && Object.keys(m.suggested_filters).length ? `
                  <button type="button" class="btn btn-soft btn-sm" style="margin-top:0.55rem;" data-ai-apply='${esc(JSON.stringify(m.suggested_filters))}'>
                    ${icon("filter")} Apply these filters
                  </button>
                ` : ""}
              </div>
            `).join("")}
            ${busy ? `<div class="ai-msg ai-msg-bot muted">Checking database records...</div>` : ""}
          </div>
          <div class="ai-quick-row">
            ${quickReplies.slice(0, 4).map((q) => `<button type="button" class="chip" style="font-size:0.74rem;padding:0.25rem 0.6rem;" data-ai-quick="${esc(q)}">${esc(q)}</button>`).join("")}
          </div>
          <form class="ai-input-row" id="ai-form">
            <input type="text" id="ai-input" class="input" placeholder="Ask about PGs, pricing, food, rules..." autocomplete="off" ${busy ? "disabled" : ""} />
            <button type="submit" class="btn btn-primary btn-sm" ${busy ? "disabled" : ""} aria-label="Send message">${icon("send")}</button>
          </form>
        </section>
      ` : ""}
      <button type="button" class="ai-fab ${ctx.pgName ? "ai-fab-context" : ""}" id="ai-toggle" aria-expanded="${isOpen}" aria-label="${esc(ctx.pgName ? `Open AI Assistant for ${ctx.pgName}` : "Open AI PG Assistant")}">
        ${icon("spark")} <span>${ctx.pgName ? "Ask about this PG" : "Ask AI"}</span>
        ${ctx.pgName ? `<span class="ai-context-dot" aria-hidden="true"></span>` : ""}
      </button>
    `;

    root.querySelector("#ai-toggle").addEventListener("click", () => {
      isOpen = !isOpen;
      render();
      if (isOpen) {
        const box = root.querySelector("#ai-messages");
        if (box) box.scrollTop = box.scrollHeight;
        root.querySelector("#ai-input")?.focus();
      }
    });

    root.querySelector("#ai-close")?.addEventListener("click", () => { isOpen = false; render(); });

    root.querySelectorAll("[data-ai-quick]").forEach((btn) => {
      btn.addEventListener("click", () => send(btn.dataset.aiQuick));
    });

    root.querySelectorAll("[data-ai-pg]").forEach((el) => {
      el.addEventListener("click", () => {
        if (onOpenPg) onOpenPg(el.dataset.aiPg);
      });
    });

    root.querySelectorAll("[data-ai-apply]").forEach((btn) => {
      btn.addEventListener("click", () => {
        try {
          const filters = JSON.parse(btn.dataset.aiApply);
          if (onApplyFilters) onApplyFilters(filters);
        } catch {}
      });
    });

    root.querySelector("#ai-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const inp = root.querySelector("#ai-input");
      const val = inp ? inp.value.trim() : "";
      if (val) send(val);
    });
  }

  async function send(text) {
    if (busy || !text.trim()) return;
    if (text.toLowerCase().includes("open compare")) {
      if (onOpenCompare) onOpenCompare();
      return;
    }
    messages.push({ role: "user", text });
    busy = true;
    render();
    const box = root.querySelector("#ai-messages");
    if (box) box.scrollTop = box.scrollHeight;

    try {
      const ctx = getContext ? getContext() : {};
      const res = await api.post("/api/assistant", {
        message: text,
        context_pg_id: ctx.pgId || null,
        compare_ids: ctx.compareIds || [],
      });
      messages.push({
        role: "bot",
        text: res.reply,
        recommended_pgs: res.recommended_pgs || [],
        suggested_filters: res.suggested_filters || {},
      });
      if (res.quick_replies?.length) quickReplies = res.quick_replies;
    } catch (err) {
      messages.push({
        role: "bot",
        text: `Sorry, I couldn't query the database right now (${err.message}). Core search and comparison continue to work without AI.`,
        recommended_pgs: [],
        suggested_filters: {},
      });
    } finally {
      busy = false;
      render();
      const msgBox = root.querySelector("#ai-messages");
      if (msgBox) msgBox.scrollTop = msgBox.scrollHeight;
    }
  }

  render();
  return {
    openWith(prompt) {
      isOpen = true;
      render();
      if (prompt) send(prompt);
    },
    refresh() {
      render();
    },
  };
}
