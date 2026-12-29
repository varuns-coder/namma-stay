"""
Namma Stay — Zero-Dependency Full-Stack HTTP Server & REST API.
Run locally: python backend/server.py
Open: http://127.0.0.1:8000
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.cookies
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Support both package import (from backend import server / Vercel api/index.py)
# and direct execution (python backend/server.py).
try:
    from .db import (
        ACTION_QUEUE_RECOMMENDATION_LABELS,
        ACTION_QUEUE_RECOMMENDATIONS,
        APPROVAL_STATUSES,
        BASE_DIR,
        OUTREACH_EVIDENCE_STATUSES,
        OUTREACH_FIELD_DEFS,
        OUTREACH_RESPONDER_ROLES,
        OUTREACH_SOURCE_TYPES,
        OUTREACH_STATUSES,
        OWNER_CONFIRMATION_STATUSES,
        RESEARCH_WORKFLOW_STATUSES,
        SOURCE_TYPES,
        UPLOADS_DIR,
        USER_ROLES,
        VERIFICATION_STATUSES,
        add_property_contact,
        ensure_db_ready,
        generate_ref_code,
        get_connection,
        hash_password,
        hash_token,
        hydrate_pg,
        init_schema,
        log_verification_record,
        migrate_schema,
        purge_demo_data,
        record_field_sources,
        seed_database,
        slugify,
        utc_now_iso,
        verify_password,
    )
    from .geo import (
        AIT_CAMPUS_ADDRESS,
        AIT_CAMPUS_FULL_NAME,
        AIT_CAMPUS_LAT,
        AIT_CAMPUS_LNG,
        AIT_CAMPUS_NAME,
        AIT_CAMPUS_OSM_URL,
        AIT_COLLECTION_SLUG,
        AIT_PRIORITY_SUBAREAS,
        AIT_RADIUS_KM,
        distance_from_ait_km,
        haversine_km,
        is_likely_duplicate,
        resolve_bengaluru_locality,
        validate_bengaluru_location,
    )
except ImportError:
    from db import (
        ACTION_QUEUE_RECOMMENDATION_LABELS,
        ACTION_QUEUE_RECOMMENDATIONS,
        APPROVAL_STATUSES,
        BASE_DIR,
        OUTREACH_EVIDENCE_STATUSES,
        OUTREACH_FIELD_DEFS,
        OUTREACH_RESPONDER_ROLES,
        OUTREACH_SOURCE_TYPES,
        OUTREACH_STATUSES,
        OWNER_CONFIRMATION_STATUSES,
        RESEARCH_WORKFLOW_STATUSES,
        SOURCE_TYPES,
        UPLOADS_DIR,
        USER_ROLES,
        VERIFICATION_STATUSES,
        add_property_contact,
        ensure_db_ready,
        generate_ref_code,
        get_connection,
        hash_password,
        hash_token,
        hydrate_pg,
        init_schema,
        log_verification_record,
        migrate_schema,
        purge_demo_data,
        record_field_sources,
        seed_database,
        slugify,
        utc_now_iso,
        verify_password,
    )
    from geo import (
        AIT_CAMPUS_ADDRESS,
        AIT_CAMPUS_FULL_NAME,
        AIT_CAMPUS_LAT,
        AIT_CAMPUS_LNG,
        AIT_CAMPUS_NAME,
        AIT_CAMPUS_OSM_URL,
        AIT_COLLECTION_SLUG,
        AIT_PRIORITY_SUBAREAS,
        AIT_RADIUS_KM,
        distance_from_ait_km,
        haversine_km,
        is_likely_duplicate,
        resolve_bengaluru_locality,
        validate_bengaluru_location,
    )

PUBLIC_DIR = BASE_DIR / "frontend"
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
SESSION_TTL_DAYS = int(os.environ.get("SESSION_TTL_DAYS", "7"))
SESSION_COOKIE_NAME = "namma_stay_session"


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


_load_dotenv(BASE_DIR / ".env")

DEMO_MODE = os.environ.get("DEMO_MODE", "false").lower() == "true"
EXPOSE_DEMO_OTP = os.environ.get("EXPOSE_DEMO_OTP", "false").lower() == "true" and DEMO_MODE
EXPOSE_DEMO_AUTH_TOKENS = os.environ.get("EXPOSE_DEMO_AUTH_TOKENS", "false").lower() == "true" and DEMO_MODE

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
SMS_API_KEY = os.environ.get("SMS_API_KEY", "").strip()
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "").strip()

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?[0-9]{10,13}$")
SAFE_URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)

ALLOWED_UPLOAD_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

VERIFICATION_META = {
    "source_listed": {
        "label": "Source Listed",
        "tone": "neutral",
        "description": "Imported from a permitted public/open data source (e.g. OpenStreetMap ODbL). Not yet confirmed by the owner or physically verified by Namma Stay.",
    },
    "owner_confirmed": {
        "label": "Owner Confirmed",
        "tone": "info",
        "description": "Details submitted or confirmed by the PG owner. Independent physical verification has not yet been completed.",
    },
    "physically_verified": {
        "label": "Physically Verified",
        "tone": "success",
        "description": "Property address, pricing, and key facilities physically checked against Namma Stay's verification checklist.",
    },
    "pending_review": {
        "label": "Pending Review",
        "tone": "warning",
        "description": "Submitted or updated listing awaiting administrator moderation and verification review.",
    },
    "needs_update": {
        "label": "Needs Update",
        "tone": "danger",
        "description": "Some pricing, availability, or contact details may be outdated or missing confirmation.",
    },
    "rejected": {
        "label": "Rejected",
        "tone": "danger",
        "description": "Information is invalid, duplicated, or could not be substantiated.",
    },
}


def normalize_phone(raw: str) -> str:
    cleaned = re.sub(r"[\s\-()]+", "", (raw or "").strip())
    if re.fullmatch(r"[6-9]\d{9}", cleaned):
        return f"+91{cleaned}"
    if re.fullmatch(r"91[6-9]\d{9}", cleaned):
        return f"+{cleaned}"
    return cleaned


def is_valid_url(url: str | None) -> bool:
    if not url:
        return False
    return bool(SAFE_URL_RE.match(url.strip()))


def safe_int(val: Any, default: int | None = None, min_val: int | None = None, max_val: int | None = None) -> int | None:
    if val is None or val == "":
        return default
    try:
        n = int(float(val))
    except (ValueError, TypeError):
        return default
    if min_val is not None and n < min_val:
        return min_val
    if max_val is not None and n > max_val:
        return max_val
    return n


def safe_float(val: Any, default: float | None = None, min_val: float | None = None, max_val: float | None = None) -> float | None:
    if val is None or val == "":
        return default
    try:
        n = float(val)
    except (ValueError, TypeError):
        return default
    if min_val is not None and n < min_val:
        return min_val
    if max_val is not None and n > max_val:
        return max_val
    return n


def user_public(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    u = dict(row)
    prefs = {}
    try:
        prefs = json.loads(u.get("preferences_json") or "{}")
    except json.JSONDecodeError:
        prefs = {}
    return {
        "id": u["id"],
        "name": u["name"],
        "email": u.get("email"),
        "phone": u.get("phone"),
        "role": u["role"],
        "email_verified": bool(u.get("email_verified")),
        "phone_verified": bool(u.get("phone_verified")),
        "city": u.get("city") or "Bengaluru",
        "preferences": prefs,
        "status": u.get("status") or "active",
        "google_linked": bool(u.get("google_sub")),
        "created_at": u.get("created_at"),
    }


def log_audit(conn: sqlite3.Connection, actor_id: int | None, action: str, target_type: str, target_id: int | None, details: str) -> None:
    conn.execute(
        "INSERT INTO audit_logs (actor_user_id, action, target_type, target_id, details, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (actor_id, action, target_type, target_id, details, utc_now_iso()),
    )


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    raw = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)).replace(microsecond=0).isoformat()
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (hash_token(raw), user_id, expires, utc_now_iso()),
    )
    conn.commit()
    return raw


def create_auth_token(conn: sqlite3.Connection, user_id: int, purpose: str, ttl_minutes: int = 30) -> str:
    raw = secrets.token_urlsafe(24)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)).replace(microsecond=0).isoformat()
    conn.execute(
        "INSERT INTO auth_tokens (token_hash, user_id, purpose, expires_at, used, created_at) VALUES (?, ?, ?, ?, 0, ?)",
        (hash_token(raw), user_id, purpose, expires, utc_now_iso()),
    )
    conn.commit()
    return raw


def get_favorite_ids(conn: sqlite3.Connection, user_id: int | None) -> set[int]:
    if not user_id:
        return set()
    rows = conn.execute("SELECT pg_id FROM favorites WHERE user_id = ?", (user_id,)).fetchall()
    return {int(r["pg_id"]) for r in rows}


def query_pgs(
    conn: sqlite3.Connection,
    params: dict[str, list[str]],
    *,
    user_id: int | None = None,
    include_unapproved: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    def qp(key: str) -> str:
        vals = params.get(key, [""])
        return (vals[0] if vals else "").strip()

    q = qp("q").lower()
    city = qp("city")
    locality = qp("locality")
    landmark_id = safe_int(qp("landmark_id"))
    gender = qp("gender").lower()
    sharing_raw = qp("sharing")
    min_rent = safe_int(qp("min_rent"))
    max_rent = safe_int(qp("max_rent"))
    food_included = qp("food_included")
    meals_raw = qp("meals")
    veg = qp("veg")
    non_veg = qp("non_veg")
    amenities_raw = qp("amenities")
    verification_status = qp("verification_status").lower()
    featured_only = qp("featured") == "1"
    near_ait = qp("near_ait") == "1"
    max_ait_km = safe_float(qp("max_ait_km"), min_val=0.1, max_val=50.0)
    sort_by = qp("sort") or "relevance"
    limit = safe_int(qp("limit"), default=50, min_val=1, max_val=100) or 50
    offset = safe_int(qp("offset"), default=0, min_val=0) or 0

    selected_sharing = [int(x) for x in sharing_raw.split(",") if x.strip().isdigit()] if sharing_raw else []
    selected_meals = [x.strip().lower() for x in meals_raw.split(",") if x.strip()] if meals_raw else []
    selected_amenities = [x.strip().lower() for x in amenities_raw.split(",") if x.strip()] if amenities_raw else []

    landmark_info = None
    if landmark_id:
        lm_row = conn.execute("SELECT * FROM landmarks WHERE id = ?", (landmark_id,)).fetchone()
        if lm_row:
            landmark_info = dict(lm_row)

    sql = "SELECT * FROM pgs WHERE 1=1"
    args: list[Any] = []
    if not include_unapproved:
        sql += " AND approval_status = 'approved'"
    if city:
        sql += " AND LOWER(city) = LOWER(?)"
        args.append(city)
    if locality:
        sql += " AND LOWER(locality) = LOWER(?)"
        args.append(locality)
    if gender in ("boys", "girls", "unisex", "not_disclosed"):
        sql += " AND gender_category = ?"
        args.append(gender)
    source_filter = qp("source_name")
    if source_filter:
        sql += " AND LOWER(COALESCE(source_name, '')) = LOWER(?)"
        args.append(source_filter)
    owner_conf = qp("owner_confirmation_status").lower()
    if owner_conf in OWNER_CONFIRMATION_STATUSES:
        sql += " AND owner_confirmation_status = ?"
        args.append(owner_conf)
    if verification_status in VERIFICATION_META:
        sql += " AND verification_status = ?"
        args.append(verification_status)
    if featured_only:
        sql += " AND is_featured = 1"
    if near_ait:
        sql += " AND near_ait = 1"
    if max_ait_km is not None:
        sql += " AND distance_from_ait_km IS NOT NULL AND distance_from_ait_km <= ?"
        args.append(max_ait_km)

    rows = conn.execute(sql, args).fetchall()
    fav_ids = get_favorite_ids(conn, user_id)

    # Landmark name matching for free-text q (prioritize exact AIT Soladevanahalli match)
    matched_landmark_from_q = None
    if q and not landmark_info:
        if any(k in q for k in ("acharya", "soladevanahalli", "achit", "thammenahalli", "mspp")) or re.search(r"\bait\b", q):
            lm_matches = conn.execute(
                "SELECT * FROM landmarks WHERE name = ? LIMIT 1",
                (AIT_CAMPUS_FULL_NAME,),
            ).fetchone()
        else:
            lm_matches = conn.execute(
                "SELECT * FROM landmarks WHERE LOWER(name) LIKE ? LIMIT 1",
                (f"%{q}%",),
            ).fetchone()
        if lm_matches:
            matched_landmark_from_q = dict(lm_matches)

    effective_lm = landmark_info or matched_landmark_from_q

    results: list[dict[str, Any]] = []
    for row in rows:
        item = hydrate_pg(
            conn,
            row,
            landmark_lat=effective_lm["lat"] if effective_lm else None,
            landmark_lng=effective_lm["lng"] if effective_lm else None,
            landmark_name=effective_lm["name"] if effective_lm else None,
            selected_sharing=selected_sharing[0] if len(selected_sharing) == 1 else None,
            favorite_ids=fav_ids,
        )

        # Free-text search
        if q:
            haystack = " ".join([
                item.get("name") or "",
                item.get("city") or "",
                item.get("locality") or "",
                item.get("address") or "",
                item.get("description") or "",
                item.get("gender_category") or "",
                item.get("source_name") or "",
            ]).lower()
            near_lm = matched_landmark_from_q is not None and item["distance_km"] is not None and item["distance_km"] <= 8.0
            if q not in haystack and not near_lm:
                continue

        # Sharing filter (must offer at least one selected sharing type)
        if selected_sharing:
            if not any(s in item["sharing_options"] for s in selected_sharing):
                continue

        # Rent range filter (matches only disclosed room rents; never fabricates rent)
        room_rents = [int(r["monthly_rent"]) for r in item["rooms"] if r.get("monthly_rent") is not None]
        if selected_sharing:
            room_rents = [
                int(r["monthly_rent"])
                for r in item["rooms"]
                if r.get("monthly_rent") is not None and int(r["sharing_count"]) in selected_sharing
            ]
        if min_rent is not None:
            if not any(r >= min_rent for r in room_rents):
                continue
        if max_rent is not None:
            if not any(r <= max_rent for r in room_rents):
                continue

        # Food filters
        if food_included == "1" and item["food_included"] != 1:
            continue
        if food_included == "0" and item["food_included"] != 0:
            continue
        if "breakfast" in selected_meals and not item["meals_breakfast"]:
            continue
        if "lunch" in selected_meals and not item["meals_lunch"]:
            continue
        if "dinner" in selected_meals and not item["meals_dinner"]:
            continue
        if veg == "1" and not item["veg_available"]:
            continue
        if non_veg == "1" and not item["non_veg_available"]:
            continue

        # Amenities filter (ALL selected must be present)
        if selected_amenities:
            have = set(item["amenity_slugs"])
            if not all(a in have for a in selected_amenities):
                continue

        results.append(item)

    # Sorting (organic — paid/featured never manipulates lowest/highest cost or distance)
    def est_cost_key(x: dict[str, Any]) -> tuple[int, int]:
        est = x["pricing"]["estimated_monthly_total"]
        if est is None:
            est = x["pricing"]["min_rent"]
            return (1, est if est is not None else 10**9)
        return (0, est)

    if sort_by == "lowest_cost":
        results.sort(key=est_cost_key)
    elif sort_by == "highest_cost":
        results.sort(key=lambda x: -(x["pricing"]["estimated_monthly_total"] or x["pricing"]["min_rent"] or 0))
    elif sort_by == "recently_updated":
        results.sort(key=lambda x: x["last_updated_at"], reverse=True)
    elif sort_by == "distance_ait":
        results.sort(
            key=lambda x: (
                0 if (x.get("ait_walking_distance_km") is not None or x.get("ait_driving_distance_km") is not None) else 1,
                x["ait_walking_distance_km"]
                if x.get("ait_walking_distance_km") is not None
                else (
                    x["ait_driving_distance_km"]
                    if x.get("ait_driving_distance_km") is not None
                    else (x["distance_from_ait_km"] if x.get("distance_from_ait_km") is not None else 9999)
                ),
            )
        )
    elif sort_by == "distance_ait_straight":
        results.sort(
            key=lambda x: x["distance_from_ait_km"] if x.get("distance_from_ait_km") is not None else 9999
        )
    elif sort_by == "distance" and effective_lm:
        results.sort(key=lambda x: x["distance_km"] if x["distance_km"] is not None else 9999)
    else:
        # Relevance: verification level + contact/address completeness + transparency + distance
        ver_rank = {
            "physically_verified": 4,
            "owner_confirmed": 3,
            "source_listed": 2,
            "pending_review": 1,
            "needs_update": 0,
        }
        results.sort(
            key=lambda x: (
                -(ver_rank.get(x["verification_status"], 0)),
                -(x["pricing"]["transparency_score"]),
                0 if x.get("address") else 1,
                0 if x.get("contact_available") else 1,
                (x["distance_km"] if (effective_lm and x["distance_km"] is not None) else 0),
                0 if x["is_featured"] else 1,
                x["name"].lower(),
            )
        )

    total = len(results)
    paged = results[offset : offset + limit]
    meta = {
        "total": total,
        "limit": limit,
        "offset": offset,
        "active_landmark": {
            "id": effective_lm["id"],
            "name": effective_lm["name"],
            "type": effective_lm["type"],
            "locality": effective_lm["locality"],
        } if effective_lm else None,
        "sort": sort_by,
        "note": "Organic results: featured labels do not alter pricing, verification, or comparison order.",
    }
    return paged, meta


def _call_optional_llm(prompt: str, context_json: str) -> str | None:
    """
    Optional backend LLM hook (Gemini or OpenAI).
    Never exposes keys to the frontend and instructs the model to strictly stay grounded in DB data.
    """
    system_instruction = (
        "You are Namma Stay's AI PG Assistant. Use ONLY the provided JSON database context. "
        "NEVER invent prices, amenities, addresses, availability, reviews, phone numbers, or verification statuses. "
        "If data is missing or null, state 'Not disclosed'. Clearly mention when listings are demo data. "
        "Keep answers concise, structured, and helpful."
    )
    if GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={urllib.parse.quote(GEMINI_API_KEY)}"
            payload = {
                "system_instruction": {"parts": [{"text": system_instruction}]},
                "contents": [{"parts": [{"text": f"DATABASE CONTEXT:\n{context_json}\n\nUSER QUESTION:\n{prompt}"}]}],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 450},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            return None
    if OPENAI_API_KEY:
        try:
            payload = {
                "model": "gpt-4o-mini",
                "messages": [
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": f"DATABASE CONTEXT:\n{context_json}\n\nUSER QUESTION:\n{prompt}"},
                ],
                "temperature": 0.2,
                "max_tokens": 450,
            }
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {OPENAI_API_KEY}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"].strip()
        except Exception:
            return None
    return None


def run_assistant(
    conn: sqlite3.Connection,
    message: str,
    context_pg_id: int | None = None,
    compare_ids: list[int] | None = None,
) -> dict[str, Any]:
    """
    Database-grounded AI PG Assistant.
    Works 100% deterministically without an API key; optionally polishes with Gemini/OpenAI if configured.
    """
    msg = (message or "").strip()
    low = msg.lower()
    compare_ids = [int(i) for i in (compare_ids or []) if str(i).isdigit()][:4]

    localities = [r["name"] for r in conn.execute("SELECT name FROM localities").fetchall()]
    all_amenities = conn.execute("SELECT slug, label FROM amenities WHERE active = 1").fetchall()
    landmarks = [dict(r) for r in conn.execute("SELECT id, name, type, locality, lat, lng FROM landmarks").fetchall()]

    # Helper to format PG summary honestly
    def summarize_pg(pg: dict[str, Any]) -> str:
        pr = pg["pricing"]
        rent_txt = f"₹{pr['min_rent']:,}/mo" if pr["min_rent"] is not None else "Not disclosed"
        if pr["estimated_monthly_total"] is not None:
            tot_txt = f"₹{pr['estimated_monthly_total']:,}/mo" + (" (partial — excludes metered/undisclosed)" if pr["is_partial"] else " (est. all-in)")
        else:
            tot_txt = "Not disclosed (insufficient cost data)"
        ver = VERIFICATION_META.get(pg["verification_status"], {}).get("label", pg["verification_status"])
        demo_tag = " [DEMO]" if pg["is_demo"] else ""
        return f"• **{pg['name']}**{demo_tag} ({pg['locality']}, {pg['gender_category'].title()}) — Rent from {rent_txt}, Est. total: {tot_txt}. Status: {ver}."

    # 1. Explain how Namma Stay works
    if any(k in low for k in ("how does namma stay", "how it works", "booking", "payment", "what is namma stay", "commission")):
        reply = (
            "Namma Stay is a **PG discovery, comparison, and accommodation information platform** — not a booking platform.\n\n"
            "Your journey stays simple:\n"
            "1. **Search** by city, locality, college, office, or metro station.\n"
            "2. **Explore** full PG details, rooms, food, rules, and transparent monthly costs inside Namma Stay.\n"
            "3. **Compare** up to 4 PGs side by side with organic, unbiased highlights.\n"
            "4. **Decide & Contact** the owner directly (no booking fees or payment processing here).\n\n"
            "Guest browsing works without login — you only need an account to save favourites, submit reviews, or manage listings."
        )
        return {
            "reply": reply,
            "mode": "grounded_db",
            "recommended_pgs": [],
            "suggested_filters": {},
            "quick_replies": ["Show PGs under ₹10,000", "Compare girls PGs with food", "PGs near Indiranagar Metro"],
            "grounded_sources": ["Namma Stay Platform Guide"],
        }

    # 2. Compare selected PGs
    if "compare" in low and len(compare_ids) >= 2:
        placeholders = ",".join("?" for _ in compare_ids)
        rows = conn.execute(f"SELECT * FROM pgs WHERE approval_status='approved' AND id IN ({placeholders})", compare_ids).fetchall()
        pgs = [hydrate_pg(conn, r) for r in rows]
        if len(pgs) >= 2:
            lines = ["Here is a side-by-side summary from our live database:\n"]
            for p in pgs:
                pr = p["pricing"]
                dep = f"₹{pr['security_deposit']:,}" if pr["security_deposit"] is not None else "Not disclosed"
                food = "Included" if p["food_included"] == 1 else (f"₹{p['food_charge_monthly']:,}/mo extra" if p["food_charge_monthly"] else "Not disclosed")
                missing = ", ".join(pr["missing_items"] + pr["metered_items"]) or "None"
                lines.append(
                    f"• **{p['name']}** ({p['locality']})\n"
                    f"  - Base rent from: {'₹' + format(pr['min_rent'], ',') if pr['min_rent'] is not None else 'Not disclosed'}\n"
                    f"  - Est. monthly total: {'₹' + format(pr['estimated_monthly_total'], ',') + (' (partial)' if pr['is_partial'] else '') if pr['estimated_monthly_total'] is not None else 'Not disclosed'}\n"
                    f"  - Security deposit: {dep} | Food: {food}\n"
                    f"  - Missing/metered info: {missing}\n"
                    f"  - Status: {VERIFICATION_META.get(p['verification_status'], {}).get('label', p['verification_status'])}\n"
                    f"  - Source: {p.get('source_name') or 'Not disclosed'}"
                )
            lines.append("\nOpen the **Compare** page to inspect every room type, amenity, and distance side by side.")
            return {
                "reply": "\n".join(lines),
                "mode": "grounded_db",
                "recommended_pgs": pgs,
                "suggested_filters": {},
                "quick_replies": ["Which has lowest deposit?", "Open Compare view"],
                "grounded_sources": [p["name"] for p in pgs],
            }

    # 3. Context-specific PG question
    if context_pg_id and any(k in low for k in ("this pg", "this listing", "price", "cost", "rent", "deposit", "food", "meal", "rule", "curfew", "visitor", "amenity", "amenities", "wifi", "ac", "laundry", "verify", "verified", "address", "contact", "hidden", "electricity", "maintenance", "source")):
        row = conn.execute("SELECT * FROM pgs WHERE id = ? AND approval_status='approved'", (context_pg_id,)).fetchone()
        if row:
            pg = hydrate_pg(conn, row, include_details=True)
            pr = pg["pricing"]
            lines = [f"**{pg['name']}** ({pg['locality']}){' [DEMO DATA]' if pg['is_demo'] else ''}\n"]
            if any(k in low for k in ("price", "cost", "rent", "deposit", "hidden", "electricity", "maintenance", "laundry")):
                lines.append("**Transparent Monthly Breakdown:**")
                for b in pr["breakdown"]:
                    lines.append(f"- {b['label']}: **{b['display']}**")
                if pr["estimated_monthly_total"] is not None:
                    tag = " (partial — excludes metered/undisclosed items)" if pr["is_partial"] else " (all mandatory recurring disclosed)"
                    lines.append(f"\n**Estimated total monthly:** ₹{pr['estimated_monthly_total']:,}/mo{tag}")
                else:
                    lines.append("\n**Estimated total monthly:** Not disclosed (missing key cost fields)")
                lines.append(f"**Security deposit:** {'₹' + format(pr['security_deposit'], ',') if pr['security_deposit'] is not None else 'Not disclosed'}")
                lines.append(f"**One-time charges:** {'₹' + format(pr['one_time_charges'], ',') if pr['one_time_charges'] is not None else 'Not disclosed'}")
                if pr["optional_charges_note"]:
                    lines.append(f"**Optional charges:** {pr['optional_charges_note']}")
            elif any(k in low for k in ("food", "meal", "veg")):
                status = "Included in rent" if pg["food_included"] == 1 else ("Charged separately / optional" if pg["food_included"] == 0 else "Not disclosed")
                meals = [m for m, ok in [("Breakfast", pg["meals_breakfast"]), ("Lunch", pg["meals_lunch"]), ("Dinner", pg["meals_dinner"])] if ok]
                diet = [d for d, ok in [("Vegetarian", pg["veg_available"]), ("Non-veg", pg["non_veg_available"])] if ok]
                lines.append(f"- Food plan: **{status}**")
                lines.append(f"- Meals disclosed: {', '.join(meals) if meals else 'Not disclosed'}")
                lines.append(f"- Diet options: {', '.join(diet) if diet else 'Not disclosed'}")
                if pg["food_notes"]:
                    lines.append(f"- Notes: {pg['food_notes']}")
            elif any(k in low for k in ("rule", "curfew", "visitor", "refund", "notice")):
                lines.append(f"- Curfew: {pg['curfew_policy'] or 'Not disclosed'}")
                lines.append(f"- Visitor policy: {pg['visitor_policy'] or 'Not disclosed'}")
                lines.append(f"- Cancellation/refund: {pg['refund_policy'] or 'Not disclosed'}")
                lines.append(f"- Other rules: {pg['rules_text'] or 'Not disclosed'}")
            elif any(k in low for k in ("verify", "verified", "trust", "contact", "phone", "address", "source")):
                lines.append(f"- Verification status: **{VERIFICATION_META.get(pg['verification_status'], {}).get('label', pg['verification_status'])}**")
                lines.append(f"- Owner confirmation: **{pg.get('owner_confirmation_status') or 'unconfirmed'}**")
                lines.append(f"- Source: **{pg.get('source_name') or 'Not disclosed'}**")
                if pg.get("source_url"):
                    lines.append(f"- Source URL: {pg['source_url']}")
                if pg.get("verification_notes"):
                    lines.append(f"- Notes: {pg['verification_notes']}")
                lines.append(f"- Last updated: {pg['last_updated_at'][:10]}")
                lines.append(f"- Address: {pg['address'] or 'Not disclosed'}")
                if not pg["contact_available"]:
                    lines.append("- Contact: **Not disclosed** (Namma Stay never fabricates owner phone numbers).")
                elif pg.get("contact_phone"):
                    lines.append(f"- Public business phone: {pg['contact_phone']}")
            else:
                am_labels = [a["label"] for a in pg["amenities"]]
                lines.append(f"- Amenities listed ({len(am_labels)}): {', '.join(am_labels) if am_labels else 'Not disclosed'}")
                lines.append(f"- Furnishing: {pg['furnishing'] or 'Not disclosed'}")
                if pg["rooms"]:
                    lines.append("- Rooms: " + "; ".join(
                        f"{r['room_type']} ({'₹' + format(r['monthly_rent'], ',') + '/mo' if r['monthly_rent'] is not None else 'Not disclosed'})"
                        for r in pg["rooms"]
                    ))
                else:
                    lines.append("- Rooms: Not disclosed")

            base_reply = "\n".join(lines)
            llm_reply = _call_optional_llm(msg, json.dumps(pg, default=str))
            return {
                "reply": llm_reply or base_reply,
                "mode": "llm_grounded" if llm_reply else "grounded_db",
                "recommended_pgs": [pg],
                "suggested_filters": {},
                "quick_replies": ["Explain this PG's pricing", "What are the food details?", "Curfew & rules"],
                "grounded_sources": [pg["name"]],
            }

    # 4. Extract structured filters from natural language query
    suggested_filters: dict[str, Any] = {}
    params: dict[str, list[str]] = {}

    if any(w in low for w in ("girl", "women", "female", "ladies")):
        suggested_filters["gender"] = "girls"
        params["gender"] = ["girls"]
    elif any(w in low for w in ("boy", "men", "male", "gents")):
        suggested_filters["gender"] = "boys"
        params["gender"] = ["boys"]
    elif any(w in low for w in ("unisex", "co-living", "coliving", "co living", "mixed")):
        suggested_filters["gender"] = "unisex"
        params["gender"] = ["unisex"]

    # Budget parsing (e.g. under 10000, below 12k, max 9,500)
    budget_match = re.search(r"(?:under|below|max|within|budget|upto|up to|<=?)\s*(?:rs\.?|₹|inr)?\s*(\d[\d,]*)\s*(k)?", low)
    if not budget_match:
        budget_match = re.search(r"(?:₹|rs\.?)\s*(\d[\d,]*)\s*(k)?", low)
    if budget_match:
        val = int(budget_match.group(1).replace(",", ""))
        if budget_match.group(2) == "k" or val < 100:
            val *= 1000
        suggested_filters["max_rent"] = str(val)
        params["max_rent"] = [str(val)]

    # Sharing
    if any(w in low for w in ("single", "private", "1 sharing", "one sharing")):
        suggested_filters["sharing"] = "1"
        params["sharing"] = ["1"]
    elif any(w in low for w in ("double", "twin", "2 sharing", "two sharing")):
        suggested_filters["sharing"] = "2"
        params["sharing"] = ["2"]
    elif any(w in low for w in ("triple", "3 sharing", "three sharing")):
        suggested_filters["sharing"] = "3"
        params["sharing"] = ["3"]
    elif any(w in low for w in ("four", "4 sharing")):
        suggested_filters["sharing"] = "4"
        params["sharing"] = ["4"]

    # Food
    if any(w in low for w in ("with food", "food included", "meals included", "including food")):
        suggested_filters["food_included"] = "1"
        params["food_included"] = ["1"]
    if re.search(r"\bveg\b|vegetarian", low) and "non-veg" not in low and "non veg" not in low:
        suggested_filters["veg"] = "1"
        params["veg"] = ["1"]

    # Locality
    for loc in localities:
        if loc.lower() in low:
            suggested_filters["locality"] = loc
            params["locality"] = [loc]
            break

    # Landmark
    if any(k in low for k in ("acharya", "soladevanahalli", "achit", "thammenahalli", "mspp")) or re.search(r"\bait\b", low):
        suggested_filters["near_ait"] = "1"
        suggested_filters["sort"] = "distance_ait"
        params["near_ait"] = ["1"]
        params["sort"] = ["distance_ait"]
    else:
        for lm in landmarks:
            tokens = [t for t in re.split(r"[^a-z0-9]+", lm["name"].lower()) if len(t) >= 4]
            if any(t in low for t in ("metro", "college", "university", "tech park", "itpl", "manyata", "christ", "infosys", "iiit", "hospital")):
                if lm["name"].lower() in low or (lm["type"] == "metro" and lm["locality"].lower() in low) or any(tok in low for tok in tokens if tok in ("manyata", "itpl", "christ", "infosys", "iiit", "rmz", "ecoworld")):
                    suggested_filters["landmark_id"] = str(lm["id"])
                    params["landmark_id"] = [str(lm["id"])]
                    params["sort"] = ["distance"]
                    break

    # Amenities (use word boundaries to avoid matching 'ac' inside 'Acharya')
    am_hits = []
    for a in all_amenities:
        slug = a["slug"]
        lbl = a["label"].lower()
        if slug == "ac":
            if re.search(r"\b(ac|a\.c\.|air\s*cond\w*)\b", low):
                am_hits.append(slug)
        elif slug == "wifi":
            if re.search(r"\b(wifi|wi-fi|internet)\b", low):
                am_hits.append(slug)
        elif re.search(rf"\b{re.escape(lbl)}\b", low):
            am_hits.append(slug)
    if am_hits:
        suggested_filters["amenities"] = ",".join(am_hits)
        params["amenities"] = [",".join(am_hits)]

    if "cheap" in low or "lowest" in low or "budget" in low or "affordable" in low:
        params.setdefault("sort", ["lowest_cost"])
        suggested_filters.setdefault("sort", "lowest_cost")

    # Query DB
    pgs, meta = query_pgs(conn, params)
    top_pgs = pgs[:4]

    if not params:
        # Friendly intro with honest DB summary
        total_approved = conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status='approved'").fetchone()[0]
        demo_count = conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status='approved' AND is_demo = 1").fetchone()[0]
        real_count = total_approved - demo_count
        if demo_count > 0 and real_count == 0:
            scope_note = f"{total_approved} active demo listings across Bengaluru"
        elif real_count > 0 and demo_count == 0:
            scope_note = f"{real_count} Bengaluru listings from permitted real-data sources"
        else:
            scope_note = f"{real_count} real Bengaluru listing(s) and {demo_count} demo preview(s)"
        reply = (
            f"Hi! I'm **Namma Stay Assistant**. I answer strictly from our live database ({scope_note}).\n\n"
            "Try asking me:\n"
            "• \"Girls hostels in Koramangala\"\n"
            "• \"PGs near Manyata Tech Park\"\n"
            "• \"Boys PG in Hebbal\"\n"
            "• \"How does Namma Stay transparent pricing work?\"\n\n"
            "Note: Missing rent, food, deposit, or contact details are always reported as **Not disclosed** — never guessed."
        )
        return {
            "reply": reply,
            "mode": "grounded_db",
            "recommended_pgs": [],
            "suggested_filters": {},
            "quick_replies": ["Girls PG with food", "Boys PG under ₹10,000", "PGs near ITPL", "How Namma Stay works"],
            "grounded_sources": ["Database summary"],
        }

    if not top_pgs:
        reply = (
            "I couldn't find a listing in our current database matching **all** of those criteria.\n\n"
            "Note: I never invent listings or availability. Try relaxing your budget, removing one amenity filter, or broadening the locality."
        )
        return {
            "reply": reply,
            "mode": "grounded_db",
            "recommended_pgs": [],
            "suggested_filters": suggested_filters,
            "quick_replies": ["Show all PGs", "PGs under ₹12,000", "Co-living options"],
            "grounded_sources": ["SQLite live query (0 matches)"],
        }

    lines = [f"Found **{len(pgs)} matching listing(s)** in our database (showing top {len(top_pgs)}):\n"]
    for p in top_pgs:
        line = summarize_pg(p)
        if params.get("near_ait") == ["1"]:
            parts = []
            if p.get("ait_walking_distance_km") is not None:
                parts.append(f"{p['ait_walking_distance_km']} km walk (~{p.get('ait_walking_duration_min') or '?'} min)")
            if p.get("ait_driving_distance_km") is not None:
                parts.append(f"{p['ait_driving_distance_km']} km drive")
            if p.get("distance_from_ait_km") is not None:
                parts.append(f"{p['distance_from_ait_km']} km straight-line")
            if parts:
                line += f" — From AIT: {' · '.join(parts)}"
        elif p.get("distance_km") is not None and meta.get("active_landmark"):
            line += f" (~{p['distance_km']} km straight-line est. from {meta['active_landmark']['name']})"
        lines.append(line)
    lines.append("\n*All figures come directly from stored listings. Undisclosed costs are flagged explicitly — never guessed.*")

    base_reply = "\n".join(lines)
    llm_reply = _call_optional_llm(msg, json.dumps([
        {
            "name": p["name"],
            "locality": p["locality"],
            "gender": p["gender_category"],
            "min_rent": p["pricing"]["min_rent"],
            "estimated_monthly_total": p["pricing"]["estimated_monthly_total"],
            "is_partial": p["pricing"]["is_partial"],
            "missing_items": p["pricing"]["missing_items"],
            "verification_status": p["verification_status"],
            "is_demo": p["is_demo"],
            "distance_km": p["distance_km"],
        }
        for p in top_pgs
    ]))
    return {
        "reply": llm_reply or base_reply,
        "mode": "llm_grounded" if llm_reply else "grounded_db",
        "recommended_pgs": top_pgs,
        "suggested_filters": suggested_filters,
        "quick_replies": ["Compare these", "Lowest monthly cost", "Show girls PGs", "How Namma Stay works"],
        "grounded_sources": [p["name"] for p in top_pgs],
    }


def _validate_and_save_pg_payload(
    conn: sqlite3.Connection,
    data: dict[str, Any],
    owner_id: int,
    existing_pg_id: int | None = None,
) -> tuple[int | None, str | None]:
    name = (data.get("name") or "").strip()
    city = (data.get("city") or "Bengaluru").strip()
    locality = (data.get("locality") or "").strip()
    address = (data.get("address") or "").strip()
    description = (data.get("description") or "").strip() or None
    gender = (data.get("gender_category") or "").strip().lower()

    if len(name) < 3:
        return None, "PG name must be at least 3 characters."
    if not locality:
        return None, "Bengaluru locality is required."
    if len(address) < 5:
        return None, "Complete Bengaluru street address is required."
    if gender not in ("boys", "girls", "unisex", "not_disclosed"):
        return None, "Gender category must be boys, girls, unisex, or not_disclosed."

    lat = safe_float(data.get("lat"), min_val=-90, max_val=90)
    lng = safe_float(data.get("lng"), min_val=-180, max_val=180)
    if lat is None or lng is None:
        loc_row = conn.execute("SELECT lat, lng FROM localities WHERE city='Bengaluru' AND LOWER(name)=LOWER(?) LIMIT 1", (locality,)).fetchone()
        if loc_row:
            lat, lng = loc_row["lat"], loc_row["lng"]

    ok_geo, geo_note = validate_bengaluru_location(
        city=city,
        address=address,
        locality=locality,
        state=data.get("state"),
        lat=lat,
        lng=lng,
        require_coords=(lat is not None or lng is not None),
    )
    if not ok_geo:
        return None, geo_note

    if lat is None or lng is None:
        resolved_loc, _ = resolve_bengaluru_locality(locality, address=address, name=name)
        loc_row = conn.execute("SELECT lat, lng FROM localities WHERE city='Bengaluru' AND LOWER(name)=LOWER(?) LIMIT 1", (resolved_loc,)).fetchone()
        lat = loc_row["lat"] if loc_row else 12.9716
        lng = loc_row["lng"] if loc_row else 77.5946
        geo_note = "Validated via Bengaluru text; coordinates set to locality center pending admin check."

    city = "Bengaluru"
    ait_dist = distance_from_ait_km(lat, lng)
    is_near_ait = 1 if (ait_dist is not None and ait_dist <= AIT_RADIUS_KM) else 0

    rooms = data.get("rooms") or []
    if not isinstance(rooms, list) or len(rooms) == 0:
        return None, "Add at least one room option with monthly rent."

    parsed_rooms = []
    for r in rooms:
        rent = safe_int(r.get("monthly_rent"), min_val=500, max_val=200000)
        sharing = safe_int(r.get("sharing_count"), min_val=1, max_val=6)
        if not rent or not sharing:
            return None, "Each room option requires a valid sharing count (1-6) and monthly rent."
        ac = r.get("ac_type") if r.get("ac_type") in ("ac", "non_ac", "both", "not_disclosed") else "not_disclosed"
        bath = r.get("bathroom_type") if r.get("bathroom_type") in ("attached", "common", "both", "not_disclosed") else "not_disclosed"
        parsed_rooms.append({
            "room_type": (r.get("room_type") or f"{sharing}-Sharing ({ac.upper()})").strip(),
            "sharing_count": sharing,
            "ac_type": ac,
            "bathroom_type": bath,
            "monthly_rent": rent,
            "security_deposit": safe_int(r.get("security_deposit"), min_val=0, max_val=500000),
            "furnishing": (r.get("furnishing") or "").strip()[:120] or None,
            "total_beds": safe_int(r.get("total_beds"), min_val=0, max_val=500),
            "available_beds": safe_int(r.get("available_beds"), min_val=0, max_val=500),
            "availability_status": (r.get("availability_status") or "Owner-reported").strip()[:60],
        })

    elec_type = data.get("electricity_charge_type") if data.get("electricity_charge_type") in ("included", "fixed", "metered", "not_disclosed") else "not_disclosed"
    food_inc_raw = data.get("food_included")
    food_inc = 1 if food_inc_raw in (1, True, "1", "true") else (0 if food_inc_raw in (0, False, "0", "false") else None)
    kitchen_raw = data.get("kitchen_available")
    kitchen_avail = 1 if kitchen_raw in (1, True, "1", "true") else (0 if kitchen_raw in (0, False, "0", "false") else None)
    state_val = (data.get("state") or "Karnataka").strip()
    postal_code = (data.get("postal_code") or "").strip()[:12] or None
    nearby_landmark = (data.get("nearby_landmark") or "").strip()[:160] or None
    audience_raw = (data.get("audience_type") or "not_disclosed").strip().lower()
    audience_type = audience_raw if audience_raw in ("students", "professionals", "both", "not_disclosed") else "not_disclosed"
    contact_consent = 1 if data.get("contact_consent") in (1, True, "1", "true") else 0
    publish_consent = 1 if data.get("publish_contact_consent") in (1, True, "1", "true") else 0
    owner_rel = (data.get("owner_relationship") or data.get("relationship_to_property") or "").strip()[:80] or None
    submission_ref = (data.get("submission_ref") or "").strip() or (generate_ref_code("NS") if existing_pg_id is None else None)

    contact_phone = (data.get("contact_phone") or "").strip() or None
    contact_whatsapp = (data.get("contact_whatsapp") or "").strip() or None
    contact_email = (data.get("contact_email") or "").strip() or None
    official_website = (data.get("official_website") or "").strip() or None
    if official_website and not is_valid_url(official_website):
        return None, "Official website URL must start with http:// or https://."
    if contact_email and not EMAIL_RE.match(contact_email):
        return None, "Contact email format is invalid."

    # Duplicate check for new owner submissions
    if existing_pg_id is None:
        existing_pgs = [
            dict(r)
            for r in conn.execute("SELECT id, name, lat, lng, contact_phone FROM pgs WHERE approval_status != 'deactivated'").fetchall()
        ]
        for ex in existing_pgs:
            dup, reason = is_likely_duplicate(name, lat, lng, contact_phone, ex)
            if dup:
                return None, f"Possible duplicate listing detected ({reason}, existing #{ex['id']} {ex['name']}). Contact admin to claim the existing listing instead."

    # Accept image URL strings or {url, category, permission_confirmed} objects
    raw_images = data.get("images") or []
    images: list[str] = []
    for item in raw_images:
        u_str = str(item.get("url") if isinstance(item, dict) else item).strip()
        if u_str.startswith(("/uploads/", "https://", "http://")):
            images.append(u_str)
    if images and data.get("photo_permission_confirmed") is False:
        return None, "Please confirm that you have permission to submit the uploaded photographs."
    photo_rights = "Owner-uploaded property photo (permission confirmed)" if images else None

    # Do not store unconsented private contact details in public pgs contact columns
    pub_phone = contact_phone if publish_consent else None
    pub_whatsapp = contact_whatsapp if publish_consent else None
    pub_email = contact_email if publish_consent else None

    now = utc_now_iso()
    if existing_pg_id is None:
        base_slug = slugify(f"{name}-{locality}")
        slug = base_slug
        n = 1
        while conn.execute("SELECT 1 FROM pgs WHERE slug = ?", (slug,)).fetchone():
            n += 1
            slug = f"{base_slug}-{n}"
        cur = conn.execute(
            """
            INSERT INTO pgs (
                slug, owner_id, name, city, state, locality, address, postal_code, nearby_landmark, audience_type,
                lat, lng, description,
                gender_category, food_included, food_notes, meal_timings, kitchen_available,
                meals_breakfast, meals_lunch, meals_dinner, veg_available, non_veg_available,
                food_charge_monthly, wifi_charge_monthly, electricity_charge_type, electricity_charge_monthly,
                maintenance_monthly, laundry_monthly, other_recurring_label, other_recurring_monthly,
                security_deposit, one_time_charges, one_time_charges_note, optional_charges_note,
                furnishing, curfew_policy, visitor_policy, refund_policy, rules_text,
                contact_phone, contact_whatsapp, contact_email, official_website,
                contact_consent, publish_contact_consent, owner_relationship, submission_ref,
                source_name, source_url, source_external_id, source_last_checked_at,
                license_attribution, owner_confirmation_status, geo_validated, geo_validation_note,
                photo_rights_note, distance_from_ait_km, near_ait, is_demo, is_featured, featured_label,
                verification_status, verification_notes, approval_status, verified_at,
                images_json, last_updated_at, created_at
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                'Direct Owner Submission', ?, NULL, ?,
                'Submitted directly by property owner/representative', 'pending_confirmation', 1, ?,
                ?, ?, ?, 0, 0, NULL,
                'pending_review', 'Submitted by owner — awaiting admin review before verification.',
                'pending', NULL, ?, ?, ?
            )
            """,
            (
                slug, owner_id, name, city, state_val, locality, address, postal_code, nearby_landmark, audience_type,
                lat, lng, description,
                gender, food_inc, (data.get("food_notes") or "").strip() or None,
                (data.get("meal_timings") or "").strip()[:120] or None, kitchen_avail,
                1 if data.get("meals_breakfast") else 0,
                1 if data.get("meals_lunch") else 0,
                1 if data.get("meals_dinner") else 0,
                1 if data.get("veg_available") else 0,
                1 if data.get("non_veg_available") else 0,
                safe_int(data.get("food_charge_monthly"), min_val=0),
                safe_int(data.get("wifi_charge_monthly"), min_val=0),
                elec_type,
                safe_int(data.get("electricity_charge_monthly"), min_val=0),
                safe_int(data.get("maintenance_monthly"), min_val=0),
                safe_int(data.get("laundry_monthly"), min_val=0),
                (data.get("other_recurring_label") or "").strip() or None,
                safe_int(data.get("other_recurring_monthly"), min_val=0),
                safe_int(data.get("security_deposit"), min_val=0),
                safe_int(data.get("one_time_charges"), min_val=0),
                (data.get("one_time_charges_note") or "").strip() or None,
                (data.get("optional_charges_note") or "").strip() or None,
                (data.get("furnishing") or "").strip() or None,
                (data.get("curfew_policy") or "").strip() or None,
                (data.get("visitor_policy") or "").strip() or None,
                (data.get("refund_policy") or "").strip() or None,
                (data.get("rules_text") or "").strip() or None,
                pub_phone, pub_whatsapp, pub_email, official_website,
                contact_consent, publish_consent, owner_rel, submission_ref,
                official_website, now, geo_note, photo_rights, ait_dist, is_near_ait,
                json.dumps(images), now, now,
            ),
        )
        pg_id = cur.lastrowid
    else:
        pg_id = existing_pg_id
        conn.execute(
            """
            UPDATE pgs SET
                name = ?, city = ?, state = ?, locality = ?, address = ?, postal_code = ?, nearby_landmark = ?, audience_type = ?,
                lat = ?, lng = ?, description = ?,
                gender_category = ?, food_included = ?, food_notes = ?, meal_timings = ?, kitchen_available = ?,
                meals_breakfast = ?, meals_lunch = ?, meals_dinner = ?, veg_available = ?, non_veg_available = ?,
                food_charge_monthly = ?, wifi_charge_monthly = ?, electricity_charge_type = ?, electricity_charge_monthly = ?,
                maintenance_monthly = ?, laundry_monthly = ?, other_recurring_label = ?, other_recurring_monthly = ?,
                security_deposit = ?, one_time_charges = ?, one_time_charges_note = ?, optional_charges_note = ?,
                furnishing = ?, curfew_policy = ?, visitor_policy = ?, refund_policy = ?, rules_text = ?,
                contact_phone = ?, contact_whatsapp = ?, contact_email = ?, official_website = ?,
                contact_consent = ?, publish_contact_consent = ?, owner_relationship = ?,
                source_last_checked_at = ?, geo_validated = 1, geo_validation_note = ?, photo_rights_note = ?,
                distance_from_ait_km = ?, near_ait = ?,
                verification_status = 'pending_review',
                verification_notes = 'Listing updated by owner — awaiting re-review before confirming.',
                images_json = ?, last_updated_at = ?
            WHERE id = ?
            """,
            (
                name, city, state_val, locality, address, postal_code, nearby_landmark, audience_type,
                lat, lng, description,
                gender, food_inc, (data.get("food_notes") or "").strip() or None,
                (data.get("meal_timings") or "").strip()[:120] or None, kitchen_avail,
                1 if data.get("meals_breakfast") else 0,
                1 if data.get("meals_lunch") else 0,
                1 if data.get("meals_dinner") else 0,
                1 if data.get("veg_available") else 0,
                1 if data.get("non_veg_available") else 0,
                safe_int(data.get("food_charge_monthly"), min_val=0),
                safe_int(data.get("wifi_charge_monthly"), min_val=0),
                elec_type,
                safe_int(data.get("electricity_charge_monthly"), min_val=0),
                safe_int(data.get("maintenance_monthly"), min_val=0),
                safe_int(data.get("laundry_monthly"), min_val=0),
                (data.get("other_recurring_label") or "").strip() or None,
                safe_int(data.get("other_recurring_monthly"), min_val=0),
                safe_int(data.get("security_deposit"), min_val=0),
                safe_int(data.get("one_time_charges"), min_val=0),
                (data.get("one_time_charges_note") or "").strip() or None,
                (data.get("optional_charges_note") or "").strip() or None,
                (data.get("furnishing") or "").strip() or None,
                (data.get("curfew_policy") or "").strip() or None,
                (data.get("visitor_policy") or "").strip() or None,
                (data.get("refund_policy") or "").strip() or None,
                (data.get("rules_text") or "").strip() or None,
                pub_phone, pub_whatsapp, pub_email, official_website,
                contact_consent, publish_consent, owner_rel,
                now, geo_note, photo_rights, ait_dist, is_near_ait,
                json.dumps(images), now, pg_id,
            ),
        )
        conn.execute("DELETE FROM pg_rooms WHERE pg_id = ?", (pg_id,))
        conn.execute("DELETE FROM pg_amenities WHERE pg_id = ?", (pg_id,))

    for r in parsed_rooms:
        conn.execute(
            """
            INSERT INTO pg_rooms (pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, security_deposit, furnishing, total_beds, available_beds, availability_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (pg_id, r["room_type"], r["sharing_count"], r["ac_type"], r["bathroom_type"], r["monthly_rent"], r["security_deposit"], r["furnishing"], r["total_beds"], r["available_beds"], r["availability_status"]),
        )

    valid_slugs = {row["slug"] for row in conn.execute("SELECT slug FROM amenities WHERE active = 1").fetchall()}
    for slug in (data.get("amenities") or []):
        if slug in valid_slugs:
            conn.execute("INSERT OR IGNORE INTO pg_amenities (pg_id, amenity_slug) VALUES (?, ?)", (pg_id, slug))

    prov = {
        "name": ("Direct Owner Submission", official_website, "owner"),
        "address": ("Direct Owner Submission", official_website, "owner"),
        "locality": ("Direct Owner Submission", official_website, "owner"),
        "rooms": ("Direct Owner Submission", official_website, "owner"),
    }
    if contact_phone:
        prov["contact_phone"] = ("Direct Owner Submission", official_website, "owner")
    if official_website:
        prov["official_website"] = ("Direct Owner Submission", official_website, "owner")
    record_field_sources(conn, pg_id, prov, fetched_at=now)

    conn.commit()
    return pg_id, None


class NammaStayHandler(BaseHTTPRequestHandler):
    server_version = "NammaStay/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        if os.environ.get("QUIET_LOGS") != "1":
            sys.stderr.write(f"[NammaStay] {self.address_string()} - {fmt % args}\n")

    def _set_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")

    def send_json(self, payload: Any, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self._set_security_headers()
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0 or length > 8 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except (ValueError, UnicodeDecodeError):
            return {}

    def _session_cookie_header(self, raw_token: str | None) -> str:
        c = http.cookies.SimpleCookie()
        if raw_token:
            c[SESSION_COOKIE_NAME] = raw_token
            c[SESSION_COOKIE_NAME]["path"] = "/"
            c[SESSION_COOKIE_NAME]["httponly"] = True
            c[SESSION_COOKIE_NAME]["samesite"] = "Lax"
            c[SESSION_COOKIE_NAME]["max-age"] = SESSION_TTL_DAYS * 86400
        else:
            c[SESSION_COOKIE_NAME] = ""
            c[SESSION_COOKIE_NAME]["path"] = "/"
            c[SESSION_COOKIE_NAME]["httponly"] = True
            c[SESSION_COOKIE_NAME]["samesite"] = "Lax"
            c[SESSION_COOKIE_NAME]["max-age"] = 0
        return c[SESSION_COOKIE_NAME].OutputString()

    def get_current_user(self, conn: sqlite3.Connection) -> dict[str, Any] | None:
        raw_token = None
        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            raw_token = auth_header[7:].strip()
        if not raw_token:
            cookie_hdr = self.headers.get("Cookie", "")
            if cookie_hdr:
                c = http.cookies.SimpleCookie()
                try:
                    c.load(cookie_hdr)
                    if SESSION_COOKIE_NAME in c:
                        raw_token = c[SESSION_COOKIE_NAME].value
                except http.cookies.CookieError:
                    raw_token = None
        if not raw_token:
            return None
        row = conn.execute(
            """
            SELECT u.* FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ? AND u.status != 'suspended'
            """,
            (hash_token(raw_token), utc_now_iso()),
        ).fetchone()
        return dict(row) if row else None

    def require_auth(self, conn: sqlite3.Connection, roles: tuple[str, ...] | None = None) -> dict[str, Any] | None:
        user = self.get_current_user(conn)
        if not user:
            self.send_json({"error": "Authentication required. Please log in to continue."}, 401)
            return None
        if roles and user["role"] not in roles:
            self.send_json({"error": "You do not have permission to perform this action."}, 403)
            return None
        return user

    def serve_static(self, rel_path: str) -> None:
        clean = rel_path.lstrip("/").split("?")[0]
        if not clean:
            clean = "index.html"
        target = (PUBLIC_DIR / clean).resolve()
        try:
            target.relative_to(PUBLIC_DIR.resolve())
        except ValueError:
            self.send_json({"error": "Forbidden"}, 403)
            return

        if not target.exists() or target.is_dir():
            # SPA fallback for client routes (avoid falling back missing assets)
            if Path(clean).suffix and clean != "index.html":
                self.send_json({"error": "Not found"}, 404)
                return
            target = PUBLIC_DIR / "index.html"

        mime, _ = mimetypes.guess_type(str(target))
        if not mime:
            mime = "application/octet-stream"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{mime}; charset=utf-8" if mime.startswith(("text/", "application/javascript")) else mime)
        self.send_header("Content-Length", str(len(data)))
        if target.suffix in (".jpg", ".jpeg", ".png", ".webp", ".svg", ".ico"):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        self._set_security_headers()
        self.end_headers()
        self.wfile.write(data)

    # ---------------- HTTP METHODS ----------------

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        params = urllib.parse.parse_qs(parsed.query)

        if not path.startswith("/api/"):
            self.serve_static(path)
            return

        ensure_db_ready()
        conn = get_connection()
        try:
            self._handle_get_api(conn, path, params)
        except Exception as exc:
            self.send_json({"error": f"Server error: {exc}"}, 500)
        finally:
            conn.close()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/")
        if not path.startswith("/api/"):
            self.send_json({"error": "Not found"}, 404)
            return
        ensure_db_ready()
        conn = get_connection()
        try:
            self._handle_post_api(conn, path)
        except Exception as exc:
            self.send_json({"error": f"Server error: {exc}"}, 500)
        finally:
            conn.close()

    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/")
        ensure_db_ready()
        conn = get_connection()
        try:
            self._handle_put_api(conn, path)
        except Exception as exc:
            self.send_json({"error": f"Server error: {exc}"}, 500)
        finally:
            conn.close()

    def do_PATCH(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/")
        ensure_db_ready()
        conn = get_connection()
        try:
            self._handle_patch_api(conn, path)
        except Exception as exc:
            self.send_json({"error": f"Server error: {exc}"}, 500)
        finally:
            conn.close()

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/")
        ensure_db_ready()
        conn = get_connection()
        try:
            self._handle_delete_api(conn, path)
        except Exception as exc:
            self.send_json({"error": f"Server error: {exc}"}, 500)
        finally:
            conn.close()

    # ---------------- GET API ----------------

    def _handle_get_api(self, conn: sqlite3.Connection, path: str, params: dict[str, list[str]]) -> None:
        user = self.get_current_user(conn)
        uid = user["id"] if user else None

        if path == "/api/health":
            return self.send_json({
                "status": "ok",
                "app": "Namma Stay",
                "demo_mode": DEMO_MODE,
                "integrations": {
                    "google_oauth": bool(GOOGLE_CLIENT_ID),
                    "sms_otp_gateway": bool(SMS_API_KEY),
                    "smtp_email": bool(SMTP_HOST),
                    "llm_api": bool(GEMINI_API_KEY or OPENAI_API_KEY),
                },
            })

        if path == "/api/meta":
            localities = [dict(r) for r in conn.execute("SELECT * FROM localities ORDER BY name ASC").fetchall()]
            for l in localities:
                l["is_demo"] = bool(l["is_demo"])
                cnt = conn.execute(
                    "SELECT COUNT(*) FROM pgs WHERE approval_status='approved' AND LOWER(locality)=LOWER(?)",
                    (l["name"],),
                ).fetchone()[0]
                l["listing_count"] = cnt
                # Compute real average rent strictly from real disclosed rooms in this locality
                for sharing_n, col in ((1, "avg_single_est"), (2, "avg_double_est"), (3, "avg_triple_est")):
                    avg_row = conn.execute(
                        """
                        SELECT ROUND(AVG(r.monthly_rent))
                        FROM pg_rooms r
                        JOIN pgs p ON p.id = r.pg_id
                        WHERE p.approval_status = 'approved'
                          AND p.is_demo = 0
                          AND LOWER(p.locality) = LOWER(?)
                          AND r.sharing_count = ?
                          AND r.monthly_rent IS NOT NULL
                        """,
                        (l["name"], sharing_n),
                    ).fetchone()
                    if avg_row and avg_row[0] is not None:
                        l[col] = int(avg_row[0])
                        l["is_demo"] = False
                    elif not DEMO_MODE:
                        l[col] = None
            landmarks = [dict(r) for r in conn.execute("SELECT * FROM landmarks ORDER BY type, name").fetchall()]
            for lm in landmarks:
                lm["is_demo"] = bool(lm["is_demo"])
            amenities = [dict(r) for r in conn.execute("SELECT * FROM amenities WHERE active = 1 ORDER BY category, label").fetchall()]
            src_rows = conn.execute(
                "SELECT COALESCE(source_name, 'Not disclosed') AS source_name, COUNT(*) AS count FROM pgs WHERE approval_status='approved' GROUP BY source_name ORDER BY count DESC"
            ).fetchall()
            demo_listing_count = conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status='approved' AND is_demo = 1").fetchone()[0]
            real_listing_count = conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status='approved' AND is_demo = 0").fetchone()[0]
            ait_count = conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status='approved' AND near_ait = 1").fetchone()[0]
            ait_lm = conn.execute("SELECT id FROM landmarks WHERE name = ? LIMIT 1", (AIT_CAMPUS_FULL_NAME,)).fetchone()
            return self.send_json({
                "cities": ["Bengaluru"],
                "localities": localities,
                "landmarks": landmarks,
                "amenities": amenities,
                "verification_meta": VERIFICATION_META,
                "owner_confirmation_statuses": list(OWNER_CONFIRMATION_STATUSES),
                "sources": [dict(r) for r in src_rows],
                "real_listing_count": int(real_listing_count),
                "demo_listing_count": int(demo_listing_count),
                "has_demo_listings": demo_listing_count > 0,
                "demo_mode": DEMO_MODE,
                "ait_campus": {
                    "slug": AIT_COLLECTION_SLUG,
                    "name": AIT_CAMPUS_NAME,
                    "full_name": AIT_CAMPUS_FULL_NAME,
                    "address": AIT_CAMPUS_ADDRESS,
                    "lat": AIT_CAMPUS_LAT,
                    "lng": AIT_CAMPUS_LNG,
                    "osm_url": AIT_CAMPUS_OSM_URL,
                    "radius_km": AIT_RADIUS_KM,
                    "landmark_id": int(ait_lm["id"]) if ait_lm else None,
                    "subareas": AIT_PRIORITY_SUBAREAS,
                    "listing_count": int(ait_count),
                },
                "google_oauth_enabled": bool(GOOGLE_CLIENT_ID),
                "sms_gateway_enabled": bool(SMS_API_KEY),
                "llm_enabled": bool(GEMINI_API_KEY or OPENAI_API_KEY),
            })

        if path == "/api/collections/acharya-institute":
            merged_params = dict(params)
            merged_params["near_ait"] = ["1"]
            merged_params.setdefault("sort", ["distance_ait"])
            merged_params.setdefault("limit", ["100"])
            items, meta = query_pgs(conn, merged_params, user_id=uid)

            all_ait_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, gender_category, verification_status, distance_from_ait_km, ait_walking_distance_km, ait_driving_distance_km, contact_phone, official_website, contact_email FROM pgs WHERE approval_status='approved' AND near_ait = 1"
                ).fetchall()
            ]
            rent_count = conn.execute(
                "SELECT COUNT(DISTINCT p.id) FROM pgs p JOIN pg_rooms r ON r.pg_id = p.id WHERE p.approval_status='approved' AND p.near_ait = 1 AND r.monthly_rent IS NOT NULL"
            ).fetchone()[0]
            stats = {
                "total_within_5km": len(all_ait_rows),
                "within_1km": sum(1 for r in all_ait_rows if (r.get("distance_from_ait_km") or 99) <= 1.0),
                "within_2km": sum(1 for r in all_ait_rows if (r.get("distance_from_ait_km") or 99) <= 2.0),
                "within_3km": sum(1 for r in all_ait_rows if (r.get("distance_from_ait_km") or 99) <= 3.0),
                "boys": sum(1 for r in all_ait_rows if r.get("gender_category") == "boys"),
                "girls": sum(1 for r in all_ait_rows if r.get("gender_category") == "girls"),
                "unisex": sum(1 for r in all_ait_rows if r.get("gender_category") == "unisex"),
                "not_disclosed": sum(1 for r in all_ait_rows if r.get("gender_category") == "not_disclosed"),
                "with_route_data": sum(1 for r in all_ait_rows if r.get("ait_walking_distance_km") is not None or r.get("ait_driving_distance_km") is not None),
                "with_contact": sum(1 for r in all_ait_rows if r.get("contact_phone") or r.get("official_website") or r.get("contact_email")),
                "with_rent": int(rent_count),
                "source_listed": sum(1 for r in all_ait_rows if r.get("verification_status") == "source_listed"),
                "owner_confirmed": sum(1 for r in all_ait_rows if r.get("verification_status") == "owner_confirmed"),
                "physically_verified": sum(1 for r in all_ait_rows if r.get("verification_status") == "physically_verified"),
                "needs_update": sum(1 for r in all_ait_rows if r.get("verification_status") == "needs_update"),
            }
            return self.send_json({
                "collection": {
                    "slug": AIT_COLLECTION_SLUG,
                    "title": "PGs Near Acharya Institute of Technology",
                    "subtitle": "Soladevanahalli, Hesaraghatta Road, Bengaluru – 560107",
                    "campus": {
                        "name": AIT_CAMPUS_NAME,
                        "full_name": AIT_CAMPUS_FULL_NAME,
                        "address": AIT_CAMPUS_ADDRESS,
                        "lat": AIT_CAMPUS_LAT,
                        "lng": AIT_CAMPUS_LNG,
                        "osm_url": AIT_CAMPUS_OSM_URL,
                        "radius_km": AIT_RADIUS_KM,
                    },
                    "disambiguation_note": "Strictly scoped to Acharya Institute of Technology (AIT), Soladevanahalli, Bengaluru 560107 — not other Acharya institutions.",
                    "subareas": AIT_PRIORITY_SUBAREAS,
                    "attribution": "Listing data: © OpenStreetMap contributors (ODbL). Route distances: OSRM / OpenStreetMap. Missing rent, deposit, meals, or photos are marked Not disclosed.",
                },
                "stats": stats,
                "items": items,
                "meta": meta,
            })

        if path == "/api/pgs":
            items, meta = query_pgs(conn, params, user_id=uid)
            return self.send_json({"items": items, "meta": meta})

        if path == "/api/compare":
            raw_ids = (params.get("ids", [""])[0] or "").split(",")
            ids = [int(x) for x in raw_ids if x.strip().isdigit()][:4]
            if not ids:
                return self.send_json({"items": [], "landmark": None, "highlights": {}})
            landmark_id = safe_int(params.get("landmark_id", [""])[0])
            lm = None
            if landmark_id:
                row = conn.execute("SELECT * FROM landmarks WHERE id = ?", (landmark_id,)).fetchone()
                lm = dict(row) if row else None
            fav_ids = get_favorite_ids(conn, uid)
            items = []
            for pid in ids:
                row = conn.execute("SELECT * FROM pgs WHERE id = ? AND approval_status = 'approved'", (pid,)).fetchone()
                if row:
                    items.append(
                        hydrate_pg(
                            conn,
                            row,
                            landmark_lat=lm["lat"] if lm else None,
                            landmark_lng=lm["lng"] if lm else None,
                            landmark_name=lm["name"] if lm else None,
                            favorite_ids=fav_ids,
                        )
                    )
            est_vals = [(p["id"], p["pricing"]["estimated_monthly_total"]) for p in items if p["pricing"]["estimated_monthly_total"] is not None]
            rent_vals = [(p["id"], p["pricing"]["min_rent"]) for p in items if p["pricing"]["min_rent"] is not None]
            dep_vals = [(p["id"], p["pricing"]["security_deposit"]) for p in items if p["pricing"]["security_deposit"] is not None]
            dist_vals = [(p["id"], p["distance_km"]) for p in items if p["distance_km"] is not None]
            return self.send_json({
                "items": items,
                "landmark": lm,
                "highlights": {
                    "lowest_estimated_total_id": min(est_vals, key=lambda x: x[1])[0] if est_vals else None,
                    "lowest_rent_id": min(rent_vals, key=lambda x: x[1])[0] if rent_vals else None,
                    "lowest_deposit_id": min(dep_vals, key=lambda x: x[1])[0] if dep_vals else None,
                    "nearest_id": min(dist_vals, key=lambda x: x[1])[0] if dist_vals else None,
                },
                "note": "Comparisons are strictly organic. Featured or paid placements never affect comparison rankings.",
            })

        m = re.fullmatch(r"/api/pgs/([a-zA-Z0-9\-_]+)", path)
        if m:
            ident = m.group(1)
            row = conn.execute(
                "SELECT * FROM pgs WHERE id = ?" if ident.isdigit() else "SELECT * FROM pgs WHERE slug = ?",
                (int(ident) if ident.isdigit() else ident,),
            ).fetchone()
            if not row:
                return self.send_json({"error": "PG listing not found."}, 404)
            # Only approved listings visible to guests; owners/admins can preview their own pending listing
            if row["approval_status"] != "approved":
                if not user or (user["role"] != "admin" and row["owner_id"] != user["id"]):
                    return self.send_json({"error": "Listing is awaiting approval."}, 404)
            fav_ids = get_favorite_ids(conn, uid)
            pg = hydrate_pg(conn, row, include_details=True, favorite_ids=fav_ids)
            return self.send_json({"item": pg})

        if path == "/api/auth/me":
            return self.send_json({"user": user_public(user) if user else None})

        if path == "/api/favorites":
            u = self.require_auth(conn)
            if not u:
                return
            rows = conn.execute(
                """
                SELECT p.* FROM favorites f
                JOIN pgs p ON p.id = f.pg_id
                WHERE f.user_id = ? AND p.approval_status = 'approved'
                ORDER BY f.created_at DESC
                """,
                (u["id"],),
            ).fetchall()
            fav_ids = {int(r["id"]) for r in rows}
            items = [hydrate_pg(conn, r, favorite_ids=fav_ids) for r in rows]
            return self.send_json({"items": items})

        if path == "/api/my-reviews":
            u = self.require_auth(conn)
            if not u:
                return
            rows = conn.execute(
                """
                SELECT rv.*, p.name AS pg_name, p.locality AS pg_locality, p.slug AS pg_slug
                FROM reviews rv
                JOIN pgs p ON p.id = rv.pg_id
                WHERE rv.user_id = ?
                ORDER BY rv.created_at DESC
                """,
                (u["id"],),
            ).fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        if path == "/api/owner/pgs":
            u = self.require_auth(conn, roles=("owner", "admin"))
            if not u:
                return
            if u["role"] == "admin":
                rows = conn.execute("SELECT * FROM pgs ORDER BY last_updated_at DESC").fetchall()
            else:
                rows = conn.execute("SELECT * FROM pgs WHERE owner_id = ? ORDER BY last_updated_at DESC", (u["id"],)).fetchall()
            return self.send_json({"items": [hydrate_pg(conn, r) for r in rows]})

        if path == "/api/owner/profile":
            u = self.require_auth(conn, roles=("owner", "admin"))
            if not u:
                return
            row = conn.execute("SELECT * FROM owner_profiles WHERE user_id = ?", (u["id"],)).fetchone()
            return self.send_json({"profile": dict(row) if row else None})

        if path == "/api/owner/submissions":
            u = self.require_auth(conn, roles=("owner", "admin"))
            if not u:
                return
            if u["role"] == "admin":
                subs = conn.execute(
                    """
                    SELECT os.*, p.name AS pg_name, p.locality AS pg_locality, p.verification_status AS pg_verification, p.approval_status AS pg_approval
                    FROM owner_submissions os
                    LEFT JOIN pgs p ON p.id = os.pg_id
                    ORDER BY os.id DESC LIMIT 50
                    """
                ).fetchall()
                upds = conn.execute(
                    """
                    SELECT ur.*, p.name AS pg_name, p.locality AS pg_locality
                    FROM update_requests ur
                    JOIN pgs p ON p.id = ur.pg_id
                    ORDER BY ur.id DESC LIMIT 50
                    """
                ).fetchall()
            else:
                subs = conn.execute(
                    """
                    SELECT os.*, p.name AS pg_name, p.locality AS pg_locality, p.verification_status AS pg_verification, p.approval_status AS pg_approval
                    FROM owner_submissions os
                    LEFT JOIN pgs p ON p.id = os.pg_id
                    WHERE os.owner_user_id = ?
                    ORDER BY os.id DESC LIMIT 50
                    """,
                    (u["id"],),
                ).fetchall()
                upds = conn.execute(
                    """
                    SELECT ur.*, p.name AS pg_name, p.locality AS pg_locality
                    FROM update_requests ur
                    JOIN pgs p ON p.id = ur.pg_id
                    WHERE ur.owner_user_id = ?
                    ORDER BY ur.id DESC LIMIT 50
                    """,
                    (u["id"],),
                ).fetchall()
            return self.send_json({
                "submissions": [dict(r) for r in subs],
                "update_requests": [dict(r) for r in upds],
            })

        # Research Team Workspace APIs (strictly research + admin roles)
        if path == "/api/research/overview":
            if not self.require_auth(conn, roles=("research", "admin")):
                return
            rows = conn.execute("SELECT workflow_status, priority_pilot, follow_up_date FROM research_tasks").fetchall()
            by_status: dict[str, int] = {s: 0 for s in RESEARCH_WORKFLOW_STATUSES}
            ait_total = 0
            follow_ups_due = 0
            today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            for r in rows:
                ws = r["workflow_status"]
                by_status[ws] = by_status.get(ws, 0) + 1
                if r["priority_pilot"] == "ait":
                    ait_total += 1
                if r["follow_up_date"] and str(r["follow_up_date"])[:10] <= today_iso and ws not in ("PUBLISHED", "REJECTED"):
                    follow_ups_due += 1
            return self.send_json({
                "total_tasks": len(rows),
                "ait_pilot_count": ait_total,
                "follow_ups_due": follow_ups_due,
                "contact_attempts_total": conn.execute("SELECT COUNT(*) FROM contact_history").fetchone()[0],
                "by_status": by_status,
                "workflow_statuses": list(RESEARCH_WORKFLOW_STATUSES),
                "source_types": list(SOURCE_TYPES),
                "ait_subareas": AIT_PRIORITY_SUBAREAS,
            })

        if path == "/api/research/tasks":
            if not self.require_auth(conn, roles=("research", "admin")):
                return
            pilot = (params.get("pilot", ["all"])[0] or "all").lower()
            wf = (params.get("status", [""])[0] or "").upper()
            q = (params.get("q", [""])[0] or "").strip().lower()
            sql = """
                SELECT rt.*, p.name, p.slug, p.locality, p.address, p.gender_category, p.lat, p.lng,
                       p.distance_from_ait_km, p.near_ait, p.verification_status, p.approval_status,
                       p.source_name, p.source_url, p.official_website, p.last_updated_at
                FROM research_tasks rt
                JOIN pgs p ON p.id = rt.pg_id
                WHERE 1=1
            """
            args: list[Any] = []
            if pilot == "ait":
                sql += " AND (rt.priority_pilot = 'ait' OR p.near_ait = 1)"
            if wf and wf in RESEARCH_WORKFLOW_STATUSES:
                sql += " AND rt.workflow_status = ?"
                args.append(wf)
            # F7: Researchers see only their own assigned tasks plus unassigned backlog; Admin keeps full oversight
            if user["role"] != "admin":
                sql += " AND (rt.assigned_to_user_id = ? OR rt.assigned_to_user_id IS NULL)"
                args.append(user["id"])
            sql += " ORDER BY CASE WHEN rt.priority_pilot='ait' THEN 0 ELSE 1 END, COALESCE(p.distance_from_ait_km, 999) ASC, rt.updated_at DESC"
            items = []
            for r in conn.execute(sql, args).fetchall():
                d = dict(r)
                if q:
                    blob = f"{d.get('name','')} {d.get('locality','')} {d.get('address','')} {d.get('research_notes','')}".lower()
                    if q not in blob:
                        continue
                # F2: return count/status/type metadata only — never raw contact values or notes
                ct_rows = conn.execute(
                    "SELECT contact_type, confirmation_status FROM property_contacts WHERE pg_id = ?",
                    (d["pg_id"],),
                ).fetchall()
                status_counts: dict[str, int] = {"unconfirmed": 0, "confirmed": 0, "rejected": 0}
                type_counts: dict[str, int] = {"phone": 0, "whatsapp": 0, "email": 0, "website": 0}
                for c in ct_rows:
                    st_c = c["confirmation_status"]
                    if st_c in status_counts:
                        status_counts[st_c] += 1
                    ty_c = c["contact_type"]
                    if ty_c in type_counts:
                        type_counts[ty_c] += 1
                last_ch = conn.execute(
                    "SELECT contacted_at, outcome, contacted_role, follow_up_date FROM contact_history WHERE pg_id = ? ORDER BY id DESC LIMIT 1",
                    (d["pg_id"],),
                ).fetchone()
                d["contact_count"] = len(ct_rows)
                d["contact_status_counts"] = status_counts
                d["contact_type_counts"] = type_counts
                d["last_contact"] = dict(last_ch) if last_ch else None
                d["contact_attempt_count"] = conn.execute("SELECT COUNT(*) FROM contact_history WHERE pg_id = ?", (d["pg_id"],)).fetchone()[0]
                d["missing_fields"] = json.loads(d.pop("missing_fields_json", "[]") or "[]")
                items.append(d)
            return self.send_json({"items": items})

        m_res_pg = re.fullmatch(r"/api/research/pgs/(\d+)", path)
        if m_res_pg:
            u = self.require_auth(conn, roles=("research", "admin"))
            if not u:
                return
            pg_id = int(m_res_pg.group(1))
            row = conn.execute("SELECT * FROM pgs WHERE id = ?", (pg_id,)).fetchone()
            if not row:
                return self.send_json({"error": "Listing not found."}, 404)
            # Enforce task-assignment scoping for research users (matching F7 unassigned-backlog policy).
            # Schema has UNIQUE(pg_id) on research_tasks; fetchall() defends safely if multiple rows ever exist.
            task_rows = conn.execute("SELECT * FROM research_tasks WHERE pg_id = ? ORDER BY id DESC", (pg_id,)).fetchall()
            if u["role"] != "admin":
                if not task_rows:
                    return self.send_json({"error": "You are not authorized to preview this listing (no research task assigned)."}, 403)
                assigned_ids = {r["assigned_to_user_id"] for r in task_rows}
                # Allow if explicitly assigned to this researcher, OR solely unassigned backlog (no other assignee).
                if u["id"] not in assigned_ids:
                    if any(aid is not None for aid in assigned_ids):
                        return self.send_json({"error": "This listing is assigned to another researcher."}, 403)
            task = task_rows[0] if task_rows else None
            if u["role"] != "admin" and len(task_rows) > 1:
                own_task = next((r for r in task_rows if r["assigned_to_user_id"] == u["id"]), None)
                if own_task is not None:
                    task = own_task
            pg = hydrate_pg(conn, row, include_details=True, include_internal_verification=True)
            # F3: Strip all inline & confirmed contact values server-side (never rely on JS masking)
            for _cf in (
                "contact_phone", "contact_whatsapp", "contact_email",
                "confirmed_phone", "confirmed_whatsapp", "confirmed_email",
            ):
                pg[_cf] = None
            pg["has_confirmed_phone"] = False
            pg["has_confirmed_whatsapp"] = False
            pg["contact_available"] = bool(pg.get("official_website"))
            contact_summary = [
                dict(c) for c in conn.execute(
                    "SELECT id, contact_type, confirmation_status, is_public_business, consent_to_publish FROM property_contacts WHERE pg_id = ? ORDER BY id DESC",
                    (pg_id,),
                ).fetchall()
            ]
            history_summary = [
                dict(h) for h in conn.execute(
                    "SELECT ch.id, ch.channel, ch.contacted_role, ch.outcome, ch.follow_up_date, ch.contacted_at, u.name AS actor_name FROM contact_history ch LEFT JOIN users u ON u.id = ch.actor_user_id WHERE ch.pg_id = ? ORDER BY ch.id DESC",
                    (pg_id,),
                ).fetchall()
            ]
            sources = [dict(s) for s in conn.execute("SELECT * FROM property_sources WHERE pg_id = ? ORDER BY id DESC", (pg_id,)).fetchall()]
            images = [dict(im) for im in conn.execute("SELECT * FROM property_images WHERE pg_id = ? ORDER BY id DESC", (pg_id,)).fetchall()]
            return self.send_json({
                "pg": pg,
                "task": dict(task) if task else None,
                "contact_count": len(contact_summary),
                "contact_summary": contact_summary,
                "contact_history_count": len(history_summary),
                "contact_history": history_summary,
                "sources": sources,
                "images": images,
            })

        if path == "/api/research/outreach-tracker":
            if not self.require_auth(conn, roles=("research", "admin")):
                return
            status_f = (params.get("status", [""])[0] or "").strip().lower()
            sql = """
                SELECT ot.*, p.name, p.slug, p.locality, p.postal_code, p.address,
                       p.distance_from_ait_km, p.geo_validated, p.geo_validation_note,
                       p.verification_status, p.approval_status, p.owner_confirmation_status,
                       p.official_website, p.source_name, p.source_url,
                       u.name AS updated_by_name
                FROM owner_outreach_tracker ot
                JOIN pgs p ON p.id = ot.pg_id
                LEFT JOIN users u ON u.id = ot.updated_by_user_id
                WHERE 1=1
            """
            args_ot: list[Any] = []
            if status_f and status_f in OUTREACH_STATUSES:
                sql += " AND ot.outreach_status = ?"
                args_ot.append(status_f)
            sql += " ORDER BY ot.is_reference DESC, ot.pg_id ASC"
            items_ot = []
            by_outreach: dict[str, int] = {s: 0 for s in OUTREACH_STATUSES}
            totals = {"owner_confirmed": 0, "official_website": 0, "directory_claim": 0, "missing": 0}
            tracked_count = 0
            ref_count = 0
            for r in conn.execute(sql, args_ot).fetchall():
                d = dict(r)
                raw_cl = json.loads(d.pop("checklist_json", "{}") or "{}")
                cl: dict[str, dict[str, Any]] = {}
                counts = {"owner_confirmed": 0, "official_website": 0, "directory_claim": 0, "missing": 0}
                for key, _label in OUTREACH_FIELD_DEFS:
                    ent = raw_cl.get(key) if isinstance(raw_cl.get(key), dict) else {}
                    st = ent.get("status") if ent.get("status") in OUTREACH_EVIDENCE_STATUSES else "missing"
                    raw_dt = ent.get("confirmed_at")
                    f_dt = str(raw_dt).strip() if isinstance(raw_dt, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_dt.strip()) else None
                    raw_src = ent.get("source")
                    if isinstance(raw_src, dict) and raw_src.get("type") in OUTREACH_SOURCE_TYPES and str(raw_src.get("reference") or "").strip():
                        f_src: dict[str, Any] | None = {
                            "type": raw_src["type"],
                            "reference": str(raw_src["reference"]).strip()[:300],
                            "recorded_at": raw_src.get("recorded_at") or None,
                        }
                    else:
                        f_src = None
                    cl[key] = {
                        "status": st,
                        "note": str(ent.get("note") or "")[:300],
                        "confirmed_at": f_dt,
                        "source": f_src,
                    }
                    counts[st] += 1
                total_fields = len(OUTREACH_FIELD_DEFS)
                d["is_reference"] = bool(d.get("is_reference"))
                d["geo_validated"] = bool(d.get("geo_validated"))
                d["responder_name"] = d.get("responder_name") or None
                d["responder_role"] = d.get("responder_role") if d.get("responder_role") in OUTREACH_RESPONDER_ROLES else None
                d["checklist"] = cl
                d["counts"] = counts
                d["owner_confirmed_count"] = counts["owner_confirmed"]
                d["total_fields"] = total_fields
                d["completion_pct"] = round(counts["owner_confirmed"] * 100 / total_fields) if total_fields else 0
                # Never expose raw phone/WhatsApp/email values in the tracker payload
                d["protected_contact_count"] = conn.execute(
                    "SELECT COUNT(*) FROM property_contacts WHERE pg_id = ?", (d["pg_id"],)
                ).fetchone()[0]
                d["has_protected_consent"] = False
                items_ot.append(d)
                if d["is_reference"]:
                    ref_count += 1
                else:
                    tracked_count += 1
                    by_outreach[d["outreach_status"]] = by_outreach.get(d["outreach_status"], 0) + 1
                    for k in totals:
                        totals[k] += counts[k]
            return self.send_json({
                "items": items_ot,
                "field_defs": [{"key": k, "label": lbl} for k, lbl in OUTREACH_FIELD_DEFS],
                "outreach_statuses": list(OUTREACH_STATUSES),
                "evidence_statuses": list(OUTREACH_EVIDENCE_STATUSES),
                "source_types": list(OUTREACH_SOURCE_TYPES),
                "responder_roles": list(OUTREACH_RESPONDER_ROLES),
                "summary": {
                    "tracked_count": tracked_count,
                    "reference_count": ref_count,
                    "by_outreach_status": by_outreach,
                    "field_totals": totals,
                    "possible_fields_total": tracked_count * len(OUTREACH_FIELD_DEFS),
                },
            })

        # Research Team: Read-only Listing Action Queue (research recommendations ≠ live PG statuses)
        if path == "/api/research/action-queue":
            u = self.require_auth(conn, roles=("research", "admin"))
            if not u:
                return
            rec_filter = (params.get("recommendation", [""])[0] or "").strip().lower()
            sql = """
                SELECT aq.id, aq.pg_id, aq.priority_rank, aq.recommendation,
                       aq.evidence_summary, aq.source_report, aq.unresolved_questions,
                       aq.internal_review_notes, aq.evidence_references,
                       aq.updated_by_user_id, aq.updated_at, aq.created_at,
                       p.name, p.locality, p.distance_from_ait_km, p.geo_validated,
                       p.approval_status AS actual_approval_status,
                       p.verification_status AS actual_verification_status,
                       p.owner_confirmation_status AS actual_owner_confirmation_status,
                       p.source_name,
                       rt.assigned_to_user_id,
                       u2.name AS updated_by_name
                FROM listing_action_queue aq
                JOIN pgs p ON p.id = aq.pg_id
                LEFT JOIN research_tasks rt ON rt.pg_id = aq.pg_id
                LEFT JOIN users u2 ON u2.id = aq.updated_by_user_id
                WHERE 1=1
            """
            args: list[Any] = []
            if u["role"] != "admin":
                sql += " AND rt.id IS NOT NULL AND (rt.assigned_to_user_id = ? OR rt.assigned_to_user_id IS NULL)"
                args.append(u["id"])
            if rec_filter and rec_filter in ACTION_QUEUE_RECOMMENDATIONS:
                sql += " AND aq.recommendation = ?"
                args.append(rec_filter)
            sql += " ORDER BY aq.priority_rank ASC, aq.pg_id ASC"
            items_aq = []
            for r in conn.execute(sql, args).fetchall():
                d = dict(r)
                d["recommendation_label"] = ACTION_QUEUE_RECOMMENDATION_LABELS.get(d["recommendation"], d["recommendation"])
                d["geo_validated"] = bool(d.get("geo_validated"))
                # Explicitly expose zero private contact data
                d["protected_contact_count"] = conn.execute(
                    "SELECT COUNT(*) FROM property_contacts WHERE pg_id = ?", (d["pg_id"],)
                ).fetchone()[0]
                items_aq.append(d)
            by_rec = {k: 0 for k in ACTION_QUEUE_RECOMMENDATIONS}
            for it in items_aq:
                by_rec[it["recommendation"]] = by_rec.get(it["recommendation"], 0) + 1
            return self.send_json({
                "items": items_aq,
                "recommendations": [
                    {"key": k, "label": ACTION_QUEUE_RECOMMENDATION_LABELS[k]}
                    for k in ACTION_QUEUE_RECOMMENDATIONS
                ],
                "summary": {"total": len(items_aq), "by_recommendation": by_rec},
                "governance_notice": "Recommendations are internal research flags only. This queue cannot approve, reject, remove, publish, verify, or modify any property record.",
            })

        if path == "/api/admin/overview":
            if not self.require_auth(conn, roles=("admin",)):
                return
            stats = {
                "total_users": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                "total_owners": conn.execute("SELECT COUNT(*) FROM users WHERE role = 'owner'").fetchone()[0],
                "total_pgs": conn.execute("SELECT COUNT(*) FROM pgs").fetchone()[0],
                "real_listings": conn.execute("SELECT COUNT(*) FROM pgs WHERE is_demo = 0").fetchone()[0],
                "pending_approvals": conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status = 'pending'").fetchone()[0],
                "source_listed": conn.execute("SELECT COUNT(*) FROM pgs WHERE verification_status = 'source_listed' AND approval_status = 'approved'").fetchone()[0],
                "owner_confirmed": conn.execute("SELECT COUNT(*) FROM pgs WHERE verification_status = 'owner_confirmed' AND approval_status = 'approved'").fetchone()[0],
                "physically_verified": conn.execute("SELECT COUNT(*) FROM pgs WHERE verification_status = 'physically_verified' AND approval_status = 'approved'").fetchone()[0],
                "verified_listings": conn.execute("SELECT COUNT(*) FROM pgs WHERE verification_status = 'physically_verified' AND approval_status = 'approved'").fetchone()[0],
                "needs_update": conn.execute("SELECT COUNT(*) FROM pgs WHERE verification_status = 'needs_update'").fetchone()[0],
                "rejected": conn.execute("SELECT COUNT(*) FROM pgs WHERE verification_status = 'rejected'").fetchone()[0],
                "deactivated": conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status IN ('deactivated', 'rejected', 'suspended')").fetchone()[0],
                "unconfirmed_contacts": conn.execute("SELECT COUNT(*) FROM property_contacts WHERE confirmation_status = 'unconfirmed'").fetchone()[0],
                "confirmed_contacts": conn.execute("SELECT COUNT(*) FROM property_contacts WHERE confirmation_status = 'confirmed'").fetchone()[0],
                "reported_open": conn.execute("SELECT COUNT(*) FROM reports WHERE status = 'open'").fetchone()[0],
                "pending_reviews": conn.execute("SELECT COUNT(*) FROM reviews WHERE status = 'pending'").fetchone()[0],
                "owner_submissions_count": conn.execute("SELECT COUNT(*) FROM owner_submissions").fetchone()[0],
                "pending_update_requests": conn.execute("SELECT COUNT(*) FROM update_requests WHERE status = 'pending'").fetchone()[0],
                "duplicate_candidates": conn.execute("SELECT COUNT(*) FROM research_tasks WHERE workflow_status = 'DUPLICATE_CANDIDATE'").fetchone()[0],
                "total_discovered": conn.execute("SELECT COUNT(*) FROM research_tasks").fetchone()[0],
                "published_pgs": conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status = 'approved'").fetchone()[0],
                "demo_listings": conn.execute("SELECT COUNT(*) FROM pgs WHERE is_demo = 1").fetchone()[0],
                "ingestion_runs_count": conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0],
            }
            return self.send_json({"stats": stats})

        if path == "/api/admin/update-requests":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute(
                """
                SELECT ur.*, p.name AS pg_name, p.locality AS pg_locality, p.verification_status AS pg_verification, u.name AS owner_name
                FROM update_requests ur
                JOIN pgs p ON p.id = ur.pg_id
                LEFT JOIN users u ON u.id = ur.owner_user_id
                ORDER BY CASE ur.status WHEN 'pending' THEN 0 ELSE 1 END, ur.id DESC
                """
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["changes"] = json.loads(d.pop("changes_json", "{}") or "{}")
                d["previous_snapshot"] = json.loads(d.pop("previous_snapshot_json", "{}") or "{}")
                out.append(d)
            return self.send_json({"items": out})

        if path == "/api/admin/duplicates":
            if not self.require_auth(conn, roles=("admin",)):
                return

            def _dup_contact_meta(pg_id: int, has_inline_phone: bool) -> dict[str, Any]:
                cts = conn.execute(
                    "SELECT contact_type, confirmation_status, consent_to_publish FROM property_contacts WHERE pg_id = ?",
                    (pg_id,),
                ).fetchall()
                return {
                    "has_contact_phone": has_inline_phone or any(c["contact_type"] == "phone" for c in cts),
                    "contact_count": len(cts),
                    "confirmed_count": sum(1 for c in cts if c["confirmation_status"] == "confirmed"),
                    "consented_count": sum(1 for c in cts if c["consent_to_publish"]),
                    "contact_types": sorted({c["contact_type"] for c in cts}),
                }

            active = [dict(r) for r in conn.execute("SELECT id, name, locality, lat, lng, contact_phone, approval_status, source_name FROM pgs WHERE approval_status != 'deactivated' ORDER BY id ASC").fetchall()]
            pairs = []
            for i in range(len(active)):
                if len(pairs) >= 40:
                    break
                for j in range(i + 1, len(active)):
                    a, b = active[i], active[j]
                    if a.get("lat") is not None and b.get("lat") is not None and abs(a["lat"] - b["lat"]) > 0.005:
                        continue
                    dup, reason = is_likely_duplicate(a["name"], a["lat"], a["lng"], a.get("contact_phone"), b)
                    if dup:
                        # F5: omit raw contact_phone from duplicate-pair JSON; expose non-sensitive indicators only
                        a_pub = {k: v for k, v in a.items() if k != "contact_phone"}
                        b_pub = {k: v for k, v in b.items() if k != "contact_phone"}
                        a_pub["contact_meta"] = _dup_contact_meta(a["id"], bool(a.get("contact_phone")))
                        b_pub["contact_meta"] = _dup_contact_meta(b["id"], bool(b.get("contact_phone")))
                        pairs.append({"a": a_pub, "b": b_pub, "reason": reason})
                        if len(pairs) >= 40:
                            break
            return self.send_json({"pairs": pairs})

        m_adm_dos = re.fullmatch(r"/api/admin/pgs/(\d+)/review-dossier", path)
        if m_adm_dos:
            if not self.require_auth(conn, roles=("admin",)):
                return
            pg_id = int(m_adm_dos.group(1))
            row = conn.execute("SELECT * FROM pgs WHERE id = ?", (pg_id,)).fetchone()
            if not row:
                return self.send_json({"error": "Listing not found."}, 404)
            pg = hydrate_pg(conn, row, include_details=True, include_internal_verification=True)
            contacts = [dict(c) for c in conn.execute("SELECT * FROM property_contacts WHERE pg_id = ? ORDER BY id DESC", (pg_id,)).fetchall()]
            sources = [dict(s) for s in conn.execute("SELECT * FROM property_sources WHERE pg_id = ? ORDER BY id DESC", (pg_id,)).fetchall()]
            images = [dict(im) for im in conn.execute("SELECT * FROM property_images WHERE pg_id = ? ORDER BY id DESC", (pg_id,)).fetchall()]
            fvs = [dict(f) for f in conn.execute("SELECT * FROM field_verifications WHERE pg_id = ? ORDER BY field_name ASC", (pg_id,)).fetchall()]
            history = [dict(h) for h in conn.execute("SELECT ch.*, u.name AS actor_name FROM contact_history ch LEFT JOIN users u ON u.id = ch.actor_user_id WHERE ch.pg_id = ? ORDER BY ch.id DESC", (pg_id,)).fetchall()]
            subs = [dict(s) for s in conn.execute("SELECT * FROM owner_submissions WHERE pg_id = ? ORDER BY id DESC", (pg_id,)).fetchall()]
            reviews = [dict(rv) for rv in conn.execute("SELECT ar.*, u.name AS reviewer_name FROM admin_reviews ar LEFT JOIN users u ON u.id = ar.reviewer_user_id WHERE ar.pg_id = ? ORDER BY ar.id DESC", (pg_id,)).fetchall()]
            task = conn.execute("SELECT * FROM research_tasks WHERE pg_id = ?", (pg_id,)).fetchone()
            # Potential duplicates (F5: strip raw contact_phone; expose non-sensitive indicators only)
            dups = []
            for ex in conn.execute("SELECT id, name, locality, lat, lng, contact_phone, approval_status FROM pgs WHERE id != ? AND approval_status != 'deactivated'", (pg_id,)).fetchall():
                exd = dict(ex)
                is_dup, reason = is_likely_duplicate(row["name"], row["lat"], row["lng"], row["contact_phone"], exd)
                if is_dup:
                    cts_d = conn.execute(
                        "SELECT contact_type, confirmation_status, consent_to_publish FROM property_contacts WHERE pg_id = ?",
                        (exd["id"],),
                    ).fetchall()
                    ex_pub = {k: v for k, v in exd.items() if k != "contact_phone"}
                    ex_pub["contact_meta"] = {
                        "has_contact_phone": bool(exd.get("contact_phone")) or any(c["contact_type"] == "phone" for c in cts_d),
                        "contact_count": len(cts_d),
                        "confirmed_count": sum(1 for c in cts_d if c["confirmation_status"] == "confirmed"),
                        "consented_count": sum(1 for c in cts_d if c["consent_to_publish"]),
                        "contact_types": sorted({c["contact_type"] for c in cts_d}),
                    }
                    dups.append({**ex_pub, "reason": reason})
            return self.send_json({
                "pg": pg,
                "task": dict(task) if task else None,
                "contacts": contacts,
                "sources": sources,
                "images": images,
                "field_verifications": fvs,
                "contact_history": history,
                "submissions": subs,
                "admin_reviews": reviews,
                "duplicates": dups,
            })

        if path == "/api/admin/contacts":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute(
                """
                SELECT pc.*, p.name AS pg_name, p.locality AS pg_locality, p.approval_status AS pg_approval
                FROM property_contacts pc
                JOIN pgs p ON p.id = pc.pg_id
                ORDER BY CASE pc.confirmation_status WHEN 'unconfirmed' THEN 0 WHEN 'confirmed' THEN 1 ELSE 2 END, pc.id DESC
                """
            ).fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        if path == "/api/admin/verification-records":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute(
                """
                SELECT vr.*, p.name AS pg_name, u.name AS verified_by_name
                FROM verification_records vr
                JOIN pgs p ON p.id = vr.pg_id
                LEFT JOIN users u ON u.id = vr.verified_by_user_id
                ORDER BY vr.id DESC LIMIT 60
                """
            ).fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        if path == "/api/admin/owner-submissions":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute(
                """
                SELECT os.*, p.name AS pg_name, u.name AS owner_name
                FROM owner_submissions os
                LEFT JOIN pgs p ON p.id = os.pg_id
                LEFT JOIN users u ON u.id = os.owner_user_id
                ORDER BY os.id DESC LIMIT 50
                """
            ).fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        if path == "/api/admin/ingestion-runs":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute("SELECT * FROM ingestion_runs ORDER BY id DESC LIMIT 30").fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        if path == "/api/admin/pgs":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute("SELECT * FROM pgs ORDER BY CASE approval_status WHEN 'pending' THEN 0 ELSE 1 END, last_updated_at DESC").fetchall()
            return self.send_json({"items": [hydrate_pg(conn, r, include_internal_verification=True) for r in rows]})

        if path == "/api/admin/users":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
            return self.send_json({"items": [user_public(r) for r in rows]})

        if path == "/api/admin/reviews":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute(
                """
                SELECT rv.*, p.name AS pg_name, p.locality AS pg_locality
                FROM reviews rv
                JOIN pgs p ON p.id = rv.pg_id
                ORDER BY CASE rv.status WHEN 'pending' THEN 0 WHEN 'flagged' THEN 1 ELSE 2 END, rv.created_at DESC
                """
            ).fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        if path == "/api/admin/reports":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute(
                """
                SELECT rp.*, u.name AS reporter_name
                FROM reports rp
                LEFT JOIN users u ON u.id = rp.reporter_user_id
                ORDER BY CASE rp.status WHEN 'open' THEN 0 ELSE 1 END, rp.created_at DESC
                """
            ).fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        if path == "/api/admin/amenities":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute("SELECT * FROM amenities ORDER BY category, label").fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        if path == "/api/admin/audit-logs":
            if not self.require_auth(conn, roles=("admin",)):
                return
            rows = conn.execute(
                """
                SELECT a.*, u.name AS actor_name
                FROM audit_logs a
                LEFT JOIN users u ON u.id = a.actor_user_id
                ORDER BY a.created_at DESC LIMIT 40
                """
            ).fetchall()
            return self.send_json({"items": [dict(r) for r in rows]})

        return self.send_json({"error": "Endpoint not found"}, 404)

    # ---------------- POST API ----------------

    def _handle_post_api(self, conn: sqlite3.Connection, path: str) -> None:
        data = self.read_json()

        # AI Assistant (available to guests & logged-in users)
        if path == "/api/assistant":
            msg = (data.get("message") or "").strip()
            if not msg:
                return self.send_json({"error": "Please enter a question."}, 400)
            ctx_pg_id = safe_int(data.get("context_pg_id"))
            comp_ids = data.get("compare_ids") if isinstance(data.get("compare_ids"), list) else []
            res = run_assistant(conn, msg, context_pg_id=ctx_pg_id, compare_ids=comp_ids)
            return self.send_json(res)

        # Auth: Register
        if path == "/api/auth/register":
            name = (data.get("name") or "").strip()
            email = (data.get("email") or "").strip().lower()
            password = data.get("password") or ""
            role = "owner" if data.get("account_type") == "owner" else "user"
            if len(name) < 2:
                return self.send_json({"error": "Please enter your full name."}, 400)
            if not EMAIL_RE.match(email):
                return self.send_json({"error": "Please enter a valid email address."}, 400)
            if len(password) < 8:
                return self.send_json({"error": "Password must be at least 8 characters."}, 400)
            if conn.execute("SELECT 1 FROM users WHERE LOWER(email) = ?", (email,)).fetchone():
                return self.send_json({"error": "An account with this email already exists. Please log in."}, 409)
            pw_hash, salt = hash_password(password)
            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, 0, 'Bengaluru', '{}', 'active', ?, ?)
                """,
                (name, email, pw_hash, salt, role, now, now),
            )
            uid = cur.lastrowid
            verify_token = create_auth_token(conn, uid, "email_verify", ttl_minutes=1440)
            session_tok = create_session(conn, uid)
            log_audit(conn, uid, "register_email", "user", uid, f"Registered as {role}")
            conn.commit()
            user_row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            resp = {
                "user": user_public(user_row),
                "message": "Account created! Please verify your email address.",
                "email_verification_note": "SMTP is not configured in demo mode. Use the verification token below to test email verification." if EXPOSE_DEMO_AUTH_TOKENS else "Verification email sent.",
            }
            if EXPOSE_DEMO_AUTH_TOKENS:
                resp["demo_verify_token"] = verify_token
            return self.send_json(resp, 201, {"Set-Cookie": self._session_cookie_header(session_tok)})

        # Auth: Login
        if path == "/api/auth/login":
            email = (data.get("email") or "").strip().lower()
            password = data.get("password") or ""
            if not EMAIL_RE.match(email) or not password:
                return self.send_json({"error": "Please enter both email and password."}, 400)
            row = conn.execute("SELECT * FROM users WHERE LOWER(email) = ?", (email,)).fetchone()
            if not row or not row["password_hash"] or not verify_password(password, row["password_hash"], row["password_salt"]):
                return self.send_json({"error": "Invalid email or password."}, 401)
            if row["status"] == "suspended":
                return self.send_json({"error": "This account has been suspended. Contact support."}, 403)
            session_tok = create_session(conn, row["id"])
            return self.send_json({"user": user_public(row)}, 200, {"Set-Cookie": self._session_cookie_header(session_tok)})

        # Auth: Verify Email
        if path == "/api/auth/verify-email":
            token = (data.get("token") or "").strip()
            if not token:
                return self.send_json({"error": "Verification token is required."}, 400)
            t_hash = hash_token(token)
            row = conn.execute(
                "SELECT * FROM auth_tokens WHERE token_hash = ? AND purpose = 'email_verify' AND used = 0 AND expires_at > ?",
                (t_hash, utc_now_iso()),
            ).fetchone()
            if not row:
                return self.send_json({"error": "Verification token is invalid or expired."}, 400)
            conn.execute("UPDATE auth_tokens SET used = 1 WHERE token_hash = ?", (t_hash,))
            conn.execute("UPDATE users SET email_verified = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), row["user_id"]))
            conn.commit()
            user_row = conn.execute("SELECT * FROM users WHERE id = ?", (row["user_id"],)).fetchone()
            return self.send_json({"message": "Email verified successfully!", "user": user_public(user_row)})

        # Auth: Forgot Password
        if path == "/api/auth/forgot-password":
            email = (data.get("email") or "").strip().lower()
            if not EMAIL_RE.match(email):
                return self.send_json({"error": "Please enter a valid email address."}, 400)
            row = conn.execute("SELECT * FROM users WHERE LOWER(email) = ?", (email,)).fetchone()
            resp: dict[str, Any] = {
                "message": "If an account exists for that email, a password reset link/token has been generated.",
            }
            if row:
                reset_tok = create_auth_token(conn, row["id"], "password_reset", ttl_minutes=30)
                if EXPOSE_DEMO_AUTH_TOKENS:
                    resp["demo_reset_token"] = reset_tok
                    resp["demo_note"] = "SMTP is not configured locally; token shown here for testing password reset."
            return self.send_json(resp)

        # Auth: Reset Password
        if path == "/api/auth/reset-password":
            token = (data.get("token") or "").strip()
            new_pw = data.get("new_password") or ""
            if len(new_pw) < 8:
                return self.send_json({"error": "New password must be at least 8 characters."}, 400)
            t_hash = hash_token(token)
            row = conn.execute(
                "SELECT * FROM auth_tokens WHERE token_hash = ? AND purpose = 'password_reset' AND used = 0 AND expires_at > ?",
                (t_hash, utc_now_iso()),
            ).fetchone()
            if not row:
                return self.send_json({"error": "Reset token is invalid or expired."}, 400)
            pw_hash, salt = hash_password(new_pw)
            conn.execute("UPDATE auth_tokens SET used = 1 WHERE token_hash = ?", (t_hash,))
            conn.execute("UPDATE users SET password_hash = ?, password_salt = ?, updated_at = ? WHERE id = ?", (pw_hash, salt, utc_now_iso(), row["user_id"]))
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["user_id"],))
            conn.commit()
            return self.send_json({"message": "Password reset successfully. Please log in with your new password."})

        # Auth: Send OTP (with cooldown rate limiting)
        if path == "/api/auth/otp/send":
            phone = normalize_phone(data.get("phone") or "")
            if not PHONE_RE.match(phone):
                return self.send_json({"error": "Enter a valid 10-digit mobile number (e.g. 9876543210)."}, 400)
            recent = conn.execute(
                "SELECT created_at FROM otp_requests WHERE phone = ? ORDER BY id DESC LIMIT 1",
                (phone,),
            ).fetchone()
            if recent:
                last_dt = datetime.fromisoformat(recent["created_at"])
                elapsed = (datetime.now(timezone.utc) - last_dt).total_seconds()
                if elapsed < 30:
                    wait = int(30 - elapsed) + 1
                    return self.send_json({"error": f"Please wait {wait}s before requesting another OTP."}, 429)

            otp = f"{secrets.randbelow(900000) + 100000}"
            salt = secrets.token_hex(8)
            otp_hash = hashlib.sha256(f"{salt}:{otp}".encode("utf-8")).hexdigest()
            expires = (datetime.now(timezone.utc) + timedelta(minutes=5)).replace(microsecond=0).isoformat()
            conn.execute(
                "INSERT INTO otp_requests (phone, otp_hash, salt, attempts, max_attempts, expires_at, verified, created_at) VALUES (?, ?, ?, 0, 3, ?, 0, ?)",
                (phone, otp_hash, salt, expires, utc_now_iso()),
            )
            conn.commit()
            resp = {
                "phone": phone,
                "expires_in_seconds": 300,
                "message": "OTP generated (valid for 5 minutes, max 3 attempts)." if EXPOSE_DEMO_OTP else "OTP sent to your mobile number.",
                "sms_gateway_configured": bool(SMS_API_KEY),
            }
            if EXPOSE_DEMO_OTP:
                resp["demo_otp"] = otp
                resp["demo_note"] = "Demo mode: SMS gateway key is not configured, so OTP is displayed locally for testing."
            return self.send_json(resp)

        # Auth: Verify OTP
        if path == "/api/auth/otp/verify":
            phone = normalize_phone(data.get("phone") or "")
            otp = re.sub(r"\D+", "", str(data.get("otp") or ""))
            name = (data.get("name") or "").strip()
            if not PHONE_RE.match(phone) or len(otp) != 6:
                return self.send_json({"error": "Enter a valid mobile number and 6-digit OTP."}, 400)
            req = conn.execute(
                "SELECT * FROM otp_requests WHERE phone = ? AND verified = 0 ORDER BY id DESC LIMIT 1",
                (phone,),
            ).fetchone()
            if not req:
                return self.send_json({"error": "No active OTP request found. Please request a new OTP."}, 400)
            if req["expires_at"] <= utc_now_iso():
                return self.send_json({"error": "OTP has expired. Please request a new one."}, 400)
            if req["attempts"] >= req["max_attempts"]:
                return self.send_json({"error": "Maximum retry attempts exceeded. Request a new OTP."}, 429)

            expected = hashlib.sha256(f"{req['salt']}:{otp}".encode("utf-8")).hexdigest()
            if not hmac.compare_digest(expected, req["otp_hash"]):
                new_attempts = req["attempts"] + 1
                conn.execute("UPDATE otp_requests SET attempts = ? WHERE id = ?", (new_attempts, req["id"]))
                conn.commit()
                left = max(0, req["max_attempts"] - new_attempts)
                return self.send_json({"error": f"Incorrect OTP. {left} attempt(s) remaining."}, 401)

            conn.execute("UPDATE otp_requests SET verified = 1 WHERE id = ?", (req["id"],))
            user_row = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
            now = utc_now_iso()
            if not user_row:
                cur = conn.execute(
                    """
                    INSERT INTO users (name, phone, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
                    VALUES (?, ?, 'user', 0, 1, 'Bengaluru', '{}', 'active', ?, ?)
                    """,
                    (name or f"User {phone[-4:]}", phone, now, now),
                )
                uid = cur.lastrowid
                user_row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
                log_audit(conn, uid, "register_phone_otp", "user", uid, "Created account via Phone OTP")
            else:
                if user_row["status"] == "suspended":
                    return self.send_json({"error": "This account has been suspended."}, 403)
                conn.execute("UPDATE users SET phone_verified = 1, updated_at = ? WHERE id = ?", (now, user_row["id"]))
                user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_row["id"],)).fetchone()
            session_tok = create_session(conn, user_row["id"])
            conn.commit()
            return self.send_json({"user": user_public(user_row)}, 200, {"Set-Cookie": self._session_cookie_header(session_tok)})

        # Auth: Google Sign-In (verifies ID token with Google when GOOGLE_CLIENT_ID is configured; safe account linking)
        if path == "/api/auth/google":
            if not GOOGLE_CLIENT_ID:
                return self.send_json(
                    {
                        "error": "Google Sign-In is not yet configured on this server. Add GOOGLE_CLIENT_ID to .env to enable live OAuth verification.",
                        "configured": False,
                    },
                    501,
                )
            id_token = (data.get("id_token") or "").strip()
            if not id_token:
                return self.send_json({"error": "Google ID token is required."}, 400)
            try:
                verify_url = f"https://oauth2.googleapis.com/tokeninfo?id_token={urllib.parse.quote(id_token)}"
                with urllib.request.urlopen(verify_url, timeout=8) as resp:
                    info = json.loads(resp.read().decode("utf-8"))
                if info.get("aud") != GOOGLE_CLIENT_ID or info.get("email_verified") != "true":
                    return self.send_json({"error": "Google token verification failed."}, 401)
                g_sub = info["sub"]
                g_email = info["email"].lower()
                g_name = info.get("name") or g_email.split("@")[0]
            except Exception:
                return self.send_json({"error": "Could not verify Google token."}, 401)

            row = conn.execute("SELECT * FROM users WHERE google_sub = ? OR LOWER(email) = ?", (g_sub, g_email)).fetchone()
            now = utc_now_iso()
            if row:
                # Account linking without duplicating email accounts
                conn.execute("UPDATE users SET google_sub = ?, email_verified = 1, updated_at = ? WHERE id = ?", (g_sub, now, row["id"]))
                uid = row["id"]
            else:
                cur = conn.execute(
                    "INSERT INTO users (name, email, google_sub, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at) VALUES (?, ?, ?, 'user', 1, 0, 'Bengaluru', '{}', 'active', ?, ?)",
                    (g_name, g_email, g_sub, now, now),
                )
                uid = cur.lastrowid
            session_tok = create_session(conn, uid)
            conn.commit()
            user_row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            return self.send_json({"user": user_public(user_row)}, 200, {"Set-Cookie": self._session_cookie_header(session_tok)})

        # Auth: Logout
        if path == "/api/auth/logout":
            cookie_hdr = self.headers.get("Cookie", "")
            if cookie_hdr:
                c = http.cookies.SimpleCookie()
                try:
                    c.load(cookie_hdr)
                    if SESSION_COOKIE_NAME in c and c[SESSION_COOKIE_NAME].value:
                        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(c[SESSION_COOKIE_NAME].value),))
                        conn.commit()
                except http.cookies.CookieError:
                    pass
            return self.send_json({"message": "Logged out safely."}, 200, {"Set-Cookie": self._session_cookie_header(None)})

        # Self-service switch to Owner role (never allows switching to admin)
        if path == "/api/auth/become-owner":
            u = self.require_auth(conn)
            if not u:
                return
            if u["role"] == "user":
                conn.execute("UPDATE users SET role = 'owner', updated_at = ? WHERE id = ?", (utc_now_iso(), u["id"]))
                log_audit(conn, u["id"], "upgrade_to_owner", "user", u["id"], "User enabled PG Owner Portal")
                conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (u["id"],)).fetchone()
            return self.send_json({"user": user_public(row), "message": "PG Owner Portal enabled for your account."})

        if path == "/api/profile/request-deletion":
            u = self.require_auth(conn)
            if not u:
                return
            conn.execute("UPDATE users SET status = 'deletion_requested', updated_at = ? WHERE id = ?", (utc_now_iso(), u["id"]))
            log_audit(conn, u["id"], "account_deletion_requested", "user", u["id"], "User requested account deletion")
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (u["id"],)).fetchone()
            return self.send_json({"user": user_public(row), "message": "Account deletion request logged. An admin will process it promptly."})

        # Favorites
        m_fav = re.fullmatch(r"/api/favorites/(\d+)", path)
        if m_fav:
            u = self.require_auth(conn)
            if not u:
                return
            pg_id = int(m_fav.group(1))
            if not conn.execute("SELECT 1 FROM pgs WHERE id = ?", (pg_id,)).fetchone():
                return self.send_json({"error": "Listing not found."}, 404)
            conn.execute("INSERT OR IGNORE INTO favorites (user_id, pg_id, created_at) VALUES (?, ?, ?)", (u["id"], pg_id, utc_now_iso()))
            conn.commit()
            return self.send_json({"saved": True, "pg_id": pg_id})

        # Submit Review
        m_rev = re.fullmatch(r"/api/pgs/(\d+)/reviews", path)
        if m_rev:
            u = self.require_auth(conn)
            if not u:
                return
            pg_id = int(m_rev.group(1))
            if not conn.execute("SELECT 1 FROM pgs WHERE id = ? AND approval_status = 'approved'", (pg_id,)).fetchone():
                return self.send_json({"error": "PG listing not found."}, 404)
            comment = (data.get("comment") or "").strip()
            if len(comment) < 10:
                return self.send_json({"error": "Please write at least 10 characters in your review."}, 400)
            fields = ["cleanliness", "food_quality", "safety", "staff_behaviour", "facilities", "value_for_money"]
            scores = {}
            for f in fields:
                v = safe_float(data.get(f), min_val=1, max_val=5)
                if v is None:
                    return self.send_json({"error": f"Rating for {f.replace('_', ' ')} must be between 1 and 5."}, 400)
                scores[f] = round(v, 1)
            overall = safe_float(data.get("overall_rating"), min_val=1, max_val=5) or round(sum(scores.values()) / len(scores), 1)
            dur = (data.get("stay_duration") or "").strip()[:60] or None
            cur = conn.execute(
                """
                INSERT INTO reviews (pg_id, user_id, reviewer_name, overall_rating, cleanliness, food_quality, safety, staff_behaviour, facilities, value_for_money, comment, stay_duration, status, is_demo, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?)
                """,
                (pg_id, u["id"], u["name"], overall, scores["cleanliness"], scores["food_quality"], scores["safety"], scores["staff_behaviour"], scores["facilities"], scores["value_for_money"], comment, dur, utc_now_iso()),
            )
            log_audit(conn, u["id"], "submit_review", "review", cur.lastrowid, f"Review submitted for PG #{pg_id} (pending moderation)")
            conn.commit()
            return self.send_json({"id": cur.lastrowid, "status": "pending", "message": "Thank you! Your review has been submitted for moderation before appearing publicly."}, 201)

        # Report PG or Review
        if path == "/api/reports":
            u = self.require_auth(conn)
            if not u:
                return
            t_type = data.get("target_type")
            t_id = safe_int(data.get("target_id"))
            reason = (data.get("reason") or "").strip()
            details = (data.get("details") or "").strip()[:600]
            if t_type not in ("pg", "review") or not t_id or len(reason) < 3:
                return self.send_json({"error": "Invalid report details."}, 400)
            cur = conn.execute(
                "INSERT INTO reports (target_type, target_id, reporter_user_id, reason, details, status, created_at) VALUES (?, ?, ?, ?, ?, 'open', ?)",
                (t_type, t_id, u["id"], reason, details, utc_now_iso()),
            )
            if t_type == "review":
                conn.execute("UPDATE reviews SET status = 'flagged' WHERE id = ? AND status = 'approved'", (t_id,))
            log_audit(conn, u["id"], "submit_report", t_type, t_id, reason)
            conn.commit()
            return self.send_json({"id": cur.lastrowid, "message": "Report submitted to our moderation team."}, 201)

        # Owner: Create PG Listing (8-step wizard -> always PENDING_REVIEW, never auto-published)
        if path == "/api/owner/pgs":
            u = self.require_auth(conn, roles=("owner", "admin"))
            if not u:
                return
            ref_code = generate_ref_code("NS")
            data["submission_ref"] = ref_code
            pg_id, err = _validate_and_save_pg_payload(conn, data, owner_id=u["id"])
            if err:
                return self.send_json({"error": err}, 400)
            now = utc_now_iso()
            owner_name = (data.get("owner_name") or u["name"]).strip()
            owner_phone = (data.get("owner_phone") or data.get("contact_phone") or "").strip() or None
            owner_email = (data.get("owner_email") or data.get("contact_email") or u.get("email") or "").strip() or None
            owner_rel = (data.get("owner_relationship") or data.get("relationship_to_property") or "Owner").strip()[:80]
            c_consent = 1 if data.get("contact_consent") in (1, True, "1", "true") else 0
            p_consent = 1 if data.get("publish_contact_consent") in (1, True, "1", "true") else 0
            photo_perm = 1 if data.get("photo_permission_confirmed") in (1, True, "1", "true") else 0

            # Persist owner profile safely
            conn.execute(
                """
                INSERT INTO owner_profiles (user_id, business_phone, relationship_to_property, contact_consent, publish_contact_consent, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    business_phone = COALESCE(excluded.business_phone, owner_profiles.business_phone),
                    relationship_to_property = excluded.relationship_to_property,
                    contact_consent = excluded.contact_consent,
                    publish_contact_consent = excluded.publish_contact_consent,
                    updated_at = excluded.updated_at
                """,
                (u["id"], owner_phone, owner_rel, c_consent, p_consent, now, now),
            )
            conn.execute(
                """
                INSERT INTO owner_submissions (
                    pg_id, owner_user_id, reference_code, owner_name, owner_phone, owner_email,
                    relationship_to_property, contact_consent, publish_contact_consent, photo_permission_confirmed,
                    submission_type, payload_json, approval_status, submitted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new_property', ?, 'pending', ?)
                """,
                (pg_id, u["id"], ref_code, owner_name, owner_phone, owner_email, owner_rel, c_consent, p_consent, photo_perm, json.dumps(data), now),
            )
            conn.execute(
                """
                INSERT INTO property_sources (pg_id, source_name, source_type, source_url, collected_by_user_id, collected_at, notes, created_at)
                VALUES (?, 'Direct Owner Submission', 'owner_submission', ?, ?, ?, ?, ?)
                """,
                (pg_id, (data.get("official_website") or "").strip() or None, u["id"], now, f"Submission ref: {ref_code}", now),
            )
            if owner_phone:
                add_property_contact(conn, pg_id, "phone", owner_phone, label=f"Owner business contact ({owner_rel})", source_name="Direct Owner Submission", confirmation_status="unconfirmed")
                conn.execute("UPDATE property_contacts SET is_public_business = ?, consent_to_publish = ? WHERE pg_id = ? AND contact_type = 'phone' AND value = ?", (p_consent, p_consent, pg_id, owner_phone))
            if data.get("contact_whatsapp"):
                wa = str(data["contact_whatsapp"]).strip()
                add_property_contact(conn, pg_id, "whatsapp", wa, label="Owner WhatsApp", source_name="Direct Owner Submission", confirmation_status="unconfirmed")
                conn.execute("UPDATE property_contacts SET is_public_business = ?, consent_to_publish = ? WHERE pg_id = ? AND contact_type = 'whatsapp' AND value = ?", (p_consent, p_consent, pg_id, wa))
            if owner_email:
                add_property_contact(conn, pg_id, "email", owner_email, label="Owner email", source_name="Direct Owner Submission", confirmation_status="unconfirmed")
                conn.execute("UPDATE property_contacts SET is_public_business = ?, consent_to_publish = ? WHERE pg_id = ? AND contact_type = 'email' AND value = ?", (p_consent, p_consent, pg_id, owner_email))
            if data.get("official_website"):
                add_property_contact(conn, pg_id, "website", str(data["official_website"]), label="Official website", source_name="Direct Owner Submission", confirmation_status="unconfirmed")
            for raw_img in (data.get("images") or []):
                if isinstance(raw_img, dict):
                    img_url = str(raw_img.get("url") or "").strip()
                    img_cat = raw_img.get("category") if raw_img.get("category") in ("general", "room", "bathroom", "exterior", "common_area", "dining") else "general"
                else:
                    img_url = str(raw_img).strip()
                    img_cat = "general"
                if img_url.startswith(("/uploads/", "https://", "http://")):
                    conn.execute(
                        """
                        INSERT INTO property_images (pg_id, image_url, category, rights_status, source_name, attribution, permission_confirmed, uploaded_by_user_id, is_active, created_at)
                        VALUES (?, ?, ?, ?, 'Direct Owner Submission', 'Uploaded by property owner/representative', ?, ?, 1, ?)
                        """,
                        (pg_id, img_url, img_cat, "owner_submitted" if photo_perm else "unverified", photo_perm, u["id"], now),
                    )
            log_verification_record(conn, pg_id, "pending_review", method="owner_submission", admin_notes=f"New owner submission {ref_code} awaiting admin review.", verified_by_user_id=u["id"])
            log_audit(conn, u["id"], "create_pg", "pg", pg_id, f"Submitted new listing ({ref_code}): {data.get('name')}")
            conn.commit()
            row = conn.execute("SELECT * FROM pgs WHERE id = ?", (pg_id,)).fetchone()
            return self.send_json({
                "item": hydrate_pg(conn, row),
                "reference_code": ref_code,
                "message": f"Listing submitted (Ref: {ref_code})! Status is PENDING_REVIEW until admin approval.",
            }, 201)

        # Owner: Submit Update Request (Module 7 — queues changes for admin review without overwriting live verified PG!)
        m_upd = re.fullmatch(r"/api/owner/pgs/(\d+)/update-request", path)
        if m_upd:
            u = self.require_auth(conn, roles=("owner", "admin"))
            if not u:
                return
            pg_id = int(m_upd.group(1))
            existing = conn.execute("SELECT * FROM pgs WHERE id = ?", (pg_id,)).fetchone()
            if not existing:
                return self.send_json({"error": "Listing not found."}, 404)
            if u["role"] != "admin" and existing["owner_id"] != u["id"]:
                return self.send_json({"error": "You can only request updates for your own listings."}, 403)
            prev_snap = hydrate_pg(conn, existing)
            # Filter allowed updatable fields
            allowed_keys = (
                "description", "food_included", "food_notes", "meal_timings", "kitchen_available",
                "food_charge_monthly", "wifi_charge_monthly", "electricity_charge_type", "electricity_charge_monthly",
                "maintenance_monthly", "laundry_monthly", "security_deposit", "one_time_charges",
                "meals_breakfast", "meals_lunch", "meals_dinner", "veg_available", "non_veg_available",
                "contact_phone", "contact_whatsapp", "official_website", "curfew_policy", "refund_policy",
                "rooms", "amenities", "images", "note",
            )
            changes = {k: data[k] for k in allowed_keys if k in data}
            if not changes:
                return self.send_json({"error": "No update fields provided."}, 400)
            ref_code = generate_ref_code("UPD")
            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO update_requests (pg_id, owner_user_id, reference_code, changes_json, previous_snapshot_json, status, submitted_at)
                VALUES (?, ?, ?, ?, ?, 'pending', ?)
                """,
                (pg_id, u["id"], ref_code, json.dumps(changes), json.dumps({k: prev_snap.get(k) for k in changes.keys() if k != "note"}), now),
            )
            log_audit(conn, u["id"], "submit_update_request", "pg", pg_id, f"Update request {ref_code} queued for admin review")
            conn.commit()
            return self.send_json({
                "id": cur.lastrowid,
                "reference_code": ref_code,
                "status": "pending",
                "message": f"Update request submitted (Ref: {ref_code}). Live verified details stay unchanged until admin approval.",
            }, 201)

        # Research Team: Discover & Register a PG candidate (never auto-publishes or auto-verifies!)
        if path == "/api/research/discover":
            u = self.require_auth(conn, roles=("research", "admin"))
            if not u:
                return
            name = (data.get("name") or "").strip()
            locality = (data.get("locality") or "").strip()
            address = (data.get("address") or "").strip() or None
            source_name = (data.get("source_name") or "").strip() or "Research Team Discovery"
            source_type = data.get("source_type") if data.get("source_type") in SOURCE_TYPES else "public_directory"
            source_url = (data.get("source_url") or "").strip() or None
            official_website = (data.get("official_website") or "").strip() or None
            if len(name) < 3 or not locality:
                return self.send_json({"error": "Property name and Bengaluru locality are required."}, 400)
            if source_url and not is_valid_url(source_url):
                return self.send_json({"error": "Source URL must start with http:// or https://."}, 400)
            if official_website and not is_valid_url(official_website):
                return self.send_json({"error": "Official website URL must start with http:// or https://."}, 400)

            lat = safe_float(data.get("lat"), min_val=-90, max_val=90)
            lng = safe_float(data.get("lng"), min_val=-180, max_val=180)
            if lat is None or lng is None:
                loc_row = conn.execute("SELECT lat, lng FROM localities WHERE city='Bengaluru' AND LOWER(name)=LOWER(?) LIMIT 1", (locality,)).fetchone()
                lat = loc_row["lat"] if loc_row else 12.9716
                lng = loc_row["lng"] if loc_row else 77.5946

            ok_geo, geo_note = validate_bengaluru_location(city="Bengaluru", address=address, locality=locality, state="Karnataka", lat=lat, lng=lng, require_coords=True)
            if not ok_geo:
                return self.send_json({"error": geo_note}, 400)

            # Duplicate check
            pub_phone = (data.get("contact_phone") or "").strip() or None
            dup_matches = []
            for ex in conn.execute("SELECT id, name, locality, lat, lng, contact_phone FROM pgs WHERE approval_status != 'deactivated'").fetchall():
                exd = dict(ex)
                is_dup, reason = is_likely_duplicate(name, lat, lng, pub_phone, exd)
                if is_dup:
                    dup_matches.append({"id": exd["id"], "name": exd["name"], "locality": exd["locality"], "reason": reason})
            if dup_matches and not data.get("allow_duplicate_flag"):
                return self.send_json({
                    "error": f"Potential duplicate detected with existing listing #{dup_matches[0]['id']} ({dup_matches[0]['name']}). Review before creating.",
                    "duplicates": dup_matches,
                }, 409)

            ait_dist = distance_from_ait_km(lat, lng)
            is_near_ait = 1 if (ait_dist is not None and ait_dist <= AIT_RADIUS_KM) else 0
            wf_status = "DUPLICATE_CANDIDATE" if dup_matches else (data.get("workflow_status") if data.get("workflow_status") in ("DISCOVERED", "DATA_COLLECTED", "NEEDS_MORE_INFO") else "DISCOVERED")
            gender = data.get("gender_category") if data.get("gender_category") in ("boys", "girls", "unisex", "not_disclosed") else "not_disclosed"
            food_inc_raw = data.get("food_included")
            food_inc = 1 if food_inc_raw in (1, True, "1", "true") else (0 if food_inc_raw in (0, False, "0", "false") else None)

            now = utc_now_iso()
            base_slug = slugify(f"{name}-{locality}")
            slug = base_slug
            n = 1
            while conn.execute("SELECT 1 FROM pgs WHERE slug = ?", (slug,)).fetchone():
                n += 1
                slug = f"{base_slug}-{n}"

            cur = conn.execute(
                """
                INSERT INTO pgs (
                    slug, name, city, state, locality, address, lat, lng, description,
                    gender_category, food_included, food_notes, official_website,
                    source_name, source_url, source_last_checked_at, license_attribution,
                    owner_confirmation_status, geo_validated, geo_validation_note,
                    distance_from_ait_km, near_ait, is_demo,
                    verification_status, verification_notes, approval_status,
                    images_json, last_updated_at, created_at
                ) VALUES (
                    ?, ?, 'Bengaluru', 'Karnataka', ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    'unconfirmed', 1, ?,
                    ?, ?, 0,
                    'source_listed', ?, 'pending',
                    '[]', ?, ?
                )
                """,
                (
                    slug, name, locality, address, lat, lng, (data.get("description") or "").strip() or None,
                    gender, food_inc, (data.get("food_notes") or "").strip() or None, official_website,
                    source_name, source_url, now, f"Collected by research team via {source_type.replace('_', ' ')}. Pending admin review.",
                    geo_note, ait_dist, is_near_ait,
                    (data.get("research_notes") or "Discovered by research team — awaiting owner confirmation & admin review.").strip(),
                    now, now,
                ),
            )
            pg_id = cur.lastrowid

            # Save advertised rooms ONLY if actually provided (never invent rent)
            for r in (data.get("rooms") or []):
                rent = safe_int(r.get("monthly_rent"), min_val=500, max_val=200000)
                sharing = safe_int(r.get("sharing_count"), min_val=1, max_val=6)
                if sharing:
                    conn.execute(
                        "INSERT INTO pg_rooms (pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, availability_status) VALUES (?, ?, ?, ?, ?, ?, 'Source advertised')",
                        (pg_id, (r.get("room_type") or f"{sharing}-Sharing").strip(), sharing, r.get("ac_type") or "not_disclosed", r.get("bathroom_type") or "not_disclosed", rent),
                    )
            valid_slugs = {row["slug"] for row in conn.execute("SELECT slug FROM amenities WHERE active = 1").fetchall()}
            for slug_a in (data.get("amenities") or []):
                if slug_a in valid_slugs:
                    conn.execute("INSERT OR IGNORE INTO pg_amenities (pg_id, amenity_slug) VALUES (?, ?)", (pg_id, slug_a))

            if pub_phone:
                add_property_contact(conn, pg_id, "phone", pub_phone, label="Public business contact (unconfirmed)", source_name=source_name, source_url=source_url, confirmation_status="unconfirmed")
            if official_website:
                add_property_contact(conn, pg_id, "website", official_website, label="Official website", source_name=source_name, source_url=official_website, confirmation_status="unconfirmed")

            conn.execute(
                """
                INSERT INTO property_sources (pg_id, source_name, source_type, source_url, advertised_rent_note, collected_by_user_id, collected_at, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pg_id, source_name, source_type, source_url, (data.get("advertised_rent_note") or "").strip() or None, u["id"], (data.get("date_collected") or now), (data.get("research_notes") or "").strip() or None, now),
            )
            conn.execute(
                """
                INSERT INTO research_tasks (pg_id, assigned_to_user_id, workflow_status, priority_pilot, source_type, research_notes, missing_fields_json, follow_up_date, date_collected, updated_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pg_id, u["id"], wf_status, "ait" if (is_near_ait or data.get("priority_pilot") == "ait") else "bengaluru", source_type, (data.get("research_notes") or "").strip() or None, json.dumps(data.get("missing_fields") or []), (data.get("follow_up_date") or "").strip() or None, (data.get("date_collected") or now), now, now),
            )
            record_field_sources(conn, pg_id, {
                "name": (source_name, source_url, "source"),
                "locality": (source_name, source_url, "source"),
                **({"address": (source_name, source_url, "source")} if address else {}),
                **({"official_website": (source_name, source_url, "source")} if official_website else {}),
            }, fetched_at=now)
            log_audit(conn, u["id"], "research_discover_pg", "pg", pg_id, f"Registered {name} ({wf_status}) via {source_type}")
            conn.commit()
            return self.send_json({
                "pg_id": pg_id,
                "workflow_status": wf_status,
                "message": f"Registered '{name}' as {wf_status} (queued in Research Workspace; requires admin approval to publish).",
            }, 201)

        # Research Team: Log contact attempt (never auto-marks owner as confirmed!)
        m_res_ct = re.fullmatch(r"/api/research/pgs/(\d+)/contacts", path)
        if m_res_ct:
            u = self.require_auth(conn, roles=("research", "admin"))
            if not u:
                return
            pg_id = int(m_res_ct.group(1))
            if not conn.execute("SELECT 1 FROM pgs WHERE id = ?", (pg_id,)).fetchone():
                return self.send_json({"error": "Listing not found."}, 404)
            # F7: Enforce read-only reference lock (e.g. #401) and task ownership for research users
            ref_row = conn.execute("SELECT is_reference FROM owner_outreach_tracker WHERE pg_id = ?", (pg_id,)).fetchone()
            if ref_row and ref_row["is_reference"]:
                return self.send_json({"error": "Reference record #401 is read-only and cannot receive contact attempts."}, 403)
            rt_row = conn.execute("SELECT assigned_to_user_id FROM research_tasks WHERE pg_id = ?", (pg_id,)).fetchone()
            if u["role"] != "admin" and rt_row and rt_row["assigned_to_user_id"] is not None and rt_row["assigned_to_user_id"] != u["id"]:
                return self.send_json({"error": "This research task is assigned to another researcher."}, 403)
            channel = data.get("channel") if data.get("channel") in ("phone", "whatsapp", "email", "in_person", "website") else "phone"
            role_c = data.get("contacted_role") if data.get("contacted_role") in ("owner", "manager", "warden", "representative", "unknown") else "unknown"
            outcome = data.get("outcome") if data.get("outcome") in ("reached", "no_answer", "invalid_number", "owner_responded", "callback_requested") else "no_answer"
            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO contact_history (pg_id, actor_user_id, channel, contact_target, contacted_role, outcome, response_summary, needs_confirmation, follow_up_date, contacted_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pg_id, u["id"], channel,
                    (data.get("contact_target") or "").strip()[:120] or None,
                    role_c, outcome,
                    (data.get("response_summary") or "").strip()[:600] or None,
                    (data.get("needs_confirmation") or "").strip()[:400] or None,
                    (data.get("follow_up_date") or "").strip()[:20] or None,
                    (data.get("contacted_at") or now),
                    now,
                ),
            )
            # Only advance task follow-up date; explicit status updates happen intentionally
            if data.get("follow_up_date"):
                conn.execute("UPDATE research_tasks SET follow_up_date = ?, updated_at = ? WHERE pg_id = ?", (str(data["follow_up_date"])[:20], now, pg_id))
            log_audit(conn, u["id"], "log_contact_attempt", "pg", pg_id, f"channel={channel}, outcome={outcome}, role={role_c}")
            conn.commit()
            return self.send_json({"id": cur.lastrowid, "message": "Contact attempt recorded."}, 201)

        # Admin: Mark individual field verification status
        m_fv = re.fullmatch(r"/api/admin/pgs/(\d+)/field-verifications", path)
        if m_fv:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            pg_id = int(m_fv.group(1))
            if not conn.execute("SELECT 1 FROM pgs WHERE id = ?", (pg_id,)).fetchone():
                return self.send_json({"error": "Listing not found."}, 404)
            field_name = (data.get("field_name") or "").strip()[:80]
            st = data.get("verification_status") or "verified"
            if not field_name or st not in ("verified", "unverified", "needs_update"):
                return self.send_json({"error": "Valid field_name and verification_status required."}, 400)
            now = utc_now_iso()
            conn.execute(
                """
                INSERT INTO field_verifications (pg_id, field_name, verified_value, verification_status, method, verified_by_user_id, verified_at, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(pg_id, field_name) DO UPDATE SET
                    verified_value = excluded.verified_value,
                    verification_status = excluded.verification_status,
                    method = excluded.method,
                    verified_by_user_id = excluded.verified_by_user_id,
                    verified_at = excluded.verified_at,
                    notes = excluded.notes
                """,
                (pg_id, field_name, (data.get("verified_value") or "").strip() or None, st, (data.get("method") or "admin_check").strip(), u["id"], now, (data.get("notes") or "").strip() or None),
            )
            log_audit(conn, u["id"], "verify_field", "pg", pg_id, f"{field_name}={st}")
            conn.commit()
            return self.send_json({"pg_id": pg_id, "field_name": field_name, "verification_status": st, "message": f"Field '{field_name}' marked {st}."})

        # Admin: Merge duplicate PG record into target PG record
        if path == "/api/admin/pgs/merge":
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            src_id = safe_int(data.get("source_pg_id"))
            tgt_id = safe_int(data.get("target_pg_id"))
            if not src_id or not tgt_id or src_id == tgt_id:
                return self.send_json({"error": "Provide distinct source_pg_id and target_pg_id."}, 400)
            src = conn.execute("SELECT * FROM pgs WHERE id = ?", (src_id,)).fetchone()
            tgt = conn.execute("SELECT * FROM pgs WHERE id = ?", (tgt_id,)).fetchone()
            if not src or not tgt:
                return self.send_json({"error": "Source or target listing not found."}, 404)
            # Migrate child records safely without overwriting existing target values
            conn.execute("UPDATE pg_rooms SET pg_id = ? WHERE pg_id = ?", (tgt_id, src_id))
            conn.execute("INSERT OR IGNORE INTO pg_amenities (pg_id, amenity_slug) SELECT ?, amenity_slug FROM pg_amenities WHERE pg_id = ?", (tgt_id, src_id))
            conn.execute("INSERT OR IGNORE INTO property_contacts (pg_id, contact_type, value, label, source_name, source_url, confirmation_status, confirmed_at, created_at) SELECT ?, contact_type, value, label, source_name, source_url, confirmation_status, confirmed_at, created_at FROM property_contacts WHERE pg_id = ?", (tgt_id, src_id))
            conn.execute("UPDATE property_images SET pg_id = ? WHERE pg_id = ?", (tgt_id, src_id))
            conn.execute("UPDATE reviews SET pg_id = ? WHERE pg_id = ?", (tgt_id, src_id))
            conn.execute("INSERT OR IGNORE INTO pg_field_sources (pg_id, field_name, source_name, source_url, confidence, fetched_at) SELECT ?, field_name, source_name, source_url, confidence, fetched_at FROM pg_field_sources WHERE pg_id = ?", (tgt_id, src_id))
            conn.execute(
                "UPDATE pgs SET approval_status = 'deactivated', verification_status = 'rejected', merged_into_pg_id = ?, verification_notes = ?, last_updated_at = ? WHERE id = ?",
                (tgt_id, f"Merged as duplicate into PG #{tgt_id} ({tgt['name']}).", utc_now_iso(), src_id),
            )
            log_verification_record(conn, src_id, "rejected", method="duplicate_merge", admin_notes=f"Merged into #{tgt_id}", verified_by_user_id=u["id"])
            log_audit(conn, u["id"], "merge_pg", "pg", tgt_id, f"Merged duplicate PG #{src_id} ({src['name']}) into #{tgt_id} ({tgt['name']})")
            conn.commit()
            row = conn.execute("SELECT * FROM pgs WHERE id = ?", (tgt_id,)).fetchone()
            return self.send_json({"message": f"Merged '{src['name']}' into '{tgt['name']}'.", "target": hydrate_pg(conn, row)})

        # Owner: Upload Image (base64 JSON upload) — accessible to owner, research & admin
        if path == "/api/owner/upload-image":
            u = self.require_auth(conn, roles=("owner", "research", "admin"))
            if not u:
                return
            data_url = data.get("data_url") or ""
            m_img = re.match(r"^data:(image/(?:jpeg|jpg|png|webp));base64,([A-Za-z0-9+/=\s]+)$", data_url)
            if not m_img:
                return self.send_json({"error": "Only JPG, PNG, or WebP images are accepted."}, 400)
            mime, b64 = m_img.group(1), m_img.group(2)
            try:
                raw_bytes = base64.b64decode(b64, validate=False)
            except Exception:
                return self.send_json({"error": "Invalid image encoding."}, 400)
            if len(raw_bytes) > 4 * 1024 * 1024:
                return self.send_json({"error": "Image size must be 4 MB or less."}, 400)
            ext = ALLOWED_UPLOAD_EXT[mime]
            filename = f"pg-{secrets.token_hex(12)}{ext}"
            UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
            (UPLOADS_DIR / filename).write_bytes(raw_bytes)
            return self.send_json({"url": f"/uploads/{filename}", "message": "Photo uploaded."}, 201)

        # Admin: Purge all illustrative demo records
        if path == "/api/admin/purge-demo":
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            res = purge_demo_data(conn)
            log_audit(conn, u["id"], "purge_demo_data", "system", 0, json.dumps(res))
            conn.commit()
            return self.send_json({"message": "Removed all illustrative demo records.", **res})

        # Admin: Create Amenity
        if path == "/api/admin/amenities":
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            label = (data.get("label") or "").strip()
            category = (data.get("category") or "Other").strip()
            icon = (data.get("icon") or "check").strip()
            slug = slugify(data.get("slug") or label).replace("-", "_")
            if len(label) < 2:
                return self.send_json({"error": "Amenity label required."}, 400)
            conn.execute(
                "INSERT OR IGNORE INTO amenities (slug, label, category, icon, active) VALUES (?, ?, ?, ?, 1)",
                (slug, label, category, icon),
            )
            log_audit(conn, u["id"], "add_amenity", "amenity", None, f"Added amenity {label}")
            conn.commit()
            row = conn.execute("SELECT * FROM amenities WHERE slug = ?", (slug,)).fetchone()
            return self.send_json({"item": dict(row)}, 201)

        return self.send_json({"error": "Endpoint not found"}, 404)

    # ---------------- PUT / PATCH / DELETE API ----------------

    def _handle_put_api(self, conn: sqlite3.Connection, path: str) -> None:
        data = self.read_json()

        if path == "/api/profile":
            u = self.require_auth(conn)
            if not u:
                return
            name = (data.get("name") or u["name"]).strip()
            city = (data.get("city") or u["city"] or "Bengaluru").strip()
            phone = normalize_phone(data.get("phone") or "") if data.get("phone") else u.get("phone")
            if len(name) < 2:
                return self.send_json({"error": "Name must be at least 2 characters."}, 400)
            prefs = data.get("preferences") if isinstance(data.get("preferences"), dict) else {}
            conn.execute(
                "UPDATE users SET name = ?, city = ?, phone = ?, preferences_json = ?, updated_at = ? WHERE id = ?",
                (name, city, phone, json.dumps(prefs), utc_now_iso(), u["id"]),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (u["id"],)).fetchone()
            return self.send_json({"user": user_public(row), "message": "Profile updated."})

        if path == "/api/owner/profile":
            u = self.require_auth(conn, roles=("owner", "admin"))
            if not u:
                return
            now = utc_now_iso()
            conn.execute(
                """
                INSERT INTO owner_profiles (user_id, business_phone, relationship_to_property, contact_consent, publish_contact_consent, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    business_phone = excluded.business_phone,
                    relationship_to_property = excluded.relationship_to_property,
                    contact_consent = excluded.contact_consent,
                    publish_contact_consent = excluded.publish_contact_consent,
                    updated_at = excluded.updated_at
                """,
                (
                    u["id"],
                    (data.get("business_phone") or "").strip() or None,
                    (data.get("relationship_to_property") or "").strip()[:80] or None,
                    1 if data.get("contact_consent") else 0,
                    1 if data.get("publish_contact_consent") else 0,
                    now, now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM owner_profiles WHERE user_id = ?", (u["id"],)).fetchone()
            return self.send_json({"profile": dict(row), "message": "Owner profile saved."})

        m_opg = re.fullmatch(r"/api/owner/pgs/(\d+)", path)
        if m_opg:
            u = self.require_auth(conn, roles=("owner", "admin"))
            if not u:
                return
            pg_id = int(m_opg.group(1))
            existing = conn.execute("SELECT * FROM pgs WHERE id = ?", (pg_id,)).fetchone()
            if not existing:
                return self.send_json({"error": "Listing not found."}, 404)
            if u["role"] != "admin" and existing["owner_id"] != u["id"]:
                return self.send_json({"error": "You can only edit your own listings."}, 403)
            _, err = _validate_and_save_pg_payload(conn, data, owner_id=existing["owner_id"] or u["id"], existing_pg_id=pg_id)
            if err:
                return self.send_json({"error": err}, 400)
            log_audit(conn, u["id"], "update_pg", "pg", pg_id, "Owner updated listing details")
            conn.commit()
            row = conn.execute("SELECT * FROM pgs WHERE id = ?", (pg_id,)).fetchone()
            return self.send_json({"item": hydrate_pg(conn, row), "message": "Listing updated and queued for re-verification."})

        return self.send_json({"error": "Endpoint not found"}, 404)

    def _handle_patch_api(self, conn: sqlite3.Connection, path: str) -> None:
        data = self.read_json()

        # Research Team: Update task workflow status (cannot publish directly!)
        m_rt = re.fullmatch(r"/api/research/tasks/(\d+)", path)
        if m_rt:
            u = self.require_auth(conn, roles=("research", "admin"))
            if not u:
                return
            task_id = int(m_rt.group(1))
            existing = conn.execute("SELECT * FROM research_tasks WHERE id = ?", (task_id,)).fetchone()
            if not existing:
                return self.send_json({"error": "Research task not found."}, 404)
            # F7: Enforce read-only reference lock (e.g. #401) and researcher task ownership
            ref_row = conn.execute("SELECT is_reference FROM owner_outreach_tracker WHERE pg_id = ?", (existing["pg_id"],)).fetchone()
            if ref_row and ref_row["is_reference"]:
                return self.send_json({"error": "Reference record #401 is read-only and cannot be modified."}, 403)
            if u["role"] != "admin" and existing["assigned_to_user_id"] is not None and existing["assigned_to_user_id"] != u["id"]:
                return self.send_json({"error": "This research task is assigned to another researcher."}, 403)
            req_assignee = safe_int(data.get("assigned_to_user_id"))
            if u["role"] != "admin" and req_assignee is not None and req_assignee != u["id"]:
                return self.send_json({"error": "Only administrators can reassign research tasks to another user."}, 403)
            new_wf = data.get("workflow_status", existing["workflow_status"])
            if new_wf not in RESEARCH_WORKFLOW_STATUSES:
                return self.send_json({"error": f"Invalid workflow_status. Must be one of {RESEARCH_WORKFLOW_STATUSES}."}, 400)
            if new_wf == "PUBLISHED" and u["role"] != "admin":
                return self.send_json({"error": "Research team members cannot publish listings directly. Move to ADMIN_REVIEW instead."}, 403)
            now = utc_now_iso()
            missing_json = json.dumps(data["missing_fields"]) if isinstance(data.get("missing_fields"), list) else existing["missing_fields_json"]
            conn.execute(
                """
                UPDATE research_tasks SET
                    workflow_status = ?, research_notes = ?, missing_fields_json = ?,
                    follow_up_date = ?, assigned_to_user_id = COALESCE(?, assigned_to_user_id), updated_at = ?
                WHERE id = ?
                """,
                (
                    new_wf,
                    data.get("research_notes", existing["research_notes"]),
                    missing_json,
                    data.get("follow_up_date", existing["follow_up_date"]),
                    req_assignee,
                    now,
                    task_id,
                ),
            )
            if new_wf == "ADMIN_REVIEW":
                conn.execute("UPDATE pgs SET verification_status = 'pending_review', last_updated_at = ? WHERE id = ? AND approval_status != 'approved'", (now, existing["pg_id"]))
            log_audit(conn, u["id"], "update_research_task", "research_task", task_id, f"PG #{existing['pg_id']} -> {new_wf}")
            conn.commit()
            updated = conn.execute("SELECT * FROM research_tasks WHERE id = ?", (task_id,)).fetchone()
            return self.send_json({"item": dict(updated), "message": f"Task moved to {new_wf}."})

        # Research Team: Update AIT Girls PG Owner Outreach Tracker (never alters pgs status or contacts)
        m_ot = re.fullmatch(r"/api/research/outreach-tracker/(\d+)", path)
        if m_ot:
            u = self.require_auth(conn, roles=("research", "admin"))
            if not u:
                return
            pg_id = int(m_ot.group(1))
            existing = conn.execute("SELECT * FROM owner_outreach_tracker WHERE pg_id = ?", (pg_id,)).fetchone()
            if not existing:
                return self.send_json({"error": "Outreach tracker record not found."}, 404)
            if existing["is_reference"]:
                return self.send_json({"error": "Reference record #401 cannot be modified from the Outreach Tracker."}, 403)
            new_status = data.get("outreach_status", existing["outreach_status"])
            if new_status not in OUTREACH_STATUSES:
                return self.send_json({"error": f"Invalid outreach_status. Must be one of {OUTREACH_STATUSES}."}, 400)

            def _validate_iso_date(val: Any, label: str) -> tuple[str | None, str | None]:
                if val in (None, ""):
                    return None, None
                s = str(val).strip()
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
                    return None, f"{label} must be a valid YYYY-MM-DD date or empty."
                try:
                    datetime.strptime(s, "%Y-%m-%d")
                except ValueError:
                    return None, f"{label} must be a valid calendar date (YYYY-MM-DD)."
                return s, None

            # Responder identity & role (role is reported by responder — NOT independently verified)
            raw_resp_name = data.get("responder_name", existing["responder_name"])
            if raw_resp_name in (None, ""):
                resp_name = None
            else:
                resp_name = str(raw_resp_name).strip()
                if len(resp_name) > 120:
                    return self.send_json({"error": "responder_name must be 120 characters or fewer."}, 400)
                if not resp_name:
                    resp_name = None

            raw_resp_role = data.get("responder_role", existing["responder_role"])
            if raw_resp_role in (None, ""):
                resp_role = None
            else:
                resp_role = str(raw_resp_role).strip().lower()
                if resp_role not in OUTREACH_RESPONDER_ROLES:
                    return self.send_json({"error": f"Invalid responder_role. Must be one of {OUTREACH_RESPONDER_ROLES} or empty."}, 400)

            # Record-level confirmation fields
            raw_conf_notes = data.get("confirmation_notes", existing["confirmation_notes"] or "")
            conf_notes = str(raw_conf_notes or "").strip()
            if len(conf_notes) > 2000:
                return self.send_json({"error": "confirmation_notes must be 2000 characters or fewer."}, 400)
            raw_src_ev = data.get("source_evidence", existing["source_evidence"])
            if raw_src_ev in (None, ""):
                src_ev = None
            else:
                src_ev = str(raw_src_ev).strip()
                if len(src_ev) > 500:
                    return self.send_json({"error": "source_evidence must be 500 characters or fewer."}, 400)
                if not src_ev:
                    src_ev = None
            conf_at, dt_err = _validate_iso_date(data.get("confirmed_at", existing["confirmed_at"]), "confirmed_at")
            if dt_err:
                return self.send_json({"error": dt_err}, 400)

            now = utc_now_iso()
            old_cl = json.loads(existing["checklist_json"] or "{}")
            in_cl = data.get("checklist") if isinstance(data.get("checklist"), dict) else {}
            new_cl: dict[str, dict[str, Any]] = {}
            field_diffs: dict[str, dict[str, Any]] = {}

            for key, label in OUTREACH_FIELD_DEFS:
                prev_raw = old_cl.get(key) if isinstance(old_cl.get(key), dict) else {}
                prev_st = prev_raw.get("status") if prev_raw.get("status") in OUTREACH_EVIDENCE_STATUSES else "missing"
                prev_note = str(prev_raw.get("note") or "").strip()[:300]
                prev_dt_raw = prev_raw.get("confirmed_at")
                prev_dt = str(prev_dt_raw).strip() if isinstance(prev_dt_raw, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", prev_dt_raw.strip()) else None
                prev_src_raw = prev_raw.get("source")
                if isinstance(prev_src_raw, dict) and prev_src_raw.get("type") in OUTREACH_SOURCE_TYPES and str(prev_src_raw.get("reference") or "").strip():
                    prev_src: dict[str, Any] | None = {
                        "type": prev_src_raw["type"],
                        "reference": str(prev_src_raw["reference"]).strip()[:300],
                        "recorded_at": prev_src_raw.get("recorded_at") or None,
                    }
                else:
                    prev_src = None

                inc = in_cl.get(key) if isinstance(in_cl.get(key), dict) else None
                if inc is not None:
                    st = inc.get("status", prev_st)
                    if st not in OUTREACH_EVIDENCE_STATUSES:
                        return self.send_json({"error": f"Invalid evidence status '{st}' for field '{key}'."}, 400)
                    raw_note = inc.get("note", prev_note)
                    note = str(raw_note or "").strip()
                    if len(note) > 300:
                        return self.send_json({"error": f"Note for '{label}' must be 300 characters or fewer."}, 400)
                    f_dt, f_dt_err = _validate_iso_date(inc.get("confirmed_at", prev_dt), f"{label} confirmed_at")
                    if f_dt_err:
                        return self.send_json({"error": f_dt_err}, 400)
                    if "source" in inc:
                        raw_src = inc.get("source")
                        if raw_src is None or raw_src == {}:
                            f_src = None
                        elif not isinstance(raw_src, dict):
                            return self.send_json({"error": f"Source for '{label}' must be an object or null."}, 400)
                        else:
                            s_type = str(raw_src.get("type") or "").strip()
                            s_ref = str(raw_src.get("reference") or "").strip()
                            if not s_type and not s_ref:
                                f_src = None
                            else:
                                if s_type not in OUTREACH_SOURCE_TYPES:
                                    return self.send_json({"error": f"Invalid source type '{s_type}' for '{label}'. Must be one of {OUTREACH_SOURCE_TYPES}."}, 400)
                                if not s_ref:
                                    return self.send_json({"error": f"Source reference is required when source type is set for '{label}'."}, 400)
                                if len(s_ref) > 300:
                                    return self.send_json({"error": f"Source reference for '{label}' must be 300 characters or fewer."}, 400)
                                rec_at = prev_src["recorded_at"] if (prev_src and prev_src["type"] == s_type and prev_src["reference"] == s_ref and prev_src.get("recorded_at")) else now
                                f_src = {"type": s_type, "reference": s_ref, "recorded_at": rec_at}
                    else:
                        f_src = prev_src
                else:
                    st, note, f_dt, f_src = prev_st, prev_note, prev_dt, prev_src

                # An owner_confirmed field requires its own confirmation date and structured source evidence
                if st == "owner_confirmed" and (not f_dt or not f_src or not f_src.get("type") or not f_src.get("reference")):
                    return self.send_json({
                        "error": f"'{label}' cannot be marked owner_confirmed without its own confirmation date (YYYY-MM-DD) and source evidence (type and reference)."
                    }, 400)

                prev_src_type = prev_src["type"] if prev_src else None
                new_src_type = f_src["type"] if f_src else None
                prev_src_ref = prev_src["reference"] if prev_src else None
                new_src_ref = f_src["reference"] if f_src else None
                prev_src_cmp = (prev_src_type, prev_src_ref) if prev_src else None
                new_src_cmp = (new_src_type, new_src_ref) if f_src else None
                retain_ack = bool(inc is not None and inc.get("retain_evidence_ack") is True)
                evidence_unchanged = (f_dt == prev_dt and new_src_cmp == prev_src_cmp)

                # Prevent silently leaving stale evidence on a revised owner_confirmed claim
                retained_ack_used = False
                if prev_st == "owner_confirmed" and st == "owner_confirmed" and note != prev_note and evidence_unchanged:
                    if not retain_ack:
                        return self.send_json({
                            "error": f"'{label}' is already owner_confirmed and its note changed without updating the confirmation date or source. Either provide new evidence or explicitly acknowledge retaining the existing evidence (retain_evidence_ack: true).",
                            "field": key,
                            "requires_evidence_ack": True,
                        }, 400)
                    retained_ack_used = True

                new_cl[key] = {"status": st, "note": note, "confirmed_at": f_dt, "source": f_src}

                # Compute compact non-PII field-level audit diff (never dump full checklist, note text, or source.reference)
                f_diff: dict[str, Any] = {}
                if st != prev_st:
                    f_diff["status"] = {"from": prev_st, "to": st}
                if note != prev_note:
                    f_diff["note_changed"] = True
                if f_dt != prev_dt:
                    f_diff["confirmed_at"] = {"from": prev_dt, "to": f_dt}
                if new_src_type != prev_src_type:
                    f_diff["source_type"] = {"from": prev_src_type, "to": new_src_type}
                if new_src_ref != prev_src_ref:
                    f_diff["source_reference_changed"] = True
                if retained_ack_used:
                    f_diff["evidence_retention_acknowledged"] = True
                if f_diff:
                    field_diffs[key] = f_diff

            audit_diff: dict[str, Any] = {"pg_id": pg_id}
            if new_status != existing["outreach_status"]:
                audit_diff["outreach_status"] = {"from": existing["outreach_status"], "to": new_status}
            if resp_name != (existing["responder_name"] or None):
                audit_diff["responder_name"] = {"from": existing["responder_name"] or None, "to": resp_name}
            if resp_role != (existing["responder_role"] or None):
                audit_diff["responder_role"] = {"from": existing["responder_role"] or None, "to": resp_role}
            if conf_notes != (existing["confirmation_notes"] or ""):
                audit_diff["confirmation_notes_changed"] = True
            if src_ev != (existing["source_evidence"] or None):
                audit_diff["source_evidence_changed"] = True
            if conf_at != (existing["confirmed_at"] or None):
                audit_diff["confirmed_at"] = {"from": existing["confirmed_at"] or None, "to": conf_at}
            if field_diffs:
                audit_diff["fields"] = field_diffs

            # Pure no-op: return 200 without updating timestamp or inserting an audit_logs row
            if len(audit_diff) == 1:
                out_d = dict(existing)
                out_d["checklist"] = new_cl
                out_d["is_reference"] = bool(out_d["is_reference"])
                return self.send_json({
                    "item": out_d,
                    "audit_diff": audit_diff,
                    "no_op": True,
                    "message": f"No changes detected for PG #{pg_id}; audit log skipped.",
                })

            # Atomic write: update tracker + write field-level diff audit log in same transaction
            conn.execute(
                """
                UPDATE owner_outreach_tracker SET
                    outreach_status = ?, checklist_json = ?, confirmation_notes = ?,
                    source_evidence = ?, confirmed_at = ?, responder_name = ?, responder_role = ?,
                    updated_by_user_id = ?, updated_at = ?
                WHERE pg_id = ? AND is_reference = 0
                """,
                (new_status, json.dumps(new_cl), conf_notes, src_ev, conf_at, resp_name, resp_role, u["id"], now, pg_id),
            )
            log_audit(
                conn,
                u["id"],
                "update_outreach_tracker",
                "owner_outreach_tracker",
                pg_id,
                json.dumps(audit_diff, ensure_ascii=False),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM owner_outreach_tracker WHERE pg_id = ?", (pg_id,)).fetchone()
            out_d = dict(updated)
            out_d["checklist"] = new_cl
            out_d["is_reference"] = bool(out_d["is_reference"])
            return self.send_json({"item": out_d, "audit_diff": audit_diff, "no_op": False, "message": f"Outreach tracker saved for PG #{pg_id}."})

        # Research Team: Update internal review notes & evidence references ONLY on Listing Action Queue
        # (NEVER modifies pgs, recommendation, priority, pricing, contacts, consent, or outreach tracker)
        m_aq = re.fullmatch(r"/api/research/action-queue/(\d+)", path)
        if m_aq:
            u = self.require_auth(conn, roles=("research", "admin"))
            if not u:
                return
            pg_id = int(m_aq.group(1))
            allowed_keys = {"internal_review_notes", "evidence_references"}
            disallowed = sorted(k for k in data.keys() if k not in allowed_keys)
            if disallowed:
                return self.send_json({
                    "error": f"Only internal_review_notes and evidence_references may be updated in the Listing Action Queue (disallowed: {', '.join(disallowed)})."
                }, 400)
            existing = conn.execute("SELECT * FROM listing_action_queue WHERE pg_id = ?", (pg_id,)).fetchone()
            if not existing:
                return self.send_json({"error": "Action queue item not found."}, 404)
            # Respect existing #401 reference lock and task-assignment scoping
            ref_row = conn.execute("SELECT is_reference FROM owner_outreach_tracker WHERE pg_id = ?", (pg_id,)).fetchone()
            if ref_row and ref_row["is_reference"]:
                return self.send_json({"error": "Reference record #401 is read-only."}, 403)
            rt_rows = conn.execute("SELECT assigned_to_user_id FROM research_tasks WHERE pg_id = ?", (pg_id,)).fetchall()
            if u["role"] != "admin":
                if not rt_rows:
                    return self.send_json({"error": "You are not authorized to update this queue item (no research task assigned)."}, 403)
                assigned_ids = {r["assigned_to_user_id"] for r in rt_rows}
                if u["id"] not in assigned_ids and any(aid is not None for aid in assigned_ids):
                    return self.send_json({"error": "This listing is assigned to another researcher."}, 403)
            new_notes = (str(data["internal_review_notes"]).strip()[:1500] or None) if "internal_review_notes" in data else existing["internal_review_notes"]
            new_refs = (str(data["evidence_references"]).strip()[:1000] or None) if "evidence_references" in data else existing["evidence_references"]
            notes_changed = new_notes != existing["internal_review_notes"]
            refs_changed = new_refs != existing["evidence_references"]
            if not notes_changed and not refs_changed:
                out_d = dict(existing)
                out_d["recommendation_label"] = ACTION_QUEUE_RECOMMENDATION_LABELS.get(out_d["recommendation"], out_d["recommendation"])
                return self.send_json({"item": out_d, "no_op": True, "message": "No changes detected; nothing saved."})
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE listing_action_queue SET
                    internal_review_notes = ?, evidence_references = ?,
                    updated_by_user_id = ?, updated_at = ?
                WHERE pg_id = ?
                """,
                (new_notes, new_refs, u["id"], now, pg_id),
            )
            # Audit non-PII boolean change flags ONLY — never dump note or reference text
            log_audit(
                conn,
                u["id"],
                "update_action_queue_note",
                "listing_action_queue",
                pg_id,
                json.dumps({"pg_id": pg_id, "notes_changed": notes_changed, "evidence_refs_changed": refs_changed}),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM listing_action_queue WHERE pg_id = ?", (pg_id,)).fetchone()
            out_d = dict(updated)
            out_d["recommendation_label"] = ACTION_QUEUE_RECOMMENDATION_LABELS.get(out_d["recommendation"], out_d["recommendation"])
            return self.send_json({"item": out_d, "no_op": False, "message": f"Internal review note saved for PG #{pg_id}."})

        # Admin: Review Owner Update Request (Module 7)
        m_ur = re.fullmatch(r"/api/admin/update-requests/(\d+)", path)
        if m_ur:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            ur_id = int(m_ur.group(1))
            ur = conn.execute("SELECT * FROM update_requests WHERE id = ?", (ur_id,)).fetchone()
            if not ur:
                return self.send_json({"error": "Update request not found."}, 404)
            decision = data.get("status")
            if decision not in ("approved", "rejected", "changes_requested"):
                return self.send_json({"error": "Status must be approved, rejected, or changes_requested."}, 400)
            notes = (data.get("admin_notes") or "").strip()[:500] or None
            now = utc_now_iso()
            if decision == "approved":
                changes = json.loads(ur["changes_json"] or "{}")
                pg_id = ur["pg_id"]
                scalar_cols = (
                    "description", "food_included", "food_notes", "meal_timings", "kitchen_available",
                    "food_charge_monthly", "wifi_charge_monthly", "electricity_charge_type", "electricity_charge_monthly",
                    "maintenance_monthly", "laundry_monthly", "security_deposit", "one_time_charges",
                    "meals_breakfast", "meals_lunch", "meals_dinner", "veg_available", "non_veg_available",
                    "official_website", "curfew_policy", "refund_policy",
                )
                sets, vals = [], []
                for col in scalar_cols:
                    if col in changes:
                        sets.append(f"{col} = ?")
                        vals.append(changes[col])
                if sets:
                    sets.append("last_updated_at = ?")
                    vals.append(now)
                    vals.append(pg_id)
                    conn.execute(f"UPDATE pgs SET {', '.join(sets)} WHERE id = ?", vals)
                if isinstance(changes.get("rooms"), list) and changes["rooms"]:
                    conn.execute("DELETE FROM pg_rooms WHERE pg_id = ?", (pg_id,))
                    for r in changes["rooms"]:
                        rent = safe_int(r.get("monthly_rent"), min_val=500, max_val=200000)
                        sharing = safe_int(r.get("sharing_count"), min_val=1, max_val=6)
                        if rent and sharing:
                            conn.execute(
                                "INSERT INTO pg_rooms (pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, security_deposit, furnishing, available_beds, availability_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (pg_id, (r.get("room_type") or f"{sharing}-Sharing").strip(), sharing, r.get("ac_type") or "not_disclosed", r.get("bathroom_type") or "not_disclosed", rent, safe_int(r.get("security_deposit"), min_val=0), (r.get("furnishing") or "").strip() or None, safe_int(r.get("available_beds"), min_val=0), (r.get("availability_status") or "Owner-reported").strip()[:60]),
                            )
                if isinstance(changes.get("amenities"), list):
                    valid_slugs = {row["slug"] for row in conn.execute("SELECT slug FROM amenities WHERE active = 1").fetchall()}
                    conn.execute("DELETE FROM pg_amenities WHERE pg_id = ?", (pg_id,))
                    for s in changes["amenities"]:
                        if s in valid_slugs:
                            conn.execute("INSERT OR IGNORE INTO pg_amenities (pg_id, amenity_slug) VALUES (?, ?)", (pg_id, s))
                conn.execute("UPDATE pgs SET owner_confirmation_status = 'owner_confirmed', owner_confirmed_at = ?, last_updated_at = ? WHERE id = ?", (now, now, pg_id))
            conn.execute(
                "UPDATE update_requests SET status = ?, admin_notes = ?, reviewed_at = ?, reviewed_by_user_id = ? WHERE id = ?",
                (decision, notes, now, u["id"], ur_id),
            )
            conn.execute(
                "INSERT INTO admin_reviews (pg_id, update_request_id, reviewer_user_id, decision, notes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (ur["pg_id"], ur_id, u["id"], decision, notes, now),
            )
            log_audit(conn, u["id"], "review_update_request", "update_request", ur_id, f"PG #{ur['pg_id']} {ur['reference_code']} -> {decision}. Prev={ur['previous_snapshot_json'][:240]}")
            conn.commit()
            return self.send_json({"id": ur_id, "status": decision, "message": f"Update request {decision}."})

        m_pg = re.fullmatch(r"/api/admin/pgs/(\d+)", path)
        if m_pg:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            pg_id = int(m_pg.group(1))
            existing = conn.execute("SELECT * FROM pgs WHERE id = ?", (pg_id,)).fetchone()
            if not existing:
                return self.send_json({"error": "Listing not found."}, 404)
            approval = data.get("approval_status", existing["approval_status"])
            verification = data.get("verification_status", existing["verification_status"])
            owner_conf = data.get("owner_confirmation_status", existing["owner_confirmation_status"])
            if approval not in APPROVAL_STATUSES:
                return self.send_json({"error": f"Invalid approval_status. Must be one of {APPROVAL_STATUSES}."}, 400)
            if verification not in VERIFICATION_META:
                return self.send_json({"error": f"Invalid verification_status. Must be one of {VERIFICATION_STATUSES}."}, 400)
            if owner_conf not in OWNER_CONFIRMATION_STATUSES:
                return self.send_json({"error": "Invalid owner_confirmation_status."}, 400)
            notes = data.get("verification_notes", existing["verification_notes"])
            is_featured = 1 if data.get("is_featured", existing["is_featured"]) else 0
            featured_label = (data.get("featured_label") or ("Sponsored / Featured" if is_featured else "")).strip() or None
            if verification == "owner_confirmed" and owner_conf == "unconfirmed":
                owner_conf = "owner_confirmed"
            verified_at = utc_now_iso() if (verification == "physically_verified" and existing["verification_status"] != "physically_verified") else existing["verified_at"]
            owner_conf_at = utc_now_iso() if (owner_conf == "owner_confirmed" and existing["owner_confirmation_status"] != "owner_confirmed") else existing["owner_confirmed_at"]
            conn.execute(
                """
                UPDATE pgs SET approval_status = ?, verification_status = ?, owner_confirmation_status = ?,
                               owner_confirmed_at = ?, verification_notes = ?, is_featured = ?, featured_label = ?,
                               verified_at = ?, last_updated_at = ?
                WHERE id = ?
                """,
                (approval, verification, owner_conf, owner_conf_at, notes, is_featured, featured_label, verified_at, utc_now_iso(), pg_id),
            )
            if verification != existing["verification_status"] or approval != existing["approval_status"]:
                log_verification_record(
                    conn,
                    pg_id,
                    verification,
                    method=data.get("verification_method") or "admin_review",
                    evidence=data.get("verification_evidence"),
                    admin_notes=notes,
                    verified_by_user_id=u["id"],
                )
            now = utc_now_iso()
            # Keep owner_submissions, research_tasks & admin_reviews synchronized
            decision_lbl = "changes_requested" if data.get("request_info") else (approval if approval in ("approved", "rejected") else verification)
            conn.execute(
                "INSERT INTO admin_reviews (pg_id, reviewer_user_id, decision, notes, created_at) VALUES (?, ?, ?, ?, ?)",
                (pg_id, u["id"], decision_lbl, notes, now),
            )
            if approval in ("approved", "rejected") or data.get("request_info"):
                sub_status = "changes_requested" if data.get("request_info") else approval
                conn.execute(
                    "UPDATE owner_submissions SET approval_status = ?, admin_notes = ?, reviewed_at = ? WHERE pg_id = ? AND approval_status = 'pending'",
                    (sub_status, notes, now, pg_id),
                )
                wf_sync = "NEEDS_MORE_INFO" if data.get("request_info") else ("PUBLISHED" if approval == "approved" else "REJECTED")
                conn.execute("UPDATE research_tasks SET workflow_status = ?, updated_at = ? WHERE pg_id = ?", (wf_sync, now, pg_id))
            log_audit(conn, u["id"], "admin_update_pg", "pg", pg_id, f"approval={approval}, verification={verification}, owner_conf={owner_conf}, featured={is_featured}")
            conn.commit()
            row = conn.execute("SELECT * FROM pgs WHERE id = ?", (pg_id,)).fetchone()
            return self.send_json({"item": hydrate_pg(conn, row, include_internal_verification=True), "message": "Listing updated."})

        m_ct = re.fullmatch(r"/api/admin/contacts/(\d+)", path)
        if m_ct:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            ct_id = int(m_ct.group(1))
            status = data.get("confirmation_status")
            if status not in ("unconfirmed", "confirmed", "rejected"):
                return self.send_json({"error": "Invalid confirmation_status."}, 400)
            row = conn.execute("SELECT * FROM property_contacts WHERE id = ?", (ct_id,)).fetchone()
            if not row:
                return self.send_json({"error": "Contact record not found."}, 404)
            now = utc_now_iso()
            conn.execute(
                "UPDATE property_contacts SET confirmation_status = ?, confirmed_at = ? WHERE id = ?",
                (status, now if status == "confirmed" else None, ct_id),
            )
            log_audit(conn, u["id"], "confirm_contact", "contact", ct_id, f"PG #{row['pg_id']} contact_id={ct_id} type={row['contact_type']} status={row['confirmation_status']}->{status}")
            conn.commit()
            updated = conn.execute("SELECT * FROM property_contacts WHERE id = ?", (ct_id,)).fetchone()
            return self.send_json({"item": dict(updated)})

        m_img = re.fullmatch(r"/api/admin/images/(\d+)", path)
        if m_img:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            img_id = int(m_img.group(1))
            rights = data.get("rights_status")
            if rights and rights not in ("owner_submitted", "licensed", "illustrative", "unverified"):
                return self.send_json({"error": "Invalid rights_status."}, 400)
            existing = conn.execute("SELECT * FROM property_images WHERE id = ?", (img_id,)).fetchone()
            if not existing:
                return self.send_json({"error": "Image record not found."}, 404)
            conn.execute(
                "UPDATE property_images SET rights_status = ?, is_active = ? WHERE id = ?",
                (rights or existing["rights_status"], 1 if data.get("is_active", existing["is_active"]) else 0, img_id),
            )
            conn.commit()
            return self.send_json({"id": img_id, "updated": True})

        m_usr = re.fullmatch(r"/api/admin/users/(\d+)", path)
        if m_usr:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            target_id = int(m_usr.group(1))
            existing = conn.execute("SELECT * FROM users WHERE id = ?", (target_id,)).fetchone()
            if not existing:
                return self.send_json({"error": "User not found."}, 404)
            new_status = data.get("status", existing["status"])
            new_role = data.get("role", existing["role"])
            if target_id == u["id"] and new_status == "suspended":
                return self.send_json({"error": "You cannot suspend your own admin account."}, 400)
            if new_status not in ("active", "suspended", "deletion_requested") or new_role not in USER_ROLES:
                return self.send_json({"error": "Invalid role or status."}, 400)
            conn.execute("UPDATE users SET status = ?, role = ?, updated_at = ? WHERE id = ?", (new_status, new_role, utc_now_iso(), target_id))
            log_audit(conn, u["id"], "admin_update_user", "user", target_id, f"role={new_role}, status={new_status}")
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (target_id,)).fetchone()
            return self.send_json({"item": user_public(row)})

        m_rev = re.fullmatch(r"/api/admin/reviews/(\d+)", path)
        if m_rev:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            rv_id = int(m_rev.group(1))
            status = data.get("status")
            if status not in ("approved", "pending", "rejected", "flagged"):
                return self.send_json({"error": "Invalid review status."}, 400)
            conn.execute("UPDATE reviews SET status = ? WHERE id = ?", (status, rv_id))
            log_audit(conn, u["id"], "moderate_review", "review", rv_id, f"status={status}")
            conn.commit()
            return self.send_json({"id": rv_id, "status": status})

        m_rep = re.fullmatch(r"/api/admin/reports/(\d+)", path)
        if m_rep:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            rp_id = int(m_rep.group(1))
            status = data.get("status")
            note = (data.get("admin_note") or "").strip()[:500]
            if status not in ("open", "resolved", "dismissed"):
                return self.send_json({"error": "Invalid report status."}, 400)
            conn.execute("UPDATE reports SET status = ?, admin_note = ? WHERE id = ?", (status, note, rp_id))
            log_audit(conn, u["id"], "resolve_report", "report", rp_id, f"status={status}")
            conn.commit()
            return self.send_json({"id": rp_id, "status": status})

        m_am = re.fullmatch(r"/api/admin/amenities/(\d+)", path)
        if m_am:
            u = self.require_auth(conn, roles=("admin",))
            if not u:
                return
            am_id = int(m_am.group(1))
            active = 1 if data.get("active", True) else 0
            conn.execute("UPDATE amenities SET active = ? WHERE id = ?", (active, am_id))
            conn.commit()
            return self.send_json({"id": am_id, "active": bool(active)})

        return self.send_json({"error": "Endpoint not found"}, 404)

    def _handle_delete_api(self, conn: sqlite3.Connection, path: str) -> None:
        m_fav = re.fullmatch(r"/api/favorites/(\d+)", path)
        if m_fav:
            u = self.require_auth(conn)
            if not u:
                return
            pg_id = int(m_fav.group(1))
            conn.execute("DELETE FROM favorites WHERE user_id = ? AND pg_id = ?", (u["id"], pg_id))
            conn.commit()
            return self.send_json({"saved": False, "pg_id": pg_id})
        return self.send_json({"error": "Endpoint not found"}, 404)


def main() -> None:
    conn = get_connection()
    init_schema(conn)
    migrate_schema(conn)
    seed_database(conn)
    conn.close()

    server = ThreadingHTTPServer((HOST, PORT), NammaStayHandler)
    print(f"Namma Stay running at http://{HOST}:{PORT}")
    print(f"Demo mode: {DEMO_MODE} | OTP preview: {EXPOSE_DEMO_OTP} | LLM API configured: {bool(GEMINI_API_KEY or OPENAI_API_KEY)}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Namma Stay server...")
        server.server_close()


if __name__ == "__main__":
    main()
