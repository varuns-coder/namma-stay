"""
Namma Stay — SQLite Database Layer, Provenance Tracking, Pricing Engine & Migrations.
Zero external dependencies (Python 3.10+ standard library only).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from .geo import (
        AIT_CAMPUS_ADDRESS,
        AIT_CAMPUS_FULL_NAME,
        AIT_CAMPUS_LAT,
        AIT_CAMPUS_LNG,
        AIT_CAMPUS_NAME,
        AIT_CAMPUS_OSM_URL,
        AIT_PRIORITY_SUBAREAS,
        AIT_RADIUS_KM,
        BENGALURU_LANDMARKS,
        BENGALURU_LOCALITIES,
        distance_from_ait_km,
        haversine_km,
    )
except ImportError:
    from geo import (
        AIT_CAMPUS_ADDRESS,
        AIT_CAMPUS_FULL_NAME,
        AIT_CAMPUS_LAT,
        AIT_CAMPUS_LNG,
        AIT_CAMPUS_NAME,
        AIT_CAMPUS_OSM_URL,
        AIT_PRIORITY_SUBAREAS,
        AIT_RADIUS_KM,
        BENGALURU_LANDMARKS,
        BENGALURU_LOCALITIES,
        distance_from_ait_km,
        haversine_km,
    )

BASE_DIR = Path(__file__).resolve().parent.parent
IS_VERCEL = bool(os.environ.get("VERCEL"))
DATA_DIR = Path("/tmp/namma_stay_data") if IS_VERCEL else (BASE_DIR / "data")
UPLOADS_DIR = Path("/tmp/namma_stay_uploads") if IS_VERCEL else (BASE_DIR / "frontend" / "uploads")
DEFAULT_DB_PATH = Path(os.environ.get("SQLITE_DB_PATH", str(DATA_DIR / "namma_stay.db")))
SNAPSHOT_DB_PATH = BASE_DIR / "backend" / "seed_bengaluru.db"
_DB_READY_PATHS: set[str] = set()

VERIFICATION_STATUSES = (
    "source_listed",
    "owner_confirmed",
    "physically_verified",
    "needs_update",
    "pending_review",
    "rejected",
)

APPROVAL_STATUSES = (
    "approved",
    "pending",
    "rejected",
    "suspended",
    "deactivated",
)

OWNER_CONFIRMATION_STATUSES = (
    "unconfirmed",
    "pending_confirmation",
    "owner_confirmed",
)

GENDER_CATEGORIES = (
    "boys",
    "girls",
    "unisex",
    "not_disclosed",
)

USER_ROLES = (
    "user",
    "owner",
    "research",
    "admin",
)

RESEARCH_WORKFLOW_STATUSES = (
    "DISCOVERED",
    "DATA_COLLECTED",
    "CONTACTED",
    "OWNER_RESPONDED",
    "ADMIN_REVIEW",
    "PUBLISHED",
    "NO_RESPONSE",
    "INVALID_CONTACT",
    "DUPLICATE_CANDIDATE",
    "NEEDS_MORE_INFO",
    "REJECTED",
)

SOURCE_TYPES = (
    "official_website",
    "public_directory",
    "authorized_feed",
    "public_listing",
    "owner_conversation",
    "owner_referral",
    "owner_submission",
    "osm",
)

OUTREACH_STATUSES = (
    "not_contacted",
    "contact_attempted",
    "response_received",
    "information_received",
    "unable_to_verify",
)

OUTREACH_EVIDENCE_STATUSES = (
    "missing",
    "directory_claim",
    "official_website",
    "owner_confirmed",
)

OUTREACH_SOURCE_TYPES = (
    "owner_direct",
    "official_website",
    "official_document",
    "directory",
    "other",
)

OUTREACH_RESPONDER_ROLES = (
    "owner",
    "manager",
    "warden",
    "representative",
)

ACTION_QUEUE_RECOMMENDATIONS = (
    "candidate_for_removal_review",
    "retain_with_warning",
    "needs_human_confirmation",
    "retain",
)

ACTION_QUEUE_RECOMMENDATION_LABELS = {
    "candidate_for_removal_review": "Candidate for removal review",
    "retain_with_warning": "Retain with warning",
    "needs_human_confirmation": "Needs human confirmation",
    "retain": "Retain",
}

INITIAL_ACTION_QUEUE_SEED = (
    (
        376,
        1,
        "candidate_for_removal_review",
        "Justdial labels New Metro Boys PG near Acharya College / Achitnagar as 'Closed Down'; zero active listings appeared on other major directories. Closure is NOT conclusively proven.",
        "reports/ait_priority_listing_reliability_audit.md",
        "Confirm whether building is permanently closed, renamed, or reopened under new management before any removal review.",
    ),
    (
        384,
        2,
        "retain_with_warning",
        "Live official site (mlvpg.com) claims boys & girls accommodation (female staff for girls), biometric/CCTV, and starting rents ₹7,500–₹13,000/mo. DB still holds gender='not_disclosed', walk=None, missing deposit/curfew/refund/AC tiers, and stale verification_notes contradicting physically_verified/owner_confirmed.",
        "reports/ait_priority_listing_reliability_audit.md",
        "Confirm separate boys/girls wings, room-level amenity inclusions, deposit, refund/deduction rules, notice period, curfew, AC split, walking route, and reconcile stale verification_notes.",
    ),
    (
        380,
        3,
        "needs_human_confirmation",
        "No active zolostays.com property page surfaced (only Zolo Astro & Zolo Bellatrix appear); Justdial still references Zolo Camaro. Unavailable webpage is NOT proof of closure.",
        "reports/ait_priority_listing_reliability_audit.md",
        "Verify via Zolo app or on-site signboard whether active, renamed, or closed, and confirm gender category. Do not merge with Zolo Astro or pending #387.",
    ),
    (
        374,
        4,
        "needs_human_confirmation",
        "OSM way/726188035 ('Acharya Boys Hostel') is not proven identical to official on-campus Acharya Halls of Residence (acharya.ac.in annual packages — never convert to monthly rent).",
        "reports/ait_priority_listing_reliability_audit.md",
        "Confirm whether OSM pin maps to an official Acharya Halls of Residence block or a private off-campus PG, and confirm institutional vs open-market eligibility.",
    ),
    (
        367,
        5,
        "needs_human_confirmation",
        "No official website or directory corroboration found for 'Arvind Institute Girls Hostel' (MSPP Colony, way/726099447). Located 903 m from #379 — keep separate.",
        "reports/ait_priority_listing_reliability_audit.md",
        "Confirm operating status, street address, signboard name, real rent/deposit/food/policies, and relationship to #379. Do not merge.",
    ),
    (
        379,
        6,
        "needs_human_confirmation",
        "No official website or directory corroboration found for 'Arvind Instititute Girls Hostel' (Achit Nagar, way/726194546; OSM typo 'Instititute'). Located 903 m from #367 — keep separate.",
        "reports/ait_priority_listing_reliability_audit.md",
        "Confirm operating status, spelling ('Instititute' vs 'Institute'), street address, pricing/policies, and relationship to #367. Do not merge.",
    ),
)

OUTREACH_FIELD_DEFS = (
    ("girls_only", "Girls-only status"),
    ("room_wise_rent", "Room-wise rent & sharing options"),
    ("deposit_refund", "Security deposit & refund conditions"),
    ("electricity_recurring", "Electricity & recurring charges"),
    ("food_meals", "Food & meal arrangements"),
    ("amenities", "Amenities"),
    ("curfew_visitor", "Curfew & visitor policies"),
    ("exact_location", "Exact property location"),
    ("public_contact_consent", "Public contact consent"),
)

LEGACY_VERIFICATION_MAP = {
    "verified": "physically_verified",
    "owner_provided": "owner_confirmed",
    "pending": "pending_review",
}

AMENITY_SEED = [
    ("wifi", "Wi-Fi", "Connectivity", "wifi"),
    ("ac", "AC", "Room", "wind"),
    ("laundry", "Laundry", "Services", "shirt"),
    ("washing_machine", "Washing machine", "Services", "disc"),
    ("parking", "Parking", "Mobility", "car"),
    ("power_backup", "Power backup", "Utilities", "zap"),
    ("housekeeping", "Housekeeping", "Services", "sparkles"),
    ("cctv", "CCTV", "Safety", "camera"),
    ("security", "Security", "Safety", "shield"),
    ("attached_bathroom", "Attached bathroom", "Room", "bath"),
    ("common_bathroom", "Common bathroom", "Room", "droplets"),
    ("drinking_water", "Drinking water", "Utilities", "cup"),
    ("water_purifier", "Water purifier", "Utilities", "droplets"),
    ("ro_water", "RO water", "Utilities", "droplets"),
    ("lift", "Lift", "Building", "arrow-up"),
    ("gym", "Gym", "Lifestyle", "dumbbell"),
    ("common_area", "Common area", "Lifestyle", "sofa"),
    ("study_area", "Study area", "Lifestyle", "book"),
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return digest, salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    computed, _ = hash_password(password, salt)
    return hmac.compare_digest(computed, stored_hash)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_ref_code(prefix: str = "NS") -> str:
    stamp = datetime.now(timezone.utc).strftime("%y%m%d")
    return f"{prefix}-{stamp}-{secrets.token_hex(3).upper()}"


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "pg-listing"


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or Path(os.environ.get("SQLITE_DB_PATH", str(DEFAULT_DB_PATH)))
    path.parent.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if not IS_VERCEL:
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def ensure_db_ready(db_path: Path | None = None) -> None:
    """Initialize schema, migrate columns, and seed reference data once per DB path."""
    path = db_path or Path(os.environ.get("SQLITE_DB_PATH", str(DEFAULT_DB_PATH)))
    key = str(path.resolve()) if path.exists() else str(path)
    if key in _DB_READY_PATHS and path.exists():
        return
    # On Vercel cold start (or fresh production DB), hydrate from sanitized real Bengaluru snapshot
    is_demo_env = os.environ.get("DEMO_MODE", "false").lower() == "true"
    if not path.exists() and not is_demo_env and SNAPSHOT_DB_PATH.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SNAPSHOT_DB_PATH, path)
    conn = get_connection(path)
    try:
        init_schema(conn)
        migrate_schema(conn)
        seed_database(conn)
        _DB_READY_PATHS.add(str(path.resolve()))
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE,
            phone TEXT UNIQUE,
            google_sub TEXT UNIQUE,
            password_hash TEXT,
            password_salt TEXT,
            role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user', 'owner', 'research', 'admin')),
            email_verified INTEGER NOT NULL DEFAULT 0,
            phone_verified INTEGER NOT NULL DEFAULT 0,
            city TEXT DEFAULT 'Bengaluru',
            preferences_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'suspended', 'deletion_requested')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS auth_tokens (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            purpose TEXT NOT NULL CHECK(purpose IN ('email_verify', 'password_reset')),
            expires_at TEXT NOT NULL,
            used INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS otp_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            expires_at TEXT NOT NULL,
            verified INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS localities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            city TEXT NOT NULL,
            name TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            avg_single_est INTEGER,
            avg_double_est INTEGER,
            avg_triple_est INTEGER,
            description TEXT,
            data_source_note TEXT NOT NULL,
            is_demo INTEGER NOT NULL DEFAULT 0,
            UNIQUE(city, name)
        );

        CREATE TABLE IF NOT EXISTS landmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            city TEXT NOT NULL,
            name TEXT NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('college', 'office', 'metro', 'hospital', 'market')),
            locality TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            is_demo INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS amenities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            label TEXT NOT NULL,
            category TEXT NOT NULL,
            icon TEXT NOT NULL DEFAULT 'check',
            active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS pgs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            owner_id INTEGER,
            name TEXT NOT NULL,
            city TEXT NOT NULL DEFAULT 'Bengaluru',
            locality TEXT NOT NULL,
            address TEXT,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            description TEXT,
            gender_category TEXT NOT NULL DEFAULT 'not_disclosed'
                CHECK(gender_category IN ('boys', 'girls', 'unisex', 'not_disclosed')),
            food_included INTEGER,
            food_notes TEXT,
            meals_breakfast INTEGER,
            meals_lunch INTEGER,
            meals_dinner INTEGER,
            veg_available INTEGER,
            non_veg_available INTEGER,
            food_charge_monthly INTEGER,
            electricity_charge_type TEXT NOT NULL DEFAULT 'not_disclosed'
                CHECK(electricity_charge_type IN ('included', 'fixed', 'metered', 'not_disclosed')),
            electricity_charge_monthly INTEGER,
            maintenance_monthly INTEGER,
            laundry_monthly INTEGER,
            other_recurring_label TEXT,
            other_recurring_monthly INTEGER,
            security_deposit INTEGER,
            one_time_charges INTEGER,
            one_time_charges_note TEXT,
            optional_charges_note TEXT,
            furnishing TEXT,
            curfew_policy TEXT,
            visitor_policy TEXT,
            refund_policy TEXT,
            rules_text TEXT,
            contact_phone TEXT,
            contact_whatsapp TEXT,
            contact_email TEXT,
            official_website TEXT,
            source_name TEXT,
            source_url TEXT,
            source_external_id TEXT,
            source_last_checked_at TEXT,
            license_attribution TEXT,
            owner_confirmation_status TEXT NOT NULL DEFAULT 'unconfirmed'
                CHECK(owner_confirmation_status IN ('unconfirmed', 'pending_confirmation', 'owner_confirmed')),
            geo_validated INTEGER NOT NULL DEFAULT 0,
            geo_validation_note TEXT,
            photo_rights_note TEXT,
            postal_code TEXT,
            nearby_landmark TEXT,
            audience_type TEXT NOT NULL DEFAULT 'not_disclosed',
            owner_confirmed_at TEXT,
            merged_into_pg_id INTEGER,
            distance_from_ait_km REAL,
            ait_walking_distance_km REAL,
            ait_walking_duration_min INTEGER,
            ait_driving_distance_km REAL,
            ait_driving_duration_min INTEGER,
            ait_route_source TEXT,
            ait_route_checked_at TEXT,
            near_ait INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 0,
            is_featured INTEGER NOT NULL DEFAULT 0,
            featured_label TEXT,
            verification_status TEXT NOT NULL DEFAULT 'pending_review'
                CHECK(verification_status IN ('source_listed', 'owner_confirmed', 'physically_verified', 'needs_update', 'pending_review', 'rejected')),
            verification_notes TEXT,
            approval_status TEXT NOT NULL DEFAULT 'pending'
                CHECK(approval_status IN ('approved', 'pending', 'rejected', 'suspended', 'deactivated')),
            verified_at TEXT,
            images_json TEXT NOT NULL DEFAULT '[]',
            last_updated_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS pg_rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            room_type TEXT NOT NULL,
            sharing_count INTEGER NOT NULL,
            ac_type TEXT NOT NULL CHECK(ac_type IN ('ac', 'non_ac', 'both', 'not_disclosed')),
            bathroom_type TEXT NOT NULL CHECK(bathroom_type IN ('attached', 'common', 'both', 'not_disclosed')),
            monthly_rent INTEGER,
            total_beds INTEGER,
            available_beds INTEGER,
            availability_status TEXT NOT NULL DEFAULT 'not_disclosed',
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS pg_amenities (
            pg_id INTEGER NOT NULL,
            amenity_slug TEXT NOT NULL,
            PRIMARY KEY (pg_id, amenity_slug),
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (amenity_slug) REFERENCES amenities(slug) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS pg_field_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            field_name TEXT NOT NULL,
            source_name TEXT NOT NULL,
            source_url TEXT,
            confidence TEXT NOT NULL DEFAULT 'source'
                CHECK(confidence IN ('source', 'inferred_from_name', 'owner', 'admin_verified')),
            fetched_at TEXT NOT NULL,
            UNIQUE(pg_id, field_name),
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS ingestion_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_name TEXT NOT NULL,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            status TEXT NOT NULL CHECK(status IN ('running', 'completed', 'failed')),
            fetched_count INTEGER NOT NULL DEFAULT 0,
            imported_count INTEGER NOT NULL DEFAULT 0,
            updated_count INTEGER NOT NULL DEFAULT 0,
            skipped_duplicates INTEGER NOT NULL DEFAULT 0,
            rejected_non_bengaluru INTEGER NOT NULL DEFAULT 0,
            rejected_invalid INTEGER NOT NULL DEFAULT 0,
            notes TEXT
        );

        CREATE TABLE IF NOT EXISTS property_contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            contact_type TEXT NOT NULL CHECK(contact_type IN ('phone', 'whatsapp', 'email', 'website')),
            value TEXT NOT NULL,
            label TEXT,
            source_name TEXT,
            source_url TEXT,
            confirmation_status TEXT NOT NULL DEFAULT 'unconfirmed'
                CHECK(confirmation_status IN ('unconfirmed', 'confirmed', 'rejected')),
            confirmed_at TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(pg_id, contact_type, value),
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS verification_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            verification_status TEXT NOT NULL
                CHECK(verification_status IN ('source_listed', 'owner_confirmed', 'physically_verified', 'needs_update', 'pending_review', 'rejected')),
            method TEXT,
            evidence TEXT,
            admin_notes TEXT,
            verified_by_user_id INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (verified_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS property_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            image_url TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'general'
                CHECK(category IN ('general', 'room', 'bathroom', 'exterior', 'common_area', 'dining')),
            rights_status TEXT NOT NULL DEFAULT 'unverified'
                CHECK(rights_status IN ('owner_submitted', 'licensed', 'illustrative', 'unverified')),
            source_name TEXT,
            attribution TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS owner_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER,
            owner_user_id INTEGER,
            payload_json TEXT NOT NULL,
            approval_status TEXT NOT NULL DEFAULT 'pending'
                CHECK(approval_status IN ('pending', 'approved', 'rejected', 'changes_requested')),
            admin_notes TEXT,
            submitted_at TEXT NOT NULL,
            reviewed_at TEXT,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE SET NULL,
            FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS favorites (
            user_id INTEGER NOT NULL,
            pg_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, pg_id),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            user_id INTEGER,
            reviewer_name TEXT NOT NULL,
            overall_rating REAL NOT NULL CHECK(overall_rating BETWEEN 1 AND 5),
            cleanliness REAL NOT NULL CHECK(cleanliness BETWEEN 1 AND 5),
            food_quality REAL NOT NULL CHECK(food_quality BETWEEN 1 AND 5),
            safety REAL NOT NULL CHECK(safety BETWEEN 1 AND 5),
            staff_behaviour REAL NOT NULL CHECK(staff_behaviour BETWEEN 1 AND 5),
            facilities REAL NOT NULL CHECK(facilities BETWEEN 1 AND 5),
            value_for_money REAL NOT NULL CHECK(value_for_money BETWEEN 1 AND 5),
            comment TEXT NOT NULL,
            stay_duration TEXT,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('approved', 'pending', 'rejected', 'flagged')),
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_type TEXT NOT NULL CHECK(target_type IN ('pg', 'review')),
            target_id INTEGER NOT NULL,
            reporter_user_id INTEGER,
            reason TEXT NOT NULL,
            details TEXT,
            status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'resolved', 'dismissed')),
            admin_note TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (reporter_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS owner_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            business_phone TEXT,
            relationship_to_property TEXT,
            contact_consent INTEGER NOT NULL DEFAULT 0,
            publish_contact_consent INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS property_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            source_name TEXT NOT NULL,
            source_type TEXT NOT NULL DEFAULT 'public_listing',
            source_url TEXT,
            advertised_rent_note TEXT,
            collected_by_user_id INTEGER,
            collected_at TEXT NOT NULL,
            notes TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (collected_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS field_verifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            field_name TEXT NOT NULL,
            verified_value TEXT,
            verification_status TEXT NOT NULL DEFAULT 'verified'
                CHECK(verification_status IN ('verified', 'unverified', 'needs_update')),
            method TEXT,
            verified_by_user_id INTEGER,
            verified_at TEXT NOT NULL,
            notes TEXT,
            UNIQUE(pg_id, field_name),
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (verified_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS research_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL UNIQUE,
            assigned_to_user_id INTEGER,
            workflow_status TEXT NOT NULL DEFAULT 'DISCOVERED',
            priority_pilot TEXT NOT NULL DEFAULT 'bengaluru',
            source_type TEXT,
            research_notes TEXT,
            missing_fields_json TEXT NOT NULL DEFAULT '[]',
            follow_up_date TEXT,
            date_collected TEXT,
            updated_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (assigned_to_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS owner_outreach_tracker (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL UNIQUE,
            is_reference INTEGER NOT NULL DEFAULT 0,
            outreach_status TEXT NOT NULL DEFAULT 'not_contacted'
                CHECK(outreach_status IN (
                    'not_contacted', 'contact_attempted', 'response_received',
                    'information_received', 'unable_to_verify'
                )),
            checklist_json TEXT NOT NULL DEFAULT '{}',
            confirmation_notes TEXT,
            source_evidence TEXT,
            confirmed_at TEXT,
            responder_name TEXT,
            responder_role TEXT
                CHECK(responder_role IS NULL OR responder_role IN ('owner', 'manager', 'warden', 'representative')),
            updated_by_user_id INTEGER,
            updated_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (updated_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS listing_action_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL UNIQUE,
            priority_rank INTEGER NOT NULL DEFAULT 10,
            recommendation TEXT NOT NULL
                CHECK(recommendation IN (
                    'candidate_for_removal_review', 'retain_with_warning',
                    'needs_human_confirmation', 'retain'
                )),
            evidence_summary TEXT NOT NULL,
            source_report TEXT NOT NULL,
            unresolved_questions TEXT NOT NULL,
            internal_review_notes TEXT,
            evidence_references TEXT,
            updated_by_user_id INTEGER,
            updated_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (updated_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS contact_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            actor_user_id INTEGER,
            channel TEXT NOT NULL DEFAULT 'phone'
                CHECK(channel IN ('phone', 'whatsapp', 'email', 'in_person', 'website')),
            contact_target TEXT,
            contacted_role TEXT NOT NULL DEFAULT 'unknown'
                CHECK(contacted_role IN ('owner', 'manager', 'warden', 'representative', 'unknown')),
            outcome TEXT NOT NULL DEFAULT 'no_answer'
                CHECK(outcome IN ('reached', 'no_answer', 'invalid_number', 'owner_responded', 'callback_requested')),
            response_summary TEXT,
            needs_confirmation TEXT,
            follow_up_date TEXT,
            contacted_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (actor_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS admin_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER,
            submission_id INTEGER,
            update_request_id INTEGER,
            reviewer_user_id INTEGER,
            decision TEXT NOT NULL,
            notes TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE SET NULL,
            FOREIGN KEY (reviewer_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS update_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            owner_user_id INTEGER NOT NULL,
            reference_code TEXT NOT NULL UNIQUE,
            changes_json TEXT NOT NULL,
            previous_snapshot_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending', 'approved', 'rejected', 'changes_requested')),
            admin_notes TEXT,
            submitted_at TEXT NOT NULL,
            reviewed_at TEXT,
            reviewed_by_user_id INTEGER,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (reviewed_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_user_id INTEGER,
            action TEXT NOT NULL,
            target_type TEXT,
            target_id INTEGER,
            details TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (actor_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_pgs_city_locality ON pgs(city, locality);
        CREATE INDEX IF NOT EXISTS idx_pgs_gender ON pgs(gender_category);
        CREATE INDEX IF NOT EXISTS idx_pgs_approval ON pgs(approval_status);
        CREATE INDEX IF NOT EXISTS idx_pgs_verification ON pgs(verification_status);
        CREATE INDEX IF NOT EXISTS idx_pgs_source ON pgs(source_name);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_pgs_source_ext_unique
            ON pgs(source_external_id) WHERE source_external_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS idx_pg_rooms_pg ON pg_rooms(pg_id);
        CREATE INDEX IF NOT EXISTS idx_pg_field_sources_pg ON pg_field_sources(pg_id);
        CREATE INDEX IF NOT EXISTS idx_reviews_pg ON reviews(pg_id, status);
        CREATE INDEX IF NOT EXISTS idx_landmarks_city ON landmarks(city, type);
        CREATE INDEX IF NOT EXISTS idx_otp_phone ON otp_requests(phone, created_at);
        """
    )
    conn.commit()


def migrate_schema(conn: sqlite3.Connection) -> None:
    """Safely upgrade older existing SQLite DBs without losing records."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(pgs)").fetchall()}
    additions = [
        ("source_name", "TEXT"),
        ("source_url", "TEXT"),
        ("source_external_id", "TEXT"),
        ("source_last_checked_at", "TEXT"),
        ("license_attribution", "TEXT"),
        ("owner_confirmation_status", "TEXT NOT NULL DEFAULT 'unconfirmed'"),
        ("geo_validated", "INTEGER NOT NULL DEFAULT 0"),
        ("geo_validation_note", "TEXT"),
        ("photo_rights_note", "TEXT"),
        ("postal_code", "TEXT"),
        ("nearby_landmark", "TEXT"),
        ("audience_type", "TEXT NOT NULL DEFAULT 'not_disclosed'"),
        ("owner_confirmed_at", "TEXT"),
        ("merged_into_pg_id", "INTEGER"),
        ("distance_from_ait_km", "REAL"),
        ("ait_walking_distance_km", "REAL"),
        ("ait_walking_duration_min", "INTEGER"),
        ("ait_driving_distance_km", "REAL"),
        ("ait_driving_duration_min", "INTEGER"),
        ("ait_route_source", "TEXT"),
        ("ait_route_checked_at", "TEXT"),
        ("near_ait", "INTEGER NOT NULL DEFAULT 0"),
    ]
    for col, spec in additions:
        if col not in cols:
            conn.execute(f"ALTER TABLE pgs ADD COLUMN {col} {spec}")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_pgs_near_ait ON pgs(near_ait, distance_from_ait_km)")

    # Backfill accurate straight-line Haversine distance from AIT Soladevanahalli where missing
    missing_ait = conn.execute(
        "SELECT id, lat, lng FROM pgs WHERE distance_from_ait_km IS NULL AND lat IS NOT NULL AND lng IS NOT NULL"
    ).fetchall()
    for r in missing_ait:
        d = distance_from_ait_km(r["lat"], r["lng"])
        if d is not None:
            conn.execute(
                "UPDATE pgs SET distance_from_ait_km = ?, near_ait = ? WHERE id = ?",
                (d, 1 if d <= AIT_RADIUS_KM else 0, r["id"]),
            )

    # Ensure unique index exists after adding column
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_pgs_source_ext_unique
            ON pgs(source_external_id) WHERE source_external_id IS NOT NULL
        """
    )

    # Check if legacy CHECK constraints block new verification statuses or gender 'not_disclosed'
    table_sql_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='pgs'").fetchone()
    table_sql = (table_sql_row["sql"] if table_sql_row else "") or ""
    ver_check = re.search(r"verification_status\s+IN\s*\(([^)]+)\)", table_sql, re.IGNORECASE)
    gen_check = re.search(r"gender_category\s+IN\s*\(([^)]+)\)", table_sql, re.IGNORECASE)
    needs_rebuild = (
        (ver_check is None)
        or ("'source_listed'" not in ver_check.group(1))
        or ("'rejected'" not in ver_check.group(1))
        or (gen_check is None)
        or ("'not_disclosed'" not in gen_check.group(1))
        or ("'deactivated'" not in table_sql)
    )

    if needs_rebuild:
        conn.execute("PRAGMA foreign_keys = OFF")
        try:
            conn.execute(
                """
                CREATE TABLE pgs_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    slug TEXT NOT NULL UNIQUE,
                    owner_id INTEGER,
                    name TEXT NOT NULL,
                    city TEXT NOT NULL DEFAULT 'Bengaluru',
                    locality TEXT NOT NULL,
                    address TEXT,
                    lat REAL NOT NULL,
                    lng REAL NOT NULL,
                    description TEXT,
                    gender_category TEXT NOT NULL DEFAULT 'not_disclosed'
                        CHECK(gender_category IN ('boys', 'girls', 'unisex', 'not_disclosed')),
                    food_included INTEGER,
                    food_notes TEXT,
                    meals_breakfast INTEGER,
                    meals_lunch INTEGER,
                    meals_dinner INTEGER,
                    veg_available INTEGER,
                    non_veg_available INTEGER,
                    food_charge_monthly INTEGER,
                    electricity_charge_type TEXT NOT NULL DEFAULT 'not_disclosed'
                        CHECK(electricity_charge_type IN ('included', 'fixed', 'metered', 'not_disclosed')),
                    electricity_charge_monthly INTEGER,
                    maintenance_monthly INTEGER,
                    laundry_monthly INTEGER,
                    other_recurring_label TEXT,
                    other_recurring_monthly INTEGER,
                    security_deposit INTEGER,
                    one_time_charges INTEGER,
                    one_time_charges_note TEXT,
                    optional_charges_note TEXT,
                    furnishing TEXT,
                    curfew_policy TEXT,
                    visitor_policy TEXT,
                    refund_policy TEXT,
                    rules_text TEXT,
                    contact_phone TEXT,
                    contact_whatsapp TEXT,
                    contact_email TEXT,
                    official_website TEXT,
                    source_name TEXT,
                    source_url TEXT,
                    source_external_id TEXT,
                    source_last_checked_at TEXT,
                    license_attribution TEXT,
                    owner_confirmation_status TEXT NOT NULL DEFAULT 'unconfirmed'
                        CHECK(owner_confirmation_status IN ('unconfirmed', 'pending_confirmation', 'owner_confirmed')),
                    geo_validated INTEGER NOT NULL DEFAULT 0,
                    geo_validation_note TEXT,
                    photo_rights_note TEXT,
                    postal_code TEXT,
                    nearby_landmark TEXT,
                    audience_type TEXT NOT NULL DEFAULT 'not_disclosed',
                    owner_confirmed_at TEXT,
                    merged_into_pg_id INTEGER,
                    distance_from_ait_km REAL,
                    ait_walking_distance_km REAL,
                    ait_walking_duration_min INTEGER,
                    ait_driving_distance_km REAL,
                    ait_driving_duration_min INTEGER,
                    ait_route_source TEXT,
                    ait_route_checked_at TEXT,
                    near_ait INTEGER NOT NULL DEFAULT 0,
                    is_demo INTEGER NOT NULL DEFAULT 0,
                    is_featured INTEGER NOT NULL DEFAULT 0,
                    featured_label TEXT,
                    verification_status TEXT NOT NULL DEFAULT 'pending_review'
                        CHECK(verification_status IN ('source_listed', 'owner_confirmed', 'physically_verified', 'needs_update', 'pending_review', 'rejected')),
                    verification_notes TEXT,
                    approval_status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(approval_status IN ('approved', 'pending', 'rejected', 'suspended', 'deactivated')),
                    verified_at TEXT,
                    images_json TEXT NOT NULL DEFAULT '[]',
                    last_updated_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL
                )
                """
            )
            old_rows = conn.execute("SELECT * FROM pgs").fetchall()
            for r in old_rows:
                d = dict(r)
                vs = LEGACY_VERIFICATION_MAP.get(d.get("verification_status"), d.get("verification_status"))
                if vs not in VERIFICATION_STATUSES:
                    vs = "pending_review"
                ap = d.get("approval_status")
                if ap not in APPROVAL_STATUSES:
                    ap = "pending"
                gc = d.get("gender_category")
                if gc not in GENDER_CATEGORIES:
                    gc = "not_disclosed"
                ocs = d.get("owner_confirmation_status") or ("owner_confirmed" if vs in ("owner_confirmed", "physically_verified") else "unconfirmed")
                if ocs not in OWNER_CONFIRMATION_STATUSES:
                    ocs = "unconfirmed"
                conn.execute(
                    """
                    INSERT INTO pgs_new (
                        id, slug, owner_id, name, city, locality, address, lat, lng, description,
                        gender_category, food_included, food_notes,
                        meals_breakfast, meals_lunch, meals_dinner, veg_available, non_veg_available,
                        food_charge_monthly, electricity_charge_type, electricity_charge_monthly,
                        maintenance_monthly, laundry_monthly, other_recurring_label, other_recurring_monthly,
                        security_deposit, one_time_charges, one_time_charges_note, optional_charges_note,
                        furnishing, curfew_policy, visitor_policy, refund_policy, rules_text,
                        contact_phone, contact_whatsapp, contact_email, official_website,
                        source_name, source_url, source_external_id, source_last_checked_at,
                        license_attribution, owner_confirmation_status, geo_validated, geo_validation_note,
                        photo_rights_note, postal_code, nearby_landmark, audience_type,
                        owner_confirmed_at, merged_into_pg_id, distance_from_ait_km,
                        ait_walking_distance_km, ait_walking_duration_min, ait_driving_distance_km,
                        ait_driving_duration_min, ait_route_source, ait_route_checked_at, near_ait,
                        is_demo, is_featured, featured_label,
                        verification_status, verification_notes, approval_status, verified_at,
                        images_json, last_updated_at, created_at
                    ) VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?
                    )
                    """,
                    (
                        d["id"], d["slug"], d.get("owner_id"), d["name"], d.get("city") or "Bengaluru",
                        d["locality"], d.get("address"), d["lat"], d["lng"], d.get("description"),
                        gc, d.get("food_included"), d.get("food_notes"),
                        d.get("meals_breakfast"), d.get("meals_lunch"), d.get("meals_dinner"),
                        d.get("veg_available"), d.get("non_veg_available"),
                        d.get("food_charge_monthly"), d.get("electricity_charge_type") or "not_disclosed",
                        d.get("electricity_charge_monthly"), d.get("maintenance_monthly"),
                        d.get("laundry_monthly"), d.get("other_recurring_label"),
                        d.get("other_recurring_monthly"), d.get("security_deposit"),
                        d.get("one_time_charges"), d.get("one_time_charges_note"),
                        d.get("optional_charges_note"), d.get("furnishing"),
                        d.get("curfew_policy"), d.get("visitor_policy"), d.get("refund_policy"),
                        d.get("rules_text"), d.get("contact_phone"), d.get("contact_whatsapp"),
                        d.get("contact_email"), d.get("official_website"),
                        d.get("source_name"), d.get("source_url"), d.get("source_external_id"),
                        d.get("source_last_checked_at"), d.get("license_attribution"), ocs,
                        int(d.get("geo_validated") or 0), d.get("geo_validation_note"),
                        d.get("photo_rights_note"), d.get("postal_code"), d.get("nearby_landmark"),
                        d.get("audience_type") or "not_disclosed", d.get("owner_confirmed_at"),
                        d.get("merged_into_pg_id"), d.get("distance_from_ait_km"),
                        d.get("ait_walking_distance_km"), d.get("ait_walking_duration_min"),
                        d.get("ait_driving_distance_km"), d.get("ait_driving_duration_min"),
                        d.get("ait_route_source"), d.get("ait_route_checked_at"),
                        int(d.get("near_ait") or 0), int(d.get("is_demo") or 0),
                        int(d.get("is_featured") or 0), d.get("featured_label"),
                        vs, d.get("verification_notes"), ap, d.get("verified_at"),
                        d.get("images_json") or "[]", d["last_updated_at"], d["created_at"],
                    ),
                )
            conn.execute("DROP TABLE pgs")
            conn.execute("ALTER TABLE pgs_new RENAME TO pgs")
            conn.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_pgs_city_locality ON pgs(city, locality);
                CREATE INDEX IF NOT EXISTS idx_pgs_gender ON pgs(gender_category);
                CREATE INDEX IF NOT EXISTS idx_pgs_approval ON pgs(approval_status);
                CREATE INDEX IF NOT EXISTS idx_pgs_verification ON pgs(verification_status);
                CREATE INDEX IF NOT EXISTS idx_pgs_source ON pgs(source_name);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_pgs_source_ext_unique
                    ON pgs(source_external_id) WHERE source_external_id IS NOT NULL;
                """
            )
            conn.commit()
        finally:
            conn.execute("PRAGMA foreign_keys = ON")

    # Safely add 'research' role to legacy users CHECK constraint if missing
    users_sql_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    users_sql = (users_sql_row["sql"] if users_sql_row else "") or ""
    if users_sql and "'research'" not in users_sql:
        conn.execute("PRAGMA foreign_keys = OFF")
        try:
            conn.execute(
                """
                CREATE TABLE users_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT UNIQUE,
                    phone TEXT UNIQUE,
                    google_sub TEXT UNIQUE,
                    password_hash TEXT,
                    password_salt TEXT,
                    role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user', 'owner', 'research', 'admin')),
                    email_verified INTEGER NOT NULL DEFAULT 0,
                    phone_verified INTEGER NOT NULL DEFAULT 0,
                    city TEXT DEFAULT 'Bengaluru',
                    preferences_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'suspended', 'deletion_requested')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO users_new (id, name, email, phone, google_sub, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
                SELECT id, name, email, phone, google_sub, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at
                FROM users
                """
            )
            conn.execute("DROP TABLE users")
            conn.execute("ALTER TABLE users_new RENAME TO users")
            conn.commit()
        finally:
            conn.execute("PRAGMA foreign_keys = ON")

    # Add hybrid collection columns to pgs, pg_rooms, owner_submissions, property_contacts, property_images
    pg_cols_now = {r["name"] for r in conn.execute("PRAGMA table_info(pgs)").fetchall()}
    for col, spec in [
        ("state", "TEXT NOT NULL DEFAULT 'Karnataka'"),
        ("wifi_charge_monthly", "INTEGER"),
        ("meal_timings", "TEXT"),
        ("kitchen_available", "INTEGER"),
        ("contact_consent", "INTEGER NOT NULL DEFAULT 0"),
        ("publish_contact_consent", "INTEGER NOT NULL DEFAULT 0"),
        ("owner_relationship", "TEXT"),
        ("submission_ref", "TEXT"),
    ]:
        if col not in pg_cols_now:
            conn.execute(f"ALTER TABLE pgs ADD COLUMN {col} {spec}")

    room_cols = {r["name"] for r in conn.execute("PRAGMA table_info(pg_rooms)").fetchall()}
    for col, spec in [
        ("furnishing", "TEXT"),
        ("security_deposit", "INTEGER"),
    ]:
        if col not in room_cols:
            conn.execute(f"ALTER TABLE pg_rooms ADD COLUMN {col} {spec}")

    sub_cols = {r["name"] for r in conn.execute("PRAGMA table_info(owner_submissions)").fetchall()}
    for col, spec in [
        ("reference_code", "TEXT"),
        ("owner_name", "TEXT"),
        ("owner_phone", "TEXT"),
        ("owner_email", "TEXT"),
        ("relationship_to_property", "TEXT"),
        ("contact_consent", "INTEGER NOT NULL DEFAULT 0"),
        ("publish_contact_consent", "INTEGER NOT NULL DEFAULT 0"),
        ("photo_permission_confirmed", "INTEGER NOT NULL DEFAULT 0"),
        ("submission_type", "TEXT NOT NULL DEFAULT 'new_property'"),
    ]:
        if col not in sub_cols:
            conn.execute(f"ALTER TABLE owner_submissions ADD COLUMN {col} {spec}")

    ct_cols = {r["name"] for r in conn.execute("PRAGMA table_info(property_contacts)").fetchall()}
    for col, spec in [
        ("is_public_business", "INTEGER NOT NULL DEFAULT 0"),
        ("consent_to_publish", "INTEGER NOT NULL DEFAULT 0"),
    ]:
        if col not in ct_cols:
            conn.execute(f"ALTER TABLE property_contacts ADD COLUMN {col} {spec}")

    img_cols = {r["name"] for r in conn.execute("PRAGMA table_info(property_images)").fetchall()}
    for col, spec in [
        ("permission_confirmed", "INTEGER NOT NULL DEFAULT 0"),
        ("uploaded_by_user_id", "INTEGER"),
    ]:
        if col not in img_cols:
            conn.execute(f"ALTER TABLE property_images ADD COLUMN {col} {spec}")

    # Ensure new hybrid tables & indexes exist on upgraded DBs
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS owner_outreach_tracker (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL UNIQUE,
            is_reference INTEGER NOT NULL DEFAULT 0,
            outreach_status TEXT NOT NULL DEFAULT 'not_contacted'
                CHECK(outreach_status IN (
                    'not_contacted', 'contact_attempted', 'response_received',
                    'information_received', 'unable_to_verify'
                )),
            checklist_json TEXT NOT NULL DEFAULT '{}',
            confirmation_notes TEXT,
            source_evidence TEXT,
            confirmed_at TEXT,
            responder_name TEXT,
            responder_role TEXT
                CHECK(responder_role IS NULL OR responder_role IN ('owner', 'manager', 'warden', 'representative')),
            updated_by_user_id INTEGER,
            updated_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (updated_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS listing_action_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL UNIQUE,
            priority_rank INTEGER NOT NULL DEFAULT 10,
            recommendation TEXT NOT NULL
                CHECK(recommendation IN (
                    'candidate_for_removal_review', 'retain_with_warning',
                    'needs_human_confirmation', 'retain'
                )),
            evidence_summary TEXT NOT NULL,
            source_report TEXT NOT NULL,
            unresolved_questions TEXT NOT NULL,
            internal_review_notes TEXT,
            evidence_references TEXT,
            updated_by_user_id INTEGER,
            updated_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (updated_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_research_tasks_status ON research_tasks(workflow_status, priority_pilot);
        CREATE INDEX IF NOT EXISTS idx_contact_history_pg ON contact_history(pg_id, contacted_at);
        CREATE INDEX IF NOT EXISTS idx_property_sources_pg ON property_sources(pg_id);
        CREATE INDEX IF NOT EXISTS idx_field_verifications_pg ON field_verifications(pg_id);
        CREATE INDEX IF NOT EXISTS idx_update_requests_status ON update_requests(status, pg_id);
        CREATE INDEX IF NOT EXISTS idx_admin_reviews_pg ON admin_reviews(pg_id);
        CREATE INDEX IF NOT EXISTS idx_pgs_submission_ref ON pgs(submission_ref);
        CREATE INDEX IF NOT EXISTS idx_outreach_tracker_status ON owner_outreach_tracker(outreach_status, is_reference);
        CREATE TABLE IF NOT EXISTS listing_action_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL UNIQUE,
            priority_rank INTEGER NOT NULL DEFAULT 10,
            recommendation TEXT NOT NULL
                CHECK(recommendation IN (
                    'candidate_for_removal_review', 'retain_with_warning',
                    'needs_human_confirmation', 'retain'
                )),
            evidence_summary TEXT NOT NULL,
            source_report TEXT NOT NULL,
            unresolved_questions TEXT NOT NULL,
            internal_review_notes TEXT,
            evidence_references TEXT,
            updated_by_user_id INTEGER,
            updated_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (updated_by_user_id) REFERENCES users(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_action_queue_priority ON listing_action_queue(priority_rank, recommendation);
        """
    )

    # Idempotently seed the 6 audit-backed Listing Action Queue items (only if PG exists; never alters pgs)
    _aq_now = utc_now_iso()
    for _pg_id, _prio, _rec, _ev, _src_rep, _uq in INITIAL_ACTION_QUEUE_SEED:
        if conn.execute("SELECT 1 FROM pgs WHERE id = ?", (_pg_id,)).fetchone():
            conn.execute(
                """
                INSERT OR IGNORE INTO listing_action_queue (
                    pg_id, priority_rank, recommendation, evidence_summary,
                    source_report, unresolved_questions, updated_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (_pg_id, _prio, _rec, _ev, _src_rep, _uq, _aq_now, _aq_now),
            )

    # Idempotently add responder columns to existing owner_outreach_tracker tables
    ot_cols = {r[1] for r in conn.execute("PRAGMA table_info(owner_outreach_tracker)").fetchall()}
    if "responder_name" not in ot_cols:
        conn.execute("ALTER TABLE owner_outreach_tracker ADD COLUMN responder_name TEXT")
    if "responder_role" not in ot_cols:
        conn.execute(
            "ALTER TABLE owner_outreach_tracker ADD COLUMN responder_role TEXT "
            "CHECK(responder_role IS NULL OR responder_role IN ('owner', 'manager', 'warden', 'representative'))"
        )

    # Idempotently backfill research_tasks & property_sources for AIT pilot & pending research leads
    now_iso = utc_now_iso()
    pilot_rows = conn.execute(
        """
        SELECT id, source_name, source_url, approval_status, verification_status, near_ait, created_at
        FROM pgs
        WHERE (near_ait = 1 OR approval_status = 'pending')
          AND is_demo = 0
        """
    ).fetchall()
    for pr in pilot_rows:
        has_task = conn.execute("SELECT 1 FROM research_tasks WHERE pg_id = ?", (pr["id"],)).fetchone()
        if not has_task:
            if pr["approval_status"] == "approved":
                wf = "PUBLISHED"
            elif pr["approval_status"] == "rejected":
                wf = "REJECTED"
            else:
                wf = "DISCOVERED"
            src_low = (pr["source_name"] or "").lower()
            src_type = "osm" if "openstreetmap" in src_low else ("owner_submission" if "owner" in src_low else "public_directory")
            conn.execute(
                """
                INSERT OR IGNORE INTO research_tasks
                    (pg_id, workflow_status, priority_pilot, source_type, research_notes, date_collected, updated_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pr["id"],
                    wf,
                    "ait" if pr["near_ait"] else "bengaluru",
                    src_type,
                    "Backfilled from existing database record.",
                    pr["created_at"],
                    now_iso,
                    now_iso,
                ),
            )
        has_src = conn.execute("SELECT 1 FROM property_sources WHERE pg_id = ?", (pr["id"],)).fetchone()
        if not has_src and pr["source_name"]:
            src_low = (pr["source_name"] or "").lower()
            src_type = "osm" if "openstreetmap" in src_low else ("owner_submission" if "owner" in src_low else "official_website" if pr["source_url"] and "openstreetmap" not in (pr["source_url"] or "") else "public_directory")
            conn.execute(
                """
                INSERT INTO property_sources (pg_id, source_name, source_type, source_url, collected_at, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (pr["id"], pr["source_name"], src_type, pr["source_url"], pr["created_at"], "Initial imported source record", now_iso),
            )

    # Idempotently seed AIT Girls PG Owner Outreach Tracker (#401 reference + #402-#416)
    # Never auto-marks anything owner_confirmed and never alters pgs statuses.
    tracker_rows = conn.execute(
        """
        SELECT id, name, official_website, geo_validated, food_included, source_name, source_url
        FROM pgs
        WHERE id BETWEEN 401 AND 416
          AND gender_category = 'girls'
          AND approval_status = 'pending'
        ORDER BY id ASC
        """
    ).fetchall()
    for tr in tracker_rows:
        if conn.execute("SELECT 1 FROM owner_outreach_tracker WHERE pg_id = ?", (tr["id"],)).fetchone():
            continue
        is_ref = 1 if tr["id"] == 401 else 0
        has_official = bool(tr["official_website"])
        am_cnt = conn.execute("SELECT COUNT(*) FROM pg_amenities WHERE pg_id = ?", (tr["id"],)).fetchone()[0]
        ps_row = conn.execute(
            "SELECT advertised_rent_note, notes, source_url FROM property_sources WHERE pg_id = ? ORDER BY id ASC LIMIT 1",
            (tr["id"],),
        ).fetchone()
        adv_note = (ps_row["advertised_rent_note"] or "") if ps_row else ""
        adv_low = adv_note.lower()

        def _entry(status: str, note: str = "") -> dict[str, str]:
            return {"status": status, "note": note}

        checklist: dict[str, dict[str, str]] = {
            "girls_only": _entry(
                "official_website" if has_official else "directory_claim",
                "Listed on official website (not owner-confirmed)." if has_official else "Listed in public directory only (needs owner confirmation).",
            ),
            "room_wise_rent": _entry("missing", "No official room-wise rents published."),
            "deposit_refund": _entry("missing", "Security deposit & refund terms undisclosed."),
            "electricity_recurring": _entry("missing", "Electricity & recurring charges undisclosed."),
            "food_meals": _entry(
                "official_website" if (has_official and tr["food_included"] == 1) else "missing",
                "Official page notes 'Wholesome Meals'; menu/timings/diet undisclosed." if (has_official and tr["food_included"] == 1) else "Food & meal plan undisclosed.",
            ),
            "amenities": _entry(
                "official_website" if (has_official and am_cnt > 0) else "missing",
                f"{am_cnt} amenities listed on official website (not owner-confirmed)." if (has_official and am_cnt > 0) else "Not confirmed on official source.",
            ),
            "curfew_visitor": _entry("missing", "Curfew & visitor policies undisclosed."),
            "exact_location": _entry(
                "official_website" if tr["geo_validated"] == 1 else "missing",
                "Official Google Maps pin recorded (not owner-confirmed)." if tr["geo_validated"] == 1 else "Approximate locality/landmark coordinate only (geo_validated=0).",
            ),
            "public_contact_consent": _entry("missing", "No consent to publish phone, WhatsApp, or email."),
        }

        if tr["id"] == 401:
            checklist["room_wise_rent"] = _entry(
                "official_website",
                "Starting ₹5,500*/bed/month on official page (tier unspecified; no tier-wise breakdown).",
            )
        elif not has_official:
            # Tag third-party directory claims honestly without treating them as official or owner-confirmed
            if "₹" in adv_note and ("/mo" in adv_low or "tariff" in adv_low):
                checklist["room_wise_rent"] = _entry(
                    "directory_claim",
                    "3rd-party directory advertised figure only (unconfirmed — NOT official price).",
                )
            if "deposit" in adv_low:
                checklist["deposit_refund"] = _entry(
                    "directory_claim",
                    "3rd-party directory deposit note only (unconfirmed — confirm written refund terms).",
                )
            if "electricity" in adv_low:
                checklist["electricity_recurring"] = _entry(
                    "directory_claim",
                    "3rd-party directory notes electricity extra (unconfirmed).",
                )
            if "curfew" in adv_low:
                checklist["curfew_visitor"] = _entry(
                    "directory_claim",
                    "3rd-party directory curfew note only (unconfirmed).",
                )

        ev = tr["source_url"] or tr["source_name"] or None
        conn.execute(
            """
            INSERT OR IGNORE INTO owner_outreach_tracker (
                pg_id, is_reference, outreach_status, checklist_json,
                confirmation_notes, source_evidence, confirmed_at,
                updated_by_user_id, updated_at, created_at
            ) VALUES (?, ?, 'not_contacted', ?, ?, ?, NULL, NULL, ?, ?)
            """,
            (
                tr["id"],
                is_ref,
                json.dumps(checklist),
                "Reference record (#401) — status locked; do not edit here." if is_ref else "",
                ev,
                now_iso,
                now_iso,
            ),
        )

    conn.commit()


def record_field_sources(
    conn: sqlite3.Connection,
    pg_id: int,
    fields: dict[str, tuple[str, str | None, str]],
    fetched_at: str | None = None,
) -> None:
    """
    Record provenance for individual PG fields.
    fields: { field_name: (source_name, source_url, confidence) }
    """
    ts = fetched_at or utc_now_iso()
    for field_name, (source_name, source_url, confidence) in fields.items():
        if confidence not in ("source", "inferred_from_name", "owner", "admin_verified"):
            confidence = "source"
        conn.execute(
            """
            INSERT INTO pg_field_sources (pg_id, field_name, source_name, source_url, confidence, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(pg_id, field_name) DO UPDATE SET
                source_name = excluded.source_name,
                source_url = excluded.source_url,
                confidence = excluded.confidence,
                fetched_at = excluded.fetched_at
            """,
            (pg_id, field_name, source_name, source_url, confidence, ts),
        )


def purge_demo_data(conn: sqlite3.Connection) -> dict[str, int]:
    """Remove all illustrative demo listings, demo reviews, and fake locality estimates."""
    pg_del = conn.execute("DELETE FROM pgs WHERE is_demo = 1").rowcount
    rv_del = conn.execute("DELETE FROM reviews WHERE is_demo = 1").rowcount
    lm_del = conn.execute("DELETE FROM landmarks WHERE is_demo = 1").rowcount
    conn.execute(
        """
        UPDATE localities
        SET avg_single_est = NULL,
            avg_double_est = NULL,
            avg_triple_est = NULL,
            data_source_note = 'Computed only from real disclosed listings; Not disclosed when insufficient data exists.',
            is_demo = 0
        WHERE is_demo = 1
        """
    )
    conn.commit()
    return {"pgs_removed": pg_del, "reviews_removed": rv_del, "landmarks_removed": lm_del}


def sharing_display_label(count: int | None) -> str:
    labels = {
        1: "Single Occupancy",
        2: "Double Sharing",
        3: "Triple Sharing",
        4: "Four Sharing",
    }
    if count is None:
        return "Not disclosed"
    return labels.get(int(count), f"{int(count)} Sharing")


def compute_pricing(pg: dict[str, Any], rooms: list[dict[str, Any]], selected_sharing: int | None = None) -> dict[str, Any]:
    """
    Transparent Pricing Engine.
    Calculates estimated monthly cost strictly from disclosed mandatory recurring costs.
    Never invents missing values — flags missing/metered components explicitly.
    """
    candidate_rooms = rooms
    if selected_sharing is not None:
        filtered = [r for r in rooms if r.get("sharing_count") == selected_sharing]
        if filtered:
            candidate_rooms = filtered

    priced_rooms = [r for r in candidate_rooms if r.get("monthly_rent") is not None]
    rents = [int(r["monthly_rent"]) for r in priced_rooms]
    min_rent = min(rents) if rents else None
    max_rent = max(rents) if rents else None
    base_room = min(priced_rooms, key=lambda r: (int(r["monthly_rent"]), int(r.get("sharing_count") or 99))) if priced_rooms else None
    base_room_id = int(base_room["id"]) if base_room and base_room.get("id") is not None else None
    base_room_type = base_room.get("room_type") if base_room else None
    base_sharing_count = int(base_room["sharing_count"]) if base_room and base_room.get("sharing_count") is not None else None
    base_sharing_label = sharing_display_label(base_sharing_count) if base_room else None

    missing_items: list[str] = []
    metered_items: list[str] = []
    breakdown: list[dict[str, Any]] = []

    monthly_known_total = 0
    if min_rent is not None:
        monthly_known_total += min_rent
        rent_label = f"Base monthly rent ({base_sharing_label})" if base_sharing_label else "Base monthly rent"
        breakdown.append({
            "key": "rent",
            "label": rent_label,
            "status": "amount",
            "amount": min_rent,
            "display": f"₹{min_rent:,}/mo",
        })
    else:
        missing_items.append("Monthly rent")
        breakdown.append({
            "key": "rent",
            "label": "Base monthly rent",
            "status": "not_disclosed",
            "amount": None,
            "display": "Not disclosed",
        })

    # Food charges
    food_inc = pg.get("food_included")
    food_amt = pg.get("food_charge_monthly")
    if food_inc == 1:
        breakdown.append({
            "key": "food",
            "label": "Food charges",
            "status": "included",
            "amount": 0,
            "display": "Included in rent",
        })
    elif food_inc == 0 and food_amt is not None:
        food_amt_i = int(food_amt)
        if food_amt_i == 0:
            breakdown.append({
                "key": "food",
                "label": "Food charges",
                "status": "not_offered",
                "amount": 0,
                "display": "Food not provided",
            })
        else:
            monthly_known_total += food_amt_i
            breakdown.append({
                "key": "food",
                "label": "Food charges (separate plan)",
                "status": "amount",
                "amount": food_amt_i,
                "display": f"₹{food_amt_i:,}/mo",
            })
    else:
        missing_items.append("Food charges")
        breakdown.append({
            "key": "food",
            "label": "Food charges",
            "status": "not_disclosed",
            "amount": None,
            "display": "Not disclosed",
        })

    # Electricity
    elec_type = pg.get("electricity_charge_type") or "not_disclosed"
    elec_amt = pg.get("electricity_charge_monthly")
    if elec_type == "included":
        breakdown.append({
            "key": "electricity",
            "label": "Electricity",
            "status": "included",
            "amount": 0,
            "display": "Included in rent",
        })
    elif elec_type == "fixed" and elec_amt is not None:
        elec_i = int(elec_amt)
        monthly_known_total += elec_i
        breakdown.append({
            "key": "electricity",
            "label": "Electricity (fixed monthly)",
            "status": "amount",
            "amount": elec_i,
            "display": f"₹{elec_i:,}/mo",
        })
    elif elec_type == "metered":
        metered_items.append("Electricity (as per usage)")
        breakdown.append({
            "key": "electricity",
            "label": "Electricity",
            "status": "metered",
            "amount": None,
            "display": "Extra (as per meter)",
        })
    else:
        missing_items.append("Electricity")
        breakdown.append({
            "key": "electricity",
            "label": "Electricity",
            "status": "not_disclosed",
            "amount": None,
            "display": "Not disclosed",
        })

    # Maintenance
    maint_amt = pg.get("maintenance_monthly")
    if maint_amt is None:
        missing_items.append("Maintenance")
        breakdown.append({
            "key": "maintenance",
            "label": "Maintenance",
            "status": "not_disclosed",
            "amount": None,
            "display": "Not disclosed",
        })
    elif int(maint_amt) == 0:
        breakdown.append({
            "key": "maintenance",
            "label": "Maintenance",
            "status": "included",
            "amount": 0,
            "display": "Included in rent",
        })
    else:
        maint_i = int(maint_amt)
        monthly_known_total += maint_i
        breakdown.append({
            "key": "maintenance",
            "label": "Maintenance",
            "status": "amount",
            "amount": maint_i,
            "display": f"₹{maint_i:,}/mo",
        })

    # Laundry
    laundry_amt = pg.get("laundry_monthly")
    if laundry_amt is None:
        missing_items.append("Laundry")
        breakdown.append({
            "key": "laundry",
            "label": "Laundry",
            "status": "not_disclosed",
            "amount": None,
            "display": "Not disclosed",
        })
    elif int(laundry_amt) == 0:
        breakdown.append({
            "key": "laundry",
            "label": "Laundry",
            "status": "included",
            "amount": 0,
            "display": "Included in rent",
        })
    else:
        laundry_i = int(laundry_amt)
        monthly_known_total += laundry_i
        breakdown.append({
            "key": "laundry",
            "label": "Laundry",
            "status": "amount",
            "amount": laundry_i,
            "display": f"₹{laundry_i:,}/mo",
        })

    # Other mandatory recurring (incl. Wi-Fi charge when separately disclosed)
    wifi_amt = pg.get("wifi_charge_monthly")
    if wifi_amt is not None and int(wifi_amt) > 0:
        wifi_i = int(wifi_amt)
        monthly_known_total += wifi_i
        breakdown.append({
            "key": "wifi",
            "label": "Wi-Fi charges",
            "status": "amount",
            "amount": wifi_i,
            "display": f"₹{wifi_i:,}/mo",
        })
    elif wifi_amt is not None and int(wifi_amt) == 0:
        breakdown.append({
            "key": "wifi",
            "label": "Wi-Fi charges",
            "status": "included",
            "amount": 0,
            "display": "Included in rent",
        })

    other_amt = pg.get("other_recurring_monthly")
    other_lbl = (pg.get("other_recurring_label") or "Other mandatory charges").strip()
    if other_amt is not None and int(other_amt) > 0:
        other_i = int(other_amt)
        monthly_known_total += other_i
        breakdown.append({
            "key": "other_recurring",
            "label": other_lbl,
            "status": "amount",
            "amount": other_i,
            "display": f"₹{other_i:,}/mo",
        })

    is_partial = len(missing_items) > 0 or len(metered_items) > 0
    has_sufficient_data = min_rent is not None and len(missing_items) <= 2

    total_recurring_fields = 5
    disclosed_recurring_count = max(0, total_recurring_fields - len(missing_items))

    return {
        "min_rent": min_rent,
        "max_rent": max_rent,
        "base_room_id": base_room_id,
        "base_room_type": base_room_type,
        "base_sharing_count": base_sharing_count,
        "base_sharing_label": base_sharing_label,
        "estimated_monthly_total": monthly_known_total if has_sufficient_data else None,
        "known_monthly_subtotal": monthly_known_total if min_rent is not None else None,
        "is_partial": is_partial,
        "missing_items": missing_items,
        "metered_items": metered_items,
        "breakdown": breakdown,
        "security_deposit": int(pg["security_deposit"]) if pg.get("security_deposit") is not None else None,
        "one_time_charges": int(pg["one_time_charges"]) if pg.get("one_time_charges") is not None else None,
        "one_time_charges_note": pg.get("one_time_charges_note") or None,
        "optional_charges_note": pg.get("optional_charges_note") or None,
        "disclosed_recurring_count": disclosed_recurring_count,
        "total_recurring_fields": total_recurring_fields,
        "transparency_score": round((disclosed_recurring_count / total_recurring_fields) * 100),
    }


def add_property_contact(
    conn: sqlite3.Connection,
    pg_id: int,
    contact_type: str,
    value: str,
    *,
    label: str | None = None,
    source_name: str | None = None,
    source_url: str | None = None,
    confirmation_status: str = "unconfirmed",
) -> None:
    clean_val = (value or "").strip()
    if not clean_val or contact_type not in ("phone", "whatsapp", "email", "website"):
        return
    if confirmation_status not in ("unconfirmed", "confirmed", "rejected"):
        confirmation_status = "unconfirmed"
    now = utc_now_iso()
    conn.execute(
        """
        INSERT OR IGNORE INTO property_contacts
            (pg_id, contact_type, value, label, source_name, source_url, confirmation_status, confirmed_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (pg_id, contact_type, clean_val, label, source_name, source_url, confirmation_status, now if confirmation_status == "confirmed" else None, now),
    )


def log_verification_record(
    conn: sqlite3.Connection,
    pg_id: int,
    verification_status: str,
    *,
    method: str | None = None,
    evidence: str | None = None,
    admin_notes: str | None = None,
    verified_by_user_id: int | None = None,
) -> None:
    if verification_status not in VERIFICATION_STATUSES:
        return
    conn.execute(
        """
        INSERT INTO verification_records (pg_id, verification_status, method, evidence, admin_notes, verified_by_user_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (pg_id, verification_status, method, evidence, admin_notes, verified_by_user_id, utc_now_iso()),
    )


def seed_reference_data(conn: sqlite3.Connection) -> None:
    """Seed amenities, real Bengaluru localities, and real Bengaluru landmarks (never fake PGs)."""
    conn.executemany(
        "INSERT OR IGNORE INTO amenities (slug, label, category, icon, active) VALUES (?, ?, ?, ?, 1)",
        AMENITY_SEED,
    )

    real_note = "Averages computed only from real disclosed listings; 'Not disclosed' when insufficient data exists."
    for name, lat, lng, desc in BENGALURU_LOCALITIES:
        conn.execute(
            """
            INSERT OR IGNORE INTO localities
                (city, name, lat, lng, avg_single_est, avg_double_est, avg_triple_est, description, data_source_note, is_demo)
            VALUES ('Bengaluru', ?, ?, ?, NULL, NULL, NULL, ?, ?, 0)
            """,
            (name, lat, lng, desc, real_note),
        )

    # Always ensure authoritative AIT (Soladevanahalli) landmark exists with exact OSM coordinates
    ait_row = conn.execute(
        "SELECT id FROM landmarks WHERE city='Bengaluru' AND name = ?",
        (AIT_CAMPUS_FULL_NAME,),
    ).fetchone()
    if not ait_row:
        conn.execute(
            """
            INSERT INTO landmarks (city, name, type, locality, lat, lng, is_demo)
            VALUES ('Bengaluru', ?, 'college', 'Soladevanahalli', ?, ?, 0)
            """,
            (AIT_CAMPUS_FULL_NAME, AIT_CAMPUS_LAT, AIT_CAMPUS_LNG),
        )

    existing_lms = conn.execute("SELECT COUNT(*) FROM landmarks WHERE is_demo = 0").fetchone()[0]
    if existing_lms <= 1:
        for name, lm_type, locality, lat, lng in BENGALURU_LANDMARKS:
            if not conn.execute("SELECT 1 FROM landmarks WHERE city='Bengaluru' AND name=?", (name,)).fetchone():
                conn.execute(
                    """
                    INSERT INTO landmarks (city, name, type, locality, lat, lng, is_demo)
                    VALUES ('Bengaluru', ?, ?, ?, ?, ?, 0)
                    """,
                    (name, lm_type, locality, lat, lng),
                )

    # Optional production admin bootstrap from environment variables (never hardcoded password)
    admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    admin_pw = os.environ.get("ADMIN_PASSWORD", "").strip()
    if admin_email and len(admin_pw) >= 8:
        if not conn.execute("SELECT 1 FROM users WHERE LOWER(email) = ?", (admin_email,)).fetchone():
            pw_hash, salt = hash_password(admin_pw)
            now = utc_now_iso()
            conn.execute(
                """
                INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
                VALUES ('Namma Stay Admin', ?, ?, ?, 'admin', 1, 0, 'Bengaluru', '{}', 'active', ?, ?)
                """,
                (admin_email, pw_hash, salt, now, now),
            )

    conn.commit()


def seed_database(conn: sqlite3.Connection, *, include_demo: bool | None = None) -> None:
    """
    Always seeds real Bengaluru reference data.
    Seeds illustrative demo PGs & accounts ONLY when DEMO_MODE=true (or include_demo=True).
    """
    seed_reference_data(conn)

    if include_demo is None:
        include_demo = os.environ.get("DEMO_MODE", "false").lower() == "true"

    if not include_demo:
        return

    existing_pgs = conn.execute("SELECT COUNT(*) FROM pgs").fetchone()[0]
    if existing_pgs > 0:
        return

    now = utc_now_iso()
    days_ago = lambda d: (datetime.now(timezone.utc) - timedelta(days=d)).replace(microsecond=0).isoformat()

    # Demo accounts (only created when DEMO_MODE=true)
    demo_users = [
        ("Priya Nair (Demo)", "priya.demo@nammastay.example", "+919000000011", "DemoPass#123", "user", 1, 1),
        ("Arjun Rao (Demo Owner)", "owner.demo@nammastay.example", "+919000000022", "OwnerPass#123", "owner", 1, 1),
        ("Namma Stay Admin (Demo)", "admin.demo@nammastay.example", "+919000000099", "AdminPass#123", "admin", 1, 1),
    ]
    user_ids: dict[str, int] = {}
    for name, email, phone, pw, role, ev, pv in demo_users:
        row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if row:
            user_ids[role] = row["id"]
            continue
        pw_hash, salt = hash_password(pw)
        cur = conn.execute(
            """
            INSERT INTO users (name, email, phone, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Bengaluru', ?, 'active', ?, ?)
            """,
            (
                name, email, phone, pw_hash, salt, role, ev, pv,
                json.dumps({"preferred_city": "Bengaluru", "demo_account": True}),
                days_ago(30), now,
            ),
        )
        user_ids[role] = cur.lastrowid

    owner_id = user_ids["owner"]

    # Clearly labeled illustrative demo records (development DEMO_MODE only)
    demo_pgs = [
        {
            "slug": "banyan-courtyard-coliving-demo",
            "name": "Banyan Courtyard Co-Living (Demo)",
            "locality": "Koramangala",
            "address": "Demo Address: 4th Block, Koramangala, Bengaluru (Illustrative only)",
            "lat": 12.9362,
            "lng": 77.6254,
            "description": "Illustrative demo co-living residence showcasing full transparent monthly cost disclosure.",
            "gender_category": "unisex",
            "food_included": 1,
            "food_notes": "Homestyle breakfast & dinner daily (demo schedule).",
            "meals_breakfast": 1, "meals_lunch": 1, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 1,
            "food_charge_monthly": 0,
            "electricity_charge_type": "fixed",
            "electricity_charge_monthly": 600,
            "maintenance_monthly": 500,
            "laundry_monthly": 0,
            "security_deposit": 25000,
            "one_time_charges": 1000,
            "one_time_charges_note": "One-time onboarding fee (demo).",
            "optional_charges_note": "Optional car parking ₹1,500/mo (demo).",
            "furnishing": "Fully furnished (demo)",
            "curfew_policy": "No curfew (demo).",
            "visitor_policy": "Day visitors in lobby until 8:00 PM (demo).",
            "refund_policy": "30-day notice period (demo).",
            "rules_text": "Quiet hours 11 PM – 6:30 AM (demo).",
            "is_featured": 1,
            "featured_label": "Demo Sample",
            "verification_status": "physically_verified",
            "verification_notes": "DEMO PREVIEW ONLY — Illustrates how a Physically Verified badge looks on a real listing.",
            "approval_status": "approved",
            "verified_at": days_ago(3),
            "last_updated_at": days_ago(2),
            "images": ["/images/pg-building-exterior.jpg", "/images/pg-single-room.jpg", "/images/pg-common-area.jpg"],
            "amenities": ["wifi", "ac", "laundry", "washing_machine", "parking", "power_backup", "housekeeping", "cctv", "security", "attached_bathroom", "drinking_water", "lift", "common_area"],
            "rooms": [
                ("Single Occupancy (AC)", 1, "ac", "attached", 17500, 10, 2, "Demo availability"),
                ("Double Sharing (Non-AC)", 2, "non_ac", "attached", 11000, 24, 5, "Demo availability"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "common", 8200, 18, 3, "Demo availability"),
            ],
            "reviews": [
                ("Kavya M. (Demo Sample)", 4.6, 4.8, 4.2, 4.9, 4.5, 4.7, 4.5, "Sample demo review illustrating category-wise resident ratings.", "8 months (demo)"),
            ],
        },
        {
            "slug": "palm-grove-womens-pg-demo",
            "name": "Palm Grove Women's PG (Demo)",
            "locality": "Indiranagar",
            "address": "Demo Address: 12th Main, Indiranagar, Bengaluru (Illustrative only)",
            "lat": 12.9765,
            "lng": 77.6416,
            "description": "Illustrative demo girls' PG close to Indiranagar Metro.",
            "gender_category": "girls",
            "food_included": 1,
            "food_notes": "Pure vegetarian menu (demo).",
            "meals_breakfast": 1, "meals_lunch": 0, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 0,
            "food_charge_monthly": 0,
            "electricity_charge_type": "included",
            "electricity_charge_monthly": 0,
            "maintenance_monthly": 0,
            "laundry_monthly": 400,
            "security_deposit": 20000,
            "one_time_charges": 0,
            "one_time_charges_note": "None (demo).",
            "optional_charges_note": "Optional lunch ₹1,800/mo (demo).",
            "furnishing": "Fully furnished (demo)",
            "curfew_policy": "10:30 PM gate entry (demo).",
            "visitor_policy": "Female guests in lounge (demo).",
            "refund_policy": "30-day notice period (demo).",
            "rules_text": "Vegetarian kitchen (demo).",
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "owner_confirmed",
            "verification_notes": "Demo sample: Owner Confirmed status preview.",
            "approval_status": "approved",
            "verified_at": None,
            "last_updated_at": days_ago(5),
            "images": ["/images/pg-double-room.jpg", "/images/pg-common-area.jpg"],
            "amenities": ["wifi", "washing_machine", "power_backup", "housekeeping", "cctv", "security", "attached_bathroom", "drinking_water", "lift", "common_area"],
            "rooms": [
                ("Single Occupancy (Non-AC)", 1, "non_ac", "attached", 16000, 6, 1, "Demo availability"),
                ("Double Sharing (Non-AC)", 2, "non_ac", "attached", 11800, 20, 4, "Demo availability"),
            ],
            "reviews": [],
        },
        {
            "slug": "gulmohar-student-home-jayanagar-demo",
            "name": "Gulmohar Student Home (Demo)",
            "locality": "Jayanagar",
            "address": "Demo Address: 4th Block, Jayanagar, Bengaluru (Illustrative only)",
            "lat": 12.9292,
            "lng": 77.5818,
            "description": "Illustrative listing demonstrating 'Needs Update' and missing cost disclosure.",
            "gender_category": "girls",
            "food_included": None,
            "food_notes": None,
            "meals_breakfast": None, "meals_lunch": None, "meals_dinner": None,
            "veg_available": 1, "non_veg_available": 0,
            "food_charge_monthly": None,
            "electricity_charge_type": "not_disclosed",
            "electricity_charge_monthly": None,
            "maintenance_monthly": None,
            "laundry_monthly": None,
            "security_deposit": 15000,
            "one_time_charges": None,
            "one_time_charges_note": None,
            "optional_charges_note": None,
            "furnishing": "Furnished (demo)",
            "curfew_policy": "9:30 PM (demo).",
            "visitor_policy": "Parents allowed (demo).",
            "refund_policy": None,
            "rules_text": None,
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "needs_update",
            "verification_notes": "Demo sample: Missing recurring cost details.",
            "approval_status": "approved",
            "verified_at": None,
            "last_updated_at": days_ago(68),
            "images": ["/images/pg-building-exterior.jpg"],
            "amenities": ["wifi", "drinking_water", "cctv", "security"],
            "rooms": [
                ("Double Sharing (Non-AC)", 2, "non_ac", "common", 8800, 12, None, "not_disclosed"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "common", 6900, 12, None, "not_disclosed"),
            ],
            "reviews": [],
        },
        {
            "slug": "lakeview-mens-residency-hsr-demo",
            "name": "Lakeview Men's Residency (Demo)",
            "locality": "HSR Layout",
            "address": "Demo Address: Sector 2, HSR Layout, Bengaluru (Illustrative only)",
            "lat": 12.9128,
            "lng": 77.6435,
            "description": "Illustrative demo boys' PG in HSR Layout.",
            "gender_category": "boys",
            "food_included": 1,
            "food_notes": "Breakfast & dinner (demo).",
            "meals_breakfast": 1, "meals_lunch": 0, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 1,
            "food_charge_monthly": 0,
            "electricity_charge_type": "metered",
            "electricity_charge_monthly": None,
            "maintenance_monthly": 300,
            "laundry_monthly": None,
            "security_deposit": 18000,
            "one_time_charges": None,
            "one_time_charges_note": None,
            "optional_charges_note": None,
            "furnishing": "Semi-furnished (demo)",
            "curfew_policy": "No curfew (demo).",
            "visitor_policy": None,
            "refund_policy": "30-day notice (demo).",
            "rules_text": None,
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "source_listed",
            "verification_notes": "Demo sample: Source Listed status preview.",
            "approval_status": "approved",
            "verified_at": None,
            "last_updated_at": days_ago(9),
            "images": ["/images/pg-single-room.jpg"],
            "amenities": ["wifi", "parking", "power_backup", "cctv", "security", "drinking_water"],
            "rooms": [
                ("Double Sharing (Non-AC)", 2, "non_ac", "attached", 9200, 20, 4, "Demo availability"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "common", 7000, 15, 3, "Demo availability"),
            ],
            "reviews": [],
        },
    ]

    for item in demo_pgs:
        cur = conn.execute(
            """
            INSERT INTO pgs (
                slug, owner_id, name, city, locality, address, lat, lng, description,
                gender_category, food_included, food_notes,
                meals_breakfast, meals_lunch, meals_dinner, veg_available, non_veg_available,
                food_charge_monthly, electricity_charge_type, electricity_charge_monthly,
                maintenance_monthly, laundry_monthly, other_recurring_label, other_recurring_monthly,
                security_deposit, one_time_charges, one_time_charges_note, optional_charges_note,
                furnishing, curfew_policy, visitor_policy, refund_policy, rules_text,
                contact_phone, contact_whatsapp, contact_email, official_website,
                source_name, source_url, source_external_id, source_last_checked_at,
                license_attribution, owner_confirmation_status, geo_validated, geo_validation_note,
                photo_rights_note, is_demo, is_featured, featured_label,
                verification_status, verification_notes, approval_status, verified_at,
                images_json, last_updated_at, created_at
            ) VALUES (
                ?, ?, ?, 'Bengaluru', ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, NULL, NULL,
                ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                NULL, NULL, NULL, NULL,
                'Demo Seed (Development Only)', NULL, ?, ?,
                'Illustrative demo data — not a real property', 'unconfirmed', 1, 'Demo Bengaluru coordinates',
                'Demo local preview photo', 1, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?
            )
            """,
            (
                item["slug"], owner_id, item["name"], item["locality"],
                item["address"], item["lat"], item["lng"], item["description"],
                item["gender_category"], item["food_included"], item["food_notes"],
                item["meals_breakfast"], item["meals_lunch"], item["meals_dinner"],
                item["veg_available"], item["non_veg_available"],
                item["food_charge_monthly"], item["electricity_charge_type"],
                item["electricity_charge_monthly"], item["maintenance_monthly"],
                item["laundry_monthly"], item["security_deposit"],
                item["one_time_charges"], item["one_time_charges_note"],
                item["optional_charges_note"], item["furnishing"],
                item["curfew_policy"], item["visitor_policy"], item["refund_policy"],
                item["rules_text"], f"demo:{item['slug']}", now,
                item["is_featured"], item["featured_label"],
                item["verification_status"], item["verification_notes"],
                item["approval_status"], item["verified_at"],
                json.dumps(item["images"]), item["last_updated_at"], days_ago(30),
            ),
        )
        pg_id = cur.lastrowid
        for r_type, sharing, ac, bath, rent, total, avail, avail_status in item["rooms"]:
            conn.execute(
                """
                INSERT INTO pg_rooms (pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, total_beds, available_beds, availability_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pg_id, r_type, sharing, ac, bath, rent, total, avail, avail_status),
            )
        for slug in item["amenities"]:
            conn.execute("INSERT OR IGNORE INTO pg_amenities (pg_id, amenity_slug) VALUES (?, ?)", (pg_id, slug))
        for r_name, overall, clean, food, safe, staff, fac, val, comment, dur in item["reviews"]:
            conn.execute(
                """
                INSERT INTO reviews (pg_id, user_id, reviewer_name, overall_rating, cleanliness, food_quality, safety, staff_behaviour, facilities, value_for_money, comment, stay_duration, status, is_demo, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'approved', 1, ?)
                """,
                (pg_id, user_ids["user"], r_name, overall, clean, food, safe, staff, fac, val, comment, dur, days_ago(8)),
            )

    conn.execute(
        "INSERT INTO audit_logs (actor_user_id, action, target_type, target_id, details, created_at) VALUES (?, 'seed_demo_data', 'system', 0, 'Initialized development demo listings (DEMO_MODE=true)', ?)",
        (user_ids["admin"], now),
    )
    conn.commit()


def _bool_or_none(val: Any) -> bool | None:
    if val is None:
        return None
    return bool(val)


def hydrate_pg(
    conn: sqlite3.Connection,
    row: sqlite3.Row | dict[str, Any],
    *,
    include_details: bool = False,
    include_internal_verification: bool = False,
    landmark_lat: float | None = None,
    landmark_lng: float | None = None,
    landmark_name: str | None = None,
    selected_sharing: int | None = None,
    favorite_ids: set[int] | None = None,
) -> dict[str, Any]:
    pg = dict(row)
    pg_id = pg["id"]
    pg["images"] = json.loads(pg.pop("images_json", "[]") or "[]")
    pg["is_demo"] = bool(pg.get("is_demo"))
    pg["is_featured"] = bool(pg.get("is_featured"))
    pg["geo_validated"] = bool(pg.get("geo_validated"))
    pg["near_ait"] = bool(pg.get("near_ait"))
    pg["distance_from_ait_km"] = round(float(pg["distance_from_ait_km"]), 2) if pg.get("distance_from_ait_km") is not None else distance_from_ait_km(pg.get("lat"), pg.get("lng"))
    if pg.get("near_ait") is False and pg["distance_from_ait_km"] is not None and pg["distance_from_ait_km"] <= AIT_RADIUS_KM:
        pg["near_ait"] = True
    pg["meals_breakfast"] = _bool_or_none(pg.get("meals_breakfast"))
    pg["meals_lunch"] = _bool_or_none(pg.get("meals_lunch"))
    pg["meals_dinner"] = _bool_or_none(pg.get("meals_dinner"))
    pg["veg_available"] = _bool_or_none(pg.get("veg_available"))
    pg["non_veg_available"] = _bool_or_none(pg.get("non_veg_available"))
    pg["kitchen_available"] = _bool_or_none(pg.get("kitchen_available"))
    pg["state"] = pg.get("state") or "Karnataka"

    rooms = [
        dict(r)
        for r in conn.execute(
            "SELECT id, pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, security_deposit, furnishing, total_beds, available_beds, availability_status FROM pg_rooms WHERE pg_id = ? ORDER BY sharing_count ASC, monthly_rent ASC",
            (pg_id,),
        ).fetchall()
    ]
    amenities = [
        dict(a)
        for a in conn.execute(
            """
            SELECT a.slug, a.label, a.category, a.icon
            FROM pg_amenities pa
            JOIN amenities a ON a.slug = pa.amenity_slug
            WHERE pa.pg_id = ? AND a.active = 1
            ORDER BY a.category, a.label
            """,
            (pg_id,),
        ).fetchall()
    ]

    rating_row = conn.execute(
        """
        SELECT
            COUNT(*) AS review_count,
            ROUND(AVG(overall_rating), 1) AS avg_overall,
            ROUND(AVG(cleanliness), 1) AS avg_cleanliness,
            ROUND(AVG(food_quality), 1) AS avg_food_quality,
            ROUND(AVG(safety), 1) AS avg_safety,
            ROUND(AVG(staff_behaviour), 1) AS avg_staff_behaviour,
            ROUND(AVG(facilities), 1) AS avg_facilities,
            ROUND(AVG(value_for_money), 1) AS avg_value_for_money,
            SUM(CASE WHEN is_demo = 1 THEN 1 ELSE 0 END) AS demo_review_count
        FROM reviews
        WHERE pg_id = ? AND status = 'approved'
        """,
        (pg_id,),
    ).fetchone()

    pricing = compute_pricing(pg, rooms, selected_sharing=selected_sharing)

    pg["rooms"] = rooms
    pg["sharing_options"] = sorted({int(r["sharing_count"]) for r in rooms if r.get("sharing_count") is not None})
    pg["amenities"] = amenities
    pg["amenity_slugs"] = [a["slug"] for a in amenities]
    pg["pricing"] = pricing
    pg["is_favorite"] = (pg_id in favorite_ids) if favorite_ids is not None else False
    pg["ratings"] = {
        "count": int(rating_row["review_count"] or 0),
        "demo_count": int(rating_row["demo_review_count"] or 0),
        "overall": rating_row["avg_overall"],
        "cleanliness": rating_row["avg_cleanliness"],
        "food_quality": rating_row["avg_food_quality"],
        "safety": rating_row["avg_safety"],
        "staff_behaviour": rating_row["avg_staff_behaviour"],
        "facilities": rating_row["avg_facilities"],
        "value_for_money": rating_row["avg_value_for_money"],
    }

    if landmark_lat is not None and landmark_lng is not None:
        pg["distance_km"] = haversine_km(pg["lat"], pg["lng"], landmark_lat, landmark_lng)
        pg["distance_from"] = landmark_name
    else:
        pg["distance_km"] = None
        pg["distance_from"] = None

    # Pull confirmed AND explicitly consented contacts strictly from property_contacts
    # (never expose unconfirmed or unconsented phone, WhatsApp, or email values publicly!)
    confirmed_rows = conn.execute(
        "SELECT contact_type, value FROM property_contacts WHERE pg_id = ? AND confirmation_status = 'confirmed' AND consent_to_publish = 1 ORDER BY id ASC",
        (pg_id,),
    ).fetchall()
    confirmed_phone = next((r["value"] for r in confirmed_rows if r["contact_type"] == "phone"), None)
    confirmed_wa = next((r["value"] for r in confirmed_rows if r["contact_type"] == "whatsapp"), None)
    confirmed_email = next((r["value"] for r in confirmed_rows if r["contact_type"] == "email"), None)
    # Only surface property_contacts websites when both confirmed AND explicitly consented for publication.
    # Legitimately published pg.official_website links remain preserved unless GOV-A2 changes source-URL policy.
    confirmed_web_row = conn.execute(
        "SELECT value FROM property_contacts WHERE pg_id = ? AND contact_type = 'website' AND confirmation_status = 'confirmed' AND consent_to_publish = 1 ORDER BY id ASC LIMIT 1",
        (pg_id,),
    ).fetchone()
    confirmed_web = confirmed_web_row["value"] if confirmed_web_row else None

    if not include_internal_verification:
        pg["verification_notes"] = None

    pub_consent = bool(pg.get("publish_contact_consent"))
    pg["confirmed_phone"] = confirmed_phone
    pg["confirmed_whatsapp"] = confirmed_wa
    pg["confirmed_email"] = confirmed_email
    pg["confirmed_website"] = confirmed_web or pg.get("official_website")
    pg["has_confirmed_phone"] = bool(confirmed_phone)
    pg["has_confirmed_whatsapp"] = bool(confirmed_wa)
    # Apply the same explicit publication-consent rule consistently to OSM and non-OSM listings
    pg["contact_phone"] = confirmed_phone if confirmed_phone else (pg.get("contact_phone") if pub_consent else None)
    pg["contact_whatsapp"] = confirmed_wa if confirmed_wa else (pg.get("contact_whatsapp") if pub_consent else None)
    pg["contact_email"] = confirmed_email if confirmed_email else (pg.get("contact_email") if pub_consent else None)
    pg["contact_available"] = bool(
        pg.get("contact_phone")
        or pg.get("contact_whatsapp")
        or pg.get("contact_email")
        or pg.get("official_website")
    )

    # Active authorized images from property_images (only owner_submitted or licensed shown publicly)
    auth_imgs = [
        dict(im)
        for im in conn.execute(
            "SELECT id, image_url, category, rights_status, source_name, attribution FROM property_images WHERE pg_id = ? AND is_active = 1 AND rights_status IN ('owner_submitted', 'licensed') ORDER BY id ASC",
            (pg_id,),
        ).fetchall()
    ]
    if auth_imgs:
        pg["images"] = [im["image_url"] for im in auth_imgs]
        pg["authorized_images"] = auth_imgs
    else:
        pg["authorized_images"] = []

    fs_count = conn.execute("SELECT COUNT(*) FROM pg_field_sources WHERE pg_id = ?", (pg_id,)).fetchone()[0]
    pg["field_source_count"] = int(fs_count)

    if include_details:
        pg["field_sources"] = [
            dict(fs)
            for fs in conn.execute(
                "SELECT field_name, source_name, source_url, confidence, fetched_at FROM pg_field_sources WHERE pg_id = ? ORDER BY field_name ASC",
                (pg_id,),
            ).fetchall()
        ]
        if include_internal_verification:
            pg["verification_history"] = [
                dict(vr)
                for vr in conn.execute(
                    "SELECT verification_status, method, evidence, admin_notes, created_at FROM verification_records WHERE pg_id = ? ORDER BY id DESC LIMIT 20",
                    (pg_id,),
                ).fetchall()
            ]
            pg["field_verifications"] = [
                dict(fv)
                for fv in conn.execute(
                    "SELECT field_name, verified_value, verification_status, method, verified_at, notes FROM field_verifications WHERE pg_id = ? ORDER BY field_name ASC",
                    (pg_id,),
                ).fetchall()
            ]
        ps_cols = (
            "source_name, source_type, source_url, advertised_rent_note, collected_at, notes"
            if include_internal_verification
            else "source_name, source_type, source_url, advertised_rent_note, collected_at"
        )
        pg["property_sources"] = [
            dict(ps)
            for ps in conn.execute(
                f"SELECT {ps_cols} FROM property_sources WHERE pg_id = ? ORDER BY id DESC",
                (pg_id,),
            ).fetchall()
        ]

        reviews = [
            dict(rv)
            for rv in conn.execute(
                """
                SELECT id, pg_id, reviewer_name, overall_rating, cleanliness, food_quality, safety,
                       staff_behaviour, facilities, value_for_money, comment, stay_duration, is_demo, created_at
                FROM reviews
                WHERE pg_id = ? AND status = 'approved'
                ORDER BY created_at DESC
                """,
                (pg_id,),
            ).fetchall()
        ]
        for rv in reviews:
            rv["is_demo"] = bool(rv["is_demo"])
        pg["reviews"] = reviews

        landmarks = [
            dict(lm)
            for lm in conn.execute(
                "SELECT id, city, name, type, locality, lat, lng, is_demo FROM landmarks WHERE city = ?",
                (pg["city"],),
            ).fetchall()
        ]
        for lm in landmarks:
            lm["is_demo"] = bool(lm["is_demo"])
            lm["distance_km"] = haversine_km(pg["lat"], pg["lng"], lm["lat"], lm["lng"])
            lm["distance_note"] = "Straight-line estimate"
        landmarks.sort(key=lambda x: x["distance_km"])
        pg["nearby_landmarks"] = landmarks[:8]

        loc_row = conn.execute(
            "SELECT * FROM localities WHERE city = ? AND name = ?",
            (pg["city"], pg["locality"]),
        ).fetchone()
        pg["locality_insight"] = dict(loc_row) if loc_row else None

    return pg
