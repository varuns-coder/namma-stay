// Reusable UI Components for Namma Stay
import { api, esc, fmtDate, fmtINR, relativeDays } from "./api.js";
import { brandLogo, icon } from "./icons.js";

const VER_BADGE_MAP = {
  physically_verified: { label: "Physically Verified", cls: "badge-success", ic: "shield" },
  owner_confirmed: { label: "Owner Confirmed", cls: "badge-info", ic: "user" },
  source_listed: { label: "Source Listed", cls: "badge-neutral", ic: "globe" },
  pending_review: { label: "Pending Review", cls: "badge-warning", ic: "clock" },
  needs_update: { label: "Needs Update", cls: "badge-danger", ic: "alert" },
  rejected: { label: "Rejected", cls: "badge-danger", ic: "alert" },
};

const OWNER_CONF_MAP = {
  owner_confirmed: "Owner Confirmed",
  pending_confirmation: "Pending Confirmation",
  unconfirmed: "Unconfirmed",
};

export function ownerConfirmationLabel(status) {
  return OWNER_CONF_MAP[status] || "Unconfirmed";
}

export const VERIFICATION_GUIDE = [
  { status: "source_listed", label: "Source Listed", cls: "badge-neutral", meaning: "Collected from a public website or open map source (e.g. OpenStreetMap). Not yet confirmed by the owner or physically inspected." },
  { status: "owner_confirmed", label: "Owner Confirmed", cls: "badge-info", meaning: "Property details were confirmed by the owner or authorised representative. Not yet physically inspected by Namma Stay." },
  { status: "physically_verified", label: "Physically Verified", cls: "badge-success", meaning: "Checked on-site by an authorised Namma Stay reviewer. Re-confirm current availability and terms directly before paying any deposit." },
  { status: "needs_update", label: "Needs Update", cls: "badge-danger", meaning: "Details may be outdated or flagged for re-verification. Confirm directly with the property." },
];

export function verificationExplanation(status) {
  const found = VERIFICATION_GUIDE.find((g) => g.status === status);
  if (found) return found.meaning;
  if (status === "pending_review") return "Awaiting review — not yet confirmed by the owner or physically inspected.";
  return "Listing status is being reviewed.";
}

export function verificationBadge(status, isDemo = false) {
  const meta = VER_BADGE_MAP[status] || VER_BADGE_MAP.pending_review;
  const title = isDemo && status === "physically_verified"
    ? "Demo preview badge — illustrates completed physical verification, not a real property check."
    : `${meta.label}: ${verificationExplanation(status)}`;
  return `<span class="badge ${meta.cls}" title="${esc(title)}">${icon(meta.ic)}<span>${esc(meta.label)}${isDemo && status === "physically_verified" ? " (Demo)" : ""}</span></span>`;
}

export function geoConfidenceBadge(pg) {
  if (pg?.geo_validated) {
    return `<span class="badge badge-success" title="Property pin coordinate has been validated within Bengaluru bounds.">Verified pin</span>`;
  }
  const note = pg?.geo_validation_note ? ` (${pg.geo_validation_note})` : "";
  return `<span class="badge badge-warning" title="Approximate locality or landmark pin — exact building entrance not yet verified${esc(note)}.">Approx. pin</span>`;
}

export function genderLabel(cat) {
  if (cat === "boys") return "Boys PG";
  if (cat === "girls") return "Girls PG";
  if (cat === "unisex") return "Unisex / Co-Living";
  return "Gender not disclosed";
}

export function sharingLabel(count) {
  const n = Number(count);
  if (n === 1) return "Single Occupancy";
  if (n === 2) return "Double Sharing";
  if (n === 3) return "Triple Sharing";
  if (n === 4) return "Four Sharing";
  return Number.isFinite(n) && n > 0 ? `${n} Sharing` : "Not disclosed";
}

export function compareBtnLabel(isCompared, count = 0) {
  const suffix = count > 0 ? ` (${count}/4)` : "";
  return isCompared ? `${icon("check")} Added${suffix}` : `${icon("compare")} Compare${suffix}`;
}

export function disclosureBadge(pr) {
  const disclosed = Number(pr?.disclosed_recurring_count ?? Math.round(((pr?.transparency_score ?? 0) / 100) * 5));
  const total = Number(pr?.total_recurring_fields ?? 5);
  const hasMetered = (pr?.metered_items?.length || 0) > 0;
  if (disclosed >= total && !hasMetered) {
    return {
      text: "All recurring costs disclosed",
      cls: "badge-success",
      title: "Rent, food, electricity, maintenance, and laundry charges are all disclosed.",
    };
  }
  if (disclosed >= total && hasMetered) {
    return {
      text: "All recurring costs listed (usage-based)",
      cls: "badge-info",
      title: "All recurring items are identified; metered charges depend on actual monthly usage.",
    };
  }
  return {
    text: `${disclosed} of ${total} recurring costs disclosed`,
    cls: "badge-warning",
    title: "Some mandatory recurring charges are marked Not disclosed.",
  };
}

export function foodSummary(pg) {
  if (pg.food_included === 1) return "Food included";
  if (pg.food_included === 0 && pg.food_charge_monthly > 0) return `Food extra (${fmtINR(pg.food_charge_monthly)}/mo)`;
  if (pg.food_included === 0) return "Food not included";
  return "Food not disclosed";
}

export function formatAitDistanceChips(pg) {
  const chips = [];
  if (pg.ait_walking_distance_km != null) {
    const dur = pg.ait_walking_duration_min != null ? ` · ~${pg.ait_walking_duration_min} min` : "";
    chips.push(`<span class="badge badge-success" title="Actual walking route distance from AIT Soladevanahalli (OSRM/OpenStreetMap)">Walk ${pg.ait_walking_distance_km} km${esc(dur)}</span>`);
  }
  if (pg.ait_driving_distance_km != null) {
    const dur = pg.ait_driving_duration_min != null ? ` · ~${pg.ait_driving_duration_min} min` : "";
    chips.push(`<span class="badge badge-info" title="Actual driving route distance from AIT Soladevanahalli (OSRM/OpenStreetMap)">Drive ${pg.ait_driving_distance_km} km${esc(dur)}</span>`);
  }
  if (!chips.length && pg.distance_from_ait_km != null && pg.distance_from_ait_km <= 5.5) {
    chips.push(`<span class="badge badge-warning" title="Straight-line distance from AIT Soladevanahalli">~${pg.distance_from_ait_km} km straight-line</span>`);
  }
  return chips.length ? `<div class="ait-dist-chips">${chips.join("")}</div>` : "";
}

export const SAMPLE_PHOTOS = [
  "/images/pg-building-exterior.jpg",
  "/images/pg-double-room.jpg",
  "/images/pg-common-area.jpg",
  "/images/pg-single-room.jpg",
];

// Real, CC / Public-Domain Wikimedia Commons photographs of actual Bengaluru localities
// (Full file credits & licenses are bundled in /images/localities/attributions.json)
export const LOCALITY_PHOTO_ANCHORS = [
  { slug: "ait-soladevanahalli", label: "AIT Soladevanahalli", lat: 13.0857, lng: 77.4824, aliases: ["soladevanahalli", "acharya college main road", "achit nagar", "mspp colony", "thammenahalli village"], license: "CC BY-SA 3.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:A_far_view_of_the_AIT_admin_block.jpg" },
  { slug: "nagasandra", label: "Nagasandra / Chikkabanavara", lat: 13.0481, lng: 77.5003, aliases: ["nagasandra", "chikkabanavara", "coconut garden layout", "hesaraghatta road"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Nagasandra_metro_station_(as_of_Aug_%2722).jpg" },
  { slug: "bellandur", label: "Bellandur", lat: 12.9259, lng: 77.6762, aliases: ["bellandur", "sarjapur road"], license: "CC BY-SA 3.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Adarsh_Palm_Retreat_Row_Houses_Birds_Eye_View_6-23-2010_8-51-16_AM.jpg" },
  { slug: "brookefield", label: "Brookefield / ITPL", lat: 12.9665, lng: 77.7166, aliases: ["brookefield", "mahadevapura", "cv raman nagar"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:ITPL-Whitefield-Bangalore1.jpg" },
  { slug: "kundalahalli", label: "Kundalahalli", lat: 12.9690, lng: 77.7160, aliases: ["kundalahalli"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Kundalahalli_Lake.jpg" },
  { slug: "btm-layout", label: "BTM Layout", lat: 12.9166, lng: 77.6101, aliases: ["btm layout", "bommanahalli", "hosur road"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:BTM_Layout_metro_station_(Nov_%2724).jpg" },
  { slug: "malleswaram", label: "Malleswaram", lat: 13.0068, lng: 77.5713, aliases: ["malleswaram", "malleshwaram", "rajajinagar", "vijayanagar"], license: "CC0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Sampigeroad.JPG" },
  { slug: "whitefield", label: "Whitefield", lat: 12.9698, lng: 77.7499, aliases: ["whitefield"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Prestige_Shantiniketan_In_Whitefield_Main_Road.jpg" },
  { slug: "basavanagudi", label: "Basavanagudi", lat: 12.9406, lng: 77.5738, aliases: ["basavanagudi", "banashankari"], license: "CC BY-SA", sourceUrl: "https://commons.wikimedia.org/wiki/File:Bugle_Rock_Kahale.jpg" },
  { slug: "yelahanka", label: "Yelahanka", lat: 13.1007, lng: 77.5963, aliases: ["yelahanka", "jakkur"], license: "Public domain", sourceUrl: "https://commons.wikimedia.org/wiki/File:YelahankaNewTown.jpg" },
  { slug: "electronic-city", label: "Electronic City", lat: 12.8456, lng: 77.6603, aliases: ["electronic city"], license: "CC BY-SA 2.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Infosys_(4911287704).jpg" },
  { slug: "seshadripuram", label: "Seshadripuram", lat: 12.9912, lng: 77.5784, aliases: ["seshadripuram"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Arch_at_Mantri_Square,_Malleshwaram,_Bangalore_(2025)_01.jpg" },
  { slug: "shivajinagar", label: "Shivajinagar", lat: 12.9857, lng: 77.6057, aliases: ["shivajinagar", "benson town", "vasanth nagar"], license: "CC BY-SA 3.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Commercial_st.jpg" },
  { slug: "hsr-layout", label: "HSR Layout", lat: 12.9116, lng: 77.6389, aliases: ["hsr layout"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:2,_Park_-_HSR_Layout,_Bengaluru.jpg" },
  { slug: "marathahalli", label: "Marathahalli", lat: 12.9592, lng: 77.6974, aliases: ["marathahalli"], license: "CC BY-SA 3.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Marathahalli_Bridge.JPG" },
  { slug: "koramangala", label: "Koramangala", lat: 12.9352, lng: 77.6245, aliases: ["koramangala", "ejipura", "madiwala"], license: "Public domain", sourceUrl: "https://commons.wikimedia.org/wiki/File:Koramangala_Junction.JPG" },
  { slug: "indiranagar", label: "Indiranagar", lat: 12.9784, lng: 77.6408, aliases: ["indiranagar", "domlur", "ulsoor", "murugeshpalya"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Indiranagar_Metro_Station.jpg" },
  { slug: "thanisandra", label: "Manyata / Thanisandra", lat: 13.0586, lng: 77.6305, aliases: ["thanisandra", "nagavara", "manyata tech park", "hebbal", "kalyan nagar", "kammanahalli", "hennur", "horamavu", "rt nagar", "bellary road"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Manyata_Embassy_Business_Park.jpg" },
  { slug: "rajarajeshwari-nagar", label: "Rajarajeshwari Nagar", lat: 12.9234, lng: 77.5196, aliases: ["rajarajeshwari nagar", "rr nagar"], license: "CC0", sourceUrl: "https://commons.wikimedia.org/wiki/File:RR_Nagar_Arch_(2010).jpg" },
  { slug: "jayanagar", label: "Jayanagar", lat: 12.9299, lng: 77.5838, aliases: ["jayanagar", "jp nagar", "bannerghatta road"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Jayanagar,_Bangalore.jpg" },
  { slug: "kr-puram", label: "KR Puram", lat: 13.0012, lng: 77.6961, aliases: ["kr puram", "krishnarajapuram", "banaswadi"], license: "CC BY 3.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Cable-Bridge_over_Krishnarajapuram_Railway_station.jpg" },
  { slug: "kengeri", label: "Kengeri", lat: 12.9077, lng: 77.4820, aliases: ["kengeri"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:Kengeri_Bus_Terminal_metro_station_(2024)_03.jpg" },
  { slug: "mathikere", label: "Mathikere", lat: 13.0334, lng: 77.5572, aliases: ["mathikere", "yeshwanthpur", "sanjay nagar", "peenya"], license: "CC BY-SA 4.0", sourceUrl: "https://commons.wikimedia.org/wiki/File:J_P_Park-1-mathikere-bangalore-India.jpg" },
];

const DEFAULT_CITY_ANCHOR = {
  slug: "bengaluru",
  label: "Bengaluru",
  license: "CC BY-SA 4.0",
  sourceUrl: "https://commons.wikimedia.org/wiki/File:UB_City_towers,_Bangalore_(2025).jpg",
};

function approxDistKm(lat1, lng1, lat2, lng2) {
  const rad = Math.PI / 180;
  const dLat = (lat2 - lat1) * rad;
  const dLng = (lng2 - lng1) * rad;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLng / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function findLocalityPhotoAnchor(pg) {
  if (pg?.near_ait) {
    const loc = String(pg?.locality || "").toLowerCase();
    if (loc.includes("chikkabanavara") || loc.includes("nagasandra")) {
      return LOCALITY_PHOTO_ANCHORS.find((a) => a.slug === "nagasandra");
    }
    return LOCALITY_PHOTO_ANCHORS.find((a) => a.slug === "ait-soladevanahalli");
  }
  const loc = String(pg?.locality || "").trim().toLowerCase();
  if (loc) {
    const exact = LOCALITY_PHOTO_ANCHORS.find((a) => a.aliases.includes(loc));
    if (exact) return exact;
  }
  const lat = Number(pg?.lat);
  const lng = Number(pg?.lng);
  if (Number.isFinite(lat) && Number.isFinite(lng) && lat > 12.5 && lat < 13.5) {
    let best = null;
    let bestDist = Infinity;
    for (const a of LOCALITY_PHOTO_ANCHORS) {
      const d = approxDistKm(lat, lng, a.lat, a.lng);
      if (d < bestDist) {
        bestDist = d;
        best = a;
      }
    }
    if (best && bestDist <= 6.5) return best;
  }
  return DEFAULT_CITY_ANCHOR;
}

function photoHashIndex(pg) {
  const numericId = Number(pg?.id);
  if (Number.isFinite(numericId) && numericId > 0) {
    return numericId % SAMPLE_PHOTOS.length;
  }
  const key = String(pg?.slug || pg?.name || "namma-stay");
  let hash = 0;
  for (let i = 0; i < key.length; i += 1) {
    hash = (hash * 31 + key.charCodeAt(i)) >>> 0;
  }
  return hash % SAMPLE_PHOTOS.length;
}

export function resolvePgPhotos(pg) {
  if (Array.isArray(pg?.images) && pg.images.length > 0) {
    return { photos: pg.images, isSample: false, isAreaPhoto: false, areaAnchor: null };
  }
  const anchor = findLocalityPhotoAnchor(pg);
  const areaUrl = `/images/localities/${anchor.slug}.jpg`;
  const start = photoHashIndex(pg);
  const sampleInteriors = [
    SAMPLE_PHOTOS[start % SAMPLE_PHOTOS.length],
    SAMPLE_PHOTOS[(start + 1) % SAMPLE_PHOTOS.length],
  ];
  return {
    photos: [areaUrl, ...sampleInteriors],
    isSample: true,
    isAreaPhoto: true,
    areaAnchor: anchor,
  };
}

export function pgCard(pg, { isCompared = false, compareFull = false, compareCount = 0, showAitDistance = false } = {}) {
  const { photos, isSample, isAreaPhoto, areaAnchor } = resolvePgPhotos(pg);
  const hasPhoto = photos.length > 0;
  const img = hasPhoto ? photos[0] : null;
  const pr = pg.pricing || {};
  const est = pr.estimated_monthly_total;
  const basisLabel = pr.base_sharing_label || (pr.base_sharing_count ? sharingLabel(pr.base_sharing_count) : null);
  const sharingTxt = (pg.sharing_options || []).map((s) => sharingLabel(s).replace(" Occupancy", "")).join(" · ") || "Not disclosed";
  const miniAmenities = (pg.amenities || []).slice(0, 4).map((a) => `<span class="mini-tag">${esc(a.label)}</span>`).join("");
  const extraCount = Math.max(0, (pg.amenities || []).length - 4);
  const srcShort = pg.source_name ? pg.source_name.replace(" (ODbL)", "") : "Not disclosed";
  const badgeText = isAreaPhoto && areaAnchor ? `Area · ${areaAnchor.label}` : "Sample photo";
  const badgeTitle = isAreaPhoto && areaAnchor
    ? `Real Wikimedia Commons photograph of ${areaAnchor.label} (${areaAnchor.license}) matched to this listing's location. Actual building/room photos not yet submitted by the owner.`
    : "Illustrative sample photo — actual property photos have not been submitted by the owner yet.";

  return `
    <article class="pg-card" data-card-id="${pg.id}">
      <div class="pg-card-media ${hasPhoto ? "" : "pg-card-no-photo"}" data-nav="/pg/${esc(pg.slug)}">
        ${hasPhoto
          ? `<img src="${esc(img)}" alt="${esc(isAreaPhoto && areaAnchor ? `${areaAnchor.label} neighbourhood near ${pg.name}` : `${pg.name} — ${pg.locality}`)}" loading="lazy" />`
          : `<div class="no-photo-placeholder">${icon("building")}<span>Photo not disclosed</span></div>`}
        <div class="pg-media-badges">
          ${pg.is_demo ? `<span class="badge badge-demo">Demo Data</span>` : ""}
          ${isSample && !pg.is_demo ? `<span class="badge badge-sample" title="${esc(badgeTitle)}">${esc(badgeText)}</span>` : ""}
          ${pg.is_featured ? `<span class="badge badge-featured">${esc(pg.featured_label || "Featured")}</span>` : ""}
        </div>
        <button type="button" class="pg-fav-btn ${pg.is_favorite ? "saved" : ""}" data-fav-id="${pg.id}" aria-label="${pg.is_favorite ? "Remove from saved PGs" : "Save PG"}" title="${pg.is_favorite ? "Saved" : "Save PG"}">
          ${icon(pg.is_favorite ? "heartFilled" : "heart")}
        </button>
      </div>
      <div class="pg-card-body">
        <div>
          <h3 class="pg-card-title" data-nav="/pg/${esc(pg.slug)}">${esc(pg.name)}</h3>
          <div class="pg-card-loc">
            ${icon("pin")}
            <span>${esc(pg.locality)}, ${esc(pg.city)}</span>
            ${pg.distance_km != null && !showAitDistance ? `<span class="badge badge-warning" style="margin-left:auto;">~${pg.distance_km} km est.</span>` : ""}
          </div>
          ${(showAitDistance || pg.near_ait) ? formatAitDistanceChips(pg) : ""}
        </div>

        <div class="pg-price-box">
          <div>
            <div class="pg-price-main">${pr.min_rent != null ? `${fmtINR(pr.min_rent)}/mo` : "Not disclosed"}</div>
            <div class="pg-price-sub">${basisLabel ? `From ${esc(basisLabel)}` : `Base rent (${esc(sharingTxt)})`}</div>
          </div>
          <div style="text-align:right;">
            <div class="text-xs tabular" style="font-weight:700;color:var(--ink);">${est != null ? `${fmtINR(est)}/mo` : "Not disclosed"}</div>
            <div class="pg-price-sub">${est != null ? (pr.is_partial ? "Partial est. (excludes undisclosed)" : "Est. monthly total") : "Insufficient cost data"}</div>
          </div>
        </div>
        <div class="text-xs muted" style="display:flex;justify-content:space-between;gap:0.5rem;flex-wrap:wrap;">
          <span>Deposit: <strong class="tabular" style="color:var(--ink);">${pr.security_deposit != null ? fmtINR(pr.security_deposit) : "Not disclosed"}</strong></span>
          <span>${pr.one_time_charges != null ? `One-time: <strong class="tabular" style="color:var(--ink);">${fmtINR(pr.one_time_charges)}</strong>` : "One-time: Not disclosed"}</span>
        </div>

        <div class="pg-meta-row">
          <span class="badge badge-neutral">${esc(genderLabel(pg.gender_category))}</span>
          <span class="badge badge-neutral">${icon("utensils")} ${esc(foodSummary(pg))}</span>
        </div>

        <div class="pg-amenities-mini">
          ${miniAmenities || `<span class="mini-tag">Amenities: Not disclosed</span>`}
          ${extraCount > 0 ? `<span class="mini-tag">+${extraCount} more</span>` : ""}
        </div>

        <div style="margin-top:0.15rem;display:flex;flex-wrap:wrap;gap:0.35rem;align-items:center;">
          ${verificationBadge(pg.verification_status, pg.is_demo)}
          ${geoConfidenceBadge(pg)}
          <span class="text-xs muted" title="Data source">Source: ${esc(srcShort)}</span>
        </div>

        <div class="pg-updated-row">
          <span>${icon("clock")} ${esc(relativeDays(pg.source_last_checked_at || pg.last_updated_at))}</span>
          ${pg.ratings && pg.ratings.count > 0 ? `<span style="display:inline-flex;align-items:center;gap:0.2rem;font-weight:600;color:var(--ink);">${icon("star")} ${pg.ratings.overall} (${pg.ratings.count}${pg.ratings.demo_count ? " demo" : ""})</span>` : `<span class="muted">No reviews yet</span>`}
        </div>
      </div>
      <div class="pg-card-footer" style="flex-wrap:wrap;">
        <button type="button" class="btn btn-primary btn-sm" data-nav="/pg/${esc(pg.slug)}">View Details</button>
        <button type="button" class="btn ${isCompared ? "btn-soft" : "btn-secondary"} btn-sm" data-compare-id="${pg.id}" aria-pressed="${isCompared}" ${!isCompared && compareFull ? "disabled title='Maximum 4 PGs selected'" : ""}>
          ${compareBtnLabel(isCompared, compareCount)}
        </button>
        ${pg.has_confirmed_phone && pg.confirmed_phone ? `<a class="btn btn-soft btn-sm" href="tel:${esc(pg.confirmed_phone)}">${icon("phone")} Call</a>` : ""}
        ${pg.has_confirmed_whatsapp && pg.confirmed_whatsapp ? `<a class="btn btn-soft btn-sm" target="_blank" rel="noopener noreferrer" href="https://wa.me/${esc(pg.confirmed_whatsapp.replace(/\D/g, ""))}">${icon("phone")} WhatsApp</a>` : ""}
      </div>
    </article>
  `;
}

export function pricingBreakdownCard(pg, { isCompared = false, compareFull = false, compareCount = 0, previewMode = false } = {}) {
  const pr = pg.pricing || {};
  const disc = disclosureBadge(pr);
  const basisLabel = pr.base_sharing_label || (pr.base_sharing_count ? sharingLabel(pr.base_sharing_count) : null);
  const basisDetail = pr.base_room_type && pr.base_room_type !== basisLabel ? pr.base_room_type : basisLabel;

  const rows = (pr.breakdown || []).map((item) => {
    let valHtml = esc(item.display);
    if (item.status === "included") valHtml = `<span style="color:var(--ok);">${esc(item.display)}</span>`;
    if (item.status === "not_disclosed") valHtml = `<span style="color:var(--danger);font-weight:600;">Not disclosed</span>`;
    if (item.status === "metered") valHtml = `<span style="color:var(--warn);font-weight:600;">${esc(item.display)}</span>`;
    return `<tr><td>${esc(item.label)}</td><td>${valHtml}</td></tr>`;
  }).join("");

  return `
    <div class="detail-section pricing-sticky" aria-labelledby="pricing-heading">
      <div class="pricing-card-head">
        <h2 id="pricing-heading" style="margin:0;">${icon("wallet")} Transparent Monthly Cost</h2>
        <span class="badge ${disc.cls}" title="${esc(disc.title)}">${esc(disc.text)}</span>
      </div>
      <p class="text-xs muted" style="margin:0 0 0.75rem;">
        Estimated recurring monthly expense — missing charges are marked <strong>Not disclosed</strong>, never guessed.
      </p>

      <table class="pricing-table" aria-label="Monthly recurring cost breakdown">
        <tbody>${rows}</tbody>
      </table>

      <div class="pricing-total-row">
        <div>
          <div style="font-weight:700;font-size:0.9rem;">Estimated Monthly Total</div>
          ${basisDetail ? `<div class="estimate-basis-line">Calculated using the <strong>${esc(basisDetail)}</strong> room</div>` : ""}
          <div class="text-xs muted">${pr.estimated_monthly_total != null ? (pr.is_partial ? "Partial estimate — excludes metered or undisclosed items" : "Includes all disclosed mandatory recurring costs") : "Insufficient disclosed data to calculate total"}</div>
        </div>
        <strong class="tabular">${pr.estimated_monthly_total != null ? `${fmtINR(pr.estimated_monthly_total)}<span class="pricing-unit">/mo</span>` : "N/A"}</strong>
      </div>

      ${(pr.missing_items?.length || pr.metered_items?.length) ? `
        <div class="callout callout-warn" style="margin-bottom:0.8rem;">
          ${icon("alert")}
          <div class="text-xs">
            ${pr.metered_items?.length ? `<div><strong>Variable:</strong> ${esc(pr.metered_items.join(", "))}</div>` : ""}
            ${pr.missing_items?.length ? `<div><strong>Not disclosed:</strong> ${esc(pr.missing_items.join(", "))}</div>` : ""}
          </div>
        </div>
      ` : ""}

      <div class="pricing-separates">
        <div class="pricing-sep-row"><span class="muted">Security deposit (refundable — confirm terms)</span><strong class="tabular">${pr.security_deposit != null ? fmtINR(pr.security_deposit) : "Not disclosed"}</strong></div>
        <div class="pricing-sep-row"><span class="muted">One-time charges (kept separate from monthly)</span><strong class="tabular">${pr.one_time_charges != null ? fmtINR(pr.one_time_charges) : "Not disclosed"}</strong></div>
        ${pr.one_time_charges_note ? `<div class="text-xs muted">Note: ${esc(pr.one_time_charges_note)}</div>` : ""}
        ${pr.optional_charges_note ? `<div class="text-xs muted" style="margin-top:0.15rem;"><strong>Optional:</strong> ${esc(pr.optional_charges_note)}</div>` : ""}
      </div>
      <div class="text-xs muted" style="margin:-0.3rem 0 0.75rem;line-height:1.4;">
        ${esc(verificationExplanation(pg.verification_status))}
      </div>

      <div class="pricing-actions">
        ${!previewMode && pg.has_confirmed_phone && pg.confirmed_phone ? `<a class="btn btn-primary btn-block" href="tel:${esc(pg.confirmed_phone)}">${icon("phone")} Call (${esc(pg.confirmed_phone)})</a>` : ""}
        ${!previewMode && pg.has_confirmed_whatsapp && pg.confirmed_whatsapp ? `<a class="btn btn-soft btn-block" target="_blank" rel="noopener noreferrer" href="https://wa.me/${esc(pg.confirmed_whatsapp.replace(/\D/g, ""))}">${icon("phone")} WhatsApp</a>` : ""}
        ${pg.official_website ? `<a class="btn btn-secondary btn-block" target="_blank" rel="noopener noreferrer" href="${esc(pg.official_website)}">${icon("globe")} Visit Official Website</a>` : ""}
        ${pg.source_url && pg.source_url !== pg.official_website ? `<a class="btn btn-ghost btn-sm btn-block" target="_blank" rel="noopener noreferrer" href="${esc(pg.source_url)}">${icon("globe")} View Source Record (${esc(pg.source_name || "Source")})</a>` : ""}
        ${previewMode ? `
          <div class="callout callout-info">
            ${icon("shield")}
            <div class="text-xs"><strong>Research preview mode.</strong> Phone/WhatsApp buttons and public actions are hidden — this listing is pending review and not public.</div>
          </div>
        ` : (!(pg.has_confirmed_phone || pg.has_confirmed_whatsapp || pg.official_website) ? `
          <div class="callout callout-info">
            ${icon("alert")}
            <div class="text-xs"><strong>Confirmed public contact not disclosed.</strong> Namma Stay shows Call/WhatsApp buttons only after confirming a phone number belongs to the property.</div>
          </div>
        ` : "")}
        ${!previewMode ? `
        <div class="pricing-action-pair">
          <button type="button" class="btn ${isCompared ? "btn-soft" : "btn-secondary"} btn-sm" data-compare-id="${pg.id}" aria-pressed="${isCompared}" ${!isCompared && compareFull ? "disabled title='Maximum 4 PGs selected'" : ""}>${compareBtnLabel(isCompared, compareCount)}</button>
          <button type="button" class="btn btn-secondary btn-sm" data-fav-id="${pg.id}" aria-pressed="${Boolean(pg.is_favorite)}">${icon(pg.is_favorite ? "heartFilled" : "heart")} ${pg.is_favorite ? "Saved" : "Save PG"}</button>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" data-report-pg="${pg.id}">${icon("flag")} Report incorrect info</button>
        ` : ""}
      </div>
    </div>
  `;
}

export function showToast(message, type = "info") {
  const region = document.getElementById("toast-region");
  if (!region) return;
  const el = document.createElement("div");
  el.className = `toast ${type === "error" ? "toast-error" : type === "success" ? "toast-success" : ""}`;
  el.textContent = message;
  region.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transition = "opacity 250ms ease";
    setTimeout(() => el.remove(), 260);
  }, 3600);
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (root) root.innerHTML = "";
}

export function openLightbox(src, alt = "PG Photo") {
  const root = document.getElementById("modal-root");
  root.innerHTML = `
    <div class="modal-backdrop" data-close-modal>
      <div class="modal-box" style="max-width:860px;padding:0.75rem;background:#0f1917;" role="dialog" aria-modal="true" aria-label="Property photo viewer">
        <button type="button" class="modal-close" data-close-modal aria-label="Close">&times;</button>
        <img src="${esc(src)}" alt="${esc(alt)}" style="width:100%;max-height:78vh;object-fit:contain;border-radius:12px;" />
      </div>
    </div>
  `;
  root.querySelectorAll("[data-close-modal]").forEach((el) => {
    el.addEventListener("click", (e) => { if (e.target === el || el.classList.contains("modal-close")) closeModal(); });
  });
}

export function openReportModal({ targetType, targetId, targetLabel, onDone }) {
  const root = document.getElementById("modal-root");
  root.innerHTML = `
    <div class="modal-backdrop" data-close-modal>
      <div class="modal-box" role="dialog" aria-modal="true" aria-label="Report listing or review">
        <button type="button" class="modal-close" data-close-modal aria-label="Close">&times;</button>
        <h2 style="margin:0 0 0.35rem;font-size:1.25rem;">Report ${targetType === "review" ? "Review" : "Listing"}</h2>
        <p class="text-sm muted" style="margin:0 0 1rem;">Help keep Namma Stay trustworthy: <strong>${esc(targetLabel || "")}</strong></p>
        <form id="report-form" style="display:flex;flex-direction:column;gap:0.85rem;">
          <div class="field">
            <label for="report-reason">Reason</label>
            <select id="report-reason" class="select" required>
              <option value="Outdated or incorrect pricing">Outdated or incorrect pricing</option>
              <option value="Missing or misleading amenities">Missing or misleading amenities</option>
              <option value="Incorrect address or map pin">Incorrect address or map pin</option>
              <option value="Fake or abusive content">Fake or abusive content</option>
              <option value="Property closed or unavailable">Property closed or unavailable</option>
            </select>
          </div>
          <div class="field">
            <label for="report-details">Additional details</label>
            <textarea id="report-details" class="textarea" placeholder="Share what looked inaccurate so our moderators can verify it..."></textarea>
          </div>
          <div id="report-err" class="callout callout-danger" hidden></div>
          <button type="submit" class="btn btn-primary btn-block">Submit Report</button>
        </form>
      </div>
    </div>
  `;
  root.querySelectorAll("[data-close-modal]").forEach((el) => {
    el.addEventListener("click", (e) => { if (e.target === el || el.classList.contains("modal-close")) closeModal(); });
  });
  root.querySelector("#report-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = root.querySelector("#report-err");
    errEl.hidden = true;
    try {
      const res = await api.post("/api/reports", {
        target_type: targetType,
        target_id: targetId,
        reason: root.querySelector("#report-reason").value,
        details: root.querySelector("#report-details").value,
      });
      closeModal();
      showToast(res.message || "Report submitted.", "success");
      if (onDone) onDone();
    } catch (err) {
      errEl.textContent = err.message;
      errEl.hidden = false;
    }
  });
}

// Reusable Auth Form Renderer (used inside both /login page and Guest Login Modal)
export function mountAuthUI(container, {
  initialMode = "email",
  reasonText = "",
  googleEnabled = false,
  onSuccess = null,
  onNavigateLegal = null,
}) {
  let method = initialMode; // "email" | "phone"
  let emailSub = "login"; // "login" | "register" | "forgot" | "reset"
  let otpSent = false;
  let phoneVal = "";
  let demoOtp = "";
  let demoResetToken = "";

  function render() {
    container.innerHTML = `
      <div style="text-align:center;margin-bottom:1rem;">
        <div style="display:inline-flex;align-items:center;gap:0.5rem;margin-bottom:0.4rem;">
          ${brandLogo(34)}
          <strong style="font-size:1.25rem;letter-spacing:-0.02em;">Namma Stay</strong>
        </div>
        <p class="text-sm muted" style="margin:0;">${esc(reasonText || "Sign in to save PGs, submit reviews, or manage listings.")}</p>
      </div>

      <button type="button" class="btn btn-secondary btn-block" id="btn-google-signin" style="margin-bottom:0.75rem;">
        ${icon("google")} Continue with Google
      </button>
      ${!googleEnabled ? `<div class="text-xs muted" style="text-align:center;margin:-0.35rem 0 0.75rem;">Google OAuth endpoint ready — add <code>GOOGLE_CLIENT_ID</code> in <code>.env</code> to activate live sign-in.</div>` : ""}

      <div class="divider-text">or continue with</div>

      <div class="auth-tabs" role="tablist">
        <button type="button" class="auth-tab ${method === "email" ? "active" : ""}" data-method="email" role="tab">Email</button>
        <button type="button" class="auth-tab ${method === "phone" ? "active" : ""}" data-method="phone" role="tab">Phone OTP</button>
      </div>

      <div id="auth-msg" hidden style="margin-bottom:0.8rem;"></div>

      ${method === "email" ? renderEmailForm() : renderPhoneForm()}

      <div class="text-xs muted" style="margin-top:1.1rem;text-align:center;line-height:1.5;">
        By continuing, you agree to our <a href="#/terms" data-legal="terms">Terms of Service</a> and <a href="#/privacy" data-legal="privacy">Privacy Policy</a>.
      </div>
    `;

    container.querySelectorAll("[data-method]").forEach((btn) => {
      btn.addEventListener("click", () => { method = btn.dataset.method; render(); });
    });

    container.querySelectorAll("[data-legal]").forEach((a) => {
      a.addEventListener("click", (e) => {
        if (onNavigateLegal) {
          e.preventDefault();
          onNavigateLegal(`/${a.dataset.legal}`);
        }
      });
    });

    container.querySelector("#btn-google-signin")?.addEventListener("click", async () => {
      try {
        await api.post("/api/auth/google", { id_token: "" });
      } catch (err) {
        setMsg(err.message, "info");
      }
    });

    bindEmailHandlers();
    bindPhoneHandlers();
  }

  function setMsg(text, tone = "danger") {
    const el = container.querySelector("#auth-msg");
    if (!el) return;
    el.className = `callout callout-${tone === "success" ? "ok" : tone === "info" ? "info" : "danger"}`;
    el.textContent = text;
    el.hidden = false;
  }

  function renderEmailForm() {
    if (emailSub === "register") {
      return `
        <form id="auth-register-form" style="display:flex;flex-direction:column;gap:0.75rem;">
          <div class="field"><label for="reg-name">Full name</label><input id="reg-name" class="input" required placeholder="e.g. Priya Nair" /></div>
          <div class="field"><label for="reg-email">Email address</label><input id="reg-email" class="input" type="email" required placeholder="you@example.com" /></div>
          <div class="field"><label for="reg-pw">Password (min 8 chars)</label><input id="reg-pw" class="input" type="password" minlength="8" required /></div>
          <div class="field">
            <label for="reg-type">I am joining as</label>
            <select id="reg-type" class="select">
              <option value="user">Student / Working Professional</option>
              <option value="owner">PG Owner (submit &amp; manage listings)</option>
            </select>
          </div>
          <button type="submit" class="btn btn-primary btn-block">Create Account</button>
          <div class="text-xs" style="text-align:center;">Already have an account? <button type="button" class="btn-ghost" style="border:none;padding:0;color:var(--brand);font-weight:600;" data-esub="login">Log in</button></div>
        </form>`;
    }
    if (emailSub === "forgot") {
      return `
        <form id="auth-forgot-form" style="display:flex;flex-direction:column;gap:0.75rem;">
          <div class="field"><label for="fg-email">Account email</label><input id="fg-email" class="input" type="email" required placeholder="you@example.com" /></div>
          <button type="submit" class="btn btn-primary btn-block">Send Reset Token</button>
          <div class="text-xs" style="text-align:center;"><button type="button" class="btn-ghost" style="border:none;padding:0;color:var(--brand);font-weight:600;" data-esub="login">Back to login</button></div>
        </form>`;
    }
    if (emailSub === "reset") {
      return `
        <form id="auth-reset-form" style="display:flex;flex-direction:column;gap:0.75rem;">
          ${demoResetToken ? `<div class="callout callout-info text-xs">Demo token: <code style="word-break:break-all;">${esc(demoResetToken)}</code></div>` : ""}
          <div class="field"><label for="rs-token">Reset token</label><input id="rs-token" class="input" required value="${esc(demoResetToken)}" /></div>
          <div class="field"><label for="rs-pw">New password (min 8 chars)</label><input id="rs-pw" class="input" type="password" minlength="8" required /></div>
          <button type="submit" class="btn btn-primary btn-block">Reset Password</button>
          <div class="text-xs" style="text-align:center;"><button type="button" class="btn-ghost" style="border:none;padding:0;color:var(--brand);font-weight:600;" data-esub="login">Back to login</button></div>
        </form>`;
    }
    return `
      <form id="auth-login-form" style="display:flex;flex-direction:column;gap:0.75rem;">
        <div class="field"><label for="lg-email">Email address</label><input id="lg-email" class="input" type="email" required placeholder="you@example.com" /></div>
        <div class="field"><label for="lg-pw">Password</label><input id="lg-pw" class="input" type="password" required /></div>
        <div style="text-align:right;margin-top:-0.35rem;">
          <button type="button" class="btn-ghost text-xs" style="border:none;padding:0;color:var(--brand);" data-esub="forgot">Forgot Password?</button>
        </div>
        <button type="submit" class="btn btn-primary btn-block">Log In with Email</button>
        <div class="text-xs" style="text-align:center;">New to Namma Stay? <button type="button" class="btn-ghost" style="border:none;padding:0;color:var(--brand);font-weight:600;" data-esub="register">Create an account</button></div>
        <div style="margin-top:0.5rem;padding:0.6rem;border-radius:10px;background:var(--surface-alt);" class="text-xs muted">
          <strong>Demo accounts:</strong>
          User: <code>priya.demo@nammastay.example</code> / <code>DemoPass#123</code><br/>
          Owner: <code>owner.demo@nammastay.example</code> / <code>OwnerPass#123</code><br/>
          Admin: <code>admin.demo@nammastay.example</code> / <code>AdminPass#123</code>
        </div>
      </form>`;
  }

  function renderPhoneForm() {
    if (!otpSent) {
      return `
        <form id="auth-otp-send-form" style="display:flex;flex-direction:column;gap:0.75rem;">
          <div class="field">
            <label for="ph-num">Mobile number (India)</label>
            <input id="ph-num" class="input" type="tel" required placeholder="9876543210" value="${esc(phoneVal)}" />
          </div>
          <button type="submit" class="btn btn-primary btn-block">Send 6-Digit OTP</button>
          <p class="text-xs muted" style="margin:0;text-align:center;">5-min expiry · 3 retry limit · 30s resend cooldown.</p>
        </form>`;
    }
    return `
      <form id="auth-otp-verify-form" style="display:flex;flex-direction:column;gap:0.75rem;">
        ${demoOtp ? `<div class="callout callout-info text-xs"><strong>Demo Mode OTP:</strong> <code>${esc(demoOtp)}</code> (SMS gateway not configured locally)</div>` : ""}
        <div class="field"><label for="otp-code">Enter 6-digit OTP sent to ${esc(phoneVal)}</label><input id="otp-code" class="input" inputmode="numeric" maxlength="6" required placeholder="123456" /></div>
        <div class="field"><label for="otp-name">Your name (for new accounts)</label><input id="otp-name" class="input" placeholder="Optional" /></div>
        <button type="submit" class="btn btn-primary btn-block">Verify OTP &amp; Continue</button>
        <div style="display:flex;justify-content:space-between;" class="text-xs">
          <button type="button" class="btn-ghost" style="border:none;padding:0;color:var(--brand);" id="otp-change-phone">Change number</button>
          <button type="button" class="btn-ghost" style="border:none;padding:0;color:var(--brand);" id="otp-resend">Resend OTP</button>
        </div>
      </form>`;
  }

  function bindEmailHandlers() {
    container.querySelectorAll("[data-esub]").forEach((btn) => {
      btn.addEventListener("click", () => { emailSub = btn.dataset.esub; render(); });
    });

    container.querySelector("#auth-login-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api.post("/api/auth/login", {
          email: container.querySelector("#lg-email").value,
          password: container.querySelector("#lg-pw").value,
        });
        if (onSuccess) onSuccess(res.user, res);
      } catch (err) {
        setMsg(err.message);
      }
    });

    container.querySelector("#auth-register-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api.post("/api/auth/register", {
          name: container.querySelector("#reg-name").value,
          email: container.querySelector("#reg-email").value,
          password: container.querySelector("#reg-pw").value,
          account_type: container.querySelector("#reg-type").value,
        });
        if (res.demo_verify_token) {
          showToast(`Account created! Demo email verify token available in Profile.`, "success");
        }
        if (onSuccess) onSuccess(res.user, res);
      } catch (err) {
        setMsg(err.message);
      }
    });

    container.querySelector("#auth-forgot-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api.post("/api/auth/forgot-password", {
          email: container.querySelector("#fg-email").value,
        });
        demoResetToken = res.demo_reset_token || "";
        emailSub = "reset";
        render();
        setMsg(res.message, "info");
      } catch (err) {
        setMsg(err.message);
      }
    });

    container.querySelector("#auth-reset-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api.post("/api/auth/reset-password", {
          token: container.querySelector("#rs-token").value,
          new_password: container.querySelector("#rs-pw").value,
        });
        emailSub = "login";
        render();
        setMsg(res.message, "success");
      } catch (err) {
        setMsg(err.message);
      }
    });
  }

  function bindPhoneHandlers() {
    container.querySelector("#auth-otp-send-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      phoneVal = container.querySelector("#ph-num").value;
      try {
        const res = await api.post("/api/auth/otp/send", { phone: phoneVal });
        phoneVal = res.phone;
        demoOtp = res.demo_otp || "";
        otpSent = true;
        render();
      } catch (err) {
        setMsg(err.message);
      }
    });

    container.querySelector("#auth-otp-verify-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api.post("/api/auth/otp/verify", {
          phone: phoneVal,
          otp: container.querySelector("#otp-code").value,
          name: container.querySelector("#otp-name").value,
        });
        if (onSuccess) onSuccess(res.user, res);
      } catch (err) {
        setMsg(err.message);
      }
    });

    container.querySelector("#otp-change-phone")?.addEventListener("click", () => { otpSent = false; demoOtp = ""; render(); });
    container.querySelector("#otp-resend")?.addEventListener("click", async () => {
      try {
        const res = await api.post("/api/auth/otp/send", { phone: phoneVal });
        demoOtp = res.demo_otp || "";
        render();
        setMsg("New OTP sent.", "success");
      } catch (err) {
        setMsg(err.message);
      }
    });
  }

  render();
}

export function openAuthModal({ reasonText, googleEnabled, onSuccess, onNavigateLegal }) {
  const root = document.getElementById("modal-root");
  root.innerHTML = `
    <div class="modal-backdrop" data-close-modal>
      <div class="modal-box" role="dialog" aria-modal="true" aria-label="Sign in to Namma Stay">
        <button type="button" class="modal-close" data-close-modal aria-label="Close">&times;</button>
        <div id="auth-modal-inner"></div>
      </div>
    </div>
  `;
  root.querySelectorAll("[data-close-modal]").forEach((el) => {
    el.addEventListener("click", (e) => { if (e.target === el || el.classList.contains("modal-close")) closeModal(); });
  });
  mountAuthUI(root.querySelector("#auth-modal-inner"), {
    reasonText,
    googleEnabled,
    onSuccess: (user, meta) => {
      closeModal();
      if (onSuccess) onSuccess(user, meta);
    },
    onNavigateLegal: (path) => {
      closeModal();
      if (onNavigateLegal) onNavigateLegal(path);
    },
  });
}

export function renderRatingBars(ratings) {
  const items = [
    ["Cleanliness", ratings.cleanliness],
    ["Food quality", ratings.food_quality],
    ["Safety", ratings.safety],
    ["Staff behaviour", ratings.staff_behaviour],
    ["Facilities", ratings.facilities],
    ["Value for money", ratings.value_for_money],
  ];
  return items.map(([label, val]) => {
    const pct = val != null ? Math.round((Number(val) / 5) * 100) : 0;
    return `
      <div class="rating-bar-row">
        <span class="muted">${esc(label)}</span>
        <div class="rating-track"><div class="rating-fill" style="width:${pct}%"></div></div>
        <strong class="tabular">${val != null ? val : "—"}</strong>
      </div>`;
  }).join("");
}

export function renderEmptyState(title, message, ctaHtml = "") {
  return `
    <div class="empty-state">
      <div style="display:inline-flex;width:48px;height:48px;border-radius:14px;background:var(--brand-soft);color:var(--brand);align-items:center;justify-content:center;">${icon("search")}</div>
      <h3>${esc(title)}</h3>
      <p>${esc(message)}</p>
      ${ctaHtml}
    </div>
  `;
}

export { fmtDate };
