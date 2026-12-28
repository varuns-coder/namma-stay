// Namma Stay — Module 1 (8-Step Owner Submission Portal) & Module 7 (Owner Update Requests)
import { api, esc, fmtDate, fmtINR } from "./api.js";
import { closeModal, renderEmptyState, sharingLabel, showToast, verificationBadge } from "./components.js";
import { icon } from "./icons.js";

const STEP_LABELS = [
  "Owner Info",
  "Property",
  "Rooms",
  "Food",
  "Expenses",
  "Amenities",
  "Photos",
  "Preview",
];

function emptyRoom() {
  return {
    room_type: "Double Sharing (Non-AC)",
    sharing_count: 2,
    ac_type: "non_ac",
    bathroom_type: "common",
    furnishing: "Bed, Mattress, Wardrobe, Study Table",
    monthly_rent: "",
    security_deposit: "",
    total_beds: "",
    available_beds: "",
    availability_status: "Available",
  };
}

function emptyDraft(user, profile) {
  return {
    owner_name: user?.name || "",
    owner_phone: profile?.business_phone || user?.phone || "",
    owner_email: user?.email || "",
    owner_relationship: profile?.relationship_to_property || "Owner",
    contact_consent: Boolean(profile?.contact_consent),
    publish_contact_consent: Boolean(profile?.publish_contact_consent),
    contact_whatsapp: "",
    official_website: "",

    name: "",
    address: "",
    locality: "Soladevanahalli",
    city: "Bengaluru",
    state: "Karnataka",
    postal_code: "",
    lat: "",
    lng: "",
    nearby_landmark: "",
    description: "",
    gender_category: "boys",
    audience_type: "both",

    rooms: [emptyRoom()],

    food_included: "1",
    meals_breakfast: true,
    meals_lunch: true,
    meals_dinner: true,
    veg_available: true,
    non_veg_available: false,
    food_charge_monthly: "",
    meal_timings: "",
    kitchen_available: "0",
    food_notes: "",

    electricity_charge_type: "metered",
    electricity_charge_monthly: "",
    maintenance_monthly: "",
    laundry_monthly: "",
    wifi_charge_monthly: "",
    other_recurring_label: "",
    other_recurring_monthly: "",
    optional_charges_note: "",
    security_deposit: "",
    one_time_charges: "",
    one_time_charges_note: "",
    curfew_policy: "",
    visitor_policy: "",
    refund_policy: "",

    amenities: ["wifi", "drinking_water", "cctv"],
    images: [], // [{ url, category }]
    photo_permission_confirmed: false,
  };
}

export async function renderOwnerPortal(root, ctx) {
  if (!ctx.user) {
    root.innerHTML = `<div class="container" style="padding:3rem 0;">${renderEmptyState("List Your PG — Sign In Required", "Log in or register as a PG Owner to submit properties through our 8-step guided wizard, track approval status, and submit update requests.", `<button class="btn btn-primary" data-nav="/login">Log In / Register</button>`)}</div>`;
    return;
  }

  if (ctx.user.role === "user") {
    root.innerHTML = `
      <div class="container" style="padding:3rem 0;max-width:680px;">
        <div class="detail-section" style="text-align:center;">
          <h2>Enable PG Owner Portal</h2>
          <p class="text-sm muted">Enable owner access on your account to list Bengaluru PGs, upload authorized photos, and track admin verification. Owners cannot publish directly — every submission enters admin review.</p>
          <button type="button" class="btn btn-primary" id="btn-enable-owner">Enable Owner Access</button>
        </div>
      </div>
    `;
    root.querySelector("#btn-enable-owner").addEventListener("click", async () => {
      try {
        const res = await api.post("/api/auth/become-owner", {});
        ctx.setUser(res.user);
        showToast(res.message, "success");
        renderOwnerPortal(root, ctx);
      } catch (err) { showToast(err.message, "error"); }
    });
    return;
  }

  let tab = "submit"; // "submit" | "listings" | "submissions"
  let step = 0;
  let lastRef = null;
  let draft = emptyDraft(ctx.user, null);

  async function loadData() {
    const [pgRes, subRes, profRes] = await Promise.all([
      api.get("/api/owner/pgs"),
      api.get("/api/owner/submissions"),
      api.get("/api/owner/profile"),
    ]);
    return {
      listings: pgRes.items || [],
      submissions: subRes.submissions || [],
      updateRequests: subRes.update_requests || [],
      profile: profRes.profile || null,
    };
  }

  let data = await loadData();
  if (data.profile) {
    draft.owner_phone = data.profile.business_phone || draft.owner_phone;
    draft.owner_relationship = data.profile.relationship_to_property || draft.owner_relationship;
    draft.contact_consent = Boolean(data.profile.contact_consent);
    draft.publish_contact_consent = Boolean(data.profile.publish_contact_consent);
  }

  const localities = (ctx.meta.localities || []).map((l) => l.name);
  const amenities = ctx.meta.amenities || [];

  function saveCurrentStepFields() {
    const g = (id) => root.querySelector(`#${id}`);
    if (step === 0) {
      if (g("ow-name")) draft.owner_name = g("ow-name").value.trim();
      if (g("ow-phone")) draft.owner_phone = g("ow-phone").value.trim();
      if (g("ow-email")) draft.owner_email = g("ow-email").value.trim();
      if (g("ow-rel")) draft.owner_relationship = g("ow-rel").value;
      if (g("ow-wa")) draft.contact_whatsapp = g("ow-wa").value.trim();
      if (g("ow-web")) draft.official_website = g("ow-web").value.trim();
      if (g("ow-consent")) draft.contact_consent = g("ow-consent").checked;
      if (g("ow-pub-consent")) draft.publish_contact_consent = g("ow-pub-consent").checked;
    } else if (step === 1) {
      if (g("pr-name")) draft.name = g("pr-name").value.trim();
      if (g("pr-address")) draft.address = g("pr-address").value.trim();
      if (g("pr-locality")) draft.locality = g("pr-locality").value;
      if (g("pr-pin")) draft.postal_code = g("pr-pin").value.trim();
      if (g("pr-landmark")) draft.nearby_landmark = g("pr-landmark").value.trim();
      if (g("pr-lat")) draft.lat = g("pr-lat").value.trim();
      if (g("pr-lng")) draft.lng = g("pr-lng").value.trim();
      if (g("pr-desc")) draft.description = g("pr-desc").value.trim();
      if (g("pr-gender")) draft.gender_category = g("pr-gender").value;
      if (g("pr-audience")) draft.audience_type = g("pr-audience").value;
    } else if (step === 2) {
      root.querySelectorAll("[data-room-idx]").forEach((row) => {
        const i = Number(row.dataset.roomIdx);
        const r = draft.rooms[i];
        if (!r) return;
        r.sharing_count = Number(row.querySelector(".rm-sharing").value);
        r.ac_type = row.querySelector(".rm-ac").value;
        r.bathroom_type = row.querySelector(".rm-bath").value;
        r.furnishing = row.querySelector(".rm-furn").value.trim();
        r.monthly_rent = row.querySelector(".rm-rent").value;
        r.security_deposit = row.querySelector(".rm-dep").value;
        r.total_beds = row.querySelector(".rm-tbeds").value;
        r.available_beds = row.querySelector(".rm-abeds").value;
        r.availability_status = row.querySelector(".rm-avail").value;
        r.room_type = `${r.sharing_count}-Sharing (${r.ac_type === "ac" ? "AC" : "Non-AC"})`;
      });
    } else if (step === 3) {
      if (g("fd-inc")) draft.food_included = g("fd-inc").value;
      if (g("fd-amt")) draft.food_charge_monthly = g("fd-amt").value;
      if (g("fd-timings")) draft.meal_timings = g("fd-timings").value.trim();
      if (g("fd-kitchen")) draft.kitchen_available = g("fd-kitchen").value;
      if (g("fd-notes")) draft.food_notes = g("fd-notes").value.trim();
      if (g("fd-bf")) draft.meals_breakfast = g("fd-bf").checked;
      if (g("fd-lu")) draft.meals_lunch = g("fd-lu").checked;
      if (g("fd-di")) draft.meals_dinner = g("fd-di").checked;
      if (g("fd-veg")) draft.veg_available = g("fd-veg").checked;
      if (g("fd-nveg")) draft.non_veg_available = g("fd-nveg").checked;
    } else if (step === 4) {
      if (g("ex-elec-type")) draft.electricity_charge_type = g("ex-elec-type").value;
      if (g("ex-elec-amt")) draft.electricity_charge_monthly = g("ex-elec-amt").value;
      if (g("ex-maint")) draft.maintenance_monthly = g("ex-maint").value;
      if (g("ex-laundry")) draft.laundry_monthly = g("ex-laundry").value;
      if (g("ex-wifi")) draft.wifi_charge_monthly = g("ex-wifi").value;
      if (g("ex-other-lbl")) draft.other_recurring_label = g("ex-other-lbl").value.trim();
      if (g("ex-other-amt")) draft.other_recurring_monthly = g("ex-other-amt").value;
      if (g("ex-opt")) draft.optional_charges_note = g("ex-opt").value.trim();
      if (g("ex-dep")) draft.security_deposit = g("ex-dep").value;
      if (g("ex-onetime")) draft.one_time_charges = g("ex-onetime").value;
      if (g("ex-onetime-note")) draft.one_time_charges_note = g("ex-onetime-note").value.trim();
      if (g("ex-curfew")) draft.curfew_policy = g("ex-curfew").value.trim();
      if (g("ex-visitor")) draft.visitor_policy = g("ex-visitor").value.trim();
      if (g("ex-refund")) draft.refund_policy = g("ex-refund").value.trim();
    } else if (step === 5) {
      draft.amenities = [...root.querySelectorAll("[data-am-chk]:checked")].map((el) => el.dataset.amChk);
    } else if (step === 6) {
      if (g("ph-perm")) draft.photo_permission_confirmed = g("ph-perm").checked;
    }
  }

  function renderStepBody() {
    if (step === 0) {
      return `
        <h2 style="margin:0 0 0.25rem;">Step 1: Owner / Authorized Representative</h2>
        <p class="text-xs muted" style="margin:0 0 1rem;">Private contact details are never exposed publicly unless you explicitly consent below and an admin confirms them.</p>
        <div class="form-row">
          <div class="field"><label>Owner / Representative Name *</label><input id="ow-name" class="input" value="${esc(draft.owner_name)}" required /></div>
          <div class="field"><label>Relationship to Property *</label>
            <select id="ow-rel" class="select">
              ${["Owner", "Co-Owner", "Property Manager", "Warden", "Authorized Representative"].map((v) => `<option ${draft.owner_relationship === v ? "selected" : ""}>${v}</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="form-row" style="margin-top:0.65rem;">
          <div class="field"><label>Business Contact Number *</label><input id="ow-phone" class="input" value="${esc(draft.owner_phone)}" placeholder="+91 9XXXXXXXXX" /></div>
          <div class="field"><label>WhatsApp Business Number (optional)</label><input id="ow-wa" class="input" value="${esc(draft.contact_whatsapp)}" placeholder="+91 9XXXXXXXXX" /></div>
        </div>
        <div class="form-row" style="margin-top:0.65rem;">
          <div class="field"><label>Email Address</label><input id="ow-email" type="email" class="input" value="${esc(draft.owner_email)}" /></div>
          <div class="field"><label>Official Website (optional)</label><input id="ow-web" type="url" class="input" value="${esc(draft.official_website)}" placeholder="https://..." /></div>
        </div>
        <div class="consent-box" style="margin-top:1rem;">
          <label class="check-item"><input type="checkbox" id="ow-consent" ${draft.contact_consent ? "checked" : ""} /> <span>I consent to Namma Stay contacting me to verify this property submission.</span></label>
          <label class="check-item"><input type="checkbox" id="ow-pub-consent" ${draft.publish_contact_consent ? "checked" : ""} /> <span>I consent to publishing the submitted <strong>business</strong> contact number (after admin confirmation). Leave unchecked to keep it private.</span></label>
        </div>
      `;
    }
    if (step === 1) {
      return `
        <h2 style="margin:0 0 0.25rem;">Step 2: Property Information</h2>
        <p class="text-xs muted" style="margin:0 0 1rem;">Public listings are currently restricted to Bengaluru, Karnataka. Priority pilot: Acharya Institute of Technology, Soladevanahalli.</p>
        <div class="form-row">
          <div class="field"><label>PG Name *</label><input id="pr-name" class="input" value="${esc(draft.name)}" placeholder="e.g. Sri Lakshmi Ladies PG" required /></div>
          <div class="field"><label>PG Category *</label>
            <select id="pr-gender" class="select">
              <option value="boys" ${draft.gender_category === "boys" ? "selected" : ""}>Boys PG</option>
              <option value="girls" ${draft.gender_category === "girls" ? "selected" : ""}>Girls PG</option>
              <option value="unisex" ${draft.gender_category === "unisex" ? "selected" : ""}>Unisex / Co-Living</option>
            </select>
          </div>
        </div>
        <div class="field" style="margin-top:0.65rem;"><label>Full Street Address *</label><input id="pr-address" class="input" value="${esc(draft.address)}" placeholder="Building / Door No., Main / Cross Road, Area" /></div>
        <div class="form-row-3" style="margin-top:0.65rem;">
          <div class="field"><label>Locality *</label>
            <select id="pr-locality" class="select">
              ${localities.map((l) => `<option value="${esc(l)}" ${draft.locality === l ? "selected" : ""}>${esc(l)}</option>`).join("")}
            </select>
          </div>
          <div class="field"><label>City / State</label><input class="input" value="Bengaluru, Karnataka" disabled /></div>
          <div class="field"><label>Postal Code</label><input id="pr-pin" class="input" value="${esc(draft.postal_code)}" placeholder="e.g. 560107" /></div>
        </div>
        <div class="form-row-3" style="margin-top:0.65rem;">
          <div class="field"><label>Nearby Landmark</label><input id="pr-landmark" class="input" value="${esc(draft.nearby_landmark)}" placeholder="e.g. AIT Main Gate" /></div>
          <div class="field"><label>Latitude (optional)</label><input id="pr-lat" class="input" value="${esc(draft.lat)}" placeholder="13.0857" /></div>
          <div class="field"><label>Longitude (optional)</label><input id="pr-lng" class="input" value="${esc(draft.lng)}" placeholder="77.4824" /></div>
        </div>
        <div style="display:flex;gap:0.6rem;align-items:center;margin-top:0.45rem;flex-wrap:wrap;">
          <button type="button" class="btn btn-soft btn-sm" id="btn-use-locality-pin">${icon("pin")} Fill locality pin</button>
          <span class="text-xs muted">Tip: Right-click in Google Maps to copy exact building lat/lng.</span>
        </div>
        <div class="form-row" style="margin-top:0.65rem;">
          <div class="field"><label>Suitable Occupants</label>
            <select id="pr-audience" class="select">
              <option value="both" ${draft.audience_type === "both" ? "selected" : ""}>Both Students &amp; Working Professionals</option>
              <option value="students" ${draft.audience_type === "students" ? "selected" : ""}>Students</option>
              <option value="professionals" ${draft.audience_type === "professionals" ? "selected" : ""}>Working Professionals</option>
            </select>
          </div>
          <div class="field"><label>Property Description</label><input id="pr-desc" class="input" value="${esc(draft.description)}" placeholder="Brief overview of building, surroundings & atmosphere" /></div>
        </div>
      `;
    }
    if (step === 2) {
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.85rem;">
          <div>
            <h2 style="margin:0;">Step 3: Room Configurations</h2>
            <p class="text-xs muted" style="margin:0.15rem 0 0;">Add every sharing type and rent option available at your PG.</p>
          </div>
          <button type="button" class="btn btn-soft btn-sm" id="btn-add-room">+ Add Room Config</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:0.85rem;">
          ${draft.rooms.map((r, i) => `
            <div class="room-config-card" data-room-idx="${i}">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.55rem;">
                <strong class="text-sm">Room Option #${i + 1}</strong>
                ${draft.rooms.length > 1 ? `<button type="button" class="btn btn-ghost btn-sm" data-rm-room="${i}">Remove</button>` : ""}
              </div>
              <div class="form-row-3">
                <div class="field"><label>Sharing *</label>
                  <select class="select rm-sharing">
                    <option value="1" ${Number(r.sharing_count) === 1 ? "selected" : ""}>Single Sharing</option>
                    <option value="2" ${Number(r.sharing_count) === 2 ? "selected" : ""}>Double Sharing</option>
                    <option value="3" ${Number(r.sharing_count) === 3 ? "selected" : ""}>Triple Sharing</option>
                    <option value="4" ${Number(r.sharing_count) === 4 ? "selected" : ""}>Four Sharing</option>
                  </select>
                </div>
                <div class="field"><label>AC / Non-AC</label>
                  <select class="select rm-ac">
                    <option value="non_ac" ${r.ac_type === "non_ac" ? "selected" : ""}>Non-AC</option>
                    <option value="ac" ${r.ac_type === "ac" ? "selected" : ""}>AC</option>
                    <option value="both" ${r.ac_type === "both" ? "selected" : ""}>Both</option>
                  </select>
                </div>
                <div class="field"><label>Bathroom</label>
                  <select class="select rm-bath">
                    <option value="attached" ${r.bathroom_type === "attached" ? "selected" : ""}>Attached</option>
                    <option value="common" ${r.bathroom_type === "common" ? "selected" : ""}>Common</option>
                    <option value="both" ${r.bathroom_type === "both" ? "selected" : ""}>Both</option>
                  </select>
                </div>
              </div>
              <div class="form-row-3" style="margin-top:0.5rem;">
                <div class="field"><label>Monthly Rent (₹) *</label><input type="number" class="input rm-rent" min="500" value="${esc(r.monthly_rent)}" placeholder="e.g. 7500" /></div>
                <div class="field"><label>Room Deposit (₹)</label><input type="number" class="input rm-dep" min="0" value="${esc(r.security_deposit)}" placeholder="e.g. 15000" /></div>
                <div class="field"><label>Availability</label>
                  <select class="select rm-avail">
                    ${["Available", "Limited beds", "Waitlist", "Full", "Contact owner"].map((v) => `<option ${r.availability_status === v ? "selected" : ""}>${v}</option>`).join("")}
                  </select>
                </div>
              </div>
              <div class="form-row-3" style="margin-top:0.5rem;">
                <div class="field"><label>Furnishing Details</label><input class="input rm-furn" value="${esc(r.furnishing)}" placeholder="Bed, mattress, wardrobe..." /></div>
                <div class="field"><label>Total Beds (optional)</label><input type="number" class="input rm-tbeds" min="0" value="${esc(r.total_beds)}" /></div>
                <div class="field"><label>Available Beds (optional)</label><input type="number" class="input rm-abeds" min="0" value="${esc(r.available_beds)}" /></div>
              </div>
            </div>
          `).join("")}
        </div>
      `;
    }
    if (step === 3) {
      return `
        <h2 style="margin:0 0 0.25rem;">Step 4: Food &amp; Kitchen Details</h2>
        <div class="form-row">
          <div class="field"><label>Food Plan</label>
            <select id="fd-inc" class="select">
              <option value="1" ${draft.food_included === "1" ? "selected" : ""}>Food included in rent</option>
              <option value="0" ${draft.food_included === "0" ? "selected" : ""}>Food separate / excluded</option>
              <option value="" ${draft.food_included === "" ? "selected" : ""}>Not disclosed</option>
            </select>
          </div>
          <div class="field"><label>Separate Food Charge (₹/mo if extra)</label><input id="fd-amt" type="number" min="0" class="input" value="${esc(draft.food_charge_monthly)}" placeholder="0 if included/none" /></div>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:0.9rem;margin:0.85rem 0;" class="text-sm">
          <label class="check-item"><input type="checkbox" id="fd-bf" ${draft.meals_breakfast ? "checked" : ""} /> Breakfast</label>
          <label class="check-item"><input type="checkbox" id="fd-lu" ${draft.meals_lunch ? "checked" : ""} /> Lunch</label>
          <label class="check-item"><input type="checkbox" id="fd-di" ${draft.meals_dinner ? "checked" : ""} /> Dinner</label>
          <label class="check-item"><input type="checkbox" id="fd-veg" ${draft.veg_available ? "checked" : ""} /> Vegetarian</label>
          <label class="check-item"><input type="checkbox" id="fd-nveg" ${draft.non_veg_available ? "checked" : ""} /> Non-Vegetarian</label>
        </div>
        <div class="form-row">
          <div class="field"><label>Meal Timings</label><input id="fd-timings" class="input" value="${esc(draft.meal_timings)}" placeholder="e.g. BF 7:30-9 AM, Lunch 12:30-2 PM, Dinner 8-9:30 PM" /></div>
          <div class="field"><label>Self-Cooking Kitchen Available?</label>
            <select id="fd-kitchen" class="select">
              <option value="0" ${draft.kitchen_available === "0" ? "selected" : ""}>No</option>
              <option value="1" ${draft.kitchen_available === "1" ? "selected" : ""}>Yes (resident kitchen)</option>
            </select>
          </div>
        </div>
        <div class="field" style="margin-top:0.65rem;"><label>Food Notes</label><input id="fd-notes" class="input" value="${esc(draft.food_notes)}" placeholder="Menu notes, Sunday special, tiffin availability..." /></div>
      `;
    }
    if (step === 4) {
      return `
        <h2 style="margin:0 0 0.25rem;">Step 5: Monthly &amp; One-Time Expenses</h2>
        <p class="text-xs muted" style="margin:0 0 0.9rem;">Recurring monthly charges are kept strictly separate from security deposit and one-time fees. Leave blank if Not disclosed.</p>
        <div class="form-row-3">
          <div class="field"><label>Electricity Type</label>
            <select id="ex-elec-type" class="select">
              <option value="included" ${draft.electricity_charge_type === "included" ? "selected" : ""}>Included in rent</option>
              <option value="fixed" ${draft.electricity_charge_type === "fixed" ? "selected" : ""}>Fixed ₹/mo</option>
              <option value="metered" ${draft.electricity_charge_type === "metered" ? "selected" : ""}>Metered (per unit)</option>
              <option value="not_disclosed" ${draft.electricity_charge_type === "not_disclosed" ? "selected" : ""}>Not disclosed</option>
            </select>
          </div>
          <div class="field"><label>Electricity (₹/mo if fixed)</label><input id="ex-elec-amt" type="number" min="0" class="input" value="${esc(draft.electricity_charge_monthly)}" /></div>
          <div class="field"><label>Wi-Fi Charge (₹/mo, 0=incl.)</label><input id="ex-wifi" type="number" min="0" class="input" value="${esc(draft.wifi_charge_monthly)}" /></div>
        </div>
        <div class="form-row-3" style="margin-top:0.6rem;">
          <div class="field"><label>Maintenance (₹/mo)</label><input id="ex-maint" type="number" min="0" class="input" value="${esc(draft.maintenance_monthly)}" /></div>
          <div class="field"><label>Laundry (₹/mo)</label><input id="ex-laundry" type="number" min="0" class="input" value="${esc(draft.laundry_monthly)}" /></div>
          <div class="field"><label>Other Mandatory Label</label><input id="ex-other-lbl" class="input" value="${esc(draft.other_recurring_label)}" placeholder="e.g. Water tanker" /></div>
        </div>
        <div class="form-row" style="margin-top:0.6rem;">
          <div class="field"><label>Other Mandatory (₹/mo)</label><input id="ex-other-amt" type="number" min="0" class="input" value="${esc(draft.other_recurring_monthly)}" /></div>
          <div class="field"><label>Optional Expenses Note</label><input id="ex-opt" class="input" value="${esc(draft.optional_charges_note)}" placeholder="e.g. Two-wheeler covered parking ₹300/mo" /></div>
        </div>
        <div style="border-top:1px dashed var(--border-strong);margin:0.9rem 0;padding-top:0.75rem;">
          <strong class="text-sm">Non-Recurring / Upfront Charges (Kept Separate)</strong>
          <div class="form-row-3" style="margin-top:0.45rem;">
            <div class="field"><label>Security Deposit (₹)</label><input id="ex-dep" type="number" min="0" class="input" value="${esc(draft.security_deposit)}" /></div>
            <div class="field"><label>One-Time Charges (₹)</label><input id="ex-onetime" type="number" min="0" class="input" value="${esc(draft.one_time_charges)}" /></div>
            <div class="field"><label>One-Time Note</label><input id="ex-onetime-note" class="input" value="${esc(draft.one_time_charges_note)}" placeholder="e.g. Documentation / key deposit" /></div>
          </div>
          <div class="form-row-3" style="margin-top:0.5rem;">
            <div class="field"><label>Curfew Policy</label><input id="ex-curfew" class="input" value="${esc(draft.curfew_policy)}" placeholder="e.g. 10:30 PM" /></div>
            <div class="field"><label>Visitor Policy</label><input id="ex-visitor" class="input" value="${esc(draft.visitor_policy)}" placeholder="e.g. Lobby only" /></div>
            <div class="field"><label>Refund / Notice Policy</label><input id="ex-refund" class="input" value="${esc(draft.refund_policy)}" placeholder="e.g. 30-day notice" /></div>
          </div>
        </div>
      `;
    }
    if (step === 5) {
      return `
        <h2 style="margin:0 0 0.25rem;">Step 6: Amenities</h2>
        <p class="text-xs muted" style="margin:0 0 0.9rem;">Select only amenities genuinely available at the property.</p>
        <div class="amenity-check-grid">
          ${amenities.map((a) => `
            <label class="check-item amenity-tile">
              <input type="checkbox" data-am-chk="${esc(a.slug)}" ${draft.amenities.includes(a.slug) ? "checked" : ""} />
              <span>${esc(a.label)} <small class="muted">(${esc(a.category)})</small></span>
            </label>
          `).join("")}
        </div>
      `;
    }
    if (step === 6) {
      return `
        <h2 style="margin:0 0 0.25rem;">Step 7: Authorized Photographs</h2>
        <p class="text-xs muted" style="margin:0 0 0.9rem;">Upload real photos of your building exterior, bedrooms, bathrooms, dining area, or common areas (JPG/PNG/WebP, max 4 MB each).</p>
        <div class="form-row">
          <div class="field">
            <label>Photo Category</label>
            <select id="ph-cat" class="select">
              <option value="exterior">Building exterior</option>
              <option value="room">Bedrooms</option>
              <option value="bathroom">Bathrooms</option>
              <option value="dining">Dining area</option>
              <option value="common_area">Common area</option>
              <option value="general">Other facilities</option>
            </select>
          </div>
          <div class="field">
            <label>Select Photo File(s)</label>
            <input id="ph-file" type="file" accept="image/jpeg,image/png,image/webp" multiple class="input" />
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:0.75rem;margin:0.9rem 0;">
          ${draft.images.map((im, idx) => `
            <div style="border:1px solid var(--border);border-radius:10px;overflow:hidden;background:var(--surface-alt);">
              <img src="${esc(im.url)}" alt="${esc(im.category)}" style="width:100%;height:96px;object-fit:cover;display:block;" />
              <div style="padding:0.35rem 0.45rem;display:flex;justify-content:space-between;align-items:center;" class="text-xs">
                <span>${esc(im.category.replace("_", " "))}</span>
                <button type="button" class="btn-ghost text-xs" style="border:none;color:var(--danger);padding:0;" data-rm-img="${idx}">Remove</button>
              </div>
            </div>
          `).join("") || `<div class="text-xs muted">No photos uploaded yet (optional, but recommended).</div>`}
        </div>
        <div class="consent-box">
          <label class="check-item"><input type="checkbox" id="ph-perm" ${draft.photo_permission_confirmed ? "checked" : ""} /> <span>I confirm I own or have explicit permission to submit these photographs for public display on Namma Stay.</span></label>
        </div>
      `;
    }
    // Step 7: Preview & Submit
    return `
      <h2 style="margin:0 0 0.25rem;">Step 8: Preview &amp; Submit for Review</h2>
      <p class="text-xs muted" style="margin:0 0 1rem;">After submission, your property is saved with status <strong>PENDING_REVIEW</strong>. An admin must verify and approve it before it appears publicly.</p>
      <div class="preview-summary-grid">
        <div><strong>Property:</strong> ${esc(draft.name || "—")} (${esc(draft.gender_category)})</div>
        <div><strong>Location:</strong> ${esc(draft.locality)}, ${esc(draft.city)} ${esc(draft.postal_code)}</div>
        <div><strong>Address:</strong> ${esc(draft.address || "—")}</div>
        <div><strong>Owner:</strong> ${esc(draft.owner_name)} (${esc(draft.owner_relationship)})</div>
        <div><strong>Contact Consent:</strong> ${draft.contact_consent ? "Yes" : "No"} · Publish public contact: ${draft.publish_contact_consent ? "Yes (after admin confirmation)" : "No (private)"}</div>
        <div><strong>Rooms:</strong> ${draft.rooms.map((r) => `${sharingLabel(r.sharing_count)} ₹${r.monthly_rent || "?"}/mo`).join(", ")}</div>
        <div><strong>Food:</strong> ${draft.food_included === "1" ? "Included" : (draft.food_included === "0" ? `Separate (₹${draft.food_charge_monthly || "?"}/mo)` : "Not disclosed")}</div>
        <div><strong>Expenses:</strong> Elec: ${esc(draft.electricity_charge_type)} · Maint: ${draft.maintenance_monthly ? fmtINR(draft.maintenance_monthly) : "Not disclosed"} · Wi-Fi: ${draft.wifi_charge_monthly !== "" ? fmtINR(draft.wifi_charge_monthly) : "Not disclosed"}</div>
        <div><strong>Deposit / One-time (separate):</strong> ${draft.security_deposit ? fmtINR(draft.security_deposit) : "Not disclosed"} / ${draft.one_time_charges ? fmtINR(draft.one_time_charges) : "None"}</div>
        <div><strong>Amenities (${draft.amenities.length}):</strong> ${esc(draft.amenities.join(", ") || "None")}</div>
        <div><strong>Photos:</strong> ${draft.images.length} uploaded · Permission confirmed: ${draft.photo_permission_confirmed ? "Yes" : "No"}</div>
      </div>
    `;
  }

  function openUpdateRequestModal(pg) {
    const rootModal = document.getElementById("modal-root");
    rootModal.innerHTML = `
      <div class="modal-backdrop" data-close-modal>
        <div class="modal-box" style="max-width:640px;" role="dialog" aria-modal="true">
          <button type="button" class="modal-close" data-close-modal>&times;</button>
          <h2 style="margin:0 0 0.3rem;">Request Listing Update</h2>
          <p class="text-xs muted" style="margin:0 0 0.9rem;">Updates for <strong>${esc(pg.name)}</strong> go into the Admin Review queue. Live verified details stay intact until approved.</p>
          <form id="upd-req-form" style="display:flex;flex-direction:column;gap:0.7rem;">
            <div class="form-row">
              <div class="field"><label>Updated Description</label><input id="ur-desc" class="input" value="${esc(pg.description || "")}" /></div>
              <div class="field"><label>Updated Security Deposit (₹)</label><input id="ur-dep" type="number" class="input" value="${esc(pg.security_deposit ?? "")}" /></div>
            </div>
            <div class="form-row-3">
              <div class="field"><label>Food Charge (₹/mo)</label><input id="ur-food" type="number" class="input" value="${esc(pg.food_charge_monthly ?? "")}" /></div>
              <div class="field"><label>Maintenance (₹/mo)</label><input id="ur-maint" type="number" class="input" value="${esc(pg.maintenance_monthly ?? "")}" /></div>
              <div class="field"><label>Wi-Fi (₹/mo)</label><input id="ur-wifi" type="number" class="input" value="${esc(pg.wifi_charge_monthly ?? "")}" /></div>
            </div>
            <div class="field"><label>Primary Monthly Rent (₹, updates room #1 if entered)</label><input id="ur-rent" type="number" class="input" value="${esc(pg.rooms?.[0]?.monthly_rent ?? "")}" /></div>
            <div class="field"><label>Note for Admin Reviewer</label><textarea id="ur-note" class="textarea" placeholder="Explain what changed (e.g. revised rent from next month, beds now available)..."></textarea></div>
            <button type="submit" class="btn btn-primary btn-block">Submit Update Request</button>
          </form>
        </div>
      </div>
    `;
    rootModal.querySelectorAll("[data-close-modal]").forEach((el) => el.addEventListener("click", (e) => { if (e.target === el || el.classList.contains("modal-close")) closeModal(); }));
    rootModal.querySelector("#upd-req-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const changes = {
        description: rootModal.querySelector("#ur-desc").value.trim(),
        security_deposit: rootModal.querySelector("#ur-dep").value !== "" ? Number(rootModal.querySelector("#ur-dep").value) : null,
        food_charge_monthly: rootModal.querySelector("#ur-food").value !== "" ? Number(rootModal.querySelector("#ur-food").value) : null,
        maintenance_monthly: rootModal.querySelector("#ur-maint").value !== "" ? Number(rootModal.querySelector("#ur-maint").value) : null,
        wifi_charge_monthly: rootModal.querySelector("#ur-wifi").value !== "" ? Number(rootModal.querySelector("#ur-wifi").value) : null,
        note: rootModal.querySelector("#ur-note").value.trim(),
      };
      const newRent = rootModal.querySelector("#ur-rent").value;
      if (newRent !== "" && Number(newRent) >= 500) {
        const baseRooms = (pg.rooms && pg.rooms.length) ? pg.rooms.map((r, i) => (i === 0 ? { ...r, monthly_rent: Number(newRent) } : r)) : [{ room_type: "Double Sharing", sharing_count: 2, ac_type: "non_ac", bathroom_type: "common", monthly_rent: Number(newRent) }];
        changes.rooms = baseRooms;
      }
      try {
        const res = await api.post(`/api/owner/pgs/${pg.id}/update-request`, changes);
        closeModal();
        showToast(res.message, "success");
        data = await loadData();
        tab = "submissions";
        draw();
      } catch (err) { showToast(err.message, "error"); }
    });
  }

  function draw() {
    let body = "";
    if (tab === "submit") {
      body = `
        ${lastRef ? `<div class="callout callout-ok" style="margin-bottom:1rem;">${icon("shield")} <div><strong>Submission received!</strong> Reference ID: <code>${esc(lastRef)}</code>. Status: <strong>PENDING_REVIEW</strong>. Track it anytime under <em>My Submissions</em>.</div></div>` : ""}
        <div class="wizard-stepper" role="tablist" aria-label="Property submission steps">
          ${STEP_LABELS.map((lbl, i) => `<button type="button" class="wizard-step ${step === i ? "active" : ""} ${i < step ? "done" : ""}" data-wiz-step="${i}"><span class="ws-num">${i + 1}</span><span>${lbl}</span></button>`).join("")}
        </div>
        <div class="detail-section">
          ${renderStepBody()}
          <div style="display:flex;justify-content:space-between;gap:0.75rem;margin-top:1.25rem;padding-top:1rem;border-top:1px solid var(--border);">
            <button type="button" class="btn btn-secondary" id="wiz-prev" ${step === 0 ? "disabled" : ""}>← Previous</button>
            ${step < STEP_LABELS.length - 1
              ? `<button type="button" class="btn btn-primary" id="wiz-next">Next: ${STEP_LABELS[step + 1]} →</button>`
              : `<button type="button" class="btn btn-primary" id="wiz-submit">Submit Listing for Admin Review</button>`}
          </div>
        </div>
      `;
    } else if (tab === "listings") {
      body = `
        <div class="detail-section">
          <h2 style="margin:0 0 0.75rem;">My Properties (${data.listings.length})</h2>
          ${data.listings.length ? `<div style="display:grid;gap:0.85rem;">
            ${data.listings.map((p) => `
              <div class="owner-prop-row">
                <div>
                  <strong>${esc(p.name)}</strong> ${p.submission_ref ? `<code class="text-xs">${esc(p.submission_ref)}</code>` : ""}
                  <div class="text-xs muted">${esc(p.locality)}, Bengaluru · Rent from ${fmtINR(p.pricing?.min_rent)}/mo</div>
                  <div style="display:flex;gap:0.35rem;flex-wrap:wrap;margin-top:0.35rem;">
                    <span class="badge ${p.approval_status === "approved" ? "badge-success" : (p.approval_status === "pending" ? "badge-warning" : "badge-danger")}">${esc(p.approval_status)}</span>
                    ${verificationBadge(p.verification_status, p.is_demo)}
                  </div>
                </div>
                <div style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                  <button type="button" class="btn btn-soft btn-sm" data-req-upd="${p.id}">Request Update</button>
                  <button type="button" class="btn btn-ghost btn-sm" data-nav="/pg/${esc(p.slug)}">Preview</button>
                </div>
              </div>
            `).join("")}
          </div>` : `<p class="text-sm muted">No properties linked to your account yet.</p>`}
        </div>
      `;
    } else {
      body = `
        <div class="detail-section" style="overflow-x:auto;">
          <h2 style="margin:0 0 0.6rem;">My Property Submissions (${data.submissions.length})</h2>
          <table class="data-table">
            <thead><tr><th>Ref ID</th><th>Property</th><th>Status</th><th>Admin Notes</th><th>Submitted</th></tr></thead>
            <tbody>
              ${data.submissions.length ? data.submissions.map((s) => `
                <tr>
                  <td><code>${esc(s.reference_code || `SUB-${s.id}`)}</code></td>
                  <td><strong>${esc(s.pg_name || `PG #${s.pg_id}`)}</strong><div class="text-xs muted">${esc(s.pg_locality || "")}</div></td>
                  <td><span class="badge ${s.approval_status === "approved" ? "badge-success" : (s.approval_status === "rejected" ? "badge-danger" : "badge-warning")}">${esc(s.approval_status)}</span></td>
                  <td class="text-xs muted">${esc(s.admin_notes || "Awaiting review")}</td>
                  <td class="text-xs">${fmtDate(s.submitted_at)}</td>
                </tr>
              `).join("") : `<tr><td colspan="5" class="muted">No submissions yet.</td></tr>`}
            </tbody>
          </table>
        </div>
        <div class="detail-section" style="overflow-x:auto;">
          <h2 style="margin:0 0 0.6rem;">My Update Requests (${data.updateRequests.length})</h2>
          <table class="data-table">
            <thead><tr><th>Ref ID</th><th>Property</th><th>Status</th><th>Admin Notes</th><th>Submitted</th></tr></thead>
            <tbody>
              ${data.updateRequests.length ? data.updateRequests.map((u) => `
                <tr>
                  <td><code>${esc(u.reference_code)}</code></td>
                  <td><strong>${esc(u.pg_name)}</strong></td>
                  <td><span class="badge ${u.status === "approved" ? "badge-success" : (u.status === "rejected" ? "badge-danger" : "badge-warning")}">${esc(u.status)}</span></td>
                  <td class="text-xs muted">${esc(u.admin_notes || "Awaiting review")}</td>
                  <td class="text-xs">${fmtDate(u.submitted_at)}</td>
                </tr>
              `).join("") : `<tr><td colspan="5" class="muted">No update requests submitted yet.</td></tr>`}
            </tbody>
          </table>
        </div>
      `;
    }

    root.innerHTML = `
      <div class="container" style="padding:2rem 0 4rem;">
        <div class="dash-header">
          <div>
            <h1 style="margin:0;font-size:1.85rem;">List Your PG — Owner Portal</h1>
            <p class="text-sm muted" style="margin:0.2rem 0 0;">Submit accurate Bengaluru PG information through our 8-step guided form. All listings &amp; updates pass through admin review before publishing.</p>
          </div>
          <span class="badge badge-info">Role: ${esc(ctx.user.role)}</span>
        </div>
        <div class="dash-tabs">
          <button type="button" class="chip ${tab === "submit" ? "active" : ""}" data-ow-tab="submit">+ Submit New PG</button>
          <button type="button" class="chip ${tab === "listings" ? "active" : ""}" data-ow-tab="listings">My Properties (${data.listings.length})</button>
          <button type="button" class="chip ${tab === "submissions" ? "active" : ""}" data-ow-tab="submissions">Track Status (${data.submissions.length + data.updateRequests.length})</button>
        </div>
        ${body}
      </div>
    `;

    root.querySelectorAll("[data-ow-tab]").forEach((b) => b.addEventListener("click", () => { saveCurrentStepFields(); tab = b.dataset.owTab; draw(); }));
    root.querySelectorAll("[data-wiz-step]").forEach((b) => b.addEventListener("click", () => { saveCurrentStepFields(); step = Number(b.dataset.wizStep); draw(); }));
    root.querySelector("#wiz-prev")?.addEventListener("click", () => { saveCurrentStepFields(); step = Math.max(0, step - 1); draw(); });
    root.querySelector("#wiz-next")?.addEventListener("click", () => { saveCurrentStepFields(); step = Math.min(STEP_LABELS.length - 1, step + 1); draw(); });
    root.querySelector("#btn-add-room")?.addEventListener("click", () => { saveCurrentStepFields(); draft.rooms.push(emptyRoom()); draw(); });
    root.querySelectorAll("[data-rm-room]").forEach((b) => b.addEventListener("click", () => { saveCurrentStepFields(); draft.rooms.splice(Number(b.dataset.rmRoom), 1); draw(); }));
    root.querySelectorAll("[data-rm-img]").forEach((b) => b.addEventListener("click", () => { saveCurrentStepFields(); draft.images.splice(Number(b.dataset.rmImg), 1); draw(); }));
    root.querySelectorAll("[data-req-upd]").forEach((b) => b.addEventListener("click", () => {
      const pg = data.listings.find((x) => x.id === Number(b.dataset.reqUpd));
      if (pg) openUpdateRequestModal(pg);
    }));

    root.querySelector("#btn-use-locality-pin")?.addEventListener("click", () => {
      saveCurrentStepFields();
      const locObj = (ctx.meta.localities || []).find((l) => l.name === draft.locality);
      if (locObj) {
        draft.lat = String(locObj.lat);
        draft.lng = String(locObj.lng);
        draw();
        showToast(`Filled ${locObj.name} center coordinates.`, "success");
      }
    });

    root.querySelector("#ph-file")?.addEventListener("change", async (e) => {
      saveCurrentStepFields();
      const cat = root.querySelector("#ph-cat")?.value || "general";
      const files = [...(e.target.files || [])];
      for (const file of files) {
        const reader = new FileReader();
        await new Promise((resolve) => {
          reader.onload = async () => {
            try {
              const up = await api.post("/api/owner/upload-image", { data_url: reader.result });
              draft.images.push({ url: up.url, category: cat });
              showToast(`Uploaded ${file.name}`, "success");
            } catch (err) {
              showToast(err.message, "error");
            }
            resolve();
          };
          reader.readAsDataURL(file);
        });
      }
      draw();
    });

    root.querySelector("#wiz-submit")?.addEventListener("click", async () => {
      saveCurrentStepFields();
      if (draft.images.length && !draft.photo_permission_confirmed) {
        step = 6;
        draw();
        showToast("Please confirm photograph submission permission first.", "error");
        return;
      }
      const payload = {
        ...draft,
        contact_phone: draft.owner_phone,
        contact_email: draft.owner_email,
        food_included: draft.food_included === "" ? null : Number(draft.food_included),
        kitchen_available: draft.kitchen_available === "1",
        rooms: draft.rooms.map((r) => ({ ...r, monthly_rent: Number(r.monthly_rent), security_deposit: r.security_deposit ? Number(r.security_deposit) : null })),
      };
      try {
        const res = await api.post("/api/owner/pgs", payload);
        lastRef = res.reference_code;
        showToast(res.message, "success");
        draft = emptyDraft(ctx.user, data.profile);
        step = 0;
        data = await loadData();
        draw();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  draw();
}
