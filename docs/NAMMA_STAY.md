# Namma Stay — Master Project Specification & Architecture

> **"Don't just find a PG. Find the right PG."**
> **Transparent pricing. Smarter comparisons. Better decisions.**

This file captures the complete master project plan, architecture decisions, environment configuration, and phase-by-phase build status for **Namma Stay**.

---

## 1. Environment Findings & Architecture Decision

Before writing code, the local environment was inspected:

| Check | Result |
|---|---|
| Active workspace | Moved to `C:\Users\Varun\OneDrive\Desktop\namma-stay` |
| Node.js / npm | **Not installed** on this machine |
| Python | **Python 3.13.7** installed (`C:\Users\Varun\AppData\Local\Programs\Python\Python313\python.exe`) |
| Git | `git 2.56.0.windows.2` installed |
| MySQL | MySQL Server 8.0 binary in PATH (no credentials configured) |
| External API keys | None configured (SMS OTP, Google OAuth, Maps API, Cloudinary, LLM API) |

### Recommended Stack Adaptation (Runnable Now + Production-Ready Path)

The master prompt suggested Next.js / React / Tailwind / Node / MongoDB / Firebase / Cloudinary / Google Maps / LLM API. Because Node.js and external cloud credentials are not present in this environment:

1. **Immediate Runnable Full-Stack Architecture (Implemented Here)**:
   - **Backend**: Modular Python 3.13 HTTP/REST API server (`server.py`) using only the Python standard library — zero fragile installs, runs instantly with `python server.py`.
   - **Database**: SQLite 3 (`data/namma_stay.db`) via `db.py` with normalized tables, foreign keys, indexes, and multi-city schema design mirroring a production MongoDB/PostgreSQL model.
   - **Frontend**: Clean modular SPA (HTML5, modern CSS design system, ES6 JavaScript modules in `public/`) — mobile-first, responsive, SEO-ready metadata, accessible landmarks, zero CDN failures.
   - **Security**: `PBKDF2-HMAC-SHA256` password hashing with per-user random salt, `HttpOnly` + `SameSite=Lax` session cookies, server-side RBAC (`user`, `owner`, `admin`), OTP expiry + retry limit + cooldown rate limiting, strict input validation, safe URL/HTML escaping, upload validation.
   - **Maps**: Built-in interactive SVG/Canvas locality map with pan/zoom, clickable PG pins, landmark pins (colleges, offices, metro stations, essentials), distance rings, and Haversine straight-line distance estimates. Optional external map provider config documented in `.env.example`.
   - **AI Assistant**: Backend-grounded `/api/assistant` endpoint that queries live SQLite records directly. Works deterministically without an API key, never fabricates prices/amenities/verification/reviews, and includes an optional backend LLM hook (`GEMINI_API_KEY` / `OPENAI_API_KEY`).

2. **Production Upgrade Path (Documented, Cleanly Decoupled)**:
   - Swap `db.py` → MongoDB Atlas or PostgreSQL (same entity contracts).
   - Swap static SPA → Next.js App Router + Tailwind CSS (reusing the exact REST API contracts and design tokens).
   - Plug in real providers via `.env`: Firebase Auth / Google OAuth (`GOOGLE_CLIENT_ID`), Twilio/MSG91 SMS OTP (`SMS_PROVIDER`), Cloudinary (`CLOUDINARY_URL`), Google Maps (`GOOGLE_MAPS_API_KEY`), SMTP (`SMTP_HOST`), Gemini/OpenAI (`GEMINI_API_KEY`).

---

## 2. Database Schema (`data/namma_stay.db`)

- `users`: id, name, email (unique nullable), phone (unique nullable), google_sub (unique nullable), password_hash, password_salt, role (`user`|`owner`|`admin`), email_verified, phone_verified, city, preferences_json, status (`active`|`suspended`|`deletion_requested`), created_at, updated_at
- `sessions`: token (sha256 hashed), user_id, expires_at, created_at
- `auth_tokens`: token_hash, user_id, purpose (`email_verify`|`password_reset`), expires_at, used, created_at
- `otp_requests`: id, phone, otp_hash, salt, attempts, max_attempts, expires_at, verified, created_at
- `localities`: id, city, name, lat, lng, avg_single_est, avg_double_est, avg_triple_est, data_source_note, is_demo
- `landmarks`: id, city, name, type (`college`|`office`|`metro`|`hospital`|`market`), locality, lat, lng, is_demo
- `amenities`: id, slug, label, category, icon, active
- `pgs`: id, slug, owner_id, name, city, locality, address, lat, lng, description, gender_category (`boys`|`girls`|`unisex`), food_included, food_notes, meals_breakfast, meals_lunch, meals_dinner, veg_available, non_veg_available, food_charge_monthly, electricity_charge_type (`included`|`fixed`|`metered`|`not_disclosed`), electricity_charge_monthly, maintenance_monthly, laundry_monthly, other_recurring_label, other_recurring_monthly, security_deposit, one_time_charges, optional_charges_note, furnishing, curfew_policy, visitor_policy, refund_policy, rules_text, contact_phone, contact_whatsapp, contact_email, official_website, is_demo, is_featured, featured_label, verification_status (`verified`|`owner_provided`|`pending`|`needs_update`), verification_notes, approval_status (`approved`|`pending`|`rejected`|`suspended`), verified_at, images_json, last_updated_at, created_at
- `pg_rooms`: id, pg_id, room_type, sharing_count, ac_type (`ac`|`non_ac`|`both`), bathroom_type (`attached`|`common`|`both`), monthly_rent, total_beds, available_beds, availability_status
- `pg_amenities`: pg_id, amenity_slug
- `favorites`: user_id, pg_id, created_at
- `reviews`: id, pg_id, user_id, overall_rating, cleanliness, food_quality, safety, staff_behaviour, facilities, value_for_money, comment, stay_duration, status (`approved`|`pending`|`rejected`|`flagged`), is_demo, created_at
- `reports`: id, target_type (`pg`|`review`), target_id, reporter_user_id, reason, details, status (`open`|`resolved`|`dismissed`), admin_note, created_at
- `audit_logs`: id, actor_user_id, action, target_type, target_id, details, created_at

---

## 3. Four Core Differentiators

1. **Transparent Pricing**: Server-side calculation helper `compute_pricing(pg, rooms)` returns:
   - Lowest/range base monthly rent
   - Explicit breakdown: Monthly Rent, Food Charges, Electricity, Maintenance, Laundry, Other Mandatory Recurring
   - Each field clearly tagged: `included`, `amount`, `metered`, or `not_disclosed`
   - `total_estimated_monthly` (computed strictly from disclosed mandatory recurring costs; flagged `is_partial: true` whenever any item is `not_disclosed` or `metered`!)
   - `security_deposit`, `one_time_charges`, `optional_charges_note` kept completely separate
2. **Verified PG Information**: Clear four-state verification badges (`Verified listing`, `Owner-provided details`, `Verification pending`, `Information needs updating`) with last-updated timestamp and verification notes. Demo listings never claim real-world verification.
3. **Database-Grounded AI Assistant**: Floating bottom-right chat widget powered by `/api/assistant`. Answers strictly from SQLite records, highlights missing/undisclosed fields honestly, offers clickable filter suggestions and inline PG/comparison links, and explains how Namma Stay works.
4. **Location Intelligence**: Interactive map explorer with PG markers, nearby colleges, offices, metro stations, Haversine straight-line distance estimates (clearly labeled as estimated), and locality-wise rent insights clearly labeled as illustrative demo estimates.

---

## 4. Development Phases

- [x] **Phase 1: Foundation** — Environment inspection, architecture doc, SQLite schema, branding, responsive design system, homepage & navigation.
- [x] **Phase 2: Core Discovery** — Multi-filter search, sorting, PG listing cards, full in-app PG details page, room/food/amenity breakdowns.
- [x] **Phase 3: Differentiators** — Transparent pricing engine, verification status workflow, side-by-side comparison (up to 4 PGs), interactive map & location intelligence.
- [x] **Phase 4: Authentication & Portals** — Email/Password (register, login, verify email, forgot/reset password), Phone OTP (expiry, retries, rate limits), Google Sign-In endpoint + account linking, guest browsing with pending-action preservation, user profile, favourites, reviews & reporting, Owner Portal, Admin Dashboard.
- [x] **Phase 5: AI Assistant** — Floating bottom-right assistant, live database grounding, filter suggestions, listing-specific Q&A, comparison assistant, optional LLM backend hook.
- [x] **Phase 6: Testing & Deployment Prep** — Automated API/RBAC/OTP/pricing/AI smoke tests, responsive checks, `.env.example`, `README.md`.

---

## 5. Product Identity

- **Name**: Namma Stay
- **Headline**: "Don't just find a PG. Find the right PG."
- **Tagline**: Transparent pricing. Smarter comparisons. Better decisions.
- **Journey**: Search → Explore → Compare → Decide → Contact PG directly.
