"""Focused regression tests for F1-F4 contact privacy remediation.

Uses a completely isolated temporary SQLite database and synthetic sentinel
contact values — never touches data/namma_stay.db or backend/seed_bengaluru.db.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Ensure isolated DB before importing db/server
_TMP = tempfile.TemporaryDirectory(prefix="ns_privacy_test_")
TEST_DB = Path(_TMP.name) / "test.db"
os.environ["SQLITE_DB_PATH"] = str(TEST_DB)
os.environ["QUIET_LOGS"] = "1"
os.environ["DEMO_MODE"] = "false"

from backend import db as dbmod  # noqa: E402
from backend import server  # noqa: E402

# Synthetic sentinel values (must never leak where suppressed)
SENT_OSM_PHONE = "+919000011101"
SENT_OSM_EMAIL = "osm-sentinel@example.invalid"
SENT_DIR_PHONE = "+919000011102"
SENT_DIR_WA = "+919000011103"
SENT_DIR_EMAIL = "dir-sentinel@example.invalid"
SENT_CONF_NO_CONSENT_PHONE = "+919000011104"
SENT_CONF_NO_CONSENT_EMAIL = "nocon-sentinel@example.invalid"
SENT_CONSENTED_PHONE = "+919000011105"
SENT_CH_TARGET = "+919000011106"
SENT_CH_SUMMARY = "SENTINEL_PRIVATE_RESPONSE_SUMMARY_XYZ"
SENT_CH_NEEDS = "SENTINEL_PRIVATE_NEEDS_CONFIRM_XYZ"


class Client:
    def __init__(self, base: str):
        self.base = base
        self.cj = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))

    def req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))


def _assert_absent(obj: object, sentinels: list[str], label: str) -> None:
    raw = json.dumps(obj, default=str, ensure_ascii=False)
    for s in sentinels:
        assert s not in raw, f"Privacy leak in {label}: sentinel value found!"


def run() -> None:
    conn = dbmod.get_connection()
    dbmod.init_schema(conn)
    dbmod.migrate_schema(conn)
    dbmod.seed_reference_data(conn)
    now = dbmod.utc_now_iso()

    # Create isolated users: admin, research, regular user
    adm_pw, adm_salt = dbmod.hash_password("TestAdmin#123!")
    conn.execute(
        "INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'admin', 1, 0, 'Bengaluru', '{}', 'active', ?, ?)",
        ("Test Admin", "adm-priv@test.local", adm_pw, adm_salt, now, now),
    )
    res_pw, res_salt = dbmod.hash_password("TestRes#123!")
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'research', 1, 0, 'Bengaluru', '{}', 'active', ?, ?)",
        ("Test Researcher", "res-priv@test.local", res_pw, res_salt, now, now),
    )
    res_uid = cur.lastrowid
    usr_pw, usr_salt = dbmod.hash_password("TestUsr#123!")
    conn.execute(
        "INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'user', 1, 0, 'Bengaluru', '{}', 'active', ?, ?)",
        ("Test User", "usr-priv@test.local", usr_pw, usr_salt, now, now),
    )

    # PG 1: Approved OSM listing with inline phone/email, publish_contact_consent=0
    osm_id = conn.execute(
        """
        INSERT INTO pgs (
            slug, name, city, state, locality, address, lat, lng,
            gender_category, source_name, contact_phone, contact_email,
            publish_contact_consent, approval_status, verification_status,
            owner_confirmation_status, near_ait, distance_from_ait_km,
            images_json, last_updated_at, created_at
        ) VALUES ('priv-osm', 'OSM Privacy Test PG', 'Bengaluru', 'Karnataka', 'Soladevanahalli', 'Near AIT', 13.085, 77.483,
                  'girls', 'OpenStreetMap (ODbL)', ?, ?, 0, 'approved', 'source_listed', 'unconfirmed', 1, 0.1,
                  '[]', ?, ?)
        """,
        (SENT_OSM_PHONE, SENT_OSM_EMAIL, now, now),
    ).lastrowid

    # PG 2: Approved non-OSM listing with inline phone/wa/email + confirmed-NO-consent contacts
    nocon_id = conn.execute(
        """
        INSERT INTO pgs (
            slug, name, city, state, locality, address, lat, lng,
            gender_category, source_name, official_website,
            contact_phone, contact_whatsapp, contact_email,
            publish_contact_consent, approval_status, verification_status,
            owner_confirmation_status, near_ait, distance_from_ait_km,
            images_json, last_updated_at, created_at
        ) VALUES ('priv-nocon', 'NoConsent Privacy Test PG', 'Bengaluru', 'Karnataka', 'Soladevanahalli', '2nd Cross', 13.086, 77.484,
                  'girls', 'Public Directory', NULL, ?, ?, ?, 0, 'approved', 'source_listed', 'unconfirmed', 1, 0.2,
                  '[]', ?, ?)
        """,
        (SENT_DIR_PHONE, SENT_DIR_WA, SENT_DIR_EMAIL, now, now),
    ).lastrowid
    ct_nocon_phone_id = conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, confirmation_status, is_public_business, consent_to_publish, created_at) VALUES (?, 'phone', ?, 'unconfirmed', 0, 0, ?)",
        (nocon_id, SENT_CONF_NO_CONSENT_PHONE, now),
    ).lastrowid
    conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, confirmation_status, is_public_business, consent_to_publish, created_at) VALUES (?, 'email', ?, 'confirmed', 1, 0, ?)",
        (nocon_id, SENT_CONF_NO_CONSENT_EMAIL, now),
    )

    # PG 3: Approved listing with confirmed AND explicitly consented phone
    ok_id = conn.execute(
        """
        INSERT INTO pgs (
            slug, name, city, state, locality, address, lat, lng,
            gender_category, source_name, publish_contact_consent,
            approval_status, verification_status, owner_confirmation_status,
            near_ait, distance_from_ait_km, images_json, last_updated_at, created_at
        ) VALUES ('priv-ok', 'Consented Contact Test PG', 'Bengaluru', 'Karnataka', 'Soladevanahalli', '3rd Cross', 13.087, 77.485,
                  'girls', 'Public Directory', 0, 'approved', 'owner_confirmed', 'owner_confirmed', 1, 0.3,
                  '[]', ?, ?)
        """,
        (now, now),
    ).lastrowid
    conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, confirmation_status, is_public_business, consent_to_publish, created_at) VALUES (?, 'phone', ?, 'confirmed', 1, 1, ?)",
        (ok_id, SENT_CONSENTED_PHONE, now),
    )

    # Attach research_task + contact_history + source provenance on nocon_id
    conn.execute(
        "INSERT INTO research_tasks (pg_id, assigned_to_user_id, workflow_status, priority_pilot, source_type, updated_at, created_at) VALUES (?, ?, 'CONTACTED', 'ait', 'public_directory', ?, ?)",
        (nocon_id, res_uid, now, now),
    )
    conn.execute(
        "INSERT INTO contact_history (pg_id, actor_user_id, channel, contact_target, contacted_role, outcome, response_summary, needs_confirmation, contacted_at, created_at) VALUES (?, ?, 'phone', ?, 'owner', 'owner_responded', ?, ?, ?, ?)",
        (nocon_id, res_uid, SENT_CH_TARGET, SENT_CH_SUMMARY, SENT_CH_NEEDS, now, now),
    )
    conn.execute(
        "INSERT INTO property_sources (pg_id, source_name, source_type, source_url, collected_at, created_at) VALUES (?, 'Test Official Source', 'official_website', 'https://example.invalid/pg', ?, ?)",
        (nocon_id, now, now),
    )
    conn.commit()
    conn.close()

    # Boot ephemeral HTTP server
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.NammaStayHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"

    try:
        guest = Client(base)
        usr = Client(base)
        res = Client(base)
        adm = Client(base)

        assert usr.req("POST", "/api/auth/login", {"email": "usr-priv@test.local", "password": "TestUsr#123!"})[0] == 200
        assert res.req("POST", "/api/auth/login", {"email": "res-priv@test.local", "password": "TestRes#123!"})[0] == 200
        assert adm.req("POST", "/api/auth/login", {"email": "adm-priv@test.local", "password": "TestAdmin#123!"})[0] == 200

        all_unconsented = [
            SENT_OSM_PHONE, SENT_OSM_EMAIL,
            SENT_DIR_PHONE, SENT_DIR_WA, SENT_DIR_EMAIL,
            SENT_CONF_NO_CONSENT_PHONE, SENT_CONF_NO_CONSENT_EMAIL,
            SENT_CH_TARGET, SENT_CH_SUMMARY, SENT_CH_NEEDS,
        ]

        # 1. F1: confirm_contact audit log must NOT contain raw phone/email
        st, upd = adm.req("PATCH", f"/api/admin/contacts/{ct_nocon_phone_id}", {"confirmation_status": "confirmed"})
        assert st == 200
        st, logs = adm.req("GET", "/api/admin/audit-logs")
        assert st == 200
        cc_logs = [l for l in logs["items"] if l["action"] == "confirm_contact"]
        assert len(cc_logs) == 1
        _assert_absent(cc_logs, [SENT_CONF_NO_CONSENT_PHONE], "confirm_contact audit_logs")
        assert f"contact_id={ct_nocon_phone_id}" in cc_logs[0]["details"]
        assert "type=phone" in cc_logs[0]["details"]
        assert "status=unconfirmed->confirmed" in cc_logs[0]["details"]

        # 2. F2: GET /api/research/tasks must contain counts/status/type only (NO raw values)
        st, tasks = res.req("GET", "/api/research/tasks?pilot=ait")
        assert st == 200, f"tasks failed: {st} {tasks}"
        t_item = next((x for x in tasks["items"] if x["pg_id"] == nocon_id), None)
        assert t_item is not None, f"nocon_id={nocon_id} missing from research tasks"
        assert "contacts" not in t_item
        assert t_item["contact_count"] == 2
        assert t_item["contact_status_counts"]["confirmed"] == 2
        assert t_item["contact_type_counts"]["phone"] == 1
        assert t_item["contact_type_counts"]["email"] == 1
        assert t_item["contact_attempt_count"] == 1
        assert t_item["last_contact"]["outcome"] == "owner_responded"
        assert "response_summary" not in t_item["last_contact"]
        _assert_absent(tasks, all_unconsented, "GET /api/research/tasks")
        # Regular user & guest blocked
        assert guest.req("GET", "/api/research/tasks")[0] == 401
        assert usr.req("GET", "/api/research/tasks")[0] == 403

        # 3. F3: GET /api/research/pgs/:id must contain NO raw contacts or contact_history targets/summaries
        st, prev = res.req("GET", f"/api/research/pgs/{nocon_id}")
        assert st == 200
        assert "contacts" not in prev
        assert prev["contact_count"] == 2
        assert len(prev["contact_summary"]) == 2
        assert prev["contact_history_count"] == 1
        assert prev["pg"]["contact_phone"] is None
        assert prev["pg"]["contact_whatsapp"] is None
        assert prev["pg"]["contact_email"] is None
        assert prev["pg"]["confirmed_phone"] is None
        assert prev["pg"]["confirmed_whatsapp"] is None
        assert prev["pg"]["confirmed_email"] is None
        assert prev["pg"]["has_confirmed_phone"] is False
        assert prev["pg"]["has_confirmed_whatsapp"] is False
        # Non-sensitive provenance preserved
        assert len(prev["sources"]) == 1 and prev["sources"][0]["source_name"] == "Test Official Source"
        assert prev["pg"]["verification_status"] == "source_listed"
        _assert_absent(prev, all_unconsented, "GET /api/research/pgs/:id")

        # 4. F4: Confirmed WITHOUT consent stays private (both OSM and non-OSM)
        st, p_osm = guest.req("GET", f"/api/pgs/{osm_id}")
        assert st == 200
        assert p_osm["item"]["contact_phone"] is None
        assert p_osm["item"]["contact_email"] is None
        assert p_osm["item"]["has_confirmed_phone"] is False
        assert p_osm["item"]["contact_available"] is False
        _assert_absent(p_osm, [SENT_OSM_PHONE, SENT_OSM_EMAIL], "public OSM /api/pgs/:id")

        st, p_nocon = guest.req("GET", f"/api/pgs/{nocon_id}")
        assert st == 200
        assert p_nocon["item"]["contact_phone"] is None
        assert p_nocon["item"]["contact_whatsapp"] is None
        assert p_nocon["item"]["contact_email"] is None
        assert p_nocon["item"]["confirmed_phone"] is None
        assert p_nocon["item"]["confirmed_email"] is None
        assert p_nocon["item"]["has_confirmed_phone"] is False
        assert p_nocon["item"]["contact_available"] is False
        _assert_absent(p_nocon, all_unconsented, "public non-OSM /api/pgs/:id")

        # 5. F4: Confirmed WITH explicit consent_to_publish=1 DOES appear publicly
        st, p_ok = guest.req("GET", f"/api/pgs/{ok_id}")
        assert st == 200
        assert p_ok["item"]["has_confirmed_phone"] is True
        assert p_ok["item"]["confirmed_phone"] == SENT_CONSENTED_PHONE
        assert p_ok["item"]["contact_phone"] == SENT_CONSENTED_PHONE
        assert p_ok["item"]["contact_available"] is True

        # 6. F4 across public list, compare, collection, and assistant
        st, plist = guest.req("GET", "/api/pgs?near_ait=1")
        assert st == 200
        _assert_absent(plist, all_unconsented, "GET /api/pgs")
        st, pcmp = guest.req("GET", f"/api/compare?ids={osm_id},{nocon_id},{ok_id}")
        assert st == 200
        _assert_absent(pcmp, all_unconsented, "GET /api/compare")
        st, pcol = guest.req("GET", "/api/collections/acharya-institute")
        assert st == 200
        _assert_absent(pcol, all_unconsented, "GET /api/collections/acharya-institute")
        for pid in (osm_id, nocon_id):
            st, ai = guest.req("POST", "/api/assistant", {"message": "What is the contact phone for this pg?", "pg_id": pid})
            assert st == 200
            _assert_absent(ai, all_unconsented, f"POST /api/assistant pg_id={pid}")
            assert "not disclosed" in ai["reply"].lower()

        # 7. Admin legitimate contact access remains intact & protected
        assert guest.req("GET", "/api/admin/contacts")[0] == 401
        assert res.req("GET", "/api/admin/contacts")[0] == 403
        st, adm_cts = adm.req("GET", "/api/admin/contacts")
        assert st == 200 and any(c["value"] == SENT_CONF_NO_CONSENT_PHONE for c in adm_cts["items"])
        st, adm_dos = adm.req("GET", f"/api/admin/pgs/{nocon_id}/review-dossier")
        assert st == 200 and any(c["value"] == SENT_CONF_NO_CONSENT_PHONE for c in adm_dos["contacts"])

        print("ALL F1-F4 PRIVACY REGRESSION TESTS PASSED (8/8 checks).")
    finally:
        httpd.shutdown()
        httpd.server_close()
        _TMP.cleanup()


if __name__ == "__main__":
    run()
