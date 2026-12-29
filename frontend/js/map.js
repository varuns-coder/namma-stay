// Interactive SVG Locality Map with Pan, Zoom, Clickable PG & Landmark Pins
import { esc, fmtINR } from "./api.js";
import { genderLabel, geoConfidenceBadge } from "./components.js";

const LM_COLORS = {
  college: "#2b6cb0",
  office: "#7c3aed",
  metro: "#c96a2b",
  hospital: "#b8323a",
  market: "#0e7a55",
};

const LM_LABELS = {
  college: "College",
  office: "Office / Tech Park",
  metro: "Metro Station",
  hospital: "Hospital",
  market: "Market",
};

export function renderInteractiveMap(container, {
  pgs = [],
  landmarks = [],
  localities = [],
  selectedPgId = null,
  activeLandmarkId = null,
  focusCenter = null,
  radiusKmRings = [],
  height = "580px",
  onSelectPg = null,
  onOpenPg = null,
}) {
  // Default bounding box covering Bengaluru localities or focused campus radius
  const allPts = [
    ...pgs.map((p) => ({ lat: p.lat, lng: p.lng })),
    ...landmarks.map((l) => ({ lat: l.lat, lng: l.lng })),
    ...(focusCenter ? [focusCenter] : localities.map((l) => ({ lat: l.lat, lng: l.lng }))),
  ].filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lng));

  let minLat, maxLat, minLng, maxLng;
  if (focusCenter && Number.isFinite(focusCenter.lat) && Number.isFinite(focusCenter.lng)) {
    const padLat = focusCenter.padLat ?? 0.025;
    const padLng = focusCenter.padLng ?? 0.032;
    const pts = allPts.length ? allPts : [focusCenter];
    minLat = Math.min(focusCenter.lat - padLat, ...pts.map((p) => p.lat)) - 0.004;
    maxLat = Math.max(focusCenter.lat + padLat, ...pts.map((p) => p.lat)) + 0.004;
    minLng = Math.min(focusCenter.lng - padLng, ...pts.map((p) => p.lng)) - 0.005;
    maxLng = Math.max(focusCenter.lng + padLng, ...pts.map((p) => p.lng)) + 0.005;
  } else {
    minLat = allPts.length ? Math.min(...allPts.map((p) => p.lat)) - 0.02 : 12.78;
    maxLat = allPts.length ? Math.max(...allPts.map((p) => p.lat)) + 0.02 : 13.16;
    minLng = allPts.length ? Math.min(...allPts.map((p) => p.lng)) - 0.025 : 77.46;
    maxLng = allPts.length ? Math.max(...allPts.map((p) => p.lng)) + 0.025 : 77.80;
  }

  const W = 900;
  const H = 600;
  const project = (lat, lng) => {
    const x = ((lng - minLng) / (maxLng - minLng || 1)) * (W - 80) + 40;
    const y = (1 - (lat - minLat) / (maxLat - minLat || 1)) * (H - 80) + 40;
    return [x, y];
  };

  let state = {
    zoom: 1,
    panX: 0,
    panY: 0,
    dragging: false,
    startX: 0,
    startY: 0,
    selectedId: selectedPgId,
  };

  const activeLm = landmarks.find((l) => Number(l.id) === Number(activeLandmarkId));

  function draw() {
    const selPg = pgs.find((p) => Number(p.id) === Number(state.selectedId));
    const viewW = W / state.zoom;
    const viewH = H / state.zoom;
    const viewX = (W - viewW) / 2 + state.panX;
    const viewY = (H - viewH) / 2 + state.panY;

    // Subtle illustrative city grid lines & arterial hints
    const gridLines = [];
    for (let i = 0; i <= 10; i++) {
      const gx = (i / 10) * W;
      const gy = (i / 10) * H;
      gridLines.push(`<line x1="${gx}" y1="0" x2="${gx}" y2="${H}" stroke="#dce7e2" stroke-width="1"/>`);
      gridLines.push(`<line x1="0" y1="${gy}" x2="${W}" y2="${gy}" stroke="#dce7e2" stroke-width="1"/>`);
    }

    // Optional km radius rings centered on focusCenter (e.g. AIT campus 1 km & 5 km)
    let ringsMarkup = "";
    if (focusCenter && radiusKmRings.length) {
      const [cx, cy] = project(focusCenter.lat, focusCenter.lng);
      ringsMarkup = radiusKmRings.map((km) => {
        const dLat = km / 111.32;
        const dLng = km / (111.32 * Math.cos((focusCenter.lat * Math.PI) / 180));
        const [ex] = project(focusCenter.lat, focusCenter.lng + dLng);
        const [, ey] = project(focusCenter.lat + dLat, focusCenter.lng);
        const rx = Math.abs(ex - cx);
        const ry = Math.abs(ey - cy);
        return `
          <g pointer-events="none">
            <ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="rgba(15,92,84,0.035)" stroke="rgba(15,92,84,0.32)" stroke-width="1.5" stroke-dasharray="6 5"/>
            <text x="${cx + rx * 0.7}" y="${cy - ry * 0.7}" font-size="11" font-weight="700" fill="#0f5c54">${km} km</text>
          </g>`;
      }).join("");
    }

    // Locality soft zone blobs & labels
    const locMarkup = (focusCenter ? localities.filter((l) => l.lat >= minLat && l.lat <= maxLat && l.lng >= minLng && l.lng <= maxLng) : localities).map((l) => {
      const [x, y] = project(l.lat, l.lng);
      return `
        <g pointer-events="none">
          <circle cx="${x}" cy="${y}" r="36" fill="rgba(15, 92, 84, 0.06)" stroke="rgba(15, 92, 84, 0.14)" stroke-dasharray="3 3"/>
          <text x="${x}" y="${y + 46}" text-anchor="middle" font-size="11" font-weight="600" fill="#4f6661">${esc(l.name)}</text>
        </g>`;
    }).join("");

    // Distance line from active landmark to selected PG
    let distLine = "";
    if (activeLm && selPg) {
      const [lx, ly] = project(activeLm.lat, activeLm.lng);
      const [px, py] = project(selPg.lat, selPg.lng);
      distLine = `<line x1="${lx}" y1="${ly}" x2="${px}" y2="${py}" stroke="#c96a2b" stroke-width="2.2" stroke-dasharray="6 4"/>`;
    }

    // Landmark pins
    const lmMarkup = landmarks.map((lm) => {
      const [x, y] = project(lm.lat, lm.lng);
      const col = LM_COLORS[lm.type] || "#475569";
      const isActive = activeLm && Number(activeLm.id) === Number(lm.id);
      return `
        <g transform="translate(${x}, ${y})">
          ${isActive ? `<circle r="16" fill="${col}" opacity="0.18"/>` : ""}
          <rect x="-5.5" y="-5.5" width="11" height="11" rx="3" fill="${col}" stroke="#fff" stroke-width="1.8"/>
          <title>${esc(lm.name)} (${LM_LABELS[lm.type] || lm.type})</title>
        </g>`;
    }).join("");

    // PG pins
    const pgMarkup = pgs.map((pg) => {
      const [x, y] = project(pg.lat, pg.lng);
      const isSel = Number(pg.id) === Number(state.selectedId);
      const hasEst = pg.pricing?.estimated_monthly_total != null;
      const isPartial = Boolean(pg.pricing?.is_partial);
      const priceLabel = hasEst
        ? `₹${Math.round(pg.pricing.estimated_monthly_total / 1000 * 10) / 10}k${isPartial ? "*" : ""}`
        : (pg.pricing?.min_rent != null ? `₹${Math.round(pg.pricing.min_rent / 1000 * 10) / 10}k+` : "PG");
      const priceNote = hasEst
        ? (isPartial ? "partial est. monthly total (excludes undisclosed/metered items)" : "est. monthly total")
        : (pg.pricing?.min_rent != null ? "starting base rent only (total not disclosed)" : "pricing not disclosed");
      const bg = isSel ? "#c96a2b" : (pg.verification_status === "physically_verified" ? "#0e7a55" : (pg.verification_status === "owner_confirmed" ? "#0f5c54" : "#3a5550"));
      return `
        <g class="map-pg-pin" data-pg-id="${pg.id}" transform="translate(${x}, ${y})" style="cursor:pointer;">
          ${isSel ? `<circle r="22" fill="rgba(201,106,43,0.22)"/>` : ""}
          <rect x="-25" y="-26" width="50" height="22" rx="11" fill="${bg}" stroke="#fff" stroke-width="2"/>
          <path d="M -5 -4 L 0 2 L 5 -4 Z" fill="${bg}"/>
          <text x="0" y="-11" text-anchor="middle" font-size="10.5" font-weight="700" fill="#fff">${esc(priceLabel)}</text>
          <title>${esc(pg.name)} — ${esc(pg.locality)} (${esc(priceNote)})</title>
        </g>`;
    }).join("");

    const popoverHtml = selPg ? `
      <div class="map-popover">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.5rem;">
          <div>
            <div style="font-weight:700;font-size:0.95rem;line-height:1.25;">${esc(selPg.name)}</div>
            <div class="text-xs muted" style="margin-top:0.15rem;">${esc(selPg.locality)} · ${esc(genderLabel(selPg.gender_category))}</div>
          </div>
          <button type="button" data-close-pop aria-label="Close property popup" style="border:none;background:var(--surface-alt);width:24px;height:24px;border-radius:50%;">&times;</button>
        </div>
        <div style="margin:0.35rem 0 0.1rem;display:flex;gap:0.35rem;flex-wrap:wrap;align-items:center;">
          ${geoConfidenceBadge(selPg)}
          ${selPg.ait_walking_distance_km != null && focusCenter ? `<span class="badge badge-success">Walk ${selPg.ait_walking_distance_km} km</span>` : (selPg.distance_km != null ? `<span class="badge badge-warning">~${selPg.distance_km} km straight-line</span>` : "")}
        </div>
        <div style="margin:0.45rem 0;display:flex;align-items:baseline;justify-content:space-between;gap:0.5rem;">
          <div>
            <span style="font-weight:800;color:var(--brand);font-size:1.02rem;" class="tabular">${selPg.pricing?.min_rent != null ? `${fmtINR(selPg.pricing.min_rent)}/mo` : "Not disclosed"}</span>
            <span class="text-xs muted">base rent</span>
          </div>
        </div>
        ${selPg.ait_driving_distance_km != null && focusCenter ? `<div class="text-xs muted" style="margin-bottom:0.35rem;">Drive from AIT: <strong>${selPg.ait_driving_distance_km} km</strong> (~${selPg.ait_driving_duration_min || "?"} min) · Straight-line: ${selPg.distance_from_ait_km} km</div>` : ""}
        <div class="text-xs muted" style="margin-bottom:0.65rem;">
          Est. total: <strong>${selPg.pricing?.estimated_monthly_total != null ? fmtINR(selPg.pricing.estimated_monthly_total) + "/mo" + (selPg.pricing.is_partial ? " (partial)" : "") : "Not disclosed"}</strong>
        </div>
        <button type="button" class="btn btn-primary btn-sm btn-block" data-open-pg="${selPg.id}">View Details Inside Namma Stay</button>
      </div>
    ` : "";

    container.innerHTML = `
      <div class="map-shell" style="height:${height};">
        <svg class="map-svg" viewBox="${viewX} ${viewY} ${viewW} ${viewH}" role="img" aria-label="Interactive Bengaluru PG Locality Map">
          <rect x="${viewX - 200}" y="${viewY - 200}" width="${viewW + 400}" height="${viewH + 400}" fill="#eaf2ef"/>
          ${gridLines.join("")}
          ${ringsMarkup}
          ${locMarkup}
          ${distLine}
          ${lmMarkup}
          ${pgMarkup}
        </svg>
        <div class="map-controls">
          <button type="button" class="map-ctrl-btn" data-zoom="in" title="Zoom in" aria-label="Zoom in">+</button>
          <button type="button" class="map-ctrl-btn" data-zoom="out" title="Zoom out" aria-label="Zoom out">&minus;</button>
          <button type="button" class="map-ctrl-btn" data-zoom="reset" title="Reset view" aria-label="Reset map" style="font-size:0.75rem;">&#8634;</button>
        </div>
        <div class="map-legend">
          <span><i class="legend-dot" style="background:#0e7a55"></i>Physically Verified</span>
          <span><i class="legend-dot" style="background:#0f5c54"></i>Owner Confirmed</span>
          <span><i class="legend-dot" style="background:#3a5550"></i>Source Listed</span>
          <span><i class="legend-dot" style="background:#c96a2b"></i>Metro</span>
          <span><i class="legend-dot" style="background:#2b6cb0"></i>College</span>
          <span><i class="legend-dot" style="background:#7c3aed"></i>Office</span>
          <span class="muted">&copy; OpenStreetMap contributors (ODbL) · Straight-line est.</span>
        </div>
        ${popoverHtml}
      </div>
    `;

    const svg = container.querySelector(".map-svg");
    container.querySelectorAll("[data-pg-id]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        const pid = Number(el.dataset.pgId);
        state.selectedId = pid;
        draw();
        if (onSelectPg) onSelectPg(pid);
      });
    });

    container.querySelector("[data-close-pop]")?.addEventListener("click", () => {
      state.selectedId = null;
      draw();
    });

    container.querySelector("[data-open-pg]")?.addEventListener("click", (e) => {
      const pid = Number(e.currentTarget.dataset.openPg);
      if (onOpenPg) onOpenPg(pid);
    });

    container.querySelectorAll("[data-zoom]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const z = btn.dataset.zoom;
        if (z === "in") state.zoom = Math.min(3.5, state.zoom * 1.35);
        if (z === "out") state.zoom = Math.max(0.85, state.zoom / 1.35);
        if (z === "reset") { state.zoom = 1; state.panX = 0; state.panY = 0; }
        draw();
      });
    });

    svg.addEventListener("pointerdown", (e) => {
      if (e.target.closest("[data-pg-id]")) return;
      state.dragging = true;
      state.startX = e.clientX;
      state.startY = e.clientY;
      svg.setPointerCapture(e.pointerId);
    });
    svg.addEventListener("pointermove", (e) => {
      if (!state.dragging) return;
      const scale = (W / state.zoom) / (svg.clientWidth || W);
      state.panX -= (e.clientX - state.startX) * scale;
      state.panY -= (e.clientY - state.startY) * scale;
      state.startX = e.clientX;
      state.startY = e.clientY;
      const vw = W / state.zoom;
      const vh = H / state.zoom;
      svg.setAttribute("viewBox", `${(W - vw) / 2 + state.panX} ${(H - vh) / 2 + state.panY} ${vw} ${vh}`);
    });
    svg.addEventListener("pointerup", () => { state.dragging = false; });
  }

  draw();

  return {
    selectPg(id) {
      state.selectedId = id;
      draw();
    },
  };
}
