"""
Namma Stay — Permitted Real-Data Ingestion Pipeline (Bengaluru, Karnataka ONLY).

Supported lawful sources:
  1. OpenStreetMap Overpass API (Open Database License — ODbL, with attribution).
  2. Authorized JSON / CSV feeds (owner-submitted or licensed partner data feeds).

Explicitly does NOT scrape Housing.com, Stanza Living, Shelterly, HiPG, Namma PG,
or warehouse Google Places API listing data.
Never fabricates rent, deposit, meals, photos, phone numbers, reviews, or verification badges.

CLI usage:
  python backend/ingest.py --source osm --purge-demo
  python backend/ingest.py --file path/to/authorized_feed.json --source-name "Partner Feed"
  python backend/ingest.py --source osm --dry-run
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

try:
    from .db import (
        DEFAULT_DB_PATH,
        ensure_db_ready,
        get_connection,
        init_schema,
        migrate_schema,
        purge_demo_data,
        record_field_sources,
        seed_reference_data,
        slugify,
        utc_now_iso,
    )
    from .geo import (
        AIT_CAMPUS_LAT,
        AIT_CAMPUS_LNG,
        AIT_RADIUS_KM,
        BLR_LAT_MAX,
        BLR_LAT_MIN,
        BLR_LNG_MAX,
        BLR_LNG_MIN,
        distance_from_ait_km,
        is_likely_duplicate,
        resolve_bengaluru_locality,
        validate_bengaluru_location,
    )
except ImportError:
    from db import (
        DEFAULT_DB_PATH,
        ensure_db_ready,
        get_connection,
        init_schema,
        migrate_schema,
        purge_demo_data,
        record_field_sources,
        seed_reference_data,
        slugify,
        utc_now_iso,
    )
    from geo import (
        AIT_CAMPUS_LAT,
        AIT_CAMPUS_LNG,
        AIT_RADIUS_KM,
        BLR_LAT_MAX,
        BLR_LAT_MIN,
        BLR_LNG_MAX,
        BLR_LNG_MIN,
        distance_from_ait_km,
        is_likely_duplicate,
        resolve_bengaluru_locality,
        validate_bengaluru_location,
    )

OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
OSRM_DRIVING_URL = "https://router.project-osrm.org/route/v1/driving"
OSRM_WALKING_URL = "https://routing.openstreetmap.de/routed-foot/route/v1/driving"
OSRM_SOURCE_NAME = "OSRM / OpenStreetMap (ODbL)"

OSM_SOURCE_NAME = "OpenStreetMap (ODbL)"
OSM_ATTRIBUTION = "© OpenStreetMap contributors, Open Database License (ODbL)"
SAFE_URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)

# Positive signal: genuinely describes a PG / hostel / co-living stay
PG_INCLUDE_RE = re.compile(
    r"(?i)\b(pg|p\.g\.|paying\s+guest|hostel|colive|co-live|co-living|coliving|stanza\s+living|zolo|zolostays|your[\s-]?space|nestaway|ladies\s+pg|gents\s+pg|mens\s+pg|men's\s+pg|womens\s+pg|women's\s+pg|working\s+women|girls\s+hostel|boys\s+hostel|ladies\s+hostel|gents\s+hostel|men's\s+hostel|women's\s+hostel|dormitory)\b"
)

# Exclude clearly non-PG facilities (tourist hotels, resorts, hospitals, parks, old-age homes, etc.)
PG_EXCLUDE_RE = re.compile(
    r"(?i)\b(hotel|resort|lodge|homestay|home\s*stay|villa|inn|motel|service\s+apartment|guest\s+house|guesthouse|backpacker|zostel|orphanage|old\s+age|rehab|ashram|shelter\s+home|clinic|hospital|police|school|office|mess|canteen|bakery|restaurant|cafe|supermarket|mart|pharmacy|salon|gym|temple|church|mosque|bus\s+stop|metro|railway|pet\s+hostel|dog\s+hostel|cat\s+hostel|park|garden|ground|road|cross|layout)\b"
)

# If it explicitly says "PG" or "Paying Guest" or "Ladies/Gents/Boys/Girls Hostel", keep even if word like "inn" or "lodge" appears
PG_STRONG_RE = re.compile(
    r"(?i)\b(p\.?g\.?|paying\s+guest|ladies\s+hostel|gents\s+hostel|boys\s+hostel|girls\s+hostel|men's\s+hostel|mens\s+hostel|women's\s+hostel|womens\s+hostel|working\s+women|stanza\s+living|colive|co-living|coliving|zolo)\b"
)

GIRLS_RE = re.compile(r"(?i)\b(ladies|lady|women|women's|womens|woman|girls|girl's|girls'|female|mahila|sakhi|stree)\b")
BOYS_RE = re.compile(r"(?i)\b(gents|gent's|men|men's|mens|boys|boy's|boys'|male|bachelor)\b")
UNISEX_RE = re.compile(r"(?i)\b(unisex|co-ed|coed|co-living|coliving|colive|co-live|mixed|family\s+and\s+bachelor)\b")


def infer_gender_from_text(name: str, tags: dict[str, Any] | None = None) -> tuple[str, str]:
    """
    Returns (gender_category, confidence).
    Never guesses: returns ('not_disclosed', 'source') when not explicitly indicated.
    """
    tags = tags or {}
    tag_female = str(tags.get("female") or "").lower()
    tag_male = str(tags.get("male") or "").lower()
    if tag_female in ("only", "yes") and tag_male in ("no", ""):
        return "girls", "source"
    if tag_male in ("only", "yes") and tag_female in ("no", ""):
        return "boys", "source"
    if tag_female == "yes" and tag_male == "yes":
        return "unisex", "source"

    low = (name or "").lower()
    has_g = bool(GIRLS_RE.search(low))
    has_b = bool(BOYS_RE.search(low))
    has_u = bool(UNISEX_RE.search(low))
    if has_u or (has_g and has_b):
        return "unisex", "inferred_from_name"
    if has_g:
        return "girls", "inferred_from_name"
    if has_b:
        return "boys", "inferred_from_name"
    return "not_disclosed", "source"


def is_genuine_pg_or_hostel(name: str, tags: dict[str, Any]) -> bool:
    clean = (name or "").strip()
    if len(clean) < 3:
        return False
    # Exclude parks, roads, amenities that are clearly not residential accommodations
    if tags.get("leisure") or tags.get("highway") or tags.get("natural"):
        return False
    # Filter junk / overly generic unnamed placeholder names
    generic_names = {
        "pg", "hostel", "boys hostel", "boys' hostel", "girls hostel", "girls' hostel",
        "ladies hostel", "gents hostel", "boys pg", "girls pg", "pg for boys", "pg for girls",
        "paying guest", "men's hostel", "women's hostel", "mens hostel", "womens hostel",
    }
    if clean.lower() in generic_names:
        return False
    tourism = str(tags.get("tourism") or "").lower()
    building = str(tags.get("building") or "").lower()
    is_strong = bool(PG_STRONG_RE.search(clean))
    if is_strong:
        # Exclude pet hostels or obviously non-human facilities
        if re.search(r"(?i)\b(pet|dog|cat|kennel|cattery|park|bus\s+stop|road|cross)\b", clean):
            return False
        # Exclude unrelated "Acharya" entities outside Bengaluru or non-accommodation buildings (e.g. nursing school block)
        if re.search(r"(?i)\b(college\s+of|institute\s+of|school\s+of)\b", clean) and "hostel" not in clean.lower():
            return False
        return True
    if PG_EXCLUDE_RE.search(clean):
        return False
    if PG_INCLUDE_RE.search(clean):
        return True
    if tourism == "hostel" or building == "dormitory":
        return not bool(PG_EXCLUDE_RE.search(clean))
    return False


def build_osm_overpass_query() -> str:
    bbox = f"{BLR_LAT_MIN},{BLR_LNG_MIN},{BLR_LAT_MAX},{BLR_LNG_MAX}"
    # Focused priority radius around Acharya Institute of Technology, Soladevanahalli (5.5 km)
    ait_around = f"around:5500,{AIT_CAMPUS_LAT},{AIT_CAMPUS_LNG}"
    return (
        f"[out:json][timeout:45];"
        f"("
        f'node["tourism"~"hostel|guest_house"]["name"]({bbox});'
        f'way["tourism"~"hostel|guest_house"]["name"]({bbox});'
        f'node["building"="dormitory"]["name"]({bbox});'
        f'way["building"="dormitory"]["name"]({bbox});'
        f'node["amenity"="student_accommodation"]["name"]({bbox});'
        f'way["amenity"="student_accommodation"]["name"]({bbox});'
        f'nwr({ait_around})["name"~"\\\\b(p\\\\.?g\\\\.?|paying guest|hostel|colive|co-living|coliving|stanza|zolo|ladies|gents|boys|girls|men.s|women.s|working women|student home|dormitory)\\\\b",i];'
        f");"
        f"out center tags;"
    )


def fetch_osm_bengaluru_elements(timeout: int = 50) -> list[dict[str, Any]]:
    """Fetch public ODbL-licensed accommodation nodes/ways from OpenStreetMap Overpass API."""
    query = build_osm_overpass_query()
    body = urllib.parse.urlencode({"data": query}).encode("utf-8")
    last_err: Exception | None = None
    for endpoint in OVERPASS_ENDPOINTS:
        req = urllib.request.Request(
            endpoint,
            data=body,
            headers={
                "User-Agent": "NammaStay/1.0 (+https://nammastay.local; ODbL Bengaluru PG ingestion)",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return list(data.get("elements") or [])
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Failed to fetch from Overpass API mirrors: {last_err}")


def normalize_osm_element(el: dict[str, Any], checked_at: str) -> dict[str, Any] | None:
    tags = el.get("tags") or {}
    name = (tags.get("name:en") or tags.get("name") or "").strip()
    if not is_genuine_pg_or_hostel(name, tags):
        return None

    lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
    lng = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
    if lat is None or lng is None:
        return None

    # Build truthful address strictly from published OSM addr:* tags
    addr_full = (tags.get("addr:full") or "").strip()
    if addr_full:
        address: str | None = addr_full
    else:
        parts = [
            tags.get("addr:housenumber"),
            tags.get("addr:housename"),
            tags.get("addr:street"),
            tags.get("addr:place"),
            tags.get("addr:suburb") or tags.get("addr:neighbourhood"),
            tags.get("addr:city"),
            tags.get("addr:postcode"),
        ]
        cleaned_parts = [str(p).strip() for p in parts if p and str(p).strip()]
        address = ", ".join(cleaned_parts) if cleaned_parts else None

    raw_locality = (
        tags.get("addr:suburb")
        or tags.get("addr:neighbourhood")
        or tags.get("addr:quarter")
        or tags.get("addr:district")
    )
    city = (tags.get("addr:city") or "").strip() or None
    state = (tags.get("addr:state") or "").strip() or None

    # Gender strictly from explicit tags or unambiguous property name
    gender, gender_conf = infer_gender_from_text(name, tags)

    # Contact details only when publicly tagged in OSM
    raw_phone = (tags.get("phone") or tags.get("contact:phone") or "").strip() or None
    raw_email = (tags.get("email") or tags.get("contact:email") or "").strip() or None
    raw_web = (tags.get("website") or tags.get("contact:website") or "").strip() or None
    if raw_web and not SAFE_URL_RE.match(raw_web):
        if re.match(r"^[a-z0-9\-]+\.[a-z]{2,}", raw_web, re.IGNORECASE):
            raw_web = f"https://{raw_web}"
        else:
            raw_web = None

    # Amenities strictly from explicit OSM tags (never assumed!)
    amenities: list[str] = []
    if str(tags.get("internet_access") or "").lower() in ("wlan", "wifi", "yes"):
        amenities.append("wifi")
    if str(tags.get("air_conditioning") or "").lower() == "yes":
        amenities.append("ac")
    if str(tags.get("elevator") or "").lower() == "yes":
        amenities.append("lift")
    if str(tags.get("parking") or "").lower() in ("yes", "surface", "underground", "multi-storey"):
        amenities.append("parking")
    if str(tags.get("laundry") or "").lower() == "yes":
        amenities.append("laundry")
    if str(tags.get("drinking_water") or "").lower() == "yes":
        amenities.append("drinking_water")

    osm_type = el.get("type", "node")
    osm_id = el.get("id")
    source_url = f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
    ext_id = f"osm:{osm_type}:{osm_id}"

    desc = (tags.get("description") or "").strip() or None

    return {
        "source_external_id": ext_id,
        "source_name": OSM_SOURCE_NAME,
        "source_url": source_url,
        "source_last_checked_at": checked_at,
        "license_attribution": OSM_ATTRIBUTION,
        "name": name,
        "city": city or "Bengaluru",
        "state": state,
        "raw_locality": raw_locality,
        "address": address,
        "lat": float(lat),
        "lng": float(lng),
        "description": desc,
        "gender_category": gender,
        "gender_confidence": gender_conf,
        "contact_phone": raw_phone,
        "contact_whatsapp": (tags.get("contact:whatsapp") or "").strip() or None,
        "contact_email": raw_email,
        "official_website": raw_web,
        "amenities": amenities,
        # Strictly undisclosed unless provided by an authorized feed/owner
        "rooms": [],
        "images": [],
        "photo_rights_note": None,
        "food_included": None,
        "food_charge_monthly": None,
        "electricity_charge_type": "not_disclosed",
        "electricity_charge_monthly": None,
        "maintenance_monthly": None,
        "laundry_monthly": None,
        "security_deposit": None,
        "one_time_charges": None,
    }


def load_feed_file(path: Path, source_name: str, attribution: str | None = None) -> list[dict[str, Any]]:
    """Load an authorized JSON or CSV feed file into normalized candidate records."""
    checked_at = utc_now_iso()
    suffix = path.suffix.lower()
    raw_items: list[dict[str, Any]] = []
    if suffix == ".json":
        parsed = json.loads(path.read_text(encoding="utf-8"))
        raw_items = parsed if isinstance(parsed, list) else list(parsed.get("items") or parsed.get("listings") or [])
    elif suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            raw_items = [dict(r) for r in csv.DictReader(f)]
    else:
        raise ValueError(f"Unsupported feed format '{suffix}'. Use .json or .csv.")

    out: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_items):
        def _opt_int(val: Any) -> int | None:
            if val is None or str(val).strip() == "":
                return None
            try:
                return int(float(val))
            except (TypeError, ValueError):
                return None

        def _opt_float(val: Any) -> float | None:
            if val is None or str(val).strip() == "":
                return None
            try:
                return float(val)
            except (TypeError, ValueError):
                return None

        raw_ams = r.get("amenities") or []
        if isinstance(raw_ams, str):
            raw_ams = [a.strip().lower() for a in raw_ams.split(",") if a.strip()]

        raw_imgs = r.get("images") or []
        if isinstance(raw_imgs, str):
            raw_imgs = [u.strip() for u in raw_imgs.split(",") if u.strip().startswith(("https://", "http://"))]

        raw_rooms = r.get("rooms") or []
        if isinstance(raw_rooms, str):
            try:
                raw_rooms = json.loads(raw_rooms)
            except ValueError:
                raw_rooms = []

        name = str(r.get("name") or "").strip()
        gender_raw = str(r.get("gender_category") or "").strip().lower()
        if gender_raw in ("boys", "girls", "unisex", "not_disclosed"):
            gender, g_conf = gender_raw, "source"
        else:
            gender, g_conf = infer_gender_from_text(name)

        food_raw = r.get("food_included")
        food_inc = 1 if food_raw in (1, True, "1", "true", "yes", "Yes") else (0 if food_raw in (0, False, "0", "false", "no", "No") else None)
        elec_type = str(r.get("electricity_charge_type") or "not_disclosed").strip().lower()
        if elec_type not in ("included", "fixed", "metered", "not_disclosed"):
            elec_type = "not_disclosed"

        ext_id = str(r.get("source_external_id") or r.get("external_id") or f"{slugify(source_name)}:{idx}").strip()
        out.append({
            "source_external_id": ext_id,
            "source_name": str(r.get("source_name") or source_name).strip(),
            "source_url": str(r.get("source_url") or r.get("official_website") or "").strip() or None,
            "source_last_checked_at": checked_at,
            "license_attribution": str(r.get("license_attribution") or attribution or f"Authorized feed: {source_name}").strip(),
            "name": name,
            "city": str(r.get("city") or "").strip() or None,
            "state": str(r.get("state") or "").strip() or None,
            "raw_locality": str(r.get("locality") or "").strip() or None,
            "address": str(r.get("address") or "").strip() or None,
            "lat": _opt_float(r.get("lat") if r.get("lat") is not None else r.get("latitude")),
            "lng": _opt_float(r.get("lng") if r.get("lng") is not None else r.get("longitude")),
            "description": str(r.get("description") or "").strip() or None,
            "gender_category": gender,
            "gender_confidence": g_conf,
            "contact_phone": str(r.get("contact_phone") or "").strip() or None,
            "contact_whatsapp": str(r.get("contact_whatsapp") or "").strip() or None,
            "contact_email": str(r.get("contact_email") or "").strip() or None,
            "official_website": str(r.get("official_website") or "").strip() or None,
            "amenities": raw_ams,
            "rooms": raw_rooms if isinstance(raw_rooms, list) else [],
            "images": raw_imgs if isinstance(raw_imgs, list) else [],
            "photo_rights_note": str(r.get("photo_rights_note") or "").strip() or None,
            "food_included": food_inc,
            "food_notes": str(r.get("food_notes") or "").strip() or None,
            "food_charge_monthly": _opt_int(r.get("food_charge_monthly")),
            "electricity_charge_type": elec_type,
            "electricity_charge_monthly": _opt_int(r.get("electricity_charge_monthly")),
            "maintenance_monthly": _opt_int(r.get("maintenance_monthly")),
            "laundry_monthly": _opt_int(r.get("laundry_monthly")),
            "other_recurring_label": str(r.get("other_recurring_label") or "").strip() or None,
            "other_recurring_monthly": _opt_int(r.get("other_recurring_monthly")),
            "security_deposit": _opt_int(r.get("security_deposit")),
            "one_time_charges": _opt_int(r.get("one_time_charges")),
            "one_time_charges_note": str(r.get("one_time_charges_note") or "").strip() or None,
            "optional_charges_note": str(r.get("optional_charges_note") or "").strip() or None,
            "furnishing": str(r.get("furnishing") or "").strip() or None,
            "curfew_policy": str(r.get("curfew_policy") or "").strip() or None,
            "visitor_policy": str(r.get("visitor_policy") or "").strip() or None,
            "refund_policy": str(r.get("refund_policy") or "").strip() or None,
            "rules_text": str(r.get("rules_text") or "").strip() or None,
            "verification_notes": str(r.get("verification_notes") or "").strip() or None,
            "geo_validation_note_override": str(r.get("geo_validation_note") or "").strip() or None,
        })
    return out


def _unique_slug(conn: sqlite3.Connection, name: str, locality: str) -> str:
    base = slugify(f"{name}-{locality}")[:90]
    slug = base
    n = 1
    while conn.execute("SELECT 1 FROM pgs WHERE slug = ?", (slug,)).fetchone():
        n += 1
        slug = f"{base}-{n}"
    return slug


def _ensure_locality_row(conn: sqlite3.Connection, locality: str, lat: float, lng: float) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO localities
            (city, name, lat, lng, avg_single_est, avg_double_est, avg_triple_est, description, data_source_note, is_demo)
        VALUES ('Bengaluru', ?, ?, ?, NULL, NULL, NULL, NULL, 'Computed only from real disclosed listings; Not disclosed when insufficient data exists.', 0)
        """,
        (locality, lat, lng),
    )


def ingest_records(
    conn: sqlite3.Connection,
    candidates: list[dict[str, Any]],
    *,
    source_name: str,
    approval_status: str = "approved",
    verification_status: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Validate, deduplicate, and ingest normalized candidate PG records into SQLite.
    Strictly enforces Bengaluru-only location validation and per-field provenance tracking.
    """
    if approval_status not in ("approved", "pending"):
        approval_status = "pending"
    init_ver = verification_status or ("pending_review" if approval_status == "pending" else "source_listed")
    if init_ver not in ("source_listed", "pending_review"):
        init_ver = "pending_review"

    now = utc_now_iso()
    run_id = None
    if not dry_run:
        cur = conn.execute(
            """
            INSERT INTO ingestion_runs (source_name, started_at, status, fetched_count)
            VALUES (?, ?, 'running', ?)
            """,
            (source_name, now, len(candidates)),
        )
        run_id = cur.lastrowid
        conn.commit()

    valid_amenities = {r["slug"] for r in conn.execute("SELECT slug FROM amenities WHERE active = 1").fetchall()}
    existing_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, lat, lng, contact_phone, source_external_id, verification_status, owner_confirmation_status, address, contact_email, official_website, description FROM pgs"
        ).fetchall()
    ]
    by_ext_id = {r["source_external_id"]: r for r in existing_rows if r.get("source_external_id")}

    stats = {
        "source_name": source_name,
        "fetched": len(candidates),
        "imported": 0,
        "updated": 0,
        "skipped_duplicates": 0,
        "rejected_non_bengaluru": 0,
        "rejected_invalid": 0,
        "sample_rejections": [],
        "dry_run": dry_run,
    }

    for rec in candidates:
        name = (rec.get("name") or "").strip()
        if len(name) < 3:
            stats["rejected_invalid"] += 1
            continue

        ok_geo, geo_note = validate_bengaluru_location(
            city=rec.get("city"),
            address=rec.get("address"),
            locality=rec.get("raw_locality"),
            state=rec.get("state"),
            lat=rec.get("lat"),
            lng=rec.get("lng"),
            require_coords=True,
        )
        if not ok_geo:
            stats["rejected_non_bengaluru"] += 1
            if len(stats["sample_rejections"]) < 5:
                stats["sample_rejections"].append(f"{name}: {geo_note}")
            continue

        lat = float(rec["lat"])
        lng = float(rec["lng"])
        ait_dist = distance_from_ait_km(lat, lng)
        is_near_ait = 1 if (ait_dist is not None and ait_dist <= AIT_RADIUS_KM) else 0
        locality, loc_method = resolve_bengaluru_locality(
            rec.get("raw_locality"),
            address=rec.get("address"),
            name=name,
            lat=lat,
            lng=lng,
        )
        ext_id = rec.get("source_external_id")
        src_url = rec.get("source_url")
        src_name = rec.get("source_name") or source_name
        checked_at = rec.get("source_last_checked_at") or now

        # Case 1: Existing record with same external ID -> safe idempotent refresh
        if ext_id and ext_id in by_ext_id:
            ex = by_ext_id[ext_id]
            stats["updated"] += 1
            if not dry_run:
                # Never overwrite confirmed owner/admin data during source re-sync
                if ex.get("verification_status") in ("owner_confirmed", "physically_verified") or ex.get("owner_confirmation_status") == "owner_confirmed":
                    conn.execute(
                        "UPDATE pgs SET source_last_checked_at = ?, geo_validated = 1, geo_validation_note = ? WHERE id = ?",
                        (checked_at, geo_note, ex["id"]),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE pgs SET
                            source_last_checked_at = ?,
                            address = COALESCE(address, ?),
                            contact_phone = COALESCE(contact_phone, ?),
                            contact_email = COALESCE(contact_email, ?),
                            official_website = COALESCE(official_website, ?),
                            description = COALESCE(description, ?),
                            geo_validated = 1,
                            geo_validation_note = ?
                        WHERE id = ?
                        """,
                        (
                            checked_at,
                            rec.get("address"),
                            rec.get("contact_phone"),
                            rec.get("contact_email"),
                            rec.get("official_website"),
                            rec.get("description"),
                            geo_note,
                            ex["id"],
                        ),
                    )
                    prov = {
                        "source_last_checked_at": (src_name, src_url, "source"),
                    }
                    if not ex.get("address") and rec.get("address"):
                        prov["address"] = (src_name, src_url, "source")
                    if not ex.get("contact_phone") and rec.get("contact_phone"):
                        prov["contact_phone"] = (src_name, src_url, "source")
                    if not ex.get("official_website") and rec.get("official_website"):
                        prov["official_website"] = (src_name, src_url, "source")
                    record_field_sources(conn, ex["id"], prov, fetched_at=checked_at)
            continue

        # Case 2: Deduplicate against existing properties (name + proximity / phone)
        dup_found = False
        for ex in existing_rows:
            is_dup, _reason = is_likely_duplicate(name, lat, lng, rec.get("contact_phone"), ex)
            if is_dup:
                dup_found = True
                break
        if dup_found:
            stats["skipped_duplicates"] += 1
            continue

        stats["imported"] += 1
        if dry_run:
            existing_rows.append({"id": -stats["imported"], "name": name, "lat": lat, "lng": lng, "contact_phone": rec.get("contact_phone")})
            continue

        _ensure_locality_row(conn, locality, lat, lng)
        slug = _unique_slug(conn, name, locality)
        gender = rec.get("gender_category") or "not_disclosed"
        if gender not in ("boys", "girls", "unisex", "not_disclosed"):
            gender = "not_disclosed"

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
                photo_rights_note, distance_from_ait_km, near_ait, is_demo, is_featured, featured_label,
                verification_status, verification_notes, approval_status, verified_at,
                images_json, last_updated_at, created_at
            ) VALUES (
                ?, NULL, ?, 'Bengaluru', ?, ?, ?, ?, ?,
                ?, ?, ?,
                NULL, NULL, NULL, NULL, NULL,
                ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, 'unconfirmed', 1, ?,
                ?, ?, ?, 0, 0, NULL,
                ?, ?, ?, NULL,
                ?, ?, ?
            )
            """,
            (
                slug, name, locality, rec.get("address"), lat, lng, rec.get("description"),
                gender, rec.get("food_included"), rec.get("food_notes"),
                rec.get("food_charge_monthly"), rec.get("electricity_charge_type") or "not_disclosed",
                rec.get("electricity_charge_monthly"), rec.get("maintenance_monthly"),
                rec.get("laundry_monthly"), rec.get("other_recurring_label"),
                rec.get("other_recurring_monthly"), rec.get("security_deposit"),
                rec.get("one_time_charges"), rec.get("one_time_charges_note"),
                rec.get("optional_charges_note"), rec.get("furnishing"),
                rec.get("curfew_policy"), rec.get("visitor_policy"),
                rec.get("refund_policy"), rec.get("rules_text"),
                rec.get("contact_phone"), rec.get("contact_whatsapp"),
                rec.get("contact_email"), rec.get("official_website"),
                src_name, src_url, ext_id, checked_at,
                rec.get("license_attribution"), rec.get("geo_validation_note_override") or geo_note,
                rec.get("photo_rights_note"), ait_dist, is_near_ait,
                init_ver,
                rec.get("verification_notes") or f"Imported from permitted source: {src_name}. Not physically verified or owner-confirmed by Namma Stay. Missing fields are displayed as 'Not disclosed'.",
                approval_status,
                json.dumps(rec.get("images") or []),
                checked_at, now,
            ),
        )
        pg_id = cur.lastrowid

        # Optional room options (only when genuinely supplied by authorized feed)
        for rm in (rec.get("rooms") or []):
            if not isinstance(rm, dict):
                continue
            sharing = rm.get("sharing_count")
            if sharing is None:
                continue
            try:
                sharing_i = int(sharing)
            except (TypeError, ValueError):
                continue
            rent = rm.get("monthly_rent")
            rent_i = int(float(rent)) if rent not in (None, "") else None
            ac = rm.get("ac_type") if rm.get("ac_type") in ("ac", "non_ac", "both", "not_disclosed") else "not_disclosed"
            bath = rm.get("bathroom_type") if rm.get("bathroom_type") in ("attached", "common", "both", "not_disclosed") else "not_disclosed"
            conn.execute(
                """
                INSERT INTO pg_rooms (pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, total_beds, available_beds, availability_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pg_id,
                    str(rm.get("room_type") or f"{sharing_i} Sharing").strip(),
                    sharing_i,
                    ac,
                    bath,
                    rent_i,
                    int(rm["total_beds"]) if rm.get("total_beds") not in (None, "") else None,
                    int(rm["available_beds"]) if rm.get("available_beds") not in (None, "") else None,
                    str(rm.get("availability_status") or "not_disclosed").strip()[:60],
                ),
            )

        # Amenities explicitly tagged in source
        for am in (rec.get("amenities") or []):
            if am in valid_amenities:
                conn.execute("INSERT OR IGNORE INTO pg_amenities (pg_id, amenity_slug) VALUES (?, ?)", (pg_id, am))

        # Per-field provenance tracking
        prov: dict[str, tuple[str, str | None, str]] = {
            "name": (src_name, src_url, "source"),
            "lat": (src_name, src_url, "source"),
            "lng": (src_name, src_url, "source"),
            "locality": (src_name, src_url, "source" if loc_method == "source_tag" else "inferred_from_name"),
        }
        if rec.get("address"):
            prov["address"] = (src_name, src_url, "source")
        if rec.get("description"):
            prov["description"] = (src_name, src_url, "source")
        if gender != "not_disclosed":
            prov["gender_category"] = (src_name, src_url, rec.get("gender_confidence") or "source")
        if rec.get("contact_phone"):
            prov["contact_phone"] = (src_name, src_url, "source")
        if rec.get("contact_email"):
            prov["contact_email"] = (src_name, src_url, "source")
        if rec.get("official_website"):
            prov["official_website"] = (src_name, src_url, "source")
        if rec.get("rooms"):
            prov["rooms"] = (src_name, src_url, "source")
        if rec.get("food_included") is not None:
            prov["food_included"] = (src_name, src_url, "source")
        if rec.get("security_deposit") is not None:
            prov["security_deposit"] = (src_name, src_url, "source")
        record_field_sources(conn, pg_id, prov, fetched_at=checked_at)

        new_row = {
            "id": pg_id,
            "name": name,
            "lat": lat,
            "lng": lng,
            "contact_phone": rec.get("contact_phone"),
            "source_external_id": ext_id,
            "verification_status": "source_listed",
            "owner_confirmation_status": "unconfirmed",
            "address": rec.get("address"),
            "contact_email": rec.get("contact_email"),
            "official_website": rec.get("official_website"),
            "description": rec.get("description"),
        }
        existing_rows.append(new_row)
        if ext_id:
            by_ext_id[ext_id] = new_row

    if not dry_run:
        note = (
            f"Imported {stats['imported']}, updated {stats['updated']}, "
            f"skipped {stats['skipped_duplicates']} duplicates, "
            f"rejected {stats['rejected_non_bengaluru']} non-Bengaluru, "
            f"rejected {stats['rejected_invalid']} invalid."
        )
        conn.execute(
            """
            UPDATE ingestion_runs SET
                finished_at = ?,
                status = 'completed',
                imported_count = ?,
                updated_count = ?,
                skipped_duplicates = ?,
                rejected_non_bengaluru = ?,
                rejected_invalid = ?,
                notes = ?
            WHERE id = ?
            """,
            (
                utc_now_iso(),
                stats["imported"],
                stats["updated"],
                stats["skipped_duplicates"],
                stats["rejected_non_bengaluru"],
                stats["rejected_invalid"],
                note,
                run_id,
            ),
        )
        conn.execute(
            "INSERT INTO audit_logs (actor_user_id, action, target_type, target_id, details, created_at) VALUES (NULL, 'ingestion_run', 'ingestion', ?, ?, ?)",
            (run_id, f"{source_name}: {note}", utc_now_iso()),
        )
        conn.commit()
        stats["run_id"] = run_id

    return stats


def ingest_from_osm(
    conn: sqlite3.Connection,
    *,
    approval_status: str = "approved",
    dry_run: bool = False,
) -> dict[str, Any]:
    checked_at = utc_now_iso()
    elements = fetch_osm_bengaluru_elements()
    candidates = []
    skipped_non_pg = 0
    for el in elements:
        norm = normalize_osm_element(el, checked_at)
        if norm is None:
            skipped_non_pg += 1
        else:
            candidates.append(norm)
    stats = ingest_records(
        conn,
        candidates,
        source_name=OSM_SOURCE_NAME,
        approval_status=approval_status,
        dry_run=dry_run,
    )
    stats["raw_osm_elements"] = len(elements)
    stats["filtered_out_non_pg"] = skipped_non_pg
    return stats


def _fetch_osrm_route(base_url: str, from_lat: float, from_lng: float, to_lat: float, to_lng: float, timeout: int = 12) -> tuple[float | None, int | None]:
    url = f"{base_url}/{from_lng},{from_lat};{to_lng},{to_lat}?overview=false"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "NammaStay/1.0 (+https://nammastay.local; AIT route enrichment)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            routes = data.get("routes") or []
            if data.get("code") == "Ok" and routes:
                dist_km = round(float(routes[0]["distance"]) / 1000.0, 2)
                dur_min = max(1, round(float(routes[0]["duration"]) / 60.0))
                return dist_km, dur_min
    except Exception:
        return None, None
    return None, None


def enrich_ait_distances(conn: sqlite3.Connection, *, max_route_km: float = 5.5, force: bool = False) -> dict[str, Any]:
    """
    Computes exact Haversine distance from AIT Soladevanahalli for ALL listings,
    and fetches real walking & driving route distances from OSRM (OpenStreetMap)
    for listings within `max_route_km`. Never invents route distances on failure.
    """
    now = utc_now_iso()
    rows = conn.execute("SELECT id, lat, lng, ait_route_checked_at FROM pgs").fetchall()
    updated_haversine = 0
    routes_checked = 0
    walking_ok = 0
    driving_ok = 0

    for r in rows:
        d = distance_from_ait_km(r["lat"], r["lng"])
        if d is None:
            continue
        is_near = 1 if d <= AIT_RADIUS_KM else 0
        conn.execute(
            "UPDATE pgs SET distance_from_ait_km = ?, near_ait = ? WHERE id = ?",
            (d, is_near, r["id"]),
        )
        updated_haversine += 1

        if d <= max_route_km and (force or not r["ait_route_checked_at"]):
            routes_checked += 1
            drv_km, drv_min = _fetch_osrm_route(OSRM_DRIVING_URL, AIT_CAMPUS_LAT, AIT_CAMPUS_LNG, float(r["lat"]), float(r["lng"]))
            time.sleep(0.12)
            wlk_km, wlk_min = _fetch_osrm_route(OSRM_WALKING_URL, AIT_CAMPUS_LAT, AIT_CAMPUS_LNG, float(r["lat"]), float(r["lng"]))
            time.sleep(0.12)
            if drv_km is not None:
                driving_ok += 1
            if wlk_km is not None:
                walking_ok += 1
            if drv_km is not None or wlk_km is not None:
                conn.execute(
                    """
                    UPDATE pgs SET
                        ait_walking_distance_km = ?,
                        ait_walking_duration_min = ?,
                        ait_driving_distance_km = ?,
                        ait_driving_duration_min = ?,
                        ait_route_source = ?,
                        ait_route_checked_at = ?
                    WHERE id = ?
                    """,
                    (wlk_km, wlk_min, drv_km, drv_min, OSRM_SOURCE_NAME, now, r["id"]),
                )
                prov: dict[str, tuple[str, str | None, str]] = {}
                if wlk_km is not None:
                    prov["ait_walking_distance_km"] = (OSRM_SOURCE_NAME, "https://routing.openstreetmap.de/", "source")
                if drv_km is not None:
                    prov["ait_driving_distance_km"] = (OSRM_SOURCE_NAME, "https://router.project-osrm.org/", "source")
                if prov:
                    record_field_sources(conn, r["id"], prov, fetched_at=now)
                conn.commit()

    conn.commit()
    return {
        "haversine_updated": updated_haversine,
        "routes_attempted": routes_checked,
        "walking_routes_resolved": walking_ok,
        "driving_routes_resolved": driving_ok,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Namma Stay Bengaluru-only permitted PG data ingestion pipeline.")
    parser.add_argument("--source", choices=("osm",), default="osm", help="Built-in permitted open data source.")
    parser.add_argument("--file", type=Path, help="Optional authorized JSON or CSV feed file to ingest instead of OSM.")
    parser.add_argument("--source-name", default="Authorized Feed", help="Source label when using --file.")
    parser.add_argument("--attribution", default=None, help="License/attribution note when using --file.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Target SQLite DB path.")
    parser.add_argument("--approval", choices=("approved", "pending"), default="approved", help="Initial approval status.")
    parser.add_argument("--purge-demo", action="store_true", help="Remove all illustrative demo listings/reviews before ingesting.")
    parser.add_argument("--enrich-ait-routes", action="store_true", help="Fetch real OSRM walking/driving route distances from AIT Soladevanahalli.")
    parser.add_argument("--force-routes", action="store_true", help="Re-fetch AIT route distances even if already cached.")
    parser.add_argument("--dry-run", action="store_true", help="Validate without modifying the database.")
    args = parser.parse_args()

    conn = get_connection(args.db)
    try:
        init_schema(conn)
        migrate_schema(conn)
        seed_reference_data(conn)

        if args.purge_demo and not args.dry_run:
            purged = purge_demo_data(conn)
            print("Purged demo data:", json.dumps(purged))

        if args.file:
            candidates = load_feed_file(args.file, args.source_name, args.attribution)
            stats = ingest_records(
                conn,
                candidates,
                source_name=args.source_name,
                approval_status=args.approval,
                dry_run=args.dry_run,
            )
        else:
            stats = ingest_from_osm(conn, approval_status=args.approval, dry_run=args.dry_run)

        if args.enrich_ait_routes and not args.dry_run:
            route_stats = enrich_ait_distances(conn, force=args.force_routes)
            stats["ait_route_enrichment"] = route_stats

        print(json.dumps(stats, indent=2))
        return 0
    except Exception as exc:
        print(f"Ingestion failed: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
