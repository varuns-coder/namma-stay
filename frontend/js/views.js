// Namma Stay Page Views
import { api, esc, fmtDate, fmtINR } from "./api.js";
import {
  VERIFICATION_GUIDE,
  disclosureBadge,
  foodSummary,
  genderLabel,
  geoConfidenceBadge,
  mountAuthUI,
  openLightbox,
  openReportModal,
  ownerConfirmationLabel,
  pgCard,
  pricingBreakdownCard,
  renderEmptyState,
  renderRatingBars,
  resolvePgPhotos,
  sharingLabel,
  showToast,
  verificationBadge,
  verificationExplanation,
} from "./components.js";
import { icon } from "./icons.js";
import { renderInteractiveMap } from "./map.js";

// ==================== 1. HOMEPAGE ====================
export async function renderHomeView(root, ctx) {
  const { meta, compareIds, navigate, applySearch } = ctx;
  root.innerHTML = `<div class="container" style="padding:3rem 0;"><div class="skeleton" style="height:260px;"></div></div>`;

  let featured = [];
  let recent = [];
  let homeLoadErr = null;
  try {
    const [fRes, rRes] = await Promise.all([
      api.get("/api/pgs?limit=6&sort=relevance"),
      api.get("/api/pgs?limit=3&sort=recently_updated"),
    ]);
    featured = fRes.items || [];
    recent = rRes.items || [];
  } catch (err) {
    homeLoadErr = err?.message || "Could not load PG listings right now.";
  }

  const allLocalities = meta.localities || [];
  const featuredLocNames = [
    "Hebbal", "Nagavara", "Manyata Tech Park", "Yelahanka",
    "HSR Layout", "Koramangala", "BTM Layout", "Marathahalli",
    "Whitefield", "Bellandur", "Electronic City", "Indiranagar",
    "Brookefield", "Sarjapur Road",
  ];
  const localities = featuredLocNames
    .map((n) => allLocalities.find((l) => l.name === n))
    .filter(Boolean);
  const landmarks = meta.landmarks || [];
  const isDemoMode = Boolean(meta.has_demo_listings || meta.demo_mode);

  root.innerHTML = `
    <section class="hero">
      <div class="container hero-grid">
        <div>
          <div class="hero-eyebrow">${icon("shield")} Transparent pricing · Smarter comparisons · Better decisions</div>
          <h1>Don't just find a PG.<br/><span>Find the right PG.</span></h1>
          <p class="hero-sub">
            Compare actual monthly expenses — rent, food, electricity, maintenance, and laundry — with clear verification statuses and locality insights. No hidden fees, no forced sign-ups, no booking commissions.
          </p>

          <form class="hero-search-card" id="hero-search-form" role="search" aria-label="Search PGs">
            <div class="search-field">
              ${icon("search")}
              <input type="text" id="hs-q" placeholder="Locality, college, office, or metro..." aria-label="Search locality, college, office, or metro" />
            </div>
            <div class="search-field">
              ${icon("pin")}
              <select id="hs-locality" aria-label="Select locality">
                <option value="">All Localities</option>
                ${localities.map((l) => `<option value="${esc(l.name)}">${esc(l.name)}</option>`).join("")}
              </select>
            </div>
            <div class="search-field">
              ${icon("user")}
              <select id="hs-gender" aria-label="Select category">
                <option value="">Any PG</option>
                <option value="boys">Boys PG</option>
                <option value="girls">Girls PG</option>
                <option value="unisex">Co-Living</option>
              </select>
            </div>
            <button type="submit" class="btn btn-primary btn-lg">Search PGs</button>
          </form>

          <div class="hero-quick-links">
            <span>Popular:</span>
            <button type="button" class="chip active" data-nav="/acharya-institute">${icon("compass")} Near Acharya Institute (AIT)</button>
            <button type="button" class="chip" data-quick-loc="Koramangala">Koramangala</button>
            <button type="button" class="chip" data-quick-loc="Indiranagar">Indiranagar</button>
            <button type="button" class="chip" data-quick-loc="HSR Layout">HSR Layout</button>
            <button type="button" class="chip" data-quick-loc="Soladevanahalli">Soladevanahalli</button>
            <button type="button" class="chip" data-quick-lm="${landmarks.find((l) => l.type === "metro")?.id || ""}">Near Metro</button>
          </div>
        </div>

        <div class="hero-visual">
          <div class="hero-photo-frame">
            <img src="/images/pg-common-area.jpg" alt="Modern co-living PG common lounge (demo preview photo)" />
          </div>
          <div class="hero-float-card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">
              <strong style="font-size:0.84rem;">How Cost Breakdown Works</strong>
              <span class="badge badge-info">Format Preview</span>
            </div>
            <div class="hero-float-row"><span>Base Rent</span><span class="muted">Per room type</span></div>
            <div class="hero-float-row"><span>Food Charges</span><span style="color:var(--ok);font-weight:600;">Included / Extra</span></div>
            <div class="hero-float-row"><span>Electricity &amp; Maint.</span><span class="muted">Listed separately</span></div>
            <div class="hero-float-row"><span>Missing Details</span><span style="color:var(--danger);font-weight:600;">Not disclosed</span></div>
            <div class="hero-float-row hero-float-total"><span>Est. Monthly Total</span><span>Only if disclosed</span></div>
          </div>
        </div>
      </div>
    </section>

    ${meta.ait_campus ? `
    <section class="section" style="padding-top:2rem;padding-bottom:1.5rem;">
      <div class="container">
        <div class="ait-spotlight">
          <div>
            <span class="badge badge-success">${icon("compass")} Priority Locality Collection</span>
            <h2 style="margin:0.55rem 0 0.35rem;font-size:1.55rem;">PGs Near Acharya Institute of Technology</h2>
            <p class="text-sm muted" style="margin:0;">
              Dedicated Soladevanahalli, Bengaluru (560107) collection within ~5 km of <strong>AIT</strong> — with actual walking &amp; driving route distances where available via OSRM/OpenStreetMap. Strictly scoped to AIT Soladevanahalli (not other Acharya institutions).
            </p>
            <div class="ait-subarea-chips">
              ${(meta.ait_campus.subareas || []).map((sa) => `<span class="mini-tag">${esc(sa)}</span>`).join("")}
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:0.6rem;">
              <button type="button" class="btn btn-primary" data-nav="/acharya-institute">Explore AIT Collection (${meta.ait_campus.listing_count || 0}) →</button>
              <button type="button" class="btn btn-secondary" data-ait-quick-filter="1">Filter in Explore</button>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.75rem;">
            <div class="stat-card"><div class="stat-num">${meta.ait_campus.listing_count || 0}</div><div class="stat-label">Real PGs ≤ 5 km</div></div>
            <div class="stat-card"><div class="stat-num">5 km</div><div class="stat-label">Campus Radius</div></div>
            <div class="stat-card" style="grid-column:span 2;"><div class="text-xs muted"><strong>Verified Campus Pin:</strong> ${esc(meta.ait_campus.address)}</div></div>
          </div>
        </div>
      </div>
    </section>` : ""}

    <section class="section">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>${isDemoMode ? "Explore Demo PG Listings" : "Explore Bengaluru PG Listings"}</h2>
            <p>${isDemoMode
              ? "Illustrative demo data active for development — real listings replace demo records when DEMO_MODE=false."
              : `${meta.real_listing_count || featured.length} real Bengaluru accommodations from permitted sources (incl. OpenStreetMap ODbL). Missing rent, food, or photos are marked <strong>Not disclosed</strong>.`}</p>
          </div>
          <button type="button" class="btn btn-secondary" data-nav="/explore">View All Listings →</button>
        </div>
        ${featured.length
          ? `<div class="pg-grid">${featured.map((pg) => pgCard(pg, { isCompared: compareIds.includes(pg.id), compareFull: compareIds.length >= 4, compareCount: compareIds.length })).join("")}</div>`
          : homeLoadErr
            ? `<div class="callout callout-danger" role="alert">${icon("alert")} <div><strong>Unable to load listings.</strong> ${esc(homeLoadErr)} <button type="button" class="btn btn-secondary btn-sm" id="btn-home-retry" style="margin-left:0.5rem;">Try again</button></div></div>`
            : renderEmptyState(
                "No Bengaluru listings available yet",
                "Namma Stay never invents PG listings. Import permitted Bengaluru records or submit a listing through the Owner Portal.",
                `<button type="button" class="btn btn-primary btn-sm" data-nav="/owner">Submit Your PG</button>`
              )}
      </div>
    </section>

    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Four Pillars That Set Namma Stay Apart</h2>
            <p>Designed to help students and working professionals decide with clarity — not guesswork.</p>
          </div>
        </div>
        <div class="grid-4">
          <div class="pillar-card">
            <div class="pillar-icon">${icon("wallet")}</div>
            <h3>Transparent Pricing</h3>
            <p>See rent, food, electricity, maintenance, laundry, deposit, and one-time fees separately. Missing costs are marked <strong>Not disclosed</strong> — never invented.</p>
          </div>
          <div class="pillar-card">
            <div class="pillar-icon">${icon("shield")}</div>
            <h3>Verified Information</h3>
            <p>Clear four-state verification badges, complete addresses, verification notes, and last-updated timestamps build genuine trust.</p>
          </div>
          <div class="pillar-card">
            <div class="pillar-icon">${icon("spark")}</div>
            <h3>AI PG Assistant</h3>
            <p>Ask our floating assistant to recommend stays, explain cost breakdowns, or compare PGs — strictly grounded in live database records.</p>
          </div>
          <div class="pillar-card">
            <div class="pillar-icon">${icon("compass")}</div>
            <h3>Location Intelligence</h3>
            <p>Interactive map exploration with nearby colleges, offices, metro stations, straight-line distance estimates, and locality rent guides.</p>
          </div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Popular Bengaluru Localities</h2>
            <p>${isDemoMode
              ? "Rent ranges below include illustrative demo estimates."
              : "Bengaluru-only coverage. Average rent is displayed only when real disclosed room prices exist for a locality."}</p>
          </div>
          <button type="button" class="btn btn-soft" data-nav="/map">${icon("map")} Explore on Map</button>
        </div>
        <div class="grid-4">
          ${localities.map((loc) => `
            <button type="button" class="locality-card" data-quick-loc="${esc(loc.name)}">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <h3>${esc(loc.name)}</h3>
                <span class="badge badge-neutral">${loc.listing_count} ${isDemoMode ? "demo" : (loc.listing_count === 1 ? "listing" : "listings")}</span>
              </div>
              <p class="text-xs muted" style="margin:0;">${esc(loc.description || "Bengaluru locality")}</p>
              <div class="locality-rent-line">${loc.avg_double_est != null ? `Avg double: ${fmtINR(loc.avg_double_est)}/mo${loc.is_demo ? "*" : ""}` : "Avg rent: Not disclosed"}</div>
              <div class="text-xs muted" style="margin-top:0.2rem;">${loc.is_demo ? "*Demo estimate only" : (loc.avg_double_est != null ? "From real disclosed listings" : "Awaiting owner rent disclosures")}</div>
            </button>
          `).join("")}
        </div>
      </div>
    </section>

    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>How Namma Stay Works</h2>
            <p>No brokers, no booking pressure, no payment processing — just clear information.</p>
          </div>
        </div>
        <div class="steps-row">
          <div class="step-card"><span class="step-num">1</span><h4>Search</h4><p>Filter by locality, college, office, metro, budget, food, and 15 amenities.</p></div>
          <div class="step-card"><span class="step-num">2</span><h4>Explore</h4><p>Read complete room, food, rule, and true monthly cost details inside Namma Stay.</p></div>
          <div class="step-card"><span class="step-num">3</span><h4>Compare</h4><p>Shortlist up to 4 PGs side by side with organic, unbiased highlights.</p></div>
          <div class="step-card"><span class="step-num">4</span><h4>Decide</h4><p>Check verification status, last-updated dates, and nearby distances.</p></div>
          <div class="step-card"><span class="step-num">5</span><h4>Contact Directly</h4><p>Reach the PG owner directly via phone, WhatsApp, or official website.</p></div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="grid-2" style="align-items:stretch;">
          <div class="card" style="padding:1.6rem;">
            <h2 style="margin:0 0 0.6rem;font-size:1.35rem;">Why Choose Namma Stay?</h2>
            <ul style="margin:0;padding-left:1.2rem;color:var(--ink-2);display:flex;flex-direction:column;gap:0.55rem;font-size:0.93rem;">
              <li><strong>Zero hidden costs:</strong> Compare actual estimated monthly totals rather than teaser base rents.</li>
              <li><strong>Guest-first browsing:</strong> Search, filter, view details, explore maps, and compare without logging in.</li>
              <li><strong>Honest data policy:</strong> Paid or featured listings are clearly labeled and never manipulate comparison results.</li>
              <li><strong>Built for trust:</strong> No fake reviews, no fabricated market stats, no disguised broker redirects.</li>
            </ul>
          </div>
          <div class="card" style="padding:1.6rem;background:var(--brand-tint);border-color:#d4e8e4;display:flex;flex-direction:column;justify-content:space-between;">
            <div>
              <span class="badge badge-info" style="margin-bottom:0.6rem;">Honest Testimonials Policy</span>
              <h2 style="margin:0 0 0.5rem;font-size:1.35rem;">Real Resident Voices Only</h2>
              <p class="text-sm" style="color:var(--ink-2);margin:0;">
                Namma Stay never publishes fabricated testimonials or invented star ratings. Genuine resident stories will appear here once real residents submit moderated reviews after moving in.
              </p>
            </div>
            <div style="margin-top:1.2rem;display:flex;gap:0.6rem;flex-wrap:wrap;">
              <button type="button" class="btn btn-primary btn-sm" data-nav="/owner">${icon("building")} List Your PG (Free)</button>
              <button type="button" class="btn btn-secondary btn-sm" data-nav="/compare">${icon("compare")} Compare Shortlist</button>
            </div>
          </div>
        </div>
      </div>
    </section>

    ${recent.length ? `
    <section class="section section-alt">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Recently Updated Listings</h2>
            <p>Freshness matters — check last-updated dates before contacting any PG.</p>
          </div>
        </div>
        <div class="pg-grid">
          ${recent.map((pg) => pgCard(pg, { isCompared: compareIds.includes(pg.id), compareFull: compareIds.length >= 4, compareCount: compareIds.length })).join("")}
        </div>
      </div>
    </section>` : ""}
  `;

  root.querySelector("#hero-search-form").addEventListener("submit", (e) => {
    e.preventDefault();
    applySearch({
      q: root.querySelector("#hs-q").value.trim(),
      locality: root.querySelector("#hs-locality").value,
      gender: root.querySelector("#hs-gender").value,
    });
  });

  root.querySelectorAll("[data-quick-loc]").forEach((el) => {
    el.addEventListener("click", () => applySearch({ locality: el.dataset.quickLoc }));
  });
  root.querySelectorAll("[data-quick-lm]").forEach((el) => {
    el.addEventListener("click", () => {
      if (el.dataset.quickLm) applySearch({ landmark_id: el.dataset.quickLm, sort: "distance" });
    });
  });
  root.querySelector("[data-ait-quick-filter]")?.addEventListener("click", () => {
    applySearch({ near_ait: "1", sort: "distance_ait" });
  });
  root.querySelector("#btn-home-retry")?.addEventListener("click", () => renderHomeView(root, ctx));
}

// ==================== 2. SEARCH & FILTERS ====================
export async function renderExploreView(root, ctx) {
  const { meta, filters, setFilters, compareIds } = ctx;
  const localities = meta.localities || [];
  const landmarks = meta.landmarks || [];
  const amenities = meta.amenities || [];
  const cities = meta.cities || ["Bengaluru"];

  const selSharing = (filters.sharing || "").split(",").filter(Boolean);
  const selMeals = (filters.meals || "").split(",").filter(Boolean);
  const selAmenities = (filters.amenities || "").split(",").filter(Boolean);

  root.innerHTML = `
    <div class="container explore-layout">
      <aside class="filter-panel" id="filter-panel" aria-label="Search filters">
        <div class="filter-head">
          <strong style="display:flex;align-items:center;gap:0.4rem;">${icon("filter")} Filters</strong>
          <button type="button" class="btn btn-ghost btn-sm" id="btn-clear-filters">Reset all</button>
        </div>

        <div class="filter-group">
          <label class="filter-label" for="f-q">Keyword</label>
          <input id="f-q" class="input" placeholder="Locality, PG name, landmark..." value="${esc(filters.q || "")}" />
        </div>

        <div class="filter-group">
          <label class="filter-label" for="f-city">City</label>
          <select id="f-city" class="select">
            <option value="Bengaluru" selected>Bengaluru (Karnataka)</option>
          </select>
        </div>

        <div class="filter-group" style="background:var(--brand-tint);padding:0.7rem;border-radius:10px;border:1px solid #c9e1dc;">
          <label class="check-item" style="font-weight:700;color:var(--brand);">
            <input type="checkbox" id="f-near-ait" ${filters.near_ait === "1" ? "checked" : ""} />
            Near Acharya Institute (AIT)
          </label>
          <div style="margin-top:0.45rem;">
            <select id="f-ait-radius" aria-label="Distance radius from AIT" class="select" style="font-size:0.82rem;padding:0.35rem 0.55rem;">
              <option value="" ${!filters.max_ait_km ? "selected" : ""}>Default radius (≤ 5 km)</option>
              <option value="1" ${filters.max_ait_km === "1" ? "selected" : ""}>Within 1 km</option>
              <option value="2" ${filters.max_ait_km === "2" ? "selected" : ""}>Within 2 km</option>
              <option value="3" ${filters.max_ait_km === "3" ? "selected" : ""}>Within 3 km</option>
              <option value="5" ${filters.max_ait_km === "5" ? "selected" : ""}>Within 5 km</option>
            </select>
          </div>
          <a href="#/acharya-institute" data-nav="/acharya-institute" class="text-xs" style="display:inline-block;margin-top:0.35rem;font-weight:600;">Open AIT Landing Page →</a>
        </div>

        <div class="filter-group">
          <label class="filter-label" for="f-locality">Locality</label>
          <select id="f-locality" class="select">
            <option value="">All Localities</option>
            ${localities.map((l) => `<option value="${esc(l.name)}" ${filters.locality === l.name ? "selected" : ""}>${esc(l.name)}</option>`).join("")}
          </select>
        </div>

        <div class="filter-group">
          <label class="filter-label" for="f-landmark">Near College / Office / Metro</label>
          <select id="f-landmark" class="select">
            <option value="">Any location</option>
            ${landmarks.map((lm) => `<option value="${lm.id}" ${String(filters.landmark_id || "") === String(lm.id) ? "selected" : ""}>${esc(lm.name)} (${esc(lm.type)})</option>`).join("")}
          </select>
        </div>

        <div class="filter-group">
          <span class="filter-label">Monthly Rent Budget (₹)</span>
          <div class="form-row">
            <input id="f-min-rent" aria-label="Minimum monthly rent in rupees" class="input" type="number" min="0" step="500" placeholder="Min" value="${esc(filters.min_rent || "")}" />
            <input id="f-max-rent" aria-label="Maximum monthly rent in rupees" class="input" type="number" min="0" step="500" placeholder="Max" value="${esc(filters.max_rent || "")}" />
          </div>
        </div>

        <div class="filter-group">
          <label class="filter-label" for="f-gender">Category</label>
          <select id="f-gender" class="select">
            <option value="">All Categories</option>
            <option value="boys" ${filters.gender === "boys" ? "selected" : ""}>Boys PG</option>
            <option value="girls" ${filters.gender === "girls" ? "selected" : ""}>Girls PG</option>
            <option value="unisex" ${filters.gender === "unisex" ? "selected" : ""}>Unisex / Co-Living</option>
            <option value="not_disclosed" ${filters.gender === "not_disclosed" ? "selected" : ""}>Not disclosed</option>
          </select>
        </div>

        <div class="filter-group">
          <span class="filter-label">Sharing Options</span>
          <div class="filter-checks">
            ${[["1", "Single sharing"], ["2", "Double sharing"], ["3", "Triple sharing"], ["4", "Four-sharing"]].map(([v, lbl]) => `
              <label class="check-item"><input type="checkbox" data-f-sharing="${v}" ${selSharing.includes(v) ? "checked" : ""} /> ${lbl}</label>
            `).join("")}
          </div>
        </div>

        <div class="filter-group">
          <span class="filter-label">Food Preferences</span>
          <select id="f-food-inc" class="select" style="margin-bottom:0.5rem;">
            <option value="">Any food plan</option>
            <option value="1" ${filters.food_included === "1" ? "selected" : ""}>Food included</option>
            <option value="0" ${filters.food_included === "0" ? "selected" : ""}>Food not included / separate</option>
          </select>
          <div class="filter-checks">
            ${[["breakfast", "Breakfast"], ["lunch", "Lunch"], ["dinner", "Dinner"]].map(([v, lbl]) => `
              <label class="check-item"><input type="checkbox" data-f-meal="${v}" ${selMeals.includes(v) ? "checked" : ""} /> ${lbl}</label>
            `).join("")}
            <label class="check-item"><input type="checkbox" id="f-veg" ${filters.veg === "1" ? "checked" : ""} /> Vegetarian available</label>
            <label class="check-item"><input type="checkbox" id="f-nonveg" ${filters.non_veg === "1" ? "checked" : ""} /> Non-vegetarian available</label>
          </div>
        </div>

        <div class="filter-group">
          <label class="filter-label" for="f-ver">Listing Status</label>
          <select id="f-ver" class="select">
            <option value="">Any status</option>
            <option value="physically_verified" ${filters.verification_status === "physically_verified" ? "selected" : ""}>Physically Verified</option>
            <option value="owner_confirmed" ${filters.verification_status === "owner_confirmed" ? "selected" : ""}>Owner Confirmed</option>
            <option value="source_listed" ${filters.verification_status === "source_listed" ? "selected" : ""}>Source Listed</option>
            <option value="pending_review" ${filters.verification_status === "pending_review" ? "selected" : ""}>Pending Review</option>
            <option value="needs_update" ${filters.verification_status === "needs_update" ? "selected" : ""}>Needs Update</option>
          </select>
        </div>

        <div class="filter-group">
          <span class="filter-label">Amenities (${amenities.length})</span>
          <div class="filter-checks">
            ${amenities.map((a) => `
              <label class="check-item"><input type="checkbox" data-f-amenity="${esc(a.slug)}" ${selAmenities.includes(a.slug) ? "checked" : ""} /> ${esc(a.label)}</label>
            `).join("")}
          </div>
        </div>

        <button type="button" class="btn btn-primary btn-block" id="btn-apply-filters">Apply Filters</button>
      </aside>

      <section>
        <div class="results-toolbar">
          <div style="display:flex;align-items:center;gap:0.65rem;flex-wrap:wrap;">
            <button type="button" class="btn btn-secondary btn-sm mobile-filter-toggle" id="btn-toggle-filters">${icon("filter")} Filters</button>
            <strong id="results-count">Loading listings...</strong>
            <span id="results-lm-badge"></span>
          </div>
          <div style="display:flex;align-items:center;gap:0.5rem;">
            <label for="f-sort" class="text-xs muted" style="font-weight:600;">Sort by</label>
            <select id="f-sort" class="select" style="width:auto;padding:0.4rem 0.65rem;font-size:0.84rem;">
              <option value="relevance" ${(!filters.sort || filters.sort === "relevance") ? "selected" : ""}>Most relevant</option>
              <option value="distance_ait" ${filters.sort === "distance_ait" ? "selected" : ""}>Nearest to Acharya Institute (AIT)</option>
              <option value="distance_ait_straight" ${filters.sort === "distance_ait_straight" ? "selected" : ""}>Straight-line nearest to AIT</option>
              <option value="lowest_cost" ${filters.sort === "lowest_cost" ? "selected" : ""}>Lowest monthly cost</option>
              <option value="highest_cost" ${filters.sort === "highest_cost" ? "selected" : ""}>Highest monthly cost</option>
              <option value="recently_updated" ${filters.sort === "recently_updated" ? "selected" : ""}>Recently updated</option>
              <option value="distance" ${filters.sort === "distance" ? "selected" : ""}>Nearest to landmark</option>
            </select>
            <button type="button" class="btn btn-soft btn-sm" data-nav="/map">${icon("map")} Map</button>
          </div>
        </div>
        <div id="explore-results-grid">
          <div class="pg-grid">
            ${[1, 2, 3].map(() => `<div class="skeleton" style="height:360px;"></div>`).join("")}
          </div>
        </div>
      </section>
    </div>
  `;

  function collectFilters() {
    const sharing = [...root.querySelectorAll("[data-f-sharing]:checked")].map((i) => i.dataset.fSharing).join(",");
    const meals = [...root.querySelectorAll("[data-f-meal]:checked")].map((i) => i.dataset.fMeal).join(",");
    const ams = [...root.querySelectorAll("[data-f-amenity]:checked")].map((i) => i.dataset.fAmenity).join(",");
    const nearAitChecked = root.querySelector("#f-near-ait").checked;
    const aitRad = root.querySelector("#f-ait-radius").value;
    return {
      q: root.querySelector("#f-q").value.trim(),
      city: root.querySelector("#f-city").value,
      locality: root.querySelector("#f-locality").value,
      landmark_id: root.querySelector("#f-landmark").value,
      near_ait: (nearAitChecked || aitRad) ? "1" : "",
      max_ait_km: aitRad,
      min_rent: root.querySelector("#f-min-rent").value.trim(),
      max_rent: root.querySelector("#f-max-rent").value.trim(),
      gender: root.querySelector("#f-gender").value,
      sharing,
      food_included: root.querySelector("#f-food-inc").value,
      meals,
      veg: root.querySelector("#f-veg").checked ? "1" : "",
      non_veg: root.querySelector("#f-nonveg").checked ? "1" : "",
      verification_status: root.querySelector("#f-ver").value,
      amenities: ams,
      sort: root.querySelector("#f-sort").value,
    };
  }

  async function loadResults(currentFilters) {
    const qs = new URLSearchParams();
    Object.entries(currentFilters).forEach(([k, v]) => { if (v) qs.set(k, v); });
    const grid = root.querySelector("#explore-results-grid");
    const cnt = root.querySelector("#results-count");
    const lmBadge = root.querySelector("#results-lm-badge");

    try {
      const res = await api.get(`/api/pgs?${qs.toString()}`);
      const items = res.items || [];
      cnt.textContent = `${items.length} PG listing${items.length === 1 ? "" : "s"} found`;
      lmBadge.innerHTML = res.meta?.active_landmark
        ? `<span class="badge badge-warning">Distance from ${esc(res.meta.active_landmark.name)}</span>`
        : "";
      if (!items.length) {
        grid.innerHTML = renderEmptyState(
          "No matching PGs found",
          "Try widening your budget, clearing an amenity requirement, or selecting a different locality. We never invent listings to fill empty results.",
          `<button type="button" class="btn btn-primary btn-sm" id="btn-empty-reset">Clear All Filters</button>`
        );
        grid.querySelector("#btn-empty-reset")?.addEventListener("click", () => { setFilters({}); renderExploreView(root, { ...ctx, filters: {} }); });
      } else {
        grid.innerHTML = `<div class="pg-grid">${items.map((pg) => pgCard(pg, { isCompared: ctx.compareIds.includes(pg.id), compareFull: ctx.compareIds.length >= 4, compareCount: ctx.compareIds.length, showAitDistance: currentFilters.near_ait === "1" || currentFilters.sort === "distance_ait" || currentFilters.sort === "distance_ait_straight" })).join("")}</div>`;
      }
    } catch (err) {
      grid.innerHTML = `<div class="callout callout-danger" role="alert">${icon("alert")} <div><strong>Unable to load listings.</strong> ${esc(err.message)} <button type="button" class="btn btn-secondary btn-sm" id="btn-explore-retry" style="margin-left:0.5rem;">Try again</button></div></div>`;
      grid.querySelector("#btn-explore-retry")?.addEventListener("click", () => loadResults(currentFilters));
    }
  }

  const applyNow = () => {
    const next = collectFilters();
    setFilters(next);
    root.querySelector("#filter-panel").classList.remove("open");
    loadResults(next);
  };
  root.querySelector("#btn-apply-filters").addEventListener("click", applyNow);
  ["#f-q", "#f-min-rent", "#f-max-rent"].forEach((sel) => {
    root.querySelector(sel)?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); applyNow(); }
    });
  });
  root.querySelector("#f-sort").addEventListener("change", () => {
    const next = collectFilters();
    setFilters(next);
    loadResults(next);
  });
  root.querySelector("#btn-clear-filters").addEventListener("click", () => {
    setFilters({});
    renderExploreView(root, ctx);
  });
  root.querySelector("#btn-toggle-filters").addEventListener("click", () => {
    root.querySelector("#filter-panel").classList.toggle("open");
  });

  await loadResults(filters);
}

// ==================== 3. MAP EXPLORER ====================
export async function renderMapView(root, ctx) {
  const { meta, navigate } = ctx;
  const landmarks = meta.landmarks || [];
  const localities = meta.localities || [];
  let activeLm = "";

  root.innerHTML = `
    <div class="container">
      <div style="padding-top:1.5rem;display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:1rem;">
        <div>
          <h1 style="margin:0;font-size:1.75rem;">Bengaluru Location Intelligence &amp; Map Explorer</h1>
          <p class="text-sm muted" style="margin:0.2rem 0 0;">Click PG pins to inspect details or measure straight-line distance from Bengaluru colleges, offices, and metro stations. <strong>&copy; OpenStreetMap contributors (ODbL).</strong></p>
        </div>
        <div style="display:flex;align-items:center;gap:0.5rem;">
          <label for="map-lm-select" class="text-xs muted" style="font-weight:600;">Measure from</label>
          <select id="map-lm-select" class="select" style="width:auto;min-width:230px;">
            <option value="">Select college / office / metro...</option>
            ${landmarks.map((lm) => `<option value="${lm.id}">${esc(lm.name)} (${esc(lm.type)})</option>`).join("")}
          </select>
        </div>
      </div>

      <div class="map-page-grid">
        <div class="map-list-pane" id="map-pg-list"></div>
        <div id="map-canvas-wrap"></div>
      </div>

      <section class="detail-section" style="margin-bottom:3rem;">
        <h2>${icon("compass")} Bengaluru Locality Rent Insights</h2>
        <p class="text-xs muted" style="margin:-0.3rem 0 0.85rem;">Average rent figures are computed strictly from real disclosed room prices in each locality. Localities without disclosed rents show <strong>Not disclosed</strong>.</p>
        <div style="overflow-x:auto;">
          <table class="data-table">
            <thead>
              <tr><th>Locality</th><th>Single Sharing (avg.)</th><th>Double Sharing (avg.)</th><th>Triple Sharing (avg.)</th><th>Active Listings</th><th>Action</th></tr>
            </thead>
            <tbody>
              ${localities.map((l) => `
                <tr>
                  <td><strong>${esc(l.name)}</strong><div class="text-xs muted">${esc(l.city)}</div></td>
                  <td class="tabular">${fmtINR(l.avg_single_est)}</td>
                  <td class="tabular">${fmtINR(l.avg_double_est)}</td>
                  <td class="tabular">${fmtINR(l.avg_triple_est)}</td>
                  <td>${l.listing_count}${l.is_demo ? " demo" : ""}</td>
                  <td><button type="button" class="btn btn-soft btn-sm" data-map-loc="${esc(l.name)}">View PGs</button></td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  `;

  let mapCtrl = null;
  let pgs = [];
  let selectedId = null;

  async function refresh() {
    const qs = activeLm ? `?landmark_id=${activeLm}&sort=distance` : "";
    const listEl = root.querySelector("#map-pg-list");
    listEl.innerHTML = `<div class="skeleton" style="height:180px;margin:0.5rem;"></div>`;
    let res;
    try {
      res = await api.get(`/api/pgs${qs}`);
    } catch (err) {
      listEl.innerHTML = `<div class="callout callout-danger" role="alert" style="margin:0.5rem;">${icon("alert")} <div><strong>Could not load map listings.</strong> ${esc(err.message)} <button type="button" class="btn btn-secondary btn-sm" id="btn-map-retry" style="margin-left:0.4rem;">Retry</button></div></div>`;
      listEl.querySelector("#btn-map-retry")?.addEventListener("click", refresh);
      return;
    }
    pgs = res.items || [];
    if (!selectedId && pgs.length) selectedId = pgs[0].id;

    listEl.innerHTML = pgs.length ? pgs.map((pg) => `
      <div class="map-pg-item ${Number(pg.id) === Number(selectedId) ? "active" : ""}" data-list-pg="${pg.id}">
        <div style="display:flex;justify-content:space-between;gap:0.5rem;align-items:flex-start;">
          <strong style="font-size:0.9rem;">${esc(pg.name)}</strong>
          ${pg.distance_km != null ? `<span class="badge badge-warning">~${pg.distance_km} km straight-line</span>` : ""}
        </div>
        <div class="text-xs muted" style="display:flex;gap:0.35rem;flex-wrap:wrap;align-items:center;margin-top:0.15rem;">
          <span>${esc(pg.locality)} · ${esc(genderLabel(pg.gender_category))}</span>
          ${geoConfidenceBadge(pg)}
        </div>
        <div style="margin-top:0.35rem;display:flex;justify-content:space-between;align-items:center;" class="text-xs">
          <span class="tabular" style="font-weight:700;color:var(--brand);">Rent ${fmtINR(pg.pricing?.min_rent)}/mo</span>
          <span>Est. ${pg.pricing?.estimated_monthly_total != null ? fmtINR(pg.pricing.estimated_monthly_total) + "/mo" + (pg.pricing.is_partial ? " (partial)" : "") : "Not disclosed"}</span>
        </div>
      </div>
    `).join("") : `<div class="text-sm muted" style="padding:1rem;">No approved listings available on the map yet.</div>`;

    listEl.querySelectorAll("[data-list-pg]").forEach((el) => {
      el.addEventListener("click", () => {
        selectedId = Number(el.dataset.listPg);
        listEl.querySelectorAll(".map-pg-item").forEach((c) => c.classList.toggle("active", Number(c.dataset.listPg) === selectedId));
        if (mapCtrl) mapCtrl.selectPg(selectedId);
      });
    });

    mapCtrl = renderInteractiveMap(root.querySelector("#map-canvas-wrap"), {
      pgs,
      landmarks,
      localities,
      selectedPgId: selectedId,
      activeLandmarkId: activeLm || null,
      height: "580px",
      onSelectPg: (pid) => {
        selectedId = pid;
        listEl.querySelectorAll(".map-pg-item").forEach((c) => c.classList.toggle("active", Number(c.dataset.listPg) === selectedId));
      },
      onOpenPg: (pid) => {
        const found = pgs.find((p) => p.id === pid);
        if (found) navigate(`/pg/${found.slug}`);
      },
    });
  }

  root.querySelector("#map-lm-select").addEventListener("change", (e) => {
    activeLm = e.target.value;
    refresh();
  });
  root.querySelectorAll("[data-map-loc]").forEach((b) => {
    b.addEventListener("click", () => ctx.applySearch({ locality: b.dataset.mapLoc }));
  });

  await refresh();
}

// ==================== 4. PG DETAIL PAGE ====================
export async function renderPgDetailView(root, ctx, slugOrId) {
  root.innerHTML = `<div class="container" style="padding:2rem 0;"><div class="skeleton" style="height:400px;"></div></div>`;
  let pg;
  try {
    const res = await api.get(`/api/pgs/${encodeURIComponent(slugOrId)}`);
    pg = res.item;
  } catch (err) {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("PG listing not found", err.message, `<button class="btn btn-primary" data-nav="/explore">Browse All PGs</button>`)}</div>`;
    return;
  }

  if (ctx.setActivePg) ctx.setActivePg({ id: pg.id, name: pg.name });

  const { photos: imgs, isSample: isSamplePhotos, isAreaPhoto, areaAnchor } = resolvePgPhotos(pg);
  const hasPhotos = imgs.length > 0;
  const meals = [
    pg.meals_breakfast ? "Breakfast" : null,
    pg.meals_lunch ? "Lunch" : null,
    pg.meals_dinner ? "Dinner" : null,
  ].filter(Boolean);
  const diet = [
    pg.veg_available ? "Vegetarian" : null,
    pg.non_veg_available ? "Non-vegetarian" : null,
  ].filter(Boolean);

  const baseRoomId = pg.pricing?.base_room_id;
  const fieldSources = Array.isArray(pg.field_sources) ? pg.field_sources : [];

  root.innerHTML = `
    <div class="container detail-page">
      <nav class="breadcrumb" aria-label="Breadcrumb">
        <a href="#/" data-nav="/">Home</a> <span aria-hidden="true">/</span>
        <a href="#/explore" data-nav="/explore">Explore PGs</a> <span aria-hidden="true">/</span>
        <span>${esc(pg.locality)}</span> <span aria-hidden="true">/</span>
        <strong style="color:var(--ink);" aria-current="page">${esc(pg.name)}</strong>
      </nav>

      <div class="detail-header-row">
        <div>
          <div class="detail-badge-row">
            ${pg.is_demo ? `<span class="badge badge-demo">Demo Listing</span>` : ""}
            ${pg.is_featured ? `<span class="badge badge-featured">${esc(pg.featured_label || "Featured")}</span>` : ""}
            <span class="badge badge-neutral">${esc(genderLabel(pg.gender_category))}</span>
            ${verificationBadge(pg.verification_status, pg.is_demo)}
            <span class="badge badge-neutral">Owner: ${esc(ownerConfirmationLabel(pg.owner_confirmation_status))}</span>
          </div>
          <h1 class="detail-title">${esc(pg.name)}</h1>
          <div class="detail-address">
            ${icon("pin")} <span>${esc(pg.address || `Address not disclosed · ${pg.locality}, Bengaluru`)}</span>
          </div>
        </div>
        <div class="detail-meta-right">
          <div class="text-xs muted detail-updated">${icon("clock")} <span>Last checked: <strong>${fmtDate(pg.source_last_checked_at || pg.last_updated_at)}</strong></span></div>
        </div>
      </div>

      <!-- Gallery (owner-submitted photos, or real locality neighbourhood photo + labeled sample interiors) -->
      ${hasPhotos ? `
      <div class="detail-gallery" role="region" aria-label="${isAreaPhoto ? "Neighbourhood and sample photographs" : (isSamplePhotos ? "Sample illustrative photographs" : "Property photographs")}">
        <button type="button" class="gallery-main" data-lightbox="${esc(imgs[0])}" aria-label="View full ${isAreaPhoto && areaAnchor ? `${esc(areaAnchor.label)} area photo` : `photo 1 of ${esc(pg.name)}`}">
          <img src="${esc(imgs[0])}" alt="${esc(isAreaPhoto && areaAnchor ? `${areaAnchor.label} neighbourhood near ${pg.name}` : `${pg.name} main photo`)}" />
        </button>
        <div class="gallery-side">
          <button type="button" class="gallery-thumb" data-lightbox="${esc(imgs[1] || imgs[0])}" aria-label="View full ${isSamplePhotos ? "sample " : ""}photo 2 of ${esc(pg.name)}">
            <img src="${esc(imgs[1] || imgs[0])}" alt="${esc(pg.name)} ${isSamplePhotos ? "sample interior photo" : "interior photo"}" />
          </button>
          <button type="button" class="gallery-thumb" data-lightbox="${esc(imgs[2] || imgs[0])}" aria-label="View full ${isSamplePhotos ? "sample " : ""}photo 3 of ${esc(pg.name)}">
            <img src="${esc(imgs[2] || imgs[0])}" alt="${esc(pg.name)} ${isSamplePhotos ? "sample common area photo" : "common area photo"}" />
          </button>
        </div>
      </div>
      ${isAreaPhoto && areaAnchor
        ? `<div class="text-xs muted" style="margin:-0.85rem 0 1.25rem;display:flex;flex-wrap:wrap;align-items:center;gap:0.4rem;"><span class="badge badge-sample">Area · ${esc(areaAnchor.label)}</span><span>Main photo: real <a href="${esc(areaAnchor.sourceUrl)}" target="_blank" rel="noopener noreferrer">Wikimedia Commons</a> photo (${esc(areaAnchor.license)}) matched to this listing's live Bengaluru location. Side thumbnails are illustrative sample PG interiors until owner submits photos.</span></div>`
        : (isSamplePhotos
          ? `<div class="text-xs muted" style="margin:-0.85rem 0 1.25rem;"><span class="badge badge-sample" style="margin-right:0.4rem;">Sample Photos</span>Illustrative demo photos only — actual property photographs have not been submitted by the owner yet.</div>`
          : (pg.photo_rights_note ? `<div class="text-xs muted" style="margin:-0.85rem 0 1.25rem;">Photo rights: ${esc(pg.photo_rights_note)}</div>` : ""))}
      ` : `
      <div class="detail-no-photo" role="region" aria-label="No photographs available">
        ${icon("building")}
        <strong>Property photographs: Not disclosed</strong>
        <span class="text-xs muted">Namma Stay displays only owner-submitted or rights-cleared photos — never stock stand-ins on real listings.</span>
      </div>
      `}

      <div class="detail-grid">
        <div>
          <!-- Overview & Source Provenance -->
          <section class="detail-section" aria-labelledby="sec-about">
            <h2 id="sec-about">About, Source &amp; Verification</h2>
            <p class="detail-body-copy">${esc(pg.description || "Detailed property description has not been disclosed by the source or owner yet.")}</p>
            ${(pg.near_ait || (pg.distance_from_ait_km != null && pg.distance_from_ait_km <= 5.5)) ? `
              <div class="ait-dist-card">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;">
                  <strong style="font-size:0.9rem;color:var(--brand);">${icon("compass")} Distance from Acharya Institute of Technology (Soladevanahalli)</strong>
                  <a href="#/acharya-institute" data-nav="/acharya-institute" class="text-xs" style="font-weight:600;">View AIT Collection →</a>
                </div>
                <div class="ait-dist-grid">
                  <div class="ait-dist-metric">
                    <div class="label">Walking Route</div>
                    <strong class="tabular">${pg.ait_walking_distance_km != null ? `${pg.ait_walking_distance_km} km` : "Not disclosed"}</strong>
                    <div class="text-xs muted">${pg.ait_walking_duration_min != null ? `~${pg.ait_walking_duration_min} min walk` : "Route unavailable"}</div>
                  </div>
                  <div class="ait-dist-metric">
                    <div class="label">Driving Route</div>
                    <strong class="tabular">${pg.ait_driving_distance_km != null ? `${pg.ait_driving_distance_km} km` : "Not disclosed"}</strong>
                    <div class="text-xs muted">${pg.ait_driving_duration_min != null ? `~${pg.ait_driving_duration_min} min drive` : "Route unavailable"}</div>
                  </div>
                  <div class="ait-dist-metric">
                    <div class="label">Straight-Line</div>
                    <strong class="tabular">${pg.distance_from_ait_km != null ? `${pg.distance_from_ait_km} km` : "Not disclosed"}</strong>
                    <div class="text-xs muted">Haversine from AIT pin</div>
                  </div>
                </div>
                ${pg.ait_route_source ? `<div class="text-xs muted" style="margin-top:0.45rem;">Route source: ${esc(pg.ait_route_source)}${pg.ait_route_checked_at ? ` · Checked ${fmtDate(pg.ait_route_checked_at)}` : ""}</div>` : ""}
              </div>
            ` : ""}
            <div class="callout callout-info" style="margin-top:1rem;">
              ${icon("shield")}
              <div class="text-xs">
                <strong>Verification Status — ${esc(pg.verification_status.replace(/_/g, " ").toUpperCase())}:</strong>
                ${esc(verificationExplanation(pg.verification_status))}
                ${pg.verification_notes ? `<div style="margin-top:0.25rem;">${esc(pg.verification_notes)}</div>` : ""}
                ${pg.verified_at ? `<div>Physically verified timestamp: ${fmtDate(pg.verified_at)}</div>` : ""}
                <details style="margin-top:0.45rem;">
                  <summary style="cursor:pointer;font-weight:600;color:var(--brand);">What do these verification statuses mean?</summary>
                  <ul style="margin:0.35rem 0 0;padding-left:1.1rem;display:flex;flex-direction:column;gap:0.25rem;">
                    ${VERIFICATION_GUIDE.map((g) => `<li><strong>${esc(g.label)}:</strong> ${esc(g.meaning)}</li>`).join("")}
                  </ul>
                </details>
              </div>
            </div>
            <div class="source-meta-grid">
              <div class="source-meta-item">
                <div class="label">Source</div>
                <strong>${esc(pg.source_name || "Not disclosed")}</strong>
                ${pg.source_url ? `<div><a href="${esc(pg.source_url)}" target="_blank" rel="noopener noreferrer" class="text-xs">Open original record ↗</a></div>` : ""}
              </div>
              <div class="source-meta-item">
                <div class="label">Source Last Checked</div>
                <strong>${fmtDate(pg.source_last_checked_at || pg.last_updated_at)}</strong>
              </div>
              <div class="source-meta-item">
                <div class="label">Owner Confirmation</div>
                <strong>${esc(ownerConfirmationLabel(pg.owner_confirmation_status))}</strong>
              </div>
              <div class="source-meta-item">
                <div class="label">Location Pin Confidence</div>
                <div style="margin-top:0.2rem;">${geoConfidenceBadge(pg)}</div>
                <div class="text-xs muted tabular" style="margin-top:0.15rem;">${Number(pg.lat).toFixed(5)}, ${Number(pg.lng).toFixed(5)}</div>
              </div>
            </div>
            ${pg.license_attribution ? `<p class="text-xs muted" style="margin:0.7rem 0 0;"><strong>Attribution:</strong> ${esc(pg.license_attribution)}</p>` : ""}
            ${fieldSources.length ? `
              <details style="margin-top:0.85rem;">
                <summary class="text-xs" style="cursor:pointer;font-weight:600;color:var(--brand);">View field-level source provenance (${fieldSources.length} fields)</summary>
                <div style="overflow-x:auto;margin-top:0.5rem;">
                  <table class="data-table">
                    <thead><tr><th>Field</th><th>Source</th><th>Basis</th><th>Checked</th></tr></thead>
                    <tbody>
                      ${fieldSources.map((fs) => `
                        <tr>
                          <td><code>${esc(fs.field_name)}</code></td>
                          <td>${fs.source_url ? `<a href="${esc(fs.source_url)}" target="_blank" rel="noopener noreferrer">${esc(fs.source_name)}</a>` : esc(fs.source_name)}</td>
                          <td class="text-xs">${esc(fs.confidence.replace(/_/g, " "))}</td>
                          <td class="text-xs">${fmtDate(fs.fetched_at)}</td>
                        </tr>
                      `).join("")}
                    </tbody>
                  </table>
                </div>
              </details>
            ` : ""}
          </section>

          <!-- Rooms -->
          <section class="detail-section" aria-labelledby="sec-rooms">
            <div class="detail-sec-head">
              <h2 id="sec-rooms" style="margin:0;">Room Types &amp; Base Monthly Rent</h2>
              <span class="text-xs muted">${(pg.rooms || []).length} option${(pg.rooms || []).length === 1 ? "" : "s"} listed</span>
            </div>
            ${(pg.rooms || []).length ? `
            <p class="text-xs muted" style="margin:0.25rem 0 0.85rem;">
              The highlighted room is used to calculate the estimated monthly total shown in the cost breakdown.
            </p>
            <div class="room-table-wrap">
              <table class="data-table room-table" aria-label="Room types and monthly base rents">
                <thead>
                  <tr>
                    <th scope="col">Room Type</th>
                    <th scope="col">Occupancy / Sharing</th>
                    <th scope="col">AC</th>
                    <th scope="col">Bathroom</th>
                    <th scope="col">Base Rent</th>
                    <th scope="col">Availability</th>
                  </tr>
                </thead>
                <tbody>
                  ${(pg.rooms || []).map((r) => {
                    const isBase = baseRoomId != null ? Number(r.id) === Number(baseRoomId) : false;
                    const acText = r.ac_type === "ac" ? "AC" : (r.ac_type === "both" ? "AC / Non-AC" : (r.ac_type === "non_ac" ? "Non-AC" : "Not disclosed"));
                    const bathText = r.bathroom_type === "attached" ? "Attached" : (r.bathroom_type === "common" ? "Common" : (r.bathroom_type === "both" ? "Attached / Common" : "Not disclosed"));
                    const availText = r.available_beds != null
                      ? `${r.available_beds} bed${Number(r.available_beds) === 1 ? "" : "s"}${r.availability_status ? ` · ${r.availability_status}` : ""}`
                      : (r.availability_status && r.availability_status !== "not_disclosed" ? r.availability_status : "Not disclosed");
                    return `
                      <tr class="${isBase ? "room-row-estimated" : ""}">
                        <td data-label="Room Type">
                          <div class="room-type-cell">
                            <strong>${esc(r.room_type)}</strong>
                            ${isBase ? `<span class="badge badge-success">Used in estimate</span>` : ""}
                          </div>
                        </td>
                        <td data-label="Occupancy / Sharing">${esc(sharingLabel(r.sharing_count))}</td>
                        <td data-label="AC">${esc(acText)}</td>
                        <td data-label="Bathroom">${esc(bathText)}</td>
                        <td data-label="Base Rent" class="tabular"><strong>${r.monthly_rent != null ? `${fmtINR(r.monthly_rent)}/mo` : "Not disclosed"}</strong></td>
                        <td data-label="Availability" class="text-xs muted">${esc(availText)}</td>
                      </tr>
                    `;
                  }).join("")}
                </tbody>
              </table>
            </div>
            ` : `
            <div class="callout callout-warn" style="margin-top:0.75rem;">
              ${icon("alert")}
              <span class="text-sm">Room types, sharing options, monthly rents, and live availability are <strong>Not disclosed</strong> by the current source. Confirm directly with the property before visiting.</span>
            </div>
            `}
            <p class="text-xs muted" style="margin:0.85rem 0 0;"><strong>Furnishing:</strong> ${esc(pg.furnishing || "Not disclosed")}</p>
          </section>

          <!-- Food -->
          <section class="detail-section" aria-labelledby="sec-food">
            <h2 id="sec-food">${icon("utensils")} Food Details</h2>
            <div class="food-summary-grid">
              <div class="amenity-tile"><span class="muted">Plan:</span> <strong>${esc(foodSummary(pg))}</strong></div>
              <div class="amenity-tile"><span class="muted">Meals:</span> <strong>${meals.length ? esc(meals.join(", ")) : "Not disclosed"}</strong></div>
              <div class="amenity-tile"><span class="muted">Diet:</span> <strong>${diet.length ? esc(diet.join(" / ")) : "Not disclosed"}</strong></div>
            </div>
            <p class="text-sm muted" style="margin:0;">${esc(pg.food_notes || "No additional food notes disclosed.")}</p>
          </section>

          <!-- Amenities -->
          <section class="detail-section" aria-labelledby="sec-amenities">
            <h2 id="sec-amenities">Amenities (${(pg.amenities || []).length} listed)</h2>
            <div class="amenities-grid">
              ${(pg.amenities || []).map((a) => `<div class="amenity-tile">${icon("check")} <span>${esc(a.label)}</span></div>`).join("") || `<span class="muted text-sm">Not disclosed</span>`}
            </div>
          </section>

          <!-- Rules -->
          <section class="detail-section" aria-labelledby="sec-rules">
            <h2 id="sec-rules">Rules, Curfew &amp; Policies</h2>
            <table class="pricing-table rules-table" aria-label="Property rules and policies">
              <tbody>
                <tr><td class="muted">Curfew timings</td><td>${esc(pg.curfew_policy || "Not disclosed")}</td></tr>
                <tr><td class="muted">Visitor policy</td><td>${esc(pg.visitor_policy || "Not disclosed")}</td></tr>
                <tr><td class="muted">Cancellation / refund</td><td>${esc(pg.refund_policy || "Not disclosed")}</td></tr>
                <tr><td class="muted">Additional rules</td><td>${esc(pg.rules_text || "Not disclosed")}</td></tr>
              </tbody>
            </table>
          </section>

          <!-- Nearby Location Intelligence -->
          <section class="detail-section" aria-labelledby="sec-location">
            <h2 id="sec-location">${icon("map")} Location &amp; Nearby Essentials</h2>
            <div id="detail-map-wrap" style="margin-bottom:1rem;"></div>
            <p class="text-xs muted" style="margin:0 0 0.6rem;">Straight-line estimates from recorded listing coordinates (${pg.geo_validated ? "verified pin" : "approximate locality/landmark pin — not verified"}) — confirm actual commute time before deciding.</p>
            <div style="overflow-x:auto;">
              <table class="data-table" aria-label="Nearby colleges, offices, metro stations, and essentials">
                <thead><tr><th scope="col">Landmark</th><th scope="col">Type</th><th scope="col">Distance (est.)</th></tr></thead>
                <tbody>
                  ${(pg.nearby_landmarks || []).map((lm) => `
                    <tr>
                      <td><strong>${esc(lm.name)}</strong></td>
                      <td><span class="badge badge-neutral">${esc(lm.type)}</span></td>
                      <td class="tabular">~${lm.distance_km} km</td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
          </section>

          <!-- Reviews & Ratings -->
          <section class="detail-section" id="reviews-section" aria-labelledby="sec-reviews">
            <div class="detail-sec-head" style="margin-bottom:0.85rem;">
              <h2 id="sec-reviews" style="margin:0;">Reviews &amp; Ratings</h2>
              <button type="button" class="btn btn-soft btn-sm" id="btn-write-review">Write a Review</button>
            </div>
            ${pg.ratings?.count > 0 ? `
              <div class="grid-2" style="margin-bottom:1.1rem;align-items:center;">
                <div style="text-align:center;padding:1rem;background:var(--surface-alt);border-radius:14px;">
                  <div style="font-size:2.4rem;font-weight:800;color:var(--brand);line-height:1;">${pg.ratings.overall}</div>
                  <div class="text-xs muted" style="margin-top:0.3rem;">${pg.ratings.count} review(s)${pg.ratings.demo_count ? " · includes labeled demo sample" : ""}</div>
                </div>
                <div>${renderRatingBars(pg.ratings)}</div>
              </div>
              <div style="display:flex;flex-direction:column;gap:0.75rem;">
                ${(pg.reviews || []).map((rv) => `
                  <div style="border:1px solid var(--border);border-radius:12px;padding:0.9rem;">
                    <div style="display:flex;justify-content:space-between;gap:0.5rem;flex-wrap:wrap;">
                      <div>
                        <strong>${esc(rv.reviewer_name)}</strong>
                        ${rv.is_demo ? `<span class="badge badge-demo" style="margin-left:0.35rem;">Demo Sample</span>` : ""}
                        ${rv.stay_duration ? `<span class="text-xs muted"> · Stay: ${esc(rv.stay_duration)}</span>` : ""}
                      </div>
                      <span style="display:inline-flex;align-items:center;gap:0.25rem;font-weight:700;">${icon("star")} ${rv.overall_rating}</span>
                    </div>
                    <p class="text-sm" style="margin:0.45rem 0;color:var(--ink-2);">${esc(rv.comment)}</p>
                    <div style="display:flex;justify-content:space-between;align-items:center;" class="text-xs muted">
                      <span>${fmtDate(rv.created_at)}</span>
                      <button type="button" class="btn-ghost text-xs" style="border:none;padding:0;" data-report-review="${rv.id}" data-report-label="${esc(rv.reviewer_name)}">Report</button>
                    </div>
                  </div>
                `).join("")}
              </div>
            ` : `
              <div class="callout callout-info">
                ${icon("alert")}
                <span class="text-sm">No reviews yet for this listing. Namma Stay never fabricates reviews or ratings. Stayed here? Share an honest review!</span>
              </div>
            `}

            <div id="review-form-wrap" hidden style="margin-top:1.1rem;border-top:1px solid var(--border);padding-top:1rem;">
              <h3 style="margin:0 0 0.65rem;font-size:1rem;">Submit Your Review</h3>
              <form id="pg-review-form" style="display:flex;flex-direction:column;gap:0.75rem;">
                <div class="form-row-3">
                  ${[["cleanliness", "Cleanliness"], ["food_quality", "Food Quality"], ["safety", "Safety"], ["staff_behaviour", "Staff Behaviour"], ["facilities", "Facilities"], ["value_for_money", "Value for Money"]].map(([k, lbl]) => `
                    <div class="field">
                      <label for="rv-${k}">${lbl} (1-5)</label>
                      <select id="rv-${k}" class="select">
                        <option value="5">5 — Excellent</option>
                        <option value="4" selected>4 — Good</option>
                        <option value="3">3 — Average</option>
                        <option value="2">2 — Poor</option>
                        <option value="1">1 — Very Poor</option>
                      </select>
                    </div>
                  `).join("")}
                </div>
                <div class="field">
                  <label for="rv-duration">Stay duration (optional)</label>
                  <input id="rv-duration" class="input" placeholder="e.g. 6 months" />
                </div>
                <div class="field">
                  <label for="rv-comment">Your honest experience (min 10 characters)</label>
                  <textarea id="rv-comment" class="textarea" required minlength="10" placeholder="Comment on actual costs vs advertised, food quality, cleanliness, safety..."></textarea>
                </div>
                <div class="text-xs muted">All submitted reviews go through moderation before being published.</div>
                <button type="submit" class="btn btn-primary" style="align-self:flex-start;">Submit for Moderation</button>
              </form>
            </div>
          </section>
        </div>

        <!-- Sticky Pricing Sidebar -->
        <aside aria-label="Monthly cost breakdown and actions">
          ${pricingBreakdownCard(pg, { isCompared: ctx.compareIds.includes(pg.id), compareFull: ctx.compareIds.length >= 4, compareCount: ctx.compareIds.length })}
        </aside>
      </div>
    </div>
  `;

  // Embedded map
  renderInteractiveMap(root.querySelector("#detail-map-wrap"), {
    pgs: [pg],
    landmarks: pg.nearby_landmarks || [],
    localities: ctx.meta.localities || [],
    selectedPgId: pg.id,
    height: "280px",
  });

  // Lightbox
  root.querySelectorAll("[data-lightbox]").forEach((el) => {
    el.addEventListener("click", () => openLightbox(el.dataset.lightbox, pg.name));
  });

  // Report PG
  root.querySelector("[data-report-pg]")?.addEventListener("click", () => {
    ctx.requireAuthThen(() => {
      openReportModal({ targetType: "pg", targetId: pg.id, targetLabel: pg.name });
    }, "Please log in to submit a report.");
  });

  // Report Review
  root.querySelectorAll("[data-report-review]").forEach((btn) => {
    btn.addEventListener("click", () => {
      ctx.requireAuthThen(() => {
        openReportModal({ targetType: "review", targetId: Number(btn.dataset.reportReview), targetLabel: `Review by ${btn.dataset.reportLabel}` });
      }, "Please log in to report a review.");
    });
  });

  // Write review (guest-gated with pending action preserved!)
  root.querySelector("#btn-write-review")?.addEventListener("click", () => {
    ctx.requireAuthThen(() => {
      const wrap = root.querySelector("#review-form-wrap");
      wrap.hidden = false;
      wrap.scrollIntoView({ behavior: "smooth", block: "center" });
    }, "Log in to submit an honest review for this PG.");
  });

  root.querySelector("#pg-review-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api.post(`/api/pgs/${pg.id}/reviews`, {
        cleanliness: root.querySelector("#rv-cleanliness").value,
        food_quality: root.querySelector("#rv-food_quality").value,
        safety: root.querySelector("#rv-safety").value,
        staff_behaviour: root.querySelector("#rv-staff_behaviour").value,
        facilities: root.querySelector("#rv-facilities").value,
        value_for_money: root.querySelector("#rv-value_for_money").value,
        stay_duration: root.querySelector("#rv-duration").value,
        comment: root.querySelector("#rv-comment").value,
      });
      showToast(res.message, "success");
      root.querySelector("#pg-review-form").reset();
      root.querySelector("#review-form-wrap").hidden = true;
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

// ==================== 5. COMPARE VIEW ====================
export async function renderCompareView(root, ctx) {
  const { compareIds, meta, toggleCompare, clearCompare } = ctx;
  const landmarks = meta.landmarks || [];

  if (!compareIds.length) {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState(
      "Your comparison list is empty",
      "Add up to 4 PGs using the 'Compare' button on any listing card to compare real monthly costs, deposits, food, amenities, and distances side by side.",
      `<button type="button" class="btn btn-primary" data-nav="/explore">Explore PGs to Compare</button>`
    )}</div>`;
    return;
  }

  let lmId = "";
  let diffOnly = false;

  async function loadAndRender() {
    const ids = ctx.compareIds;
    if (!ids.length) {
      root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState(
        "Your comparison list is empty",
        "Add up to 4 PGs using the 'Compare' button on any listing card to compare real monthly costs, deposits, food, amenities, and distances side by side.",
        `<button type="button" class="btn btn-primary" data-nav="/explore">Explore PGs to Compare</button>`
      )}</div>`;
      return;
    }
    const qs = `ids=${ids.join(",")}${lmId ? `&landmark_id=${lmId}` : ""}`;
    let res;
    try {
      res = await api.get(`/api/compare?${qs}`);
    } catch (err) {
      root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Unable to load comparison", err.message, `<button type="button" class="btn btn-primary btn-sm" id="btn-cmp-retry">Try again</button>`)}</div>`;
      root.querySelector("#btn-cmp-retry")?.addEventListener("click", loadAndRender);
      return;
    }
    const items = res.items || [];
    const hl = res.highlights || {};

    const allAmenities = [...new Set(items.flatMap((p) => (p.amenities || []).map((a) => a.label)))].sort();

    const rows = [
      {
        label: "Base Rent (lowest room)",
        vals: items.map((p) => ({
          txt: fmtINR(p.pricing?.min_rent),
          win: p.id === hl.lowest_rent_id,
        })),
      },
      {
        label: "Est. Monthly Total",
        vals: items.map((p) => ({
          txt: p.pricing?.estimated_monthly_total != null
            ? `${fmtINR(p.pricing.estimated_monthly_total)}/mo${p.pricing.is_partial ? " (partial)" : ""}`
            : "Not disclosed",
          win: p.id === hl.lowest_estimated_total_id,
        })),
      },
      {
        label: "Security Deposit",
        vals: items.map((p) => ({
          txt: fmtINR(p.pricing?.security_deposit),
          win: p.id === hl.lowest_deposit_id,
        })),
      },
      {
        label: "One-Time Charges",
        vals: items.map((p) => ({ txt: fmtINR(p.pricing?.one_time_charges) })),
      },
      {
        label: "Cost Transparency",
        vals: items.map((p) => ({ txt: disclosureBadge(p.pricing).text })),
      },
      {
        label: "Estimate Basis Room",
        vals: items.map((p) => ({ txt: p.pricing?.base_room_type || p.pricing?.base_sharing_label || "Not disclosed" })),
      },
      {
        label: "Category",
        vals: items.map((p) => ({ txt: genderLabel(p.gender_category) })),
      },
      {
        label: "Food Plan",
        vals: items.map((p) => ({ txt: foodSummary(p) })),
      },
      {
        label: "Sharing Options",
        vals: items.map((p) => ({ txt: (p.sharing_options || []).map((s) => sharingLabel(s)).join(", ") || "Not disclosed" })),
      },
      {
        label: "Furnishing",
        vals: items.map((p) => ({ txt: p.furnishing || "Not disclosed" })),
      },
      {
        label: "Locality",
        vals: items.map((p) => ({ txt: `${p.locality}, ${p.city}` })),
      },
      ...(lmId ? [{
        label: `Distance from ${res.landmark?.name || "Landmark"}`,
        vals: items.map((p) => ({
          txt: p.distance_km != null ? `~${p.distance_km} km est.` : "N/A",
          win: p.id === hl.nearest_id,
        })),
      }] : []),
      {
        label: "Listing Status",
        vals: items.map((p) => ({ html: verificationBadge(p.verification_status, p.is_demo) })),
      },
      {
        label: "Location Pin Confidence",
        vals: items.map((p) => ({ html: geoConfidenceBadge(p), raw: p.geo_validated ? "verified" : "approx" })),
      },
      {
        label: "Owner Confirmation",
        vals: items.map((p) => ({ txt: ownerConfirmationLabel(p.owner_confirmation_status) })),
      },
      {
        label: "Data Source",
        vals: items.map((p) => ({ txt: p.source_name || "Not disclosed" })),
      },
      {
        label: "Ratings",
        vals: items.map((p) => ({
          txt: p.ratings?.count ? `${p.ratings.overall}/5 (${p.ratings.count}${p.ratings.demo_count ? " demo" : ""})` : "No reviews yet",
        })),
      },
      {
        label: "Last Updated",
        vals: items.map((p) => ({ txt: fmtDate(p.last_updated_at) })),
      },
      {
        label: "Curfew Policy",
        vals: items.map((p) => ({ txt: p.curfew_policy || "Not disclosed" })),
      },
      ...allAmenities.map((am) => ({
        label: am,
        vals: items.map((p) => {
          const has = (p.amenities || []).some((a) => a.label === am);
          return { html: has ? `<span style="color:var(--ok);font-weight:700;">✓ Yes</span>` : `<span class="muted">— No</span>`, raw: has ? "1" : "0" };
        }),
      })),
    ];

    const visibleRows = rows.filter((row) => {
      if (!diffOnly) return true;
      const sigs = row.vals.map((v) => v.raw ?? v.txt ?? v.html ?? "");
      return new Set(sigs).size > 1;
    });

    root.innerHTML = `
      <div class="container" style="padding:1.75rem 0 4rem;">
        <div class="dash-header">
          <div>
            <h1 style="margin:0;font-size:1.8rem;">Side-by-Side PG Comparison</h1>
            <p class="text-sm muted" style="margin:0.2rem 0 0;">Strictly organic comparison — featured or paid placements never alter highlights or rankings.</p>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:0.5rem;align-items:center;">
            <select id="cmp-lm" class="select" style="width:auto;min-width:210px;">
              <option value="">Distance from college/office/metro...</option>
              ${landmarks.map((lm) => `<option value="${lm.id}" ${String(lmId) === String(lm.id) ? "selected" : ""}>${esc(lm.name)}</option>`).join("")}
            </select>
            <label class="check-item" style="background:var(--surface);padding:0.45rem 0.75rem;border:1px solid var(--border);border-radius:999px;">
              <input type="checkbox" id="cmp-diff-only" ${diffOnly ? "checked" : ""} /> Show differences only
            </label>
            <button type="button" class="btn btn-soft btn-sm" id="btn-ask-ai-cmp">${icon("spark")} Ask AI to compare</button>
            <button type="button" class="btn btn-ghost btn-sm" id="btn-cmp-clear">Clear all</button>
          </div>
        </div>

        <div class="compare-table-wrap">
          <table class="compare-table">
            <thead>
              <tr>
                <th>Attribute</th>
                ${items.map((p) => `
                  <th>
                    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.4rem;">
                      <div>
                        <a href="#/pg/${esc(p.slug)}" data-nav="/pg/${esc(p.slug)}" style="font-size:0.95rem;font-weight:700;color:var(--ink);">${esc(p.name)}</a>
                        <div class="text-xs muted">${esc(p.locality)}</div>
                      </div>
                      <button type="button" class="btn-ghost" style="border:none;padding:0;font-size:1.1rem;" data-rm-cmp="${p.id}" aria-label="Remove ${esc(p.name)} from comparison">&times;</button>
                    </div>
                  </th>
                `).join("")}
              </tr>
            </thead>
            <tbody>
              ${visibleRows.map((r) => {
                const sigs = r.vals.map((v) => v.raw ?? v.txt ?? v.html ?? "");
                const differs = new Set(sigs).size > 1;
                return `
                  <tr class="${differs ? "compare-row-diff" : ""}">
                    <td>${esc(r.label)}</td>
                    ${r.vals.map((v) => `<td class="${v.win ? "compare-winner tabular" : "tabular"}">${v.html ?? esc(v.txt)}${v.win ? ` <span class="badge badge-success" style="margin-left:0.25rem;">Best</span>` : ""}</td>`).join("")}
                  </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
        <p class="text-xs muted" style="margin:0.75rem 0 0;">
          <strong>Note:</strong> Partial totals exclude undisclosed or metered mandatory recurring charges. Deposits and one-time fees are shown separately from monthly costs. <em>Source Listed</em> does not mean owner-confirmed or physically verified.
        </p>
      </div>
    `;

    root.querySelector("#cmp-lm").addEventListener("change", (e) => { lmId = e.target.value; loadAndRender(); });
    root.querySelector("#cmp-diff-only").addEventListener("change", (e) => { diffOnly = e.target.checked; loadAndRender(); });
    root.querySelector("#btn-cmp-clear").addEventListener("click", () => { clearCompare(); loadAndRender(); });
    root.querySelector("#btn-ask-ai-cmp").addEventListener("click", () => {
      if (ctx.assistant) ctx.assistant.openWith("Compare my selected PGs and highlight cost differences");
    });
    root.querySelectorAll("[data-rm-cmp]").forEach((btn) => {
      btn.addEventListener("click", () => {
        toggleCompare(Number(btn.dataset.rmCmp));
        loadAndRender();
      });
    });
  }

  await loadAndRender();
}

// ==================== 6. AUTH PAGE ====================
export function renderAuthView(root, ctx) {
  root.innerHTML = `<div class="auth-page"><div class="auth-card" id="auth-page-card"></div></div>`;
  mountAuthUI(root.querySelector("#auth-page-card"), {
    googleEnabled: ctx.meta.google_oauth_enabled,
    reasonText: "Welcome to Namma Stay. Guest browsing is always free — sign in for personal features.",
    onSuccess: (user) => {
      ctx.onAuthSuccess(user);
      ctx.navigate("/profile");
    },
    onNavigateLegal: (p) => ctx.navigate(p),
  });
}

// ==================== 7. USER PROFILE ====================
export async function renderProfileView(root, ctx) {
  if (!ctx.user) {
    renderAuthView(root, ctx);
    return;
  }
  const [favRes, revRes] = await Promise.all([
    api.get("/api/favorites"),
    api.get("/api/my-reviews"),
  ]);
  const favs = favRes.items || [];
  const revs = revRes.items || [];
  const u = ctx.user;

  root.innerHTML = `
    <div class="container" style="padding:2rem 0 4rem;">
      <div class="dash-header">
        <div>
          <h1 style="margin:0;font-size:1.8rem;">${esc(u.name)}</h1>
          <div class="text-sm muted" style="margin-top:0.2rem;display:flex;flex-wrap:wrap;gap:0.4rem;align-items:center;">
            <span class="badge badge-info">${esc(u.role.toUpperCase())}</span>
            ${u.email ? `<span>${esc(u.email)} (${u.email_verified ? "verified" : "unverified"})</span>` : ""}
            ${u.phone ? `<span>· ${esc(u.phone)} (${u.phone_verified ? "verified" : "unverified"})</span>` : ""}
          </div>
        </div>
        <div style="display:flex;gap:0.5rem;flex-wrap:wrap;">
          ${u.role === "user" ? `<button type="button" class="btn btn-soft btn-sm" id="btn-become-owner">${icon("building")} Switch to PG Owner Portal</button>` : ""}
          ${(u.role === "owner" || u.role === "admin") ? `<button type="button" class="btn btn-soft btn-sm" data-nav="/owner">Open Owner Portal</button>` : ""}
          ${u.role === "admin" ? `<button type="button" class="btn btn-primary btn-sm" data-nav="/admin">Admin Dashboard</button>` : ""}
          <button type="button" class="btn btn-secondary btn-sm" id="btn-prof-logout">Log Out</button>
        </div>
      </div>

      <div class="grid-2" style="align-items:start;">
        <section class="detail-section">
          <h2>Edit Profile &amp; Preferences</h2>
          <form id="profile-form" style="display:flex;flex-direction:column;gap:0.75rem;">
            <div class="field"><label for="pf-name">Full name</label><input id="pf-name" class="input" value="${esc(u.name)}" required /></div>
            <div class="form-row">
              <div class="field"><label for="pf-city">Preferred city</label><input id="pf-city" class="input" value="${esc(u.city || "Bengaluru")}" /></div>
              <div class="field"><label for="pf-phone">Phone number</label><input id="pf-phone" class="input" value="${esc(u.phone || "")}" placeholder="+91..." /></div>
            </div>
            <button type="submit" class="btn btn-primary btn-sm" style="align-self:flex-start;">Save Changes</button>
          </form>

          ${!u.email_verified && u.email ? `
            <div style="margin-top:1.1rem;padding-top:1rem;border-top:1px solid var(--border);">
              <strong class="text-sm">Verify your email address</strong>
              <form id="verify-email-form" style="display:flex;gap:0.5rem;margin-top:0.4rem;">
                <input id="ve-token" class="input" placeholder="Paste email verification token" />
                <button type="submit" class="btn btn-soft btn-sm">Verify</button>
              </form>
            </div>` : ""}

          <div style="margin-top:1.25rem;padding-top:1rem;border-top:1px solid var(--border);">
            <button type="button" class="btn btn-danger btn-sm" id="btn-req-delete">Request Account Deletion</button>
            ${u.status === "deletion_requested" ? `<div class="text-xs" style="color:var(--danger);margin-top:0.35rem;">Deletion request logged and awaiting admin processing.</div>` : ""}
          </div>
        </section>

        <section class="detail-section">
          <h2>My Submitted Reviews (${revs.length})</h2>
          ${revs.length ? revs.map((rv) => `
            <div style="padding:0.75rem 0;border-bottom:1px solid var(--surface-alt);">
              <div style="display:flex;justify-content:space-between;gap:0.5rem;">
                <strong>${esc(rv.pg_name)}</strong>
                <span class="badge ${rv.status === "approved" ? "badge-success" : (rv.status === "pending" ? "badge-warning" : "badge-danger")}">${esc(rv.status)}</span>
              </div>
              <p class="text-xs muted" style="margin:0.3rem 0 0;">${esc(rv.comment)}</p>
            </div>
          `).join("") : `<p class="text-sm muted">You haven't submitted any reviews yet.</p>`}
        </section>
      </div>

      <section class="detail-section" style="margin-top:0.5rem;">
        <h2>Saved Favourite PGs (${favs.length})</h2>
        ${favs.length
          ? `<div class="pg-grid">${favs.map((pg) => pgCard(pg, { isCompared: ctx.compareIds.includes(pg.id), compareFull: ctx.compareIds.length >= 4 })).join("")}</div>`
          : renderEmptyState("No saved PGs yet", "Tap the heart icon on any PG card to save it for later.", `<button type="button" class="btn btn-primary btn-sm" data-nav="/explore">Browse PGs</button>`)}
      </section>
    </div>
  `;

  root.querySelector("#profile-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api.put("/api/profile", {
        name: root.querySelector("#pf-name").value,
        city: root.querySelector("#pf-city").value,
        phone: root.querySelector("#pf-phone").value,
      });
      ctx.setUser(res.user);
      showToast("Profile updated.", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  root.querySelector("#verify-email-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api.post("/api/auth/verify-email", { token: root.querySelector("#ve-token").value });
      ctx.setUser(res.user);
      showToast(res.message, "success");
      renderProfileView(root, ctx);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  root.querySelector("#btn-become-owner")?.addEventListener("click", async () => {
    try {
      const res = await api.post("/api/auth/become-owner", {});
      ctx.setUser(res.user);
      showToast(res.message, "success");
      ctx.navigate("/owner");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  root.querySelector("#btn-req-delete")?.addEventListener("click", async () => {
    try {
      const res = await api.post("/api/profile/request-deletion", {});
      ctx.setUser(res.user);
      showToast(res.message, "info");
      renderProfileView(root, ctx);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  root.querySelector("#btn-prof-logout")?.addEventListener("click", () => ctx.logout());
}

// ==================== 8. PG OWNER PORTAL ====================
export async function renderOwnerView(root, ctx) {
  if (!ctx.user) {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("PG Owner Portal", "Sign in or register as a PG Owner to submit and manage accommodation listings with transparent pricing.", `<button class="btn btn-primary" data-nav="/login">Log In / Register as Owner</button>`)}</div>`;
    return;
  }
  if (ctx.user.role === "user") {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Activate PG Owner Access", "Your current account is a regular user account. Enable Owner Portal access to submit listings (all new listings require admin moderation before verification).", `<button class="btn btn-primary" id="btn-enable-owner">Enable Owner Portal</button>`)}</div>`;
    root.querySelector("#btn-enable-owner").addEventListener("click", async () => {
      const res = await api.post("/api/auth/become-owner", {});
      ctx.setUser(res.user);
      showToast(res.message, "success");
      renderOwnerView(root, ctx);
    });
    return;
  }

  const res = await api.get("/api/owner/pgs");
  const listings = res.items || [];
  const localities = ctx.meta.localities || [];
  const amenities = ctx.meta.amenities || [];
  let editing = null;
  let uploadedImgs = [];

  function draw() {
    root.innerHTML = `
      <div class="container" style="padding:2rem 0 4rem;">
        <div class="dash-header">
          <div>
            <h1 style="margin:0;font-size:1.8rem;">PG Owner Portal</h1>
            <p class="text-sm muted" style="margin:0.2rem 0 0;">Submit transparent PG details, upload photos, and track verification status. New or edited listings require admin review before being marked verified.</p>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" id="owner-reset-form">+ New PG Listing</button>
        </div>

        <div class="grid-2" style="align-items:start;">
          <section class="detail-section">
            <h2>${editing ? `Edit: ${esc(editing.name)}` : "Submit a New PG Listing"}</h2>
            <form id="owner-pg-form" style="display:flex;flex-direction:column;gap:0.8rem;">
              <div class="form-row">
                <div class="field"><label>PG Name *</label><input id="op-name" class="input" required value="${esc(editing?.name || "")}" placeholder="e.g. Greenleaf Residency" /></div>
                <div class="field"><label>Gender Category *</label>
                  <select id="op-gender" class="select">
                    <option value="boys" ${editing?.gender_category === "boys" ? "selected" : ""}>Boys PG</option>
                    <option value="girls" ${editing?.gender_category === "girls" ? "selected" : ""}>Girls PG</option>
                    <option value="unisex" ${(!editing || editing?.gender_category === "unisex") ? "selected" : ""}>Unisex / Co-Living</option>
                    <option value="not_disclosed" ${editing?.gender_category === "not_disclosed" ? "selected" : ""}>Not disclosed</option>
                  </select>
                </div>
              </div>
              <div class="form-row">
                <div class="field"><label>City (Bengaluru Only) *</label><input id="op-city" class="input" required value="Bengaluru" readonly /></div>
                <div class="field"><label>Locality *</label>
                  <input id="op-locality" list="loc-datalist" class="input" required value="${esc(editing?.locality || "")}" placeholder="e.g. Koramangala" />
                  <datalist id="loc-datalist">${localities.map((l) => `<option value="${esc(l.name)}">`).join("")}</datalist>
                </div>
              </div>
              <div class="field"><label>Complete Address *</label><input id="op-address" class="input" required value="${esc(editing?.address || "")}" /></div>
              <div class="field"><label>Description</label><textarea id="op-desc" class="textarea" placeholder="Describe the property, study environment, and surroundings...">${esc(editing?.description || "")}</textarea></div>

              <div style="border-top:1px solid var(--border);padding-top:0.75rem;">
                <strong class="text-sm">Room &amp; Rent Options</strong>
                <div class="form-row-3" style="margin-top:0.45rem;">
                  <div class="field"><label>Sharing</label>
                    <select id="op-sharing" class="select">
                      <option value="1">Single (1)</option>
                      <option value="2" selected>Double (2)</option>
                      <option value="3">Triple (3)</option>
                      <option value="4">Four (4)</option>
                    </select>
                  </div>
                  <div class="field"><label>Monthly Rent (₹) *</label><input id="op-rent" type="number" class="input" required min="500" value="${esc(editing?.rooms?.[0]?.monthly_rent || "")}" placeholder="9500" /></div>
                  <div class="field"><label>AC / Bathroom</label>
                    <select id="op-ac" class="select">
                      <option value="non_ac|attached">Non-AC · Attached</option>
                      <option value="non_ac|common">Non-AC · Common</option>
                      <option value="ac|attached">AC · Attached</option>
                    </select>
                  </div>
                </div>
              </div>

              <div style="border-top:1px solid var(--border);padding-top:0.75rem;">
                <strong class="text-sm">Transparent Monthly Charges (leave blank if Not disclosed)</strong>
                <div class="form-row" style="margin-top:0.45rem;">
                  <div class="field"><label>Food Plan</label>
                    <select id="op-food-inc" class="select">
                      <option value="1" ${editing?.food_included === 1 ? "selected" : ""}>Included in rent</option>
                      <option value="0" ${editing?.food_included === 0 ? "selected" : ""}>Separate / Not included</option>
                      <option value="" ${editing?.food_included === null ? "selected" : ""}>Not disclosed</option>
                    </select>
                  </div>
                  <div class="field"><label>Separate Food Charge (₹/mo)</label><input id="op-food-amt" type="number" class="input" min="0" value="${esc(editing?.food_charge_monthly ?? "")}" /></div>
                </div>
                <div class="form-row-3" style="margin-top:0.5rem;">
                  <div class="field"><label>Electricity Type</label>
                    <select id="op-elec-type" class="select">
                      <option value="included" ${editing?.electricity_charge_type === "included" ? "selected" : ""}>Included</option>
                      <option value="fixed" ${editing?.electricity_charge_type === "fixed" ? "selected" : ""}>Fixed ₹/mo</option>
                      <option value="metered" ${editing?.electricity_charge_type === "metered" ? "selected" : ""}>Metered extra</option>
                      <option value="not_disclosed" ${(!editing || editing?.electricity_charge_type === "not_disclosed") ? "selected" : ""}>Not disclosed</option>
                    </select>
                  </div>
                  <div class="field"><label>Electricity ₹/mo</label><input id="op-elec-amt" type="number" class="input" min="0" value="${esc(editing?.electricity_charge_monthly ?? "")}" /></div>
                  <div class="field"><label>Maintenance ₹/mo</label><input id="op-maint" type="number" class="input" min="0" value="${esc(editing?.maintenance_monthly ?? "")}" /></div>
                </div>
                <div class="form-row-3" style="margin-top:0.5rem;">
                  <div class="field"><label>Laundry ₹/mo</label><input id="op-laundry" type="number" class="input" min="0" value="${esc(editing?.laundry_monthly ?? "")}" /></div>
                  <div class="field"><label>Security Deposit (₹)</label><input id="op-deposit" type="number" class="input" min="0" value="${esc(editing?.security_deposit ?? "")}" /></div>
                  <div class="field"><label>One-Time Charges (₹)</label><input id="op-onetime" type="number" class="input" min="0" value="${esc(editing?.one_time_charges ?? "")}" /></div>
                </div>
                <div style="display:flex;flex-wrap:wrap;gap:0.75rem;margin-top:0.55rem;" class="text-xs">
                  <label class="check-item"><input type="checkbox" id="op-bf" ${editing?.meals_breakfast ? "checked" : ""} /> Breakfast</label>
                  <label class="check-item"><input type="checkbox" id="op-lu" ${editing?.meals_lunch ? "checked" : ""} /> Lunch</label>
                  <label class="check-item"><input type="checkbox" id="op-di" ${editing?.meals_dinner ? "checked" : ""} /> Dinner</label>
                  <label class="check-item"><input type="checkbox" id="op-veg" ${editing?.veg_available ? "checked" : ""} /> Veg</label>
                  <label class="check-item"><input type="checkbox" id="op-nveg" ${editing?.non_veg_available ? "checked" : ""} /> Non-Veg</label>
                </div>
              </div>

              <div style="border-top:1px solid var(--border);padding-top:0.75rem;">
                <strong class="text-sm">Amenities</strong>
                <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:0.35rem;margin-top:0.45rem;">
                  ${amenities.map((a) => `<label class="check-item"><input type="checkbox" data-op-am="${esc(a.slug)}" ${(editing?.amenity_slugs || []).includes(a.slug) ? "checked" : ""} /> ${esc(a.label)}</label>`).join("")}
                </div>
              </div>

              <div class="form-row">
                <div class="field"><label>Owner Phone (optional)</label><input id="op-phone" class="input" value="${esc(editing?.contact_phone || "")}" placeholder="+91..." /></div>
                <div class="field"><label>Official Website (https://...)</label><input id="op-web" class="input" type="url" value="${esc(editing?.official_website || "")}" placeholder="https://..." /></div>
              </div>
              <div class="form-row">
                <div class="field"><label>Curfew Policy</label><input id="op-curfew" class="input" value="${esc(editing?.curfew_policy || "")}" placeholder="e.g. No curfew / 10:30 PM" /></div>
                <div class="field"><label>Refund / Notice Policy</label><input id="op-refund" class="input" value="${esc(editing?.refund_policy || "")}" placeholder="e.g. 30-day notice" /></div>
              </div>

              <div class="field">
                <label>Upload Property Photo (JPG/PNG/WebP, max 4 MB)</label>
                <input id="op-photo" type="file" accept="image/jpeg,image/png,image/webp" class="input" />
                <div class="text-xs muted" id="op-upload-status">${uploadedImgs.length ? `${uploadedImgs.length} photo(s) attached` : "Saved locally to /uploads (Cloudinary ready in .env)"}</div>
              </div>

              <button type="submit" class="btn btn-primary btn-block">${editing ? "Save Changes & Re-queue Verification" : "Submit PG Listing for Moderation"}</button>
            </form>
          </section>

          <section class="detail-section">
            <h2>My Listings (${listings.length})</h2>
            ${listings.length ? `<div style="display:flex;flex-direction:column;gap:0.75rem;">
              ${listings.map((p) => `
                <div style="border:1px solid var(--border);border-radius:12px;padding:0.9rem;">
                  <div style="display:flex;justify-content:space-between;gap:0.5rem;align-items:flex-start;">
                    <div>
                      <strong>${esc(p.name)}</strong>
                      <div class="text-xs muted">${esc(p.locality)} · Base rent ${fmtINR(p.pricing?.min_rent)}/mo</div>
                    </div>
                    <span class="badge ${p.approval_status === "approved" ? "badge-success" : (p.approval_status === "pending" ? "badge-warning" : "badge-danger")}">${esc(p.approval_status)}</span>
                  </div>
                  <div style="margin-top:0.45rem;display:flex;flex-wrap:wrap;gap:0.4rem;align-items:center;">
                    ${verificationBadge(p.verification_status, p.is_demo)}
                    <button type="button" class="btn btn-soft btn-sm" data-edit-pg="${p.id}">Edit</button>
                    <button type="button" class="btn btn-ghost btn-sm" data-nav="/pg/${esc(p.slug)}">Preview</button>
                  </div>
                </div>
              `).join("")}
            </div>` : `<p class="text-sm muted">No listings yet. Submit your first PG on the left!</p>`}
          </section>
        </div>
      </div>
    `;

    root.querySelector("#owner-reset-form").addEventListener("click", () => { editing = null; uploadedImgs = []; draw(); });
    root.querySelectorAll("[data-edit-pg]").forEach((btn) => {
      btn.addEventListener("click", () => {
        editing = listings.find((p) => p.id === Number(btn.dataset.editPg));
        uploadedImgs = editing?.images ? [...editing.images] : [];
        draw();
      });
    });

    root.querySelector("#op-photo").addEventListener("change", (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          const up = await api.post("/api/owner/upload-image", { data_url: reader.result });
          uploadedImgs.push(up.url);
          root.querySelector("#op-upload-status").textContent = `Uploaded! ${uploadedImgs.length} photo(s) attached.`;
          showToast("Photo uploaded.", "success");
        } catch (err) {
          showToast(err.message, "error");
        }
      };
      reader.readAsDataURL(file);
    });

    root.querySelector("#owner-pg-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const [acType, bathType] = root.querySelector("#op-ac").value.split("|");
      const sharing = Number(root.querySelector("#op-sharing").value);
      const rent = Number(root.querySelector("#op-rent").value);
      const foodIncVal = root.querySelector("#op-food-inc").value;

      const payload = {
        name: root.querySelector("#op-name").value.trim(),
        city: root.querySelector("#op-city").value.trim(),
        locality: root.querySelector("#op-locality").value.trim(),
        address: root.querySelector("#op-address").value.trim(),
        description: root.querySelector("#op-desc").value.trim(),
        gender_category: root.querySelector("#op-gender").value,
        food_included: foodIncVal === "" ? null : Number(foodIncVal),
        food_charge_monthly: root.querySelector("#op-food-amt").value || null,
        electricity_charge_type: root.querySelector("#op-elec-type").value,
        electricity_charge_monthly: root.querySelector("#op-elec-amt").value || null,
        maintenance_monthly: root.querySelector("#op-maint").value || null,
        laundry_monthly: root.querySelector("#op-laundry").value || null,
        security_deposit: root.querySelector("#op-deposit").value || null,
        one_time_charges: root.querySelector("#op-onetime").value || null,
        meals_breakfast: root.querySelector("#op-bf").checked,
        meals_lunch: root.querySelector("#op-lu").checked,
        meals_dinner: root.querySelector("#op-di").checked,
        veg_available: root.querySelector("#op-veg").checked,
        non_veg_available: root.querySelector("#op-nveg").checked,
        contact_phone: root.querySelector("#op-phone").value.trim(),
        official_website: root.querySelector("#op-web").value.trim(),
        curfew_policy: root.querySelector("#op-curfew").value.trim(),
        refund_policy: root.querySelector("#op-refund").value.trim(),
        amenities: [...root.querySelectorAll("[data-op-am]:checked")].map((i) => i.dataset.opAm),
        images: uploadedImgs,
        rooms: [{
          room_type: `${sharing}-Sharing (${acType === "ac" ? "AC" : "Non-AC"})`,
          sharing_count: sharing,
          ac_type: acType,
          bathroom_type: bathType,
          monthly_rent: rent,
        }],
      };

      try {
        if (editing) {
          const r = await api.put(`/api/owner/pgs/${editing.id}`, payload);
          showToast(r.message, "success");
        } else {
          const r = await api.post("/api/owner/pgs", payload);
          showToast(r.message, "success");
        }
        renderOwnerView(root, ctx);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  draw();
}

// ==================== 9. ADMIN DASHBOARD ====================
export async function renderAdminView(root, ctx) {
  if (!ctx.user || ctx.user.role !== "admin") {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Admin Access Required", "Log in with an Administrator account (demo: admin.demo@nammastay.example / AdminPass#123) to moderate listings, reviews, reports, and users.", `<button class="btn btn-primary" data-nav="/login">Go to Login</button>`)}</div>`;
    return;
  }

  let activeTab = "listings";

  async function draw() {
    const [ov, pgsRes, revRes, repRes, usrRes, amRes, logRes, ingRes, ctRes, vrRes] = await Promise.all([
      api.get("/api/admin/overview"),
      api.get("/api/admin/pgs"),
      api.get("/api/admin/reviews"),
      api.get("/api/admin/reports"),
      api.get("/api/admin/users"),
      api.get("/api/admin/amenities"),
      api.get("/api/admin/audit-logs"),
      api.get("/api/admin/ingestion-runs"),
      api.get("/api/admin/contacts"),
      api.get("/api/admin/verification-records"),
    ]);
    const st = ov.stats;

    let bodyHtml = "";
    if (activeTab === "listings") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          ${st.demo_listings > 0 ? `<div class="callout callout-warn" style="margin-bottom:0.85rem;display:flex;justify-content:space-between;align-items:center;gap:0.75rem;flex-wrap:wrap;"><span><strong>${st.demo_listings} demo listing(s)</strong> currently exist in the database.</span><button type="button" class="btn btn-danger btn-sm" id="btn-purge-demo">Purge All Demo Data</button></div>` : ""}
          <form id="adm-merge-form" style="display:flex;gap:0.5rem;flex-wrap:wrap;align-items:center;margin-bottom:0.9rem;padding:0.65rem;border:1px solid var(--border);border-radius:10px;background:var(--surface-alt);">
            <strong class="text-xs">Merge Duplicate:</strong>
            <input id="merge-src" type="number" class="input" style="max-width:130px;" placeholder="Duplicate ID" required />
            <span class="text-xs muted">into</span>
            <input id="merge-tgt" type="number" class="input" style="max-width:130px;" placeholder="Primary ID" required />
            <button type="submit" class="btn btn-secondary btn-sm">Merge &amp; Deactivate Duplicate</button>
          </form>
          <table class="data-table">
            <thead><tr><th>PG Listing &amp; Source</th><th>Approval</th><th>Listing Status</th><th>Owner Conf.</th><th>Actions</th></tr></thead>
            <tbody>
              ${pgsRes.items.map((p) => `
                <tr>
                  <td>
                    <strong>#${p.id} ${esc(p.name)}</strong>
                    <div class="text-xs muted">${esc(p.locality)} · ${esc(p.source_name || "Unknown source")} ${p.is_demo ? "· DEMO" : ""}</div>
                    ${p.verification_notes ? `<div class="text-xs muted" style="max-width:340px;">${esc(p.verification_notes)}</div>` : ""}
                    ${p.source_url ? `<a href="${esc(p.source_url)}" target="_blank" rel="noopener noreferrer" class="text-xs">Source URL ↗</a>` : ""}
                  </td>
                  <td><span class="badge ${p.approval_status === "approved" ? "badge-success" : (p.approval_status === "pending" ? "badge-warning" : "badge-danger")}">${esc(p.approval_status)}</span></td>
                  <td>${verificationBadge(p.verification_status, p.is_demo)}</td>
                  <td class="text-xs">${esc(ownerConfirmationLabel(p.owner_confirmation_status))}</td>
                  <td style="display:flex;flex-wrap:wrap;gap:0.3rem;">
                    <button class="btn btn-soft btn-sm" data-adm-pg="${p.id}" data-act="approve">Approve</button>
                    <button class="btn btn-secondary btn-sm" data-adm-pg="${p.id}" data-act="owner_confirm">Owner Confirmed</button>
                    <button class="btn btn-primary btn-sm" data-adm-pg="${p.id}" data-act="verify">Physically Verify</button>
                    <button class="btn btn-secondary btn-sm" data-adm-pg="${p.id}" data-act="needs_update">Needs Update</button>
                    <button class="btn btn-danger btn-sm" data-adm-pg="${p.id}" data-act="reject">Reject</button>
                    <button class="btn btn-ghost btn-sm" data-adm-pg="${p.id}" data-act="deactivate">Deactivate</button>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "contacts") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <h3 style="margin:0 0 0.35rem;">Public Business Contacts Verification Queue</h3>
          <p class="text-xs muted" style="margin:0 0 0.85rem;">Unconfirmed research-lead numbers remain <strong>unpublished</strong>. Only contacts marked <strong>confirmed</strong> appear with Call/WhatsApp buttons on public cards.</p>
          <table class="data-table">
            <thead><tr><th>Property</th><th>Type</th><th>Value</th><th>Source / Note</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${ctRes.items.length ? ctRes.items.map((ct) => `
                <tr>
                  <td><strong>#${ct.pg_id} ${esc(ct.pg_name)}</strong><div class="text-xs muted">${esc(ct.pg_locality)} (${esc(ct.pg_approval)})</div></td>
                  <td><span class="badge badge-neutral">${esc(ct.contact_type)}</span></td>
                  <td class="tabular"><strong>${esc(ct.value)}</strong></td>
                  <td class="text-xs muted">${esc(ct.label || "")} ${ct.source_name ? `· ${esc(ct.source_name)}` : ""}</td>
                  <td><span class="badge ${ct.confirmation_status === "confirmed" ? "badge-success" : (ct.confirmation_status === "rejected" ? "badge-danger" : "badge-warning")}">${esc(ct.confirmation_status)}</span></td>
                  <td style="display:flex;gap:0.35rem;">
                    <button class="btn btn-soft btn-sm" data-adm-ct="${ct.id}" data-st="confirmed">Confirm</button>
                    <button class="btn btn-danger btn-sm" data-adm-ct="${ct.id}" data-st="rejected">Reject</button>
                  </td>
                </tr>
              `).join("") : `<tr><td colspan="6" class="muted">No contact records queued.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "verification") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <h3 style="margin:0 0 0.35rem;">Verification Status Audit Trail</h3>
          <table class="data-table">
            <thead><tr><th>When</th><th>PG</th><th>Status</th><th>Method</th><th>Notes</th></tr></thead>
            <tbody>
              ${vrRes.items.length ? vrRes.items.map((vr) => `
                <tr>
                  <td class="text-xs">${fmtDate(vr.created_at)}</td>
                  <td><strong>#${vr.pg_id} ${esc(vr.pg_name)}</strong></td>
                  <td>${verificationBadge(vr.verification_status)}</td>
                  <td class="text-xs">${esc(vr.method || "—")}</td>
                  <td class="text-xs muted">${esc(vr.admin_notes || "")}</td>
                </tr>
              `).join("") : `<tr><td colspan="5" class="muted">No verification records yet.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "ingestion") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <h3 style="margin:0 0 0.4rem;">Permitted Data Source Ingestion Runs</h3>
          <p class="text-xs muted" style="margin:0 0 0.85rem;">Audit log of every OpenStreetMap (ODbL) or authorized feed import. Run <code>python backend/ingest.py --source osm</code> to refresh.</p>
          <table class="data-table">
            <thead><tr><th>Run</th><th>Source</th><th>Status</th><th>Fetched</th><th>Imported</th><th>Updated</th><th>Duplicates</th><th>Non-BLR Rejected</th><th>When</th></tr></thead>
            <tbody>
              ${ingRes.items.length ? ingRes.items.map((r) => `
                <tr>
                  <td>#${r.id}</td>
                  <td><strong>${esc(r.source_name)}</strong><div class="text-xs muted">${esc(r.notes || "")}</div></td>
                  <td><span class="badge ${r.status === "completed" ? "badge-success" : "badge-warning"}">${esc(r.status)}</span></td>
                  <td class="tabular">${r.fetched_count}</td>
                  <td class="tabular">${r.imported_count}</td>
                  <td class="tabular">${r.updated_count}</td>
                  <td class="tabular">${r.skipped_duplicates}</td>
                  <td class="tabular">${r.rejected_non_bengaluru}</td>
                  <td class="text-xs">${fmtDate(r.started_at)}</td>
                </tr>
              `).join("") : `<tr><td colspan="9" class="muted">No ingestion runs recorded yet.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "reviews") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>PG</th><th>Reviewer</th><th>Rating</th><th>Comment</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${revRes.items.map((r) => `
                <tr>
                  <td>${esc(r.pg_name)}</td>
                  <td>${esc(r.reviewer_name)}</td>
                  <td class="tabular">${r.overall_rating}/5</td>
                  <td style="max-width:300px;">${esc(r.comment)}</td>
                  <td><span class="badge ${r.status === "approved" ? "badge-success" : "badge-warning"}">${esc(r.status)}</span></td>
                  <td style="display:flex;gap:0.35rem;">
                    <button class="btn btn-soft btn-sm" data-adm-rev="${r.id}" data-st="approved">Approve</button>
                    <button class="btn btn-danger btn-sm" data-adm-rev="${r.id}" data-st="rejected">Reject</button>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "reports") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>Target</th><th>Reason</th><th>Reporter</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${repRes.items.length ? repRes.items.map((r) => `
                <tr>
                  <td>${esc(r.target_type)} #${r.target_id}</td>
                  <td><strong>${esc(r.reason)}</strong><div class="text-xs muted">${esc(r.details || "")}</div></td>
                  <td>${esc(r.reporter_name || "Guest")}</td>
                  <td><span class="badge ${r.status === "open" ? "badge-warning" : "badge-neutral"}">${esc(r.status)}</span></td>
                  <td style="display:flex;gap:0.35rem;">
                    <button class="btn btn-soft btn-sm" data-adm-rep="${r.id}" data-st="resolved">Resolve</button>
                    <button class="btn btn-ghost btn-sm" data-adm-rep="${r.id}" data-st="dismissed">Dismiss</button>
                  </td>
                </tr>
              `).join("") : `<tr><td colspan="5" class="muted">No open reports.</td></tr>`}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "users") {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>Name</th><th>Email / Phone</th><th>Role</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>
              ${usrRes.items.map((u) => `
                <tr>
                  <td><strong>${esc(u.name)}</strong></td>
                  <td class="text-xs">${esc(u.email || "—")}<br/>${esc(u.phone || "")}</td>
                  <td><span class="badge badge-info">${esc(u.role)}</span></td>
                  <td><span class="badge ${u.status === "active" ? "badge-success" : "badge-danger"}">${esc(u.status)}</span></td>
                  <td>${u.id !== ctx.user.id ? `<button class="btn btn-secondary btn-sm" data-adm-usr="${u.id}" data-st="${u.status === "suspended" ? "active" : "suspended"}">${u.status === "suspended" ? "Reactivate" : "Suspend"}</button>` : `<span class="text-xs muted">You</span>`}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>`;
    } else if (activeTab === "amenities") {
      bodyHtml = `
        <div class="detail-section">
          <form id="adm-am-form" style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-bottom:1rem;">
            <input id="am-label" class="input" style="max-width:240px;" placeholder="New amenity label" required />
            <input id="am-cat" class="input" style="max-width:180px;" placeholder="Category (e.g. Safety)" required />
            <button type="submit" class="btn btn-primary btn-sm">Add Amenity</button>
          </form>
          <div style="display:flex;flex-wrap:wrap;gap:0.45rem;">
            ${amRes.items.map((a) => `<span class="badge ${a.active ? "badge-success" : "badge-neutral"}">${esc(a.label)} (${esc(a.category)})</span>`).join("")}
          </div>
        </div>`;
    } else {
      bodyHtml = `
        <div class="detail-section" style="overflow-x:auto;">
          <table class="data-table">
            <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Details</th></tr></thead>
            <tbody>
              ${logRes.items.map((l) => `<tr><td class="text-xs">${fmtDate(l.created_at)}</td><td>${esc(l.actor_name || "System")}</td><td><code>${esc(l.action)}</code></td><td class="text-xs muted">${esc(l.details || "")}</td></tr>`).join("")}
            </tbody>
          </table>
        </div>`;
    }

    root.innerHTML = `
      <div class="container" style="padding:2rem 0 4rem;">
        <div class="dash-header">
          <div>
            <h1 style="margin:0;font-size:1.8rem;">Admin Dashboard</h1>
            <p class="text-sm muted" style="margin:0.2rem 0 0;">Moderation, verification management, owner oversight, and platform transparency controls.</p>
          </div>
        </div>

        <div class="stat-grid">
          <div class="stat-card"><div class="stat-num">${st.real_listings ?? st.total_pgs}</div><div class="stat-label">Real Bengaluru (${st.demo_listings} demo)</div></div>
          <div class="stat-card"><div class="stat-num">${st.source_listed ?? 0}</div><div class="stat-label">Source Listed</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--warn);">${st.pending_approvals}</div><div class="stat-label">Pending Approvals</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--ok);">${st.physically_verified ?? 0}</div><div class="stat-label">Physically Verified · ${st.owner_confirmed ?? 0} Owner Conf.</div></div>
        </div>

        <div class="dash-tabs">
          ${[["listings", "Listings & Verification"], ["contacts", `Contacts (${st.unconfirmed_contacts || 0} unconf.)`], ["verification", "Verification Trail"], ["ingestion", `Data Sources (${st.ingestion_runs_count || 0})`], ["reviews", `Reviews (${st.pending_reviews} pending)`], ["reports", `Reports (${st.reported_open} open)`], ["users", "Users & Owners"], ["amenities", "Amenities"], ["logs", "Audit Logs"]].map(([k, lbl]) => `
            <button type="button" class="chip ${activeTab === k ? "active" : ""}" data-adm-tab="${k}">${lbl}</button>
          `).join("")}
        </div>

        ${bodyHtml}
      </div>
    `;

    root.querySelectorAll("[data-adm-tab]").forEach((b) => b.addEventListener("click", () => { activeTab = b.dataset.admTab; draw(); }));

    root.querySelector("#btn-purge-demo")?.addEventListener("click", async () => {
      try {
        const res = await api.post("/api/admin/purge-demo", {});
        showToast(`Purged ${res.pgs_removed} demo PG(s).`, "success");
        draw();
      } catch (err) { showToast(err.message, "error"); }
    });

    root.querySelector("#adm-merge-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api.post("/api/admin/pgs/merge", {
          source_pg_id: Number(root.querySelector("#merge-src").value),
          target_pg_id: Number(root.querySelector("#merge-tgt").value),
        });
        showToast(res.message, "success");
        draw();
      } catch (err) { showToast(err.message, "error"); }
    });

    root.querySelectorAll("[data-adm-ct]").forEach((b) => b.addEventListener("click", async () => {
      try {
        await api.patch(`/api/admin/contacts/${b.dataset.admCt}`, { confirmation_status: b.dataset.st });
        showToast(`Contact marked ${b.dataset.st}.`, "success");
        draw();
      } catch (err) { showToast(err.message, "error"); }
    }));

    root.querySelectorAll("[data-adm-pg]").forEach((b) => {
      b.addEventListener("click", async () => {
        const pid = Number(b.dataset.admPg);
        const act = b.dataset.act;
        const p = pgsRes.items.find((x) => x.id === pid);
        const body = {};
        if (act === "approve") body.approval_status = "approved";
        if (act === "owner_confirm") { body.approval_status = "approved"; body.verification_status = "owner_confirmed"; body.owner_confirmation_status = "owner_confirmed"; body.verification_notes = "Details confirmed by property owner and approved by admin."; }
        if (act === "verify") { body.approval_status = "approved"; body.verification_status = "physically_verified"; body.verification_notes = "Physically verified by Namma Stay admin moderator."; }
        if (act === "needs_update") { body.verification_status = "needs_update"; body.verification_notes = "Admin flagged listing for updated pricing/details."; }
        if (act === "reject") { body.approval_status = "rejected"; body.verification_status = "rejected"; body.verification_notes = "Rejected by admin moderator."; }
        if (act === "deactivate") body.approval_status = "deactivated";
        if (act === "suspend") body.approval_status = "suspended";
        if (act === "toggle_feat") { body.is_featured = !p.is_featured; body.featured_label = !p.is_featured ? "Sponsored / Featured" : ""; }
        try {
          await api.patch(`/api/admin/pgs/${pid}`, body);
          showToast("Listing updated.", "success");
          draw();
        } catch (err) { showToast(err.message, "error"); }
      });
    });

    root.querySelectorAll("[data-adm-rev]").forEach((b) => b.addEventListener("click", async () => {
      await api.patch(`/api/admin/reviews/${b.dataset.admRev}`, { status: b.dataset.st });
      showToast("Review moderated.", "success");
      draw();
    }));

    root.querySelectorAll("[data-adm-rep]").forEach((b) => b.addEventListener("click", async () => {
      await api.patch(`/api/admin/reports/${b.dataset.admRep}`, { status: b.dataset.st });
      showToast("Report updated.", "success");
      draw();
    }));

    root.querySelectorAll("[data-adm-usr]").forEach((b) => b.addEventListener("click", async () => {
      try {
        await api.patch(`/api/admin/users/${b.dataset.admUsr}`, { status: b.dataset.st });
        showToast("User status updated.", "success");
        draw();
      } catch (err) { showToast(err.message, "error"); }
    }));

    root.querySelector("#adm-am-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api.post("/api/admin/amenities", {
          label: root.querySelector("#am-label").value,
          category: root.querySelector("#am-cat").value,
        });
        showToast("Amenity added.", "success");
        draw();
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  await draw();
}

// ==================== 10. LEGAL ====================
export function renderLegalView(root, type) {
  const isPrivacy = type === "privacy";
  root.innerHTML = `
    <div class="container" style="padding:2.5rem 0 4rem;max-width:820px;">
      <article class="detail-section">
        <h1 style="margin:0 0 0.75rem;">${isPrivacy ? "Privacy Policy" : "Terms of Service"}</h1>
        <p class="text-sm muted">Last updated: December 2026 — Namma Stay (Local Demo Build)</p>
        ${isPrivacy ? `
          <p>Namma Stay collects only the information needed to support user accounts (name, email or verified mobile number, preferences, saved PGs, and submitted reviews).</p>
          <ul>
            <li>Passwords are hashed using PBKDF2-HMAC-SHA256 with per-user salts — never stored in plain text.</li>
            <li>Guest browsing (search, filters, PG details, maps, comparison) requires no login or personal data.</li>
            <li>API keys and third-party secrets remain strictly on the backend.</li>
            <li>You may request account deletion anytime from your User Profile.</li>
          </ul>
        ` : `
          <p>Namma Stay is a <strong>PG discovery, comparison, and accommodation information platform</strong>. It does not process bookings, rent payments, or tenancy agreements.</p>
          <ul>
            <li>Always verify current availability, exact monthly charges, and agreements directly with the PG owner before paying any deposit.</li>
            <li>Sample listings labeled <strong>Demo Data</strong> are illustrative placeholders and do not represent real verified properties.</li>
            <li>Featured or sponsored placements, when introduced, are clearly labeled and never manipulate organic comparison outputs.</li>
            <li>Abusive, fabricated, or misleading reviews and listings may be removed by moderators.</li>
          </ul>
        `}
      </article>
    </div>
  `;
}

// ==================== 11. PRIORITY COLLECTION: PGs NEAR ACHARYA INSTITUTE OF TECHNOLOGY ====================
export async function renderAitView(root, ctx) {
  root.innerHTML = `<div class="container" style="padding:3rem 0;"><div class="skeleton" style="height:280px;"></div></div>`;

  let radius = "5";
  let qText = "";
  let gender = "";
  let verStatus = "";
  let maxBudget = "";
  let sharing = "";
  let foodInc = "";
  let amenity = "";
  let sortBy = "distance_ait";
  let selectedId = null;
  let mapCtrl = null;

  async function draw() {
    const qs = new URLSearchParams();
    if (radius) qs.set("max_ait_km", radius);
    if (qText) qs.set("q", qText);
    if (gender) qs.set("gender", gender);
    if (verStatus) qs.set("verification_status", verStatus);
    if (maxBudget) qs.set("max_rent", maxBudget);
    if (sharing) qs.set("sharing", sharing);
    if (foodInc) qs.set("food_included", foodInc);
    if (amenity) qs.set("amenities", amenity);
    if (sortBy) qs.set("sort", sortBy);

    let data;
    try {
      data = await api.get(`/api/collections/acharya-institute?${qs.toString()}`);
    } catch (err) {
      root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("Unable to load AIT collection", err.message, `<button type="button" class="btn btn-primary btn-sm" id="btn-ait-err-retry">Try again</button>`)}</div>`;
      root.querySelector("#btn-ait-err-retry")?.addEventListener("click", draw);
      return;
    }

    const col = data.collection;
    const campus = col.campus;
    const st = data.stats;
    const items = data.items || [];
    if (!selectedId && items.length) selectedId = items[0].id;

    root.innerHTML = `
      <section class="ait-hero">
        <div class="container">
          <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:1.2rem;flex-wrap:wrap;">
            <div>
              <span class="badge" style="background:rgba(255,255,255,0.18);color:#fff;">${icon("compass")} PGs Near Acharya Institute of Technology</span>
              <h1>Find the right PG near your campus.</h1>
              <p>Discover, explore and compare PG accommodations around Acharya Institute of Technology, Soladevanahalli, Bengaluru.</p>
              <div class="text-xs" style="color:#d6ebe6;margin-top:0.4rem;">${esc(campus.address)}</div>
              <div class="ait-disambig">${icon("shield")} <span>${esc(col.disambiguation_note)}</span></div>
            </div>
            <div style="display:flex;gap:0.5rem;flex-wrap:wrap;">
              <a href="${esc(campus.osm_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary btn-sm">${icon("globe")} Verified Campus Pin</a>
              <button type="button" class="btn btn-soft btn-sm" id="btn-ait-open-explore">${icon("filter")} Full Filter View</button>
            </div>
          </div>
          <div class="ait-subarea-chips" style="margin-bottom:0;">
            ${(col.subareas || []).map((sa) => `<span class="badge" style="background:rgba(255,255,255,0.14);color:#eef8f5;">${esc(sa)}</span>`).join("")}
          </div>
        </div>
      </section>

      <div class="container" style="padding:1.5rem 0 4rem;">
        <div class="stat-grid">
          <div class="stat-card"><div class="stat-num">${st.total_within_5km}</div><div class="stat-label">Approved PGs within 5 km</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--ok);">${st.within_1km}</div><div class="stat-label">Within 1 km of Campus</div></div>
          <div class="stat-card"><div class="stat-num">${st.boys} / ${st.girls} / ${st.unisex}</div><div class="stat-label">Boys / Girls / Unisex (${st.not_disclosed} unspec.)</div></div>
          <div class="stat-card"><div class="stat-num" style="color:var(--brand);">${st.with_rent ?? 0}</div><div class="stat-label">With Disclosed Rent (${st.with_route_data} routed)</div></div>
        </div>

        <div class="ait-filter-bar" role="search" aria-label="Filter PGs near AIT">
          <label for="ait-f-q" class="text-xs muted" style="font-weight:700;">Filter AIT PGs:</label>
          <input id="ait-f-q" aria-label="Search AIT PG name or locality" class="input" style="width:170px;" placeholder="Name or locality..." value="${esc(qText)}" />
          <select id="ait-f-radius" aria-label="Radius from AIT" class="select" style="width:auto;">
            <option value="1" ${radius === "1" ? "selected" : ""}>Within 1 km</option>
            <option value="2" ${radius === "2" ? "selected" : ""}>Within 2 km</option>
            <option value="3" ${radius === "3" ? "selected" : ""}>Within 3 km</option>
            <option value="5" ${radius === "5" ? "selected" : ""}>Within 5 km (All)</option>
          </select>
          <select id="ait-f-gender" aria-label="PG category" class="select" style="width:auto;">
            <option value="">All Categories</option>
            <option value="boys" ${gender === "boys" ? "selected" : ""}>Boys PG</option>
            <option value="girls" ${gender === "girls" ? "selected" : ""}>Girls PG</option>
            <option value="unisex" ${gender === "unisex" ? "selected" : ""}>Unisex / Co-Living</option>
            <option value="not_disclosed" ${gender === "not_disclosed" ? "selected" : ""}>Not disclosed</option>
          </select>
          <select id="ait-f-budget" aria-label="Maximum monthly budget" class="select" style="width:auto;">
            <option value="" ${!maxBudget ? "selected" : ""}>Any Budget</option>
            <option value="6000" ${maxBudget === "6000" ? "selected" : ""}>Up to ₹6,000</option>
            <option value="8000" ${maxBudget === "8000" ? "selected" : ""}>Up to ₹8,000</option>
            <option value="10000" ${maxBudget === "10000" ? "selected" : ""}>Up to ₹10,000</option>
            <option value="15000" ${maxBudget === "15000" ? "selected" : ""}>Up to ₹15,000</option>
          </select>
          <select id="ait-f-sharing" aria-label="Room sharing type" class="select" style="width:auto;">
            <option value="" ${!sharing ? "selected" : ""}>Any Sharing</option>
            <option value="1" ${sharing === "1" ? "selected" : ""}>Single</option>
            <option value="2" ${sharing === "2" ? "selected" : ""}>Double</option>
            <option value="3" ${sharing === "3" ? "selected" : ""}>Triple</option>
            <option value="4" ${sharing === "4" ? "selected" : ""}>Four</option>
          </select>
          <select id="ait-f-food" aria-label="Food plan" class="select" style="width:auto;">
            <option value="" ${!foodInc ? "selected" : ""}>Any Food Plan</option>
            <option value="1" ${foodInc === "1" ? "selected" : ""}>Food Included</option>
            <option value="0" ${foodInc === "0" ? "selected" : ""}>Food Separate</option>
          </select>
          <select id="ait-f-amenity" aria-label="Amenity" class="select" style="width:auto;">
            <option value="" ${!amenity ? "selected" : ""}>Any Amenity</option>
            ${(ctx.meta.amenities || []).map((a) => `<option value="${esc(a.slug)}" ${amenity === a.slug ? "selected" : ""}>${esc(a.label)}</option>`).join("")}
          </select>
          <select id="ait-f-status" aria-label="Listing verification status" class="select" style="width:auto;">
            <option value="">Any Listing Status</option>
            <option value="physically_verified" ${verStatus === "physically_verified" ? "selected" : ""}>Physically Verified</option>
            <option value="owner_confirmed" ${verStatus === "owner_confirmed" ? "selected" : ""}>Owner Confirmed</option>
            <option value="source_listed" ${verStatus === "source_listed" ? "selected" : ""}>Source Listed</option>
            <option value="needs_update" ${verStatus === "needs_update" ? "selected" : ""}>Needs Update</option>
          </select>
          <select id="ait-f-sort" aria-label="Sort AIT listings" class="select" style="width:auto;">
            <option value="distance_ait" ${sortBy === "distance_ait" ? "selected" : ""}>Nearest walking / driving</option>
            <option value="distance_ait_straight" ${sortBy === "distance_ait_straight" ? "selected" : ""}>Nearest straight-line</option>
            <option value="lowest_cost" ${sortBy === "lowest_cost" ? "selected" : ""}>Lowest monthly rent</option>
            <option value="recently_updated" ${sortBy === "recently_updated" ? "selected" : ""}>Recently updated</option>
          </select>
          ${(qText || radius !== "5" || gender || verStatus || maxBudget || sharing || foodInc || amenity || sortBy !== "distance_ait") ? `<button type="button" class="btn btn-ghost btn-sm" id="btn-ait-reset-bar">Reset</button>` : ""}
          <strong class="text-sm" style="margin-left:auto;">${items.length} listing${items.length === 1 ? "" : "s"} shown</strong>
        </div>

        <div class="map-page-grid" style="margin-bottom:2rem;">
          <div class="map-list-pane" id="ait-pg-list">
            ${items.length ? items.map((pg) => `
              <div class="map-pg-item ${Number(pg.id) === Number(selectedId) ? "active" : ""}" data-ait-list-pg="${pg.id}">
                <div style="display:flex;justify-content:space-between;gap:0.4rem;align-items:flex-start;">
                  <strong style="font-size:0.9rem;">${esc(pg.name)}</strong>
                  ${pg.ait_walking_distance_km != null
                    ? `<span class="badge badge-success">${pg.ait_walking_distance_km} km walk</span>`
                    : (pg.distance_from_ait_km != null ? `<span class="badge badge-warning">~${pg.distance_from_ait_km} km straight-line</span>` : "")}
                </div>
                <div class="text-xs muted" style="display:flex;gap:0.35rem;flex-wrap:wrap;align-items:center;margin-top:0.15rem;">
                  <span>${esc(pg.locality)} · ${esc(genderLabel(pg.gender_category))}</span>
                  ${geoConfidenceBadge(pg)}
                </div>
                <div class="text-xs muted" style="margin-top:0.25rem;">
                  ${pg.ait_driving_distance_km != null ? `Drive: ${pg.ait_driving_distance_km} km (~${pg.ait_driving_duration_min || "?"}m) · ` : ""}
                  Rent: ${pg.pricing?.min_rent != null ? `${fmtINR(pg.pricing.min_rent)}/mo` : "Not disclosed"}
                </div>
              </div>
            `).join("") : `<div class="muted text-sm" style="padding:1rem;">No approved listings match these filters.</div>`}
          </div>
          <div id="ait-map-wrap"></div>
        </div>

        <div class="section-head" style="margin-bottom:1rem;">
          <div>
            <h2>Nearby Properties (${items.length})</h2>
            <p class="text-xs muted" style="margin:0;">${esc(col.attribution)}</p>
          </div>
          <button type="button" class="btn btn-soft btn-sm" data-nav="/owner">${icon("building")} Own a PG near AIT? List it free</button>
        </div>

        ${items.length
          ? `<div class="pg-grid">${items.map((pg) => pgCard(pg, { isCompared: ctx.compareIds.includes(pg.id), compareFull: ctx.compareIds.length >= 4, compareCount: ctx.compareIds.length, showAitDistance: true })).join("")}</div>`
          : renderEmptyState(
              "No PGs match these AIT filters",
              "Try widening the radius or clearing the category/status filter. We never invent listings to fill empty results.",
              `<button type="button" class="btn btn-primary btn-sm" id="btn-ait-reset">Show All Within 5 km</button>`
            )}
      </div>
    `;

    const aitLm = {
      id: -1,
      name: campus.full_name,
      type: "college",
      locality: "Soladevanahalli",
      lat: campus.lat,
      lng: campus.lng,
    };

    mapCtrl = renderInteractiveMap(root.querySelector("#ait-map-wrap"), {
      pgs: items,
      landmarks: [aitLm],
      localities: ctx.meta.localities || [],
      selectedPgId: selectedId,
      activeLandmarkId: -1,
      focusCenter: { lat: campus.lat, lng: campus.lng, padLat: 0.022, padLng: 0.026 },
      radiusKmRings: [1, 5],
      height: "480px",
      onSelectPg: (pid) => {
        selectedId = pid;
        root.querySelectorAll("[data-ait-list-pg]").forEach((el) => el.classList.toggle("active", Number(el.dataset.aitListPg) === pid));
      },
      onOpenPg: (pid) => {
        const found = items.find((p) => p.id === pid);
        if (found) ctx.navigate(`/pg/${found.slug}`);
      },
    });

    root.querySelectorAll("[data-ait-list-pg]").forEach((el) => {
      el.addEventListener("click", () => {
        selectedId = Number(el.dataset.aitListPg);
        root.querySelectorAll("[data-ait-list-pg]").forEach((c) => c.classList.toggle("active", Number(c.dataset.aitListPg) === selectedId));
        if (mapCtrl) mapCtrl.selectPg(selectedId);
      });
    });

    const resetAit = () => { qText = ""; radius = "5"; gender = ""; verStatus = ""; maxBudget = ""; sharing = ""; foodInc = ""; amenity = ""; sortBy = "distance_ait"; draw(); };
    root.querySelector("#ait-f-q").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); qText = e.target.value.trim(); draw(); } });
    root.querySelector("#ait-f-q").addEventListener("change", (e) => { qText = e.target.value.trim(); draw(); });
    root.querySelector("#ait-f-radius").addEventListener("change", (e) => { radius = e.target.value; draw(); });
    root.querySelector("#ait-f-gender").addEventListener("change", (e) => { gender = e.target.value; draw(); });
    root.querySelector("#ait-f-budget").addEventListener("change", (e) => { maxBudget = e.target.value; draw(); });
    root.querySelector("#ait-f-sharing").addEventListener("change", (e) => { sharing = e.target.value; draw(); });
    root.querySelector("#ait-f-food").addEventListener("change", (e) => { foodInc = e.target.value; draw(); });
    root.querySelector("#ait-f-amenity").addEventListener("change", (e) => { amenity = e.target.value; draw(); });
    root.querySelector("#ait-f-status").addEventListener("change", (e) => { verStatus = e.target.value; draw(); });
    root.querySelector("#ait-f-sort").addEventListener("change", (e) => { sortBy = e.target.value; draw(); });
    root.querySelector("#btn-ait-reset")?.addEventListener("click", resetAit);
    root.querySelector("#btn-ait-reset-bar")?.addEventListener("click", resetAit);
    root.querySelector("#btn-ait-open-explore")?.addEventListener("click", () => {
      ctx.applySearch({ q: qText, near_ait: "1", max_ait_km: radius, gender, verification_status: verStatus, sort: sortBy });
    });
  }

  await draw();
}
