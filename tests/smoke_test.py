"""
Namma Stay — End-to-End Automated Smoke, Bengaluru-Only Ingestion & Security Test Suite.
Runs against isolated temp SQLite DBs on ephemeral ports.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP_DIR = Path(tempfile.mkdtemp(prefix="nammastay_test_"))
os.environ["SQLITE_DB_PATH"] = str(TMP_DIR / "test_demo.db")
os.environ["QUIET_LOGS"] = "1"
os.environ["DEMO_MODE"] = "true"
os.environ["EXPOSE_DEMO_OTP"] = "true"
os.environ["EXPOSE_DEMO_AUTH_TOKENS"] = "true"

from backend import db  # noqa: E402
from backend import geo  # noqa: E402
from backend import ingest  # noqa: E402
from backend import server  # noqa: E402


class Client:
    def __init__(self, base_url: str):
        self.base = base_url
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict | str]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        r = urllib.request.Request(f"{self.base}{path}", data=data, headers=headers, method=method)
        try:
            with self.opener.open(r, timeout=5) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                ctype = resp.headers.get("Content-Type", "")
                return resp.status, (json.loads(raw) if "application/json" in ctype else raw)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw


def test_geo_and_ingestion_pipeline() -> None:
    """Validate Bengaluru-only guardrails, deduplication, provenance, and zero fabricated values."""
    ok, _ = geo.validate_bengaluru_location(city="Bengaluru", lat=12.9352, lng=77.6245, require_coords=True)
    assert ok is True

    # Must reject Chennai, Hyderabad, Mumbai, out-of-bounds coordinates
    for city, lat, lng in [
        ("Chennai", 13.0827, 80.2707),
        ("Hyderabad", 17.3850, 78.4867),
        ("Mumbai", 19.0760, 72.8777),
        ("Bengaluru", 13.0827, 80.2707),  # spoofed city, Chennai coords
        ("Bengaluru", None, None),
    ]:
        bad, _ = geo.validate_bengaluru_location(city=city, lat=lat, lng=lng, require_coords=True)
        assert bad is False, f"Expected rejection for {city} ({lat}, {lng})"

    # Test isolated production-mode DB (DEMO_MODE=false => 0 demo listings!)
    prod_db = TMP_DIR / "test_prod.db"
    conn = db.get_connection(prod_db)
    db.init_schema(conn)
    db.migrate_schema(conn)
    db.seed_database(conn, include_demo=False)
    assert conn.execute("SELECT COUNT(*) FROM pgs").fetchone()[0] == 0, "Production seed must not add demo PGs"
    assert conn.execute("SELECT COUNT(*) FROM localities").fetchone()[0] >= 40, "Must seed Bengaluru localities"
    assert conn.execute("SELECT COUNT(*) FROM landmarks WHERE is_demo = 0").fetchone()[0] >= 15

    # Authorized feed ingestion test (mix of valid BLR, duplicate, non-BLR)
    sample_candidates = [
        {
            "source_external_id": "test:1",
            "source_name": "OpenStreetMap (ODbL)",
            "source_url": "https://www.openstreetmap.org/node/1001",
            "license_attribution": "© OpenStreetMap contributors, ODbL",
            "name": "Example Ladies Hostel Koramangala",
            "city": "Bengaluru",
            "raw_locality": "Koramangala",
            "address": "4th Block, Koramangala, Bengaluru",
            "lat": 12.9355,
            "lng": 77.6248,
            "gender_category": "girls",
            "gender_confidence": "inferred_from_name",
            "amenities": ["wifi"],
            "rooms": [],
            "images": [],
        },
        {
            # Duplicate of test:1 (same normalized name within 50m)
            "source_external_id": "test:dup",
            "source_name": "Authorized Feed",
            "source_url": None,
            "name": "Example Ladies PG Koramangala",
            "city": "Bengaluru",
            "raw_locality": "Koramangala",
            "lat": 12.9356,
            "lng": 77.6249,
            "gender_category": "girls",
            "rooms": [],
            "images": [],
        },
        {
            # Chennai property — MUST be rejected
            "source_external_id": "test:chn",
            "source_name": "OpenStreetMap (ODbL)",
            "name": "Marina Hostel Chennai",
            "city": "Chennai",
            "lat": 13.0600,
            "lng": 80.2800,
            "gender_category": "not_disclosed",
            "rooms": [],
            "images": [],
        },
    ]
    st1 = ingest.ingest_records(conn, sample_candidates, source_name="OpenStreetMap (ODbL)")
    assert st1["imported"] == 1, f"Expected 1 imported, got {st1}"
    assert st1["skipped_duplicates"] == 1, f"Expected 1 duplicate skipped, got {st1}"
    assert st1["rejected_non_bengaluru"] == 1, f"Expected 1 non-BLR rejected, got {st1}"

    # Verify source_listed (never auto-verified!), no fabricated rent/photo, provenance saved
    row = conn.execute("SELECT * FROM pgs WHERE source_external_id = 'test:1'").fetchone()
    pg = db.hydrate_pg(conn, row, include_details=True)
    assert pg["verification_status"] == "source_listed"
    assert pg["owner_confirmation_status"] == "unconfirmed"
    assert pg["pricing"]["min_rent"] is None
    assert pg["pricing"]["estimated_monthly_total"] is None
    assert pg["images"] == []
    assert len(pg["field_sources"]) >= 4

    # Idempotent re-sync updates timestamp without duplicating or overwriting confirmed data
    conn.execute("UPDATE pgs SET verification_status = 'physically_verified', owner_confirmation_status = 'owner_confirmed' WHERE id = ?", (pg["id"],))
    conn.commit()
    st2 = ingest.ingest_records(conn, [sample_candidates[0]], source_name="OpenStreetMap (ODbL)")
    assert st2["imported"] == 0 and st2["updated"] == 1
    row_after = conn.execute("SELECT verification_status, owner_confirmation_status FROM pgs WHERE id = ?", (pg["id"],)).fetchone()
    assert row_after["verification_status"] == "physically_verified"
    assert row_after["owner_confirmation_status"] == "owner_confirmed"

    # Ingestion run logged
    runs = conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0]
    assert runs == 2
    conn.close()


def run_tests() -> None:
    test_geo_and_ingestion_pipeline()

    # Demo-mode HTTP API integration tests
    conn = db.get_connection()
    db.init_schema(conn)
    db.migrate_schema(conn)
    db.seed_database(conn, include_demo=True)
    conn.close()

    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.NammaStayHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"

    guest = Client(base)
    user_c = Client(base)
    owner_c = Client(base)
    admin_c = Client(base)

    try:
        # 1. Static assets
        st, html = guest.req("GET", "/")
        assert st == 200 and "Namma Stay" in html
        for asset in ["/css/styles.css", "/js/app.js", "/js/views.js", "/js/components.js", "/js/map.js", "/js/assistant.js"]:
            ast, _ = guest.req("GET", asset)
            assert ast == 200, f"Asset missing: {asset} ({ast})"

        # 2. Health & Meta with 5 listing statuses & Bengaluru-only cities
        st, h = guest.req("GET", "/api/health")
        assert st == 200 and h["status"] == "ok"
        st, meta = guest.req("GET", "/api/meta")
        assert st == 200 and meta["cities"] == ["Bengaluru"]
        for req_status in ("source_listed", "owner_confirmed", "physically_verified", "needs_update", "pending_review", "rejected"):
            assert req_status in meta["verification_meta"], f"Missing status {req_status}"
        assert len(meta["amenities"]) >= 17, "Expected 17 amenities including water_purifier and study_area"

        # 3. Search, filter, pricing engine
        st, all_pgs = guest.req("GET", "/api/pgs")
        assert st == 200 and len(all_pgs["items"]) == 4

        st, full_d = guest.req("GET", "/api/pgs/banyan-courtyard-coliving-demo")
        assert st == 200
        assert full_d["item"]["pricing"]["estimated_monthly_total"] == 8200 + 600 + 500
        assert full_d["item"]["pricing"]["base_sharing_label"] == "Triple Sharing"

        st, partial_d = guest.req("GET", "/api/pgs/gulmohar-student-home-jayanagar-demo")
        assert st == 200 and partial_d["item"]["pricing"]["estimated_monthly_total"] is None

        # 4. Guest blocked from protected endpoints
        for m, p, b in [("GET", "/api/favorites", None), ("GET", "/api/owner/pgs", None), ("GET", "/api/admin/overview", None), ("GET", "/api/admin/ingestion-runs", None)]:
            st, _ = guest.req(m, p, b)
            assert st == 401

        # 5. Auth + RBAC
        st, reg = user_c.req("POST", "/api/auth/register", {
            "name": "Test Resident",
            "email": "resident.test@example.com",
            "password": "StrongPassword!1",
            "account_type": "user",
        })
        assert st == 201 and reg["demo_verify_token"]
        st, _ = user_c.req("GET", "/api/admin/overview")
        assert st == 403

        # 6. Owner Portal rejects non-Bengaluru submissions!
        st, _ = owner_c.req("POST", "/api/auth/login", {"email": "owner.demo@nammastay.example", "password": "OwnerPass#123"})
        assert st == 200
        st, bad_city = owner_c.req("POST", "/api/owner/pgs", {
            "name": "Test Chennai Stay",
            "city": "Chennai",
            "locality": "Adyar",
            "address": "Adyar Main Road, Chennai",
            "gender_category": "boys",
            "rooms": [{"sharing_count": 2, "monthly_rent": 8000}],
        })
        assert st == 400 and "Bengaluru" in bad_city["error"], f"Should reject Chennai: {st} {bad_city}"

        st, created = owner_c.req("POST", "/api/owner/pgs", {
            "name": "Hebbal Test Stay",
            "city": "Bengaluru",
            "locality": "Hebbal",
            "address": "Near Kempapura Cross, Hebbal, Bengaluru",
            "gender_category": "boys",
            "food_included": 1,
            "electricity_charge_type": "fixed",
            "electricity_charge_monthly": 500,
            "maintenance_monthly": 0,
            "laundry_monthly": 0,
            "security_deposit": 15000,
            "amenities": ["wifi", "cctv"],
            "rooms": [{"sharing_count": 2, "monthly_rent": 9000, "ac_type": "non_ac", "bathroom_type": "attached"}],
        })
        assert st == 201
        assert created["item"]["verification_status"] == "pending_review"
        assert created["item"]["approval_status"] == "pending"
        assert created["item"]["images"] == [], "Owner submission without uploaded photo must not inject stock photo"
        new_id = created["item"]["id"]

        # 7. Admin lifecycle: contact confirmation -> approve -> physically_verified -> duplicate merge -> rejected -> deactivate
        st, _ = admin_c.req("POST", "/api/auth/login", {"email": "admin.demo@nammastay.example", "password": "AdminPass#123"})
        assert st == 200
        # Unconfirmed owner phone must NOT be exposed publicly before confirmation
        st, cts = admin_c.req("GET", "/api/admin/contacts")
        assert st == 200
        st, ap = admin_c.req("PATCH", f"/api/admin/pgs/{new_id}", {
            "approval_status": "approved",
            "verification_status": "physically_verified",
            "verification_notes": "Physically inspected.",
        })
        assert st == 200 and ap["item"]["verification_status"] == "physically_verified"

        # Verify audit record was written
        st, vrs = admin_c.req("GET", "/api/admin/verification-records")
        assert st == 200 and any(v["pg_id"] == new_id and v["verification_status"] == "physically_verified" for v in vrs["items"])

        # Add unconfirmed phone -> must NOT show as confirmed_phone publicly until admin confirms!
        st, owner_pg2 = owner_c.req("POST", "/api/owner/pgs", {
            "name": "Soladevanahalli Contact Test PG",
            "city": "Bengaluru",
            "locality": "Soladevanahalli",
            "address": "Soladevanahalli Main Road, Bengaluru",
            "gender_category": "boys",
            "contact_phone": "+919876500001",
            "rooms": [{"sharing_count": 2, "monthly_rent": 8500}],
        })
        assert st == 201
        pg2_id = owner_pg2["item"]["id"]
        admin_c.req("PATCH", f"/api/admin/pgs/{pg2_id}", {"approval_status": "approved", "verification_status": "source_listed"})
        st, pub_before = guest.req("GET", f"/api/pgs/{pg2_id}")
        assert st == 200 and pub_before["item"]["has_confirmed_phone"] is False and pub_before["item"]["contact_phone"] is None

        st, cts2 = admin_c.req("GET", "/api/admin/contacts")
        ct_row = next(c for c in cts2["items"] if c["pg_id"] == pg2_id and c["contact_type"] == "phone")
        st, _ = admin_c.req("PATCH", f"/api/admin/contacts/{ct_row['id']}", {"confirmation_status": "confirmed"})
        assert st == 200
        # F4: confirmed WITHOUT explicit consent_to_publish must still stay private publicly
        st, pub_after = guest.req("GET", f"/api/pgs/{pg2_id}")
        assert st == 200 and pub_after["item"]["has_confirmed_phone"] is False and pub_after["item"]["confirmed_phone"] is None and pub_after["item"]["contact_phone"] is None

        # Merge duplicate pg2 into new_id
        st, merged = admin_c.req("POST", "/api/admin/pgs/merge", {"source_pg_id": pg2_id, "target_pg_id": new_id})
        assert st == 200 and merged["target"]["id"] == new_id
        st, _ = guest.req("GET", f"/api/pgs/{pg2_id}")
        assert st == 404, "Merged duplicate must be deactivated"

        st, deact = admin_c.req("PATCH", f"/api/admin/pgs/{new_id}", {"approval_status": "deactivated"})
        assert st == 200 and deact["item"]["approval_status"] == "deactivated"
        st, _ = guest.req("GET", f"/api/pgs/{new_id}")
        assert st == 404, "Deactivated listing must not be visible to guests"

        # 8. AI Assistant grounded test + AIT collection endpoint check
        st, ai = guest.req("POST", "/api/assistant", {"message": "How does Namma Stay work?"})
        assert st == 200 and "not a booking platform" in ai["reply"].lower()

        st, ait_col = guest.req("GET", "/api/collections/acharya-institute")
        assert st == 200 and ait_col["collection"]["title"] == "PGs Near Acharya Institute of Technology"
        assert ait_col["collection"]["campus"]["lat"] == geo.AIT_CAMPUS_LAT
        assert ait_col["collection"]["campus"]["lng"] == geo.AIT_CAMPUS_LNG
        assert "Soladevanahalli" in ait_col["collection"]["campus"]["address"]
        assert "not other Acharya" in ait_col["collection"]["disambiguation_note"]

        st, ait_filt = guest.req("GET", "/api/pgs?near_ait=1&sort=distance_ait")
        assert st == 200 and isinstance(ait_filt["items"], list)

        st, ai_ait = guest.req("POST", "/api/assistant", {"message": "PGs near Acharya Institute of Technology"})
        assert st == 200 and ai_ait["suggested_filters"].get("near_ait") == "1"

        # 9. Admin purge demo removes all demo listings while keeping real owner submission
        st, purged = admin_c.req("POST", "/api/admin/purge-demo", {})
        assert st == 200 and purged["pgs_removed"] == 4
        st, remaining = guest.req("GET", "/api/pgs")
        assert st == 200 and len(remaining["items"]) == 0

        print("ALL BENGALURU-ONLY, INGESTION, RBAC, PRICING & API TESTS PASSED!")
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    run_tests()
