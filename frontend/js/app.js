// Namma Stay — Main SPA Controller, Router, State & Pending-Action Auth Flow
import { renderAdminPortal } from "./admin_portal.js";
import { api, esc } from "./api.js";
import { initAssistant } from "./assistant.js";
import { compareBtnLabel, openAuthModal, showToast } from "./components.js";
import { brandLogo, icon } from "./icons.js";
import { renderOwnerPortal } from "./owner_portal.js";
import { renderResearchPreview, renderResearchWorkspace } from "./research_workspace.js";
import {
  renderAuthView,
  renderCompareView,
  renderExploreView,
  renderHomeView,
  renderLegalView,
  renderMapView,
  renderPgDetailView,
  renderProfileView,
  renderAitView,
} from "./views.js";

const COMPARE_KEY = "namma_stay_compare_ids";

const state = {
  user: null,
  meta: { cities: ["Bengaluru"], localities: [], landmarks: [], amenities: [], google_oauth_enabled: false },
  filters: {},
  compareIds: loadCompareIds(),
  compareCache: {},
  activePg: null,
  pendingAction: null,
  assistant: null,
};

function loadCompareIds() {
  try {
    const arr = JSON.parse(localStorage.getItem(COMPARE_KEY) || "[]");
    return Array.isArray(arr) ? arr.filter((n) => Number.isInteger(n)).slice(0, 4) : [];
  } catch {
    return [];
  }
}

function saveCompareIds() {
  try { localStorage.setItem(COMPARE_KEY, JSON.stringify(state.compareIds)); } catch {}
}

function getRoute() {
  const hash = window.location.hash || "#/";
  const path = hash.startsWith("#") ? hash.slice(1) : hash;
  return path || "/";
}

function navigate(path) {
  const target = path.startsWith("#") ? path : `#${path.startsWith("/") ? path : "/" + path}`;
  if (window.location.hash === target) {
    renderRoute();
  } else {
    window.location.hash = target;
  }
  window.scrollTo({ top: 0, behavior: "instant" });
}

function renderHeader() {
  const header = document.getElementById("site-header");
  const route = getRoute();
  const cmpCount = state.compareIds.length;
  const u = state.user;

  header.innerHTML = `
    <div class="container nav-wrap">
      <a href="#/" class="brand-link" data-nav="/">
        ${brandLogo(34)}
        <span>
          Namma Stay
          <span class="brand-text-sub">Transparent PG Discovery</span>
        </span>
      </a>

      <nav class="nav-links" aria-label="Primary navigation">
        <a href="#/" class="nav-link ${route === "/" ? "active" : ""}" data-nav="/">Home</a>
        <a href="#/explore" class="nav-link ${route.startsWith("/explore") ? "active" : ""}" data-nav="/explore">Explore PGs</a>
        <a href="#/acharya-institute" class="nav-link ${route.startsWith("/acharya-institute") || route.startsWith("/ait") ? "active" : ""}" data-nav="/acharya-institute">Near AIT</a>
        <a href="#/map" class="nav-link ${route.startsWith("/map") ? "active" : ""}" data-nav="/map">${icon("map")} Map</a>
        <a href="#/compare" class="nav-link ${route.startsWith("/compare") ? "active" : ""}" data-nav="/compare">${icon("compare")} Compare ${cmpCount ? `<span class="nav-count">${cmpCount}</span>` : ""}</a>
        <a href="#/owner" class="nav-link ${route.startsWith("/owner") ? "active" : ""}" data-nav="/owner">List Your PG</a>
        ${u && (u.role === "research" || u.role === "admin") ? `<a href="#/research" class="nav-link ${route.startsWith("/research") ? "active" : ""}" data-nav="/research">Research</a>` : ""}
        ${u?.role === "admin" ? `<a href="#/admin" class="nav-link ${route.startsWith("/admin") ? "active" : ""}" data-nav="/admin">Admin</a>` : ""}
      </nav>

      <div class="nav-actions">
        ${u ? `
          <a href="#/profile" class="btn btn-soft btn-sm btn-desktop-only" data-nav="/profile">${icon("user")} ${esc(u.name.split(" ")[0])}</a>
        ` : `
          <a href="#/login" class="btn btn-primary btn-sm btn-desktop-only" data-nav="/login">Log In</a>
        `}
        <button type="button" class="mobile-menu-btn" id="mobile-menu-toggle" aria-label="Toggle menu">${icon("menu")}</button>
      </div>
    </div>
    <div class="mobile-drawer" id="mobile-drawer">
      <a href="#/" class="nav-link" data-nav="/">Home</a>
      <a href="#/explore" class="nav-link" data-nav="/explore">Explore PGs</a>
      <a href="#/acharya-institute" class="nav-link" data-nav="/acharya-institute">PGs Near AIT</a>
      <a href="#/map" class="nav-link" data-nav="/map">Map Explorer</a>
      <a href="#/compare" class="nav-link" data-nav="/compare">Compare (${cmpCount})</a>
      <a href="#/owner" class="nav-link" data-nav="/owner">List Your PG (Owners)</a>
      ${u && (u.role === "research" || u.role === "admin") ? `<a href="#/research" class="nav-link" data-nav="/research">Research Workspace</a>` : ""}
      ${u?.role === "admin" ? `<a href="#/admin" class="nav-link" data-nav="/admin">Admin Dashboard</a>` : ""}
      ${u ? `<a href="#/profile" class="btn btn-soft btn-sm" data-nav="/profile">My Profile (${esc(u.name)})</a>` : `<a href="#/login" class="btn btn-primary btn-sm" data-nav="/login">Log In / Register</a>`}
    </div>
  `;

  header.querySelector("#mobile-menu-toggle")?.addEventListener("click", () => {
    header.querySelector("#mobile-drawer")?.classList.toggle("open");
  });
}

function renderFooter() {
  document.getElementById("site-footer").innerHTML = `
    <div class="container">
      <div class="footer-grid">
        <div>
          <div style="display:flex;align-items:center;gap:0.55rem;margin-bottom:0.65rem;">
            ${brandLogo(30)}
            <strong style="color:#fff;font-size:1.1rem;">Namma Stay</strong>
          </div>
          <p style="font-size:0.86rem;margin:0 0 0.6rem;max-width:300px;color:#b8ccc7;">
            "Don't just find a PG. Find the right PG."
          </p>
          <p style="font-size:0.78rem;margin:0;color:#8fa8a2;">
            Transparent pricing. Smarter comparisons. Better decisions. Discovery &amp; comparison only — zero booking fees.
          </p>
        </div>
        <div>
          <h4>Discover</h4>
          <ul>
            <li><a href="#/explore" data-nav="/explore">Search &amp; Filter PGs</a></li>
            <li><a href="#/acharya-institute" data-nav="/acharya-institute">PGs Near Acharya Institute (AIT)</a></li>
            <li><a href="#/map" data-nav="/map">Map Explorer</a></li>
            <li><a href="#/compare" data-nav="/compare">Side-by-Side Compare</a></li>
          </ul>
        </div>
        <div>
          <h4>Portals</h4>
          <ul>
            <li><a href="#/owner" data-nav="/owner">List Your PG (Owner Portal)</a></li>
            <li><a href="#/research" data-nav="/research">Research Workspace</a></li>
            <li><a href="#/admin" data-nav="/admin">Admin Dashboard</a></li>
            <li><a href="#/profile" data-nav="/profile">User Profile</a></li>
          </ul>
        </div>
        <div>
          <h4>Trust &amp; Legal</h4>
          <ul>
            <li><a href="#/terms" data-nav="/terms">Terms of Service</a></li>
            <li><a href="#/privacy" data-nav="/privacy">Privacy Policy</a></li>
          </ul>
        </div>
      </div>
      <div class="footer-bottom">
        <span>&copy; 2026 Namma Stay — Bengaluru PG Discovery &amp; Comparison.</span>
        <span>${state.meta.has_demo_listings ? "Demo records are clearly labeled." : "Real Bengaluru locations include data from © OpenStreetMap contributors (ODbL). Missing fields are marked Not disclosed."}</span>
      </div>
    </div>
  `;
}

async function renderCompareTray() {
  const tray = document.getElementById("compare-tray");
  if (!state.compareIds.length || getRoute().startsWith("/compare")) {
    tray.hidden = true;
    return;
  }
  const missing = state.compareIds.filter((id) => !state.compareCache[id]);
  if (missing.length) {
    try {
      const res = await api.get(`/api/compare?ids=${state.compareIds.join(",")}`);
      (res.items || []).forEach((p) => { state.compareCache[p.id] = p; });
    } catch {}
  }

  tray.hidden = false;
  tray.innerHTML = `
    <div class="compare-tray-items">
      <strong style="font-size:0.8rem;white-space:nowrap;">Compare (${state.compareIds.length}/4):</strong>
      ${state.compareIds.map((id) => {
        const p = state.compareCache[id];
        return `<span class="compare-pill">${esc(p ? p.name.split(" (")[0] : `PG #${id}`)} <button type="button" data-tray-rm="${id}" aria-label="Remove">&times;</button></span>`;
      }).join("")}
    </div>
    <button type="button" class="btn btn-primary btn-sm" data-nav="/compare">Compare Now</button>
    <button type="button" class="btn-ghost text-xs" style="border:none;color:#b8ccc7;" id="tray-clear">Clear</button>
  `;

  tray.querySelectorAll("[data-tray-rm]").forEach((btn) => {
    btn.addEventListener("click", () => toggleCompare(Number(btn.dataset.trayRm)));
  });
  tray.querySelector("#tray-clear")?.addEventListener("click", clearCompare);
}

function toggleCompare(pgId) {
  const id = Number(pgId);
  if (state.compareIds.includes(id)) {
    state.compareIds = state.compareIds.filter((x) => x !== id);
    showToast("Removed from compare.");
  } else {
    if (state.compareIds.length >= 4) {
      showToast("You can compare up to 4 PGs side by side.", "error");
      return;
    }
    state.compareIds = [...state.compareIds, id];
    showToast("Added to compare shortlist!", "success");
  }
  saveCompareIds();
  renderHeader();
  renderCompareTray();
  state.assistant?.refresh();
  // Update every Compare button state & count across the page
  const count = state.compareIds.length;
  const full = count >= 4;
  document.querySelectorAll("[data-compare-id]").forEach((btn) => {
    const btnId = Number(btn.dataset.compareId);
    const added = state.compareIds.includes(btnId);
    btn.classList.toggle("btn-soft", added);
    btn.classList.toggle("btn-secondary", !added);
    btn.setAttribute("aria-pressed", String(added));
    btn.disabled = !added && full;
    if (!added && full) btn.title = "Maximum 4 PGs selected";
    else btn.removeAttribute("title");
    btn.innerHTML = compareBtnLabel(added, count);
  });
}

function clearCompare() {
  state.compareIds = [];
  saveCompareIds();
  renderHeader();
  renderCompareTray();
  state.assistant?.refresh();
  document.querySelectorAll("[data-compare-id]").forEach((btn) => {
    btn.classList.remove("btn-soft");
    btn.classList.add("btn-secondary");
    btn.setAttribute("aria-pressed", "false");
    btn.disabled = false;
    btn.removeAttribute("title");
    btn.innerHTML = compareBtnLabel(false, 0);
  });
}

function onAuthSuccess(user) {
  state.user = user;
  renderHeader();
  showToast(`Welcome, ${user.name}!`, "success");
  if (state.pendingAction) {
    const fn = state.pendingAction;
    state.pendingAction = null;
    Promise.resolve(fn()).catch((err) => showToast(err.message, "error"));
  }
}

function requireAuthThen(actionFn, reasonText = "Log in to continue.") {
  if (state.user) {
    actionFn();
    return;
  }
  state.pendingAction = actionFn;
  openAuthModal({
    reasonText,
    googleEnabled: state.meta.google_oauth_enabled,
    onSuccess: onAuthSuccess,
    onNavigateLegal: navigate,
  });
}

async function toggleFavorite(pgId, btnEl) {
  const doToggle = async () => {
    const isSaved = btnEl?.classList.contains("saved");
    if (isSaved) {
      await api.del(`/api/favorites/${pgId}`);
      showToast("Removed from saved PGs.");
    } else {
      await api.post(`/api/favorites/${pgId}`, {});
      showToast("PG saved to your favourites!", "success");
    }
    document.querySelectorAll(`[data-fav-id="${pgId}"]`).forEach((b) => {
      b.classList.toggle("saved", !isSaved);
      if (b.classList.contains("pg-fav-btn")) {
        b.innerHTML = icon(!isSaved ? "heartFilled" : "heart");
      } else {
        b.innerHTML = `${icon(!isSaved ? "heartFilled" : "heart")} ${!isSaved ? "Saved" : "Save PG"}`;
      }
    });
  };
  requireAuthThen(doToggle, "Log in to save favourite PGs — we'll finish saving this PG right after sign-in!");
}

async function logout() {
  await api.post("/api/auth/logout", {});
  state.user = null;
  renderHeader();
  showToast("Logged out securely.");
  navigate("/");
}

function applySearch(newFilters = {}) {
  state.filters = { ...newFilters };
  navigate("/explore");
}

function makeCtx() {
  return {
    meta: state.meta,
    get user() { return state.user; },
    get filters() { return state.filters; },
    get compareIds() { return state.compareIds; },
    assistant: state.assistant,
    navigate,
    applySearch,
    setFilters: (f) => { state.filters = f; },
    setUser: (u) => { state.user = u; renderHeader(); },
    setActivePg: (p) => { state.activePg = p; state.assistant?.refresh(); },
    onAuthSuccess,
    requireAuthThen,
    toggleCompare,
    clearCompare,
    logout,
  };
}

async function renderRoute() {
  const main = document.getElementById("main-content");
  const route = getRoute();
  state.activePg = null;
  renderHeader();
  renderCompareTray();

  const ctx = makeCtx();
  if (route === "/" || route === "") {
    await renderHomeView(main, ctx);
  } else if (route.startsWith("/acharya-institute") || route.startsWith("/ait")) {
    await renderAitView(main, ctx);
  } else if (route.startsWith("/explore")) {
    await renderExploreView(main, ctx);
  } else if (route.startsWith("/map")) {
    await renderMapView(main, ctx);
  } else if (route.startsWith("/pg/")) {
    const slug = decodeURIComponent(route.slice(4));
    await renderPgDetailView(main, ctx, slug);
  } else if (route.startsWith("/compare")) {
    await renderCompareView(main, ctx);
  } else if (route.startsWith("/login")) {
    renderAuthView(main, ctx);
  } else if (route.startsWith("/profile")) {
    await renderProfileView(main, ctx);
  } else if (route.startsWith("/owner")) {
    await renderOwnerPortal(main, ctx);
  } else if (route.startsWith("/research/preview/")) {
    const pid = decodeURIComponent(route.slice("/research/preview/".length)).split(/[/?#]/)[0];
    await renderResearchPreview(main, ctx, pid);
  } else if (route.startsWith("/research")) {
    await renderResearchWorkspace(main, ctx);
  } else if (route.startsWith("/admin")) {
    await renderAdminPortal(main, ctx);
  } else if (route.startsWith("/terms")) {
    renderLegalView(main, "terms");
  } else if (route.startsWith("/privacy")) {
    renderLegalView(main, "privacy");
  } else {
    await renderHomeView(main, ctx);
  }
}

// Global delegated click handlers for clean SPA navigation & cards
document.addEventListener("click", (e) => {
  const navEl = e.target.closest("[data-nav]");
  if (navEl) {
    e.preventDefault();
    document.getElementById("mobile-drawer")?.classList.remove("open");
    navigate(navEl.dataset.nav);
    return;
  }
  const cmpBtn = e.target.closest("[data-compare-id]");
  if (cmpBtn) {
    e.stopPropagation();
    toggleCompare(Number(cmpBtn.dataset.compareId));
    return;
  }
  const favBtn = e.target.closest("[data-fav-id]");
  if (favBtn) {
    e.stopPropagation();
    toggleFavorite(Number(favBtn.dataset.favId), favBtn);
  }
});

document.getElementById("demo-banner-close")?.addEventListener("click", () => {
  document.getElementById("demo-banner").hidden = true;
});

async function boot() {
  renderHeader();
  renderFooter();

  try {
    const [meta, me] = await Promise.all([api.get("/api/meta"), api.get("/api/auth/me")]);
    state.meta = meta;
    state.user = me.user;
    renderFooter();
    const banner = document.getElementById("demo-banner");
    const bannerText = document.getElementById("demo-banner-text");
    if (banner && bannerText) {
      if (meta.demo_mode || meta.has_demo_listings) {
        bannerText.innerHTML = "<strong>Demo Preview Mode:</strong> Sample PG listings shown here are clearly labeled illustrative data for development — not real verified properties.";
        banner.hidden = false;
      } else {
        bannerText.innerHTML = `<strong>Bengaluru-Only Real Data Mode:</strong> ${meta.real_listing_count || 0} genuine Bengaluru listings from permitted sources (incl. &copy; OpenStreetMap contributors, ODbL). Missing pricing, meals, or photos are shown honestly as <strong>Not disclosed</strong>.`;
        banner.hidden = false;
      }
    }
  } catch (err) {
    showToast("Could not connect to API server.", "error");
  }

  state.assistant = initAssistant({
    getContext: () => ({
      pgId: state.activePg?.id || null,
      pgName: state.activePg?.name || null,
      compareIds: state.compareIds,
    }),
    onOpenPg: (slug) => navigate(`/pg/${slug}`),
    onApplyFilters: (filters) => applySearch(filters),
    onOpenCompare: () => navigate("/compare"),
  });

  window.addEventListener("hashchange", renderRoute);
  await renderRoute();
}

boot();
