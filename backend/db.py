"""
Namma Stay — SQLite Database Layer, Pricing Engine, Distance Utilities & Demo Seed Data.
Zero external dependencies (Python 3.10+ standard library only).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
IS_VERCEL = bool(os.environ.get("VERCEL"))
DATA_DIR = Path("/tmp/namma_stay_data") if IS_VERCEL else (BASE_DIR / "data")
UPLOADS_DIR = Path("/tmp/namma_stay_uploads") if IS_VERCEL else (BASE_DIR / "frontend" / "uploads")
DEFAULT_DB_PATH = Path(os.environ.get("SQLITE_DB_PATH", str(DATA_DIR / "namma_stay.db")))
_DB_READY_PATHS: set[str] = set()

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
    ("lift", "Lift", "Building", "arrow-up"),
    ("gym", "Gym", "Lifestyle", "dumbbell"),
    ("common_area", "Common area", "Lifestyle", "sofa"),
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


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "pg-listing"


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(r * c, 2)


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
    """Initialize schema & seed demo data once per DB path (Vercel cold-start safe)."""
    path = db_path or Path(os.environ.get("SQLITE_DB_PATH", str(DEFAULT_DB_PATH)))
    key = str(path.resolve()) if path.exists() else str(path)
    if key in _DB_READY_PATHS and path.exists():
        return
    conn = get_connection(path)
    try:
        init_schema(conn)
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
            role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user', 'owner', 'admin')),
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
            is_demo INTEGER NOT NULL DEFAULT 1,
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
            is_demo INTEGER NOT NULL DEFAULT 1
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
            city TEXT NOT NULL,
            locality TEXT NOT NULL,
            address TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            description TEXT NOT NULL,
            gender_category TEXT NOT NULL CHECK(gender_category IN ('boys', 'girls', 'unisex')),
            food_included INTEGER,
            food_notes TEXT,
            meals_breakfast INTEGER NOT NULL DEFAULT 0,
            meals_lunch INTEGER NOT NULL DEFAULT 0,
            meals_dinner INTEGER NOT NULL DEFAULT 0,
            veg_available INTEGER NOT NULL DEFAULT 0,
            non_veg_available INTEGER NOT NULL DEFAULT 0,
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
            is_demo INTEGER NOT NULL DEFAULT 0,
            is_featured INTEGER NOT NULL DEFAULT 0,
            featured_label TEXT,
            verification_status TEXT NOT NULL DEFAULT 'pending'
                CHECK(verification_status IN ('verified', 'owner_provided', 'pending', 'needs_update')),
            verification_notes TEXT,
            approval_status TEXT NOT NULL DEFAULT 'pending'
                CHECK(approval_status IN ('approved', 'pending', 'rejected', 'suspended')),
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
            ac_type TEXT NOT NULL CHECK(ac_type IN ('ac', 'non_ac', 'both')),
            bathroom_type TEXT NOT NULL CHECK(bathroom_type IN ('attached', 'common', 'both')),
            monthly_rent INTEGER NOT NULL,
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
        CREATE INDEX IF NOT EXISTS idx_pg_rooms_pg ON pg_rooms(pg_id);
        CREATE INDEX IF NOT EXISTS idx_reviews_pg ON reviews(pg_id, status);
        CREATE INDEX IF NOT EXISTS idx_landmarks_city ON landmarks(city, type);
        CREATE INDEX IF NOT EXISTS idx_otp_phone ON otp_requests(phone, created_at);
        """
    )
    conn.commit()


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

    # Other mandatory recurring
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


def seed_database(conn: sqlite3.Connection) -> None:
    """Populate schema with clearly labeled demo data on first run only."""
    existing_amenities = conn.execute("SELECT COUNT(*) FROM amenities").fetchone()[0]
    if existing_amenities == 0:
        conn.executemany(
            "INSERT OR IGNORE INTO amenities (slug, label, category, icon, active) VALUES (?, ?, ?, ?, 1)",
            AMENITY_SEED,
        )

    existing_pgs = conn.execute("SELECT COUNT(*) FROM pgs").fetchone()[0]
    if existing_pgs > 0:
        conn.commit()
        return

    now = utc_now_iso()
    days_ago = lambda d: (datetime.now(timezone.utc) - timedelta(days=d)).replace(microsecond=0).isoformat()

    # Demo accounts (clearly documented sandbox credentials)
    demo_users = [
        ("Priya Nair (Demo)", "priya.demo@nammastay.example", "+919000000011", "DemoPass#123", "user", 1, 1),
        ("Arjun Rao (Demo Owner)", "owner.demo@nammastay.example", "+919000000022", "OwnerPass#123", "owner", 1, 1),
        ("Namma Stay Admin (Demo)", "admin.demo@nammastay.example", "+919000000099", "AdminPass#123", "admin", 1, 1),
    ]
    user_ids: dict[str, int] = {}
    for name, email, phone, pw, role, ev, pv in demo_users:
        pw_hash, salt = hash_password(pw)
        cur = conn.execute(
            """
            INSERT INTO users (name, email, phone, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Bengaluru', ?, 'active', ?, ?)
            """,
            (
                name,
                email,
                phone,
                pw_hash,
                salt,
                role,
                ev,
                pv,
                json.dumps({"preferred_city": "Bengaluru", "demo_account": True}),
                days_ago(30),
                now,
            ),
        )
        user_ids[role] = cur.lastrowid

    owner_id = user_ids["owner"]

    # Localities (clearly marked illustrative demo estimates)
    note = "Illustrative demo estimate only — not derived from live market transactions."
    localities = [
        ("Bengaluru", "Koramangala", 12.9352, 77.6245, 16500, 11200, 8400, "Popular hub for startups, cafes, and Christ University students.", note),
        ("Bengaluru", "Indiranagar", 12.9784, 77.6408, 18500, 12500, 9200, "Connected via Purple Line Metro; favoured by working professionals.", note),
        ("Bengaluru", "HSR Layout", 12.9116, 77.6389, 15000, 10200, 7800, "Quiet residential sectors close to Silk Board and Outer Ring Road.", note),
        ("Bengaluru", "BTM Layout", 12.9166, 77.6101, 12800, 8800, 6800, "Budget-friendly locality popular with students and early-career professionals.", note),
        ("Bengaluru", "Electronic City", 12.8456, 77.6603, 11500, 8000, 6200, "Major IT corridor with Phase 1 & Phase 2 tech parks.", note),
        ("Bengaluru", "Whitefield", 12.9698, 77.7499, 14500, 9600, 7200, "ITPL corridor with Purple Line Metro extension access.", note),
        ("Bengaluru", "Jayanagar", 12.9299, 77.5838, 13800, 9400, 7200, "Green, established residential neighbourhood with Green Line Metro.", note),
        ("Bengaluru", "Hebbal", 13.0358, 77.5970, 14000, 9500, 7100, "North Bengaluru corridor near Manyata Tech Park.", note),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO localities (city, name, lat, lng, avg_single_est, avg_double_est, avg_triple_est, description, data_source_note, is_demo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        """,
        localities,
    )

    # Landmarks (colleges, offices, metro, hospitals, markets)
    landmarks = [
        ("Bengaluru", "Christ University (Central Campus)", "college", "Koramangala", 12.9344, 77.6062),
        ("Bengaluru", "RV College of Engineering Area", "college", "Jayanagar", 12.9237, 77.4987),
        ("Bengaluru", "IIIT-B Campus (Electronic City)", "college", "Electronic City", 12.8449, 77.6632),
        ("Bengaluru", "NMIMS Bengaluru (Koramangala)", "college", "Koramangala", 12.9380, 77.6215),
        ("Bengaluru", "Jain University (Jayanagar)", "college", "Jayanagar", 12.9288, 77.5938),
        ("Bengaluru", "Indiranagar Metro Station", "metro", "Indiranagar", 12.9784, 77.6386),
        ("Bengaluru", "Jayanagar Metro Station", "metro", "Jayanagar", 12.9295, 77.5801),
        ("Bengaluru", "Whitefield (Kadugodi) Metro", "metro", "Whitefield", 12.9854, 77.7460),
        ("Bengaluru", "Rashtreeya Vidyalaya Road Metro", "metro", "Jayanagar", 12.9212, 77.5801),
        ("Bengaluru", "Manyata Tech Park", "office", "Hebbal", 13.0457, 77.6203),
        ("Bengaluru", "ITPL / International Tech Park", "office", "Whitefield", 12.9850, 77.7365),
        ("Bengaluru", "Infosys Campus (E-City Phase 1)", "office", "Electronic City", 12.8498, 77.6634),
        ("Bengaluru", "RMZ Ecoworld Corridor (Bellandur)", "office", "HSR Layout", 12.9213, 77.6812),
        ("Bengaluru", "Sony World Signal Business Hub", "office", "Koramangala", 12.9367, 77.6285),
        ("Bengaluru", "St. John's Hospital", "hospital", "Koramangala", 12.9298, 77.6205),
        ("Bengaluru", "Manipal Hospital (HAL Airport Rd)", "hospital", "Indiranagar", 12.9592, 77.6480),
        ("Bengaluru", "HSR BDA Complex Market", "market", "HSR Layout", 12.9121, 77.6386),
    ]
    conn.executemany(
        """
        INSERT INTO landmarks (city, name, type, locality, lat, lng, is_demo)
        VALUES (?, ?, ?, ?, ?, ?, 1)
        """,
        landmarks,
    )

    demo_pgs = [
        {
            "slug": "banyan-courtyard-coliving-demo",
            "name": "Banyan Courtyard Co-Living (Demo)",
            "city": "Bengaluru",
            "locality": "Koramangala",
            "address": "Demo Address: 4th Block, Near 80ft Road, Koramangala, Bengaluru (Illustrative listing)",
            "lat": 12.9362,
            "lng": 77.6254,
            "description": "Illustrative demo co-living residence showcasing full transparent monthly cost disclosure. Designed around quiet study corners, high-speed Wi-Fi, and walkable access to Koramangala offices and colleges.",
            "gender_category": "unisex",
            "food_included": 1,
            "food_notes": "Homestyle breakfast & dinner daily; lunch packed on weekdays (demo schedule).",
            "meals_breakfast": 1, "meals_lunch": 1, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 1,
            "food_charge_monthly": 0,
            "electricity_charge_type": "fixed",
            "electricity_charge_monthly": 600,
            "maintenance_monthly": 500,
            "laundry_monthly": 0,
            "other_recurring_label": None,
            "other_recurring_monthly": None,
            "security_deposit": 25000,
            "one_time_charges": 1000,
            "one_time_charges_note": "One-time onboarding & key card fee (demo).",
            "optional_charges_note": "Dedicated covered car parking ₹1,500/mo (optional). AC upgrade varies by room.",
            "furnishing": "Fully furnished (bed, mattress, wardrobe, study desk, chair)",
            "curfew_policy": "No curfew for residents; biometric entry after 11:00 PM.",
            "visitor_policy": "Day visitors allowed in common lounge until 8:00 PM with reception entry.",
            "refund_policy": "30-day prior notice required; deposit refunded within 15 working days (demo policy).",
            "rules_text": "No smoking inside rooms. Quiet hours 11:00 PM – 6:30 AM. Guests must register at front desk.",
            "is_featured": 1,
            "featured_label": "Demo Featured Preview",
            "verification_status": "verified",
            "verification_notes": "DEMO PREVIEW ONLY — Illustrates how a completed verification badge and notes appear on a real Namma Stay listing.",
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
                ("Kavya M. (Demo Sample)", 4.6, 4.8, 4.2, 4.9, 4.5, 4.7, 4.5, "Sample demo review illustrating how category-wise resident feedback is structured. Real resident reviews will replace demo data after launch.", "8 months (demo)"),
            ],
        },
        {
            "slug": "palm-grove-womens-pg-demo",
            "name": "Palm Grove Women's PG (Demo)",
            "city": "Bengaluru",
            "locality": "Indiranagar",
            "address": "Demo Address: 12th Main Corridor, Near Metro, Indiranagar, Bengaluru (Illustrative listing)",
            "lat": 12.9765,
            "lng": 77.6416,
            "description": "Illustrative demo girls' PG close to Indiranagar Purple Line Metro. Focuses on 24×7 security, CCTV coverage, vegetarian meals, and well-lit residential access.",
            "gender_category": "girls",
            "food_included": 1,
            "food_notes": "Pure vegetarian South & North Indian menu; Sunday special lunch (demo).",
            "meals_breakfast": 1, "meals_lunch": 0, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 0,
            "food_charge_monthly": 0,
            "electricity_charge_type": "included",
            "electricity_charge_monthly": 0,
            "maintenance_monthly": 0,
            "laundry_monthly": 400,
            "other_recurring_label": None,
            "other_recurring_monthly": None,
            "security_deposit": 20000,
            "one_time_charges": 0,
            "one_time_charges_note": "No onboarding fee disclosed (demo).",
            "optional_charges_note": "Optional weekday lunch tiffin ₹1,800/mo.",
            "furnishing": "Fully furnished with individual cupboards and bedside lamp",
            "curfew_policy": "10:30 PM gate entry; late entry with prior warden intimation.",
            "visitor_policy": "Female guests allowed in common area only; no overnight visitors.",
            "refund_policy": "One calendar month notice period (demo policy).",
            "rules_text": "Strict vegetarian kitchen. Respect quiet study hours after 10:30 PM.",
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "owner_provided",
            "verification_notes": "Demo sample: Details entered by owner; physical verification visit not yet completed.",
            "approval_status": "approved",
            "verified_at": None,
            "last_updated_at": days_ago(5),
            "images": ["/images/pg-double-room.jpg", "/images/pg-common-area.jpg", "/images/pg-building-exterior.jpg"],
            "amenities": ["wifi", "washing_machine", "power_backup", "housekeeping", "cctv", "security", "attached_bathroom", "drinking_water", "lift", "common_area"],
            "rooms": [
                ("Single Occupancy (Non-AC)", 1, "non_ac", "attached", 16000, 6, 1, "Demo availability"),
                ("Double Sharing (Non-AC)", 2, "non_ac", "attached", 11800, 20, 4, "Demo availability"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "common", 9000, 12, 2, "Demo availability"),
            ],
            "reviews": [
                ("Ananya S. (Demo Sample)", 4.4, 4.6, 4.0, 4.9, 4.3, 4.3, 4.2, "Sample demo review showing safety, food, and value rating breakdowns. Not a real verified review.", "6 months (demo)"),
            ],
        },
        {
            "slug": "lakeview-mens-residency-demo",
            "name": "Lakeview Men's Residency (Demo)",
            "city": "Bengaluru",
            "locality": "HSR Layout",
            "address": "Demo Address: Sector 2, Near Agara Lake Link Road, HSR Layout, Bengaluru (Illustrative listing)",
            "lat": 12.9128,
            "lng": 77.6435,
            "description": "Illustrative demo boys' PG demonstrating partial pricing transparency — electricity is billed as per meter and laundry pricing is marked 'Not disclosed'.",
            "gender_category": "boys",
            "food_included": 1,
            "food_notes": "Breakfast & dinner on weekdays; 3 meals on weekends (demo).",
            "meals_breakfast": 1, "meals_lunch": 0, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 1,
            "food_charge_monthly": 0,
            "electricity_charge_type": "metered",
            "electricity_charge_monthly": None,
            "maintenance_monthly": 300,
            "laundry_monthly": None,
            "other_recurring_label": None,
            "other_recurring_monthly": None,
            "security_deposit": 18000,
            "one_time_charges": None,
            "one_time_charges_note": "Not disclosed",
            "optional_charges_note": "Two-wheeler parking included; car parking availability not disclosed.",
            "furnishing": "Semi-furnished (bed, wardrobe, ceiling fan, study table)",
            "curfew_policy": "No curfew.",
            "visitor_policy": "Not disclosed.",
            "refund_policy": "30-day notice period (demo policy).",
            "rules_text": "Metered electricity split evenly among room occupants.",
            "is_featured": 1,
            "featured_label": "Demo Featured Preview",
            "verification_status": "owner_provided",
            "verification_notes": "Demo sample: Missing laundry charge and one-time fee details; owner requested to update.",
            "approval_status": "approved",
            "verified_at": None,
            "last_updated_at": days_ago(9),
            "images": ["/images/pg-single-room.jpg", "/images/pg-double-room.jpg", "/images/pg-building-exterior.jpg"],
            "amenities": ["wifi", "parking", "power_backup", "housekeeping", "cctv", "security", "attached_bathroom", "common_bathroom", "drinking_water", "gym"],
            "rooms": [
                ("Single Occupancy (Non-AC)", 1, "non_ac", "attached", 13500, 8, 2, "Demo availability"),
                ("Double Sharing (Non-AC)", 2, "non_ac", "attached", 9200, 22, 6, "Demo availability"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "common", 7000, 15, 3, "Demo availability"),
                ("Four Sharing (Non-AC)", 4, "non_ac", "common", 5900, 16, 4, "Demo availability"),
            ],
            "reviews": [],
        },
        {
            "slug": "maple-budget-stays-btm-demo",
            "name": "Maple Budget Stays BTM (Demo)",
            "city": "Bengaluru",
            "locality": "BTM Layout",
            "address": "Demo Address: Stage 2, 16th Main Area, BTM Layout, Bengaluru (Illustrative listing)",
            "lat": 12.9145,
            "lng": 77.6085,
            "description": "Illustrative student-friendly budget PG in BTM Layout with optional separate food plan so residents can compare rent-only vs total monthly expense fairly.",
            "gender_category": "boys",
            "food_included": 0,
            "food_notes": "Food is optional via in-house mess plan (charged separately).",
            "meals_breakfast": 1, "meals_lunch": 1, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 0,
            "food_charge_monthly": 2800,
            "electricity_charge_type": "fixed",
            "electricity_charge_monthly": 450,
            "maintenance_monthly": 250,
            "laundry_monthly": 300,
            "other_recurring_label": None,
            "other_recurring_monthly": None,
            "security_deposit": 12000,
            "one_time_charges": 500,
            "one_time_charges_note": "Registration & ID card fee (demo).",
            "optional_charges_note": "Self-cooking pantry access available on ground floor.",
            "furnishing": "Basic furnished (cot, mattress, wall shelf, shared table)",
            "curfew_policy": "11:00 PM main gate lock; key provided for night-shift residents.",
            "visitor_policy": "Friends allowed in lobby between 9:00 AM and 8:00 PM.",
            "refund_policy": "20-day notice period (demo policy).",
            "rules_text": "No pets. Keep pantry clean after use.",
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "verified",
            "verification_notes": "DEMO PREVIEW ONLY — Shows how a budget PG with separate food charges displays transparent total cost.",
            "approval_status": "approved",
            "verified_at": days_ago(6),
            "last_updated_at": days_ago(4),
            "images": ["/images/pg-double-room.jpg", "/images/pg-building-exterior.jpg"],
            "amenities": ["wifi", "washing_machine", "parking", "drinking_water", "cctv", "common_bathroom", "common_area"],
            "rooms": [
                ("Double Sharing (Non-AC)", 2, "non_ac", "common", 6800, 20, 5, "Demo availability"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "common", 5600, 18, 7, "Demo availability"),
                ("Four Sharing (Non-AC)", 4, "non_ac", "common", 4700, 16, 4, "Demo availability"),
            ],
            "reviews": [],
        },
        {
            "slug": "veranda-tech-living-ecity-demo",
            "name": "Veranda Tech Living (Demo)",
            "city": "Bengaluru",
            "locality": "Electronic City",
            "address": "Demo Address: Phase 1, Near Tech Park Ring Road, Electronic City, Bengaluru (Illustrative listing)",
            "lat": 12.8482,
            "lng": 77.6612,
            "description": "Illustrative co-living PG tailored for IT professionals in Electronic City Phase 1. Highlights complete all-inclusive pricing with gym, lift, and backup power.",
            "gender_category": "unisex",
            "food_included": 1,
            "food_notes": "Weekday breakfast & dinner + all 3 meals on Sat/Sun (demo).",
            "meals_breakfast": 1, "meals_lunch": 1, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 1,
            "food_charge_monthly": 0,
            "electricity_charge_type": "included",
            "electricity_charge_monthly": 0,
            "maintenance_monthly": 0,
            "laundry_monthly": 0,
            "other_recurring_label": None,
            "other_recurring_monthly": None,
            "security_deposit": 15000,
            "one_time_charges": 0,
            "one_time_charges_note": "Zero move-in fee (demo).",
            "optional_charges_note": "Covered car parking ₹1,000/mo optional.",
            "furnishing": "Fully furnished (bed, ergonomic chair, desk, wardrobe, geyser)",
            "curfew_policy": "No curfew — 24×7 access card entry.",
            "visitor_policy": "Day visitors allowed till 9:00 PM.",
            "refund_policy": "30-day notice period; instant refund inspection (demo policy).",
            "rules_text": "No loud music after 11 PM. Non-smoking building.",
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "verified",
            "verification_notes": "DEMO PREVIEW ONLY — Demonstrates an all-inclusive pricing card.",
            "approval_status": "approved",
            "verified_at": days_ago(1),
            "last_updated_at": days_ago(1),
            "images": ["/images/pg-common-area.jpg", "/images/pg-single-room.jpg", "/images/pg-building-exterior.jpg"],
            "amenities": ["wifi", "ac", "laundry", "washing_machine", "parking", "power_backup", "housekeeping", "cctv", "security", "attached_bathroom", "drinking_water", "lift", "gym", "common_area"],
            "rooms": [
                ("Single Occupancy (AC)", 1, "ac", "attached", 12500, 12, 3, "Demo availability"),
                ("Double Sharing (Non-AC)", 2, "non_ac", "attached", 8200, 30, 8, "Demo availability"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "attached", 6400, 24, 6, "Demo availability"),
            ],
            "reviews": [],
        },
        {
            "slug": "cypress-womens-suites-whitefield-demo",
            "name": "Cypress Women's Suites (Demo)",
            "city": "Bengaluru",
            "locality": "Whitefield",
            "address": "Demo Address: Near ITPL Main Road, Whitefield, Bengaluru (Illustrative listing)",
            "lat": 12.9812,
            "lng": 77.7392,
            "description": "Illustrative demo women's PG near ITPL and Whitefield Metro. Demonstrates a listing whose verification is still pending review.",
            "gender_category": "girls",
            "food_included": 1,
            "food_notes": "Breakfast & dinner included; lunch optional (demo).",
            "meals_breakfast": 1, "meals_lunch": 0, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 1,
            "food_charge_monthly": 0,
            "electricity_charge_type": "fixed",
            "electricity_charge_monthly": 500,
            "maintenance_monthly": 400,
            "laundry_monthly": None,
            "other_recurring_label": None,
            "other_recurring_monthly": None,
            "security_deposit": 18000,
            "one_time_charges": None,
            "one_time_charges_note": "Not disclosed",
            "optional_charges_note": "AC room electricity charged separately at actuals.",
            "furnishing": "Fully furnished",
            "curfew_policy": "10:30 PM gate timing (flexible for verified night-shift IT employees).",
            "visitor_policy": "Family visitors welcome in reception lounge.",
            "refund_policy": "Not disclosed.",
            "rules_text": "No outsiders inside residential floors.",
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "pending",
            "verification_notes": "Demo sample: Submitted recently; awaiting Namma Stay document & photo check.",
            "approval_status": "approved",
            "verified_at": None,
            "last_updated_at": days_ago(7),
            "images": ["/images/pg-single-room.jpg", "/images/pg-common-area.jpg"],
            "amenities": ["wifi", "ac", "power_backup", "housekeeping", "cctv", "security", "attached_bathroom", "drinking_water", "lift", "common_area"],
            "rooms": [
                ("Single Occupancy (AC)", 1, "ac", "attached", 15200, 8, 2, "Demo availability"),
                ("Double Sharing (AC)", 2, "ac", "attached", 10400, 16, 4, "Demo availability"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "attached", 7600, 12, 3, "Demo availability"),
            ],
            "reviews": [],
        },
        {
            "slug": "gulmohar-student-home-jayanagar-demo",
            "name": "Gulmohar Student Home (Demo)",
            "city": "Bengaluru",
            "locality": "Jayanagar",
            "address": "Demo Address: 4th Block, Near Metro Station, Jayanagar, Bengaluru (Illustrative listing)",
            "lat": 12.9292,
            "lng": 77.5818,
            "description": "Illustrative quiet residential PG in Jayanagar marked 'Information needs updating' to demonstrate stale-data transparency on Namma Stay.",
            "gender_category": "girls",
            "food_included": None,
            "food_notes": "Food plan pricing and meal schedule need owner confirmation.",
            "meals_breakfast": 1, "meals_lunch": 0, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 0,
            "food_charge_monthly": None,
            "electricity_charge_type": "not_disclosed",
            "electricity_charge_monthly": None,
            "maintenance_monthly": None,
            "laundry_monthly": None,
            "other_recurring_label": None,
            "other_recurring_monthly": None,
            "security_deposit": 15000,
            "one_time_charges": None,
            "one_time_charges_note": "Not disclosed",
            "optional_charges_note": None,
            "furnishing": "Furnished (bed, cupboard, study desk)",
            "curfew_policy": "9:30 PM curfew (demo — confirm with owner).",
            "visitor_policy": "Parents & guardians allowed in ground-floor hall.",
            "refund_policy": "Not disclosed.",
            "rules_text": "Quiet study environment preferred.",
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "needs_update",
            "verification_notes": "Demo sample: Listing has not been refreshed in over 60 days. Recurring charges marked 'Not disclosed'.",
            "approval_status": "approved",
            "verified_at": None,
            "last_updated_at": days_ago(68),
            "images": ["/images/pg-building-exterior.jpg", "/images/pg-double-room.jpg"],
            "amenities": ["wifi", "drinking_water", "cctv", "security", "housekeeping", "common_bathroom"],
            "rooms": [
                ("Double Sharing (Non-AC)", 2, "non_ac", "common", 8800, 12, None, "not_disclosed"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "common", 6900, 12, None, "not_disclosed"),
            ],
            "reviews": [],
        },
        {
            "slug": "northstar-mens-colive-hebbal-demo",
            "name": "Northstar Men's Co-Live (Demo)",
            "city": "Bengaluru",
            "locality": "Hebbal",
            "address": "Demo Address: Nagavara, Near Manyata Tech Park Gate 2, Hebbal, Bengaluru (Illustrative listing)",
            "lat": 13.0432,
            "lng": 77.6190,
            "description": "Illustrative PG near Manyata Tech Park suited for working professionals seeking short commutes and transparent all-in monthly budgeting.",
            "gender_category": "boys",
            "food_included": 1,
            "food_notes": "North & South Indian menu; breakfast + dinner daily, lunch on weekends (demo).",
            "meals_breakfast": 1, "meals_lunch": 0, "meals_dinner": 1,
            "veg_available": 1, "non_veg_available": 1,
            "food_charge_monthly": 0,
            "electricity_charge_type": "fixed",
            "electricity_charge_monthly": 500,
            "maintenance_monthly": 300,
            "laundry_monthly": 350,
            "other_recurring_label": "Water purifier & Wi-Fi upkeep",
            "other_recurring_monthly": 150,
            "security_deposit": 16000,
            "one_time_charges": 500,
            "one_time_charges_note": "Biometric registration fee (demo).",
            "optional_charges_note": "Covered bike parking ₹300/mo optional.",
            "furnishing": "Fully furnished with individual locker & study table",
            "curfew_policy": "No curfew.",
            "visitor_policy": "Visitors permitted in common lounge till 8:30 PM.",
            "refund_policy": "30-day notice period (demo policy).",
            "rules_text": "Respect common kitchen & gym equipment.",
            "is_featured": 0,
            "featured_label": None,
            "verification_status": "owner_provided",
            "verification_notes": "Demo sample: All recurring costs disclosed by owner; awaiting physical check.",
            "approval_status": "approved",
            "verified_at": None,
            "last_updated_at": days_ago(3),
            "images": ["/images/pg-common-area.jpg", "/images/pg-double-room.jpg", "/images/pg-building-exterior.jpg"],
            "amenities": ["wifi", "laundry", "washing_machine", "parking", "power_backup", "housekeeping", "cctv", "security", "attached_bathroom", "drinking_water", "lift", "gym", "common_area"],
            "rooms": [
                ("Single Occupancy (Non-AC)", 1, "non_ac", "attached", 13800, 10, 2, "Demo availability"),
                ("Double Sharing (Non-AC)", 2, "non_ac", "attached", 9100, 26, 6, "Demo availability"),
                ("Triple Sharing (Non-AC)", 3, "non_ac", "common", 7200, 18, 4, "Demo availability"),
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
                is_demo, is_featured, featured_label, verification_status, verification_notes,
                approval_status, verified_at, images_json, last_updated_at, created_at
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                NULL, NULL, NULL, NULL,
                1, ?, ?, ?, ?,
                ?, ?, ?, ?, ?
            )
            """,
            (
                item["slug"], owner_id, item["name"], item["city"], item["locality"],
                item["address"], item["lat"], item["lng"], item["description"],
                item["gender_category"], item["food_included"], item["food_notes"],
                item["meals_breakfast"], item["meals_lunch"], item["meals_dinner"],
                item["veg_available"], item["non_veg_available"],
                item["food_charge_monthly"], item["electricity_charge_type"],
                item["electricity_charge_monthly"], item["maintenance_monthly"],
                item["laundry_monthly"], item["other_recurring_label"],
                item["other_recurring_monthly"], item["security_deposit"],
                item["one_time_charges"], item["one_time_charges_note"],
                item["optional_charges_note"], item["furnishing"],
                item["curfew_policy"], item["visitor_policy"], item["refund_policy"],
                item["rules_text"], item["is_featured"], item["featured_label"],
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
            conn.execute(
                "INSERT OR IGNORE INTO pg_amenities (pg_id, amenity_slug) VALUES (?, ?)",
                (pg_id, slug),
            )

        for r_name, overall, clean, food, safe, staff, fac, val, comment, dur in item["reviews"]:
            conn.execute(
                """
                INSERT INTO reviews (pg_id, user_id, reviewer_name, overall_rating, cleanliness, food_quality, safety, staff_behaviour, facilities, value_for_money, comment, stay_duration, status, is_demo, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'approved', 1, ?)
                """,
                (pg_id, user_ids["user"], r_name, overall, clean, food, safe, staff, fac, val, comment, dur, days_ago(8)),
            )

    # One pending owner submission so Admin Approval Queue is immediately testable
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
            is_demo, is_featured, featured_label, verification_status, verification_notes,
            approval_status, verified_at, images_json, last_updated_at, created_at
        ) VALUES (
            'solace-corner-hsr-pending-demo', ?, 'Solace Corner HSR (Pending Demo)', 'Bengaluru', 'HSR Layout',
            'Demo Address: Sector 1, HSR Layout, Bengaluru (Pending approval sample)', 12.9152, 77.6495,
            'Sample pending listing queued for admin moderation in the Admin Dashboard.',
            'unisex', 1, 'Breakfast & dinner (demo)', 1, 0, 1, 1, 0,
            0, 'fixed', 500, 300, 0, NULL, NULL,
            18000, 0, 'None', NULL,
            'Fully furnished', 'No curfew', 'Day visitors allowed', '30 days notice', 'No smoking.',
            NULL, NULL, NULL, NULL,
            1, 0, NULL, 'pending', 'Awaiting initial admin moderation check (demo queue item).',
            'pending', NULL, ?, ?, ?
        )
        """,
        (owner_id, json.dumps(["/images/pg-single-room.jpg"]), days_ago(1), days_ago(1)),
    )
    pending_pg_id = cur.lastrowid
    conn.execute(
        "INSERT INTO pg_rooms (pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, total_beds, available_beds, availability_status) VALUES (?, 'Double Sharing (Non-AC)', 2, 'non_ac', 'attached', 10500, 14, 4, 'Demo availability')",
        (pending_pg_id,),
    )
    for slug in ("wifi", "power_backup", "cctv", "security", "drinking_water"):
        conn.execute("INSERT OR IGNORE INTO pg_amenities (pg_id, amenity_slug) VALUES (?, ?)", (pending_pg_id, slug))

    conn.execute(
        "INSERT INTO audit_logs (actor_user_id, action, target_type, target_id, details, created_at) VALUES (?, 'seed_demo_data', 'system', 0, 'Initialized demo listings and reference localities', ?)",
        (user_ids["admin"], now),
    )

    conn.commit()


def hydrate_pg(
    conn: sqlite3.Connection,
    row: sqlite3.Row | dict[str, Any],
    *,
    include_details: bool = False,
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
    pg["meals_breakfast"] = bool(pg.get("meals_breakfast"))
    pg["meals_lunch"] = bool(pg.get("meals_lunch"))
    pg["meals_dinner"] = bool(pg.get("meals_dinner"))
    pg["veg_available"] = bool(pg.get("veg_available"))
    pg["non_veg_available"] = bool(pg.get("non_veg_available"))

    rooms = [
        dict(r)
        for r in conn.execute(
            "SELECT id, pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, total_beds, available_beds, availability_status FROM pg_rooms WHERE pg_id = ? ORDER BY sharing_count ASC, monthly_rent ASC",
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
    pg["sharing_options"] = sorted({int(r["sharing_count"]) for r in rooms})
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

    # Contact safety: never fabricate phone or external URL for demo listings
    pg["contact_available"] = bool(pg.get("contact_phone") or pg.get("contact_whatsapp") or pg.get("official_website"))

    if include_details:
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
            lm["distance_note"] = "Straight-line estimate (demo)"
        landmarks.sort(key=lambda x: x["distance_km"])
        pg["nearby_landmarks"] = landmarks[:8]

        loc_row = conn.execute(
            "SELECT * FROM localities WHERE city = ? AND name = ?",
            (pg["city"], pg["locality"]),
        ).fetchone()
        pg["locality_insight"] = dict(loc_row) if loc_row else None

    return pg
