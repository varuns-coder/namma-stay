"""Dedicated regression tests for Research Preview access hardening,
user_public / GET /api/admin/users serialization, and free-text PII hygiene.

Uses an isolated temporary SQLite DB and synthetic sentinel values only.
Never touches data/namma_stay.db or backend/seed_bengaluru.db.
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

_TMP = tempfile.TemporaryDirectory(prefix="ns_prev_harden_")
os.environ["SQLITE_DB_PATH"] = str(Path(_TMP.name) / "harden.db")
os.environ["QUIET_LOGS"] = "1"
os.environ["DEMO_MODE"] = "false"

from backend import db as dbmod  # noqa: E402
from backend import server  # noqa: E402

SENT_PHONE_A = "+919000033301"
SENT_EMAIL_A = "harden-a@example.invalid"
SENT_TARGET = "+919000033302"
SENT_SUMMARY = "SENTINEL_SUMMARY_9000033303_harden@example.invalid"
SENT_NEEDS = "SENTINEL_NEEDS_9000033304"
SENT_OT_NOTE = "SENTINEL_OT_NOTE_9000033305_note@example.invalid"
SENT_OT_REF = "SENTINEL_OT_REF_9000033306_ref@example.invalid"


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


def _seed_user(conn, name: str, email: str, password: str, role: str) -> int:
    pw_h, salt = dbmod.hash_password(password)
    now = dbmod.utc_now_iso()
    return conn.execute(
        """
        INSERT INTO users (name, email, password_hash, password_salt, google_sub, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 1, 0, 'Bengaluru', '{}', 'active', ?, ?)
        """,
        (name, email, pw_h, salt, f"gsub_{email}", role, now, now),
    ).lastrowid


def _assert_absent(obj: object, sentinels: list[str], label: str) -> None:
    raw = json.dumps(obj, default=str, ensure_ascii=False)
    for s in sentinels:
        assert s not in raw, f"PII sentinel leaked in {label}!"


def run() -> None:
    # 1. Unit test user_public() against expected AND unexpected sensitive columns
    synthetic_user = {
        "id": 999,
        "name": "Synthetic User",
        "email": "synth@example.invalid",
        "phone": "+919000033399",
        "role": "user",
        "email_verified": 1,
        "phone_verified": 0,
        "city": "Bengaluru",
        "preferences_json": "{}",
        "status": "active",
        "google_sub": "SECRET_GOOGLE_SUB",
        "created_at": "2026-12-29T00:00:00+00:00",
        "password_hash": "SECRET_PW_HASH",
        "password_salt": "SECRET_PW_SALT",
        # Unexpected extra columns that could appear after future migrations
        "reset_token": "SECRET_RESET_TOKEN",
        "session_token": "SECRET_SESSION_TOKEN",
        "api_secret": "SECRET_API_SECRET",
        "otp_code": "123456",
    }
    pub_u = server.user_public(synthetic_user)
    expected_keys = {
        "id", "name", "email", "phone", "role", "email_verified",
        "phone_verified", "city", "preferences", "status", "google_linked", "created_at",
    }
    assert set(pub_u.keys()) == expected_keys, f"Unexpected keys from user_public: {set(pub_u.keys())}"
    _assert_absent(
        pub_u,
        ["SECRET_GOOGLE_SUB", "SECRET_PW_HASH", "SECRET_PW_SALT", "SECRET_RESET_TOKEN", "SECRET_SESSION_TOKEN", "SECRET_API_SECRET", "123456"],
        "user_public() unit check",
    )

    conn = dbmod.get_connection()
    dbmod.init_schema(conn)
    dbmod.migrate_schema(conn)
    dbmod.seed_reference_data(conn)
    now = dbmod.utc_now_iso()

    _seed_user(conn, "Admin", "adm@harden.local", "TestPass#123", "admin")
    res_a_id = _seed_user(conn, "Researcher A", "resa@harden.local", "TestPass#123", "research")
    _seed_user(conn, "Researcher B", "resb@harden.local", "TestPass#123", "research")
    _seed_user(conn, "Owner", "own@harden.local", "TestPass#123", "owner")
    _seed_user(conn, "Regular User", "usr@harden.local", "TestPass#123", "user")

    # PG A: Assigned to Researcher A (with contact sentinels)
    pg_a = conn.execute(
        """
        INSERT INTO pgs (slug, name, city, state, locality, lat, lng, gender_category, contact_phone, contact_email, source_name, approval_status, verification_status, owner_confirmation_status, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
        VALUES ('harden-a', 'Assigned A PG', 'Bengaluru', 'Karnataka', 'Soladevanahalli', 13.085, 77.483, 'girls', ?, ?, 'Public Directory', 'pending', 'pending_review', 'unconfirmed', 1, 0.1, '[]', ?, ?)
        """,
        (SENT_PHONE_A, SENT_EMAIL_A, now, now),
    ).lastrowid
    conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, confirmation_status, is_public_business, consent_to_publish, created_at) VALUES (?, 'phone', ?, 'unconfirmed', 0, 0, ?)",
        (pg_a, SENT_PHONE_A, now),
    )
    conn.execute(
        "INSERT INTO research_tasks (pg_id, assigned_to_user_id, workflow_status, priority_pilot, source_type, updated_at, created_at) VALUES (?, ?, 'DISCOVERED', 'ait', 'public_directory', ?, ?)",
        (pg_a, res_a_id, now, now),
    )

    # PG U: Unassigned backlog (with tracker row for PII hygiene test)
    pg_u = conn.execute(
        """
        INSERT INTO pgs (slug, name, city, state, locality, lat, lng, gender_category, source_name, approval_status, verification_status, owner_confirmation_status, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
        VALUES ('harden-u', 'Unassigned Backlog PG', 'Bengaluru', 'Karnataka', 'Chikkasandra', 13.070, 77.502, 'girls', 'Public Directory', 'pending', 'pending_review', 'unconfirmed', 1, 2.7, '[]', ?, ?)
        """,
        (now, now),
    ).lastrowid
    conn.execute(
        "INSERT INTO research_tasks (pg_id, assigned_to_user_id, workflow_status, priority_pilot, source_type, updated_at, created_at) VALUES (?, NULL, 'DISCOVERED', 'ait', 'public_directory', ?, ?)",
        (pg_u, now, now),
    )
    conn.execute(
        "INSERT INTO owner_outreach_tracker (pg_id, is_reference, outreach_status, checklist_json, updated_at, created_at) VALUES (?, 0, 'not_contacted', '{}', ?, ?)",
        (pg_u, now, now),
    )

    # PG N: No research_tasks row at all (unrelated listing)
    pg_n = conn.execute(
        """
        INSERT INTO pgs (slug, name, city, state, locality, lat, lng, gender_category, source_name, approval_status, verification_status, owner_confirmation_status, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
        VALUES ('harden-n', 'No Task PG', 'Bengaluru', 'Karnataka', 'Koramangala', 12.935, 77.624, 'boys', 'OpenStreetMap (ODbL)', 'approved', 'source_listed', 'unconfirmed', 0, 20.0, '[]', ?, ?)
        """,
        (now, now),
    ).lastrowid

    # PG #401: Locked reference record with unassigned research task
    conn.execute(
        """
        INSERT INTO pgs (id, slug, name, city, state, locality, lat, lng, gender_category, source_name, approval_status, verification_status, owner_confirmation_status, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
        VALUES (401, 'harden-401', 'Reference 401 PG', 'Bengaluru', 'Karnataka', 'Soladevanahalli', 13.086, 77.484, 'girls', 'Official', 'pending', 'source_listed', 'unconfirmed', 1, 0.27, '[]', ?, ?)
        """,
        (now, now),
    )
    conn.execute(
        "INSERT INTO owner_outreach_tracker (pg_id, is_reference, outreach_status, checklist_json, updated_at, created_at) VALUES (401, 1, 'not_contacted', '{}', ?, ?)",
        (now, now),
    )
    t_401 = conn.execute(
        "INSERT INTO research_tasks (pg_id, assigned_to_user_id, workflow_status, priority_pilot, source_type, updated_at, created_at) VALUES (401, NULL, 'DISCOVERED', 'ait', 'official_website', ?, ?)",
        (now, now),
    ).lastrowid
    conn.commit()
    conn.close()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.NammaStayHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    try:
        guest = Client(base)
        usr = Client(base)
        own = Client(base)
        res_a = Client(base)
        res_b = Client(base)
        adm = Client(base)

        assert usr.req("POST", "/api/auth/login", {"email": "usr@harden.local", "password": "TestPass#123"})[0] == 200
        assert own.req("POST", "/api/auth/login", {"email": "own@harden.local", "password": "TestPass#123"})[0] == 200
        assert res_a.req("POST", "/api/auth/login", {"email": "resa@harden.local", "password": "TestPass#123"})[0] == 200
        assert res_b.req("POST", "/api/auth/login", {"email": "resb@harden.local", "password": "TestPass#123"})[0] == 200
        assert adm.req("POST", "/api/auth/login", {"email": "adm@harden.local", "password": "TestPass#123"})[0] == 200

        # 2. Research Preview task-assignment scoping
        assert guest.req("GET", f"/api/research/pgs/{pg_a}")[0] == 401
        assert usr.req("GET", f"/api/research/pgs/{pg_a}")[0] == 403
        assert own.req("GET", f"/api/research/pgs/{pg_a}")[0] == 403

        # Assigned researcher CAN preview own PG, with raw contacts stripped
        st, prev_a = res_a.req("GET", f"/api/research/pgs/{pg_a}")
        assert st == 200 and prev_a["pg"]["id"] == pg_a
        _assert_absent(prev_a, [SENT_PHONE_A, SENT_EMAIL_A], "assigned preview A")

        # Other researcher CANNOT preview Researcher A's assigned PG (403)
        assert res_b.req("GET", f"/api/research/pgs/{pg_a}")[0] == 403

        # Neither researcher can preview a PG with NO research_task (403)
        assert res_a.req("GET", f"/api/research/pgs/{pg_n}")[0] == 403
        assert res_b.req("GET", f"/api/research/pgs/{pg_n}")[0] == 403

        # Unassigned backlog IS viewable (per explicit unassigned-backlog policy)
        assert res_a.req("GET", f"/api/research/pgs/{pg_u}")[0] == 200
        assert res_b.req("GET", f"/api/research/pgs/{pg_u}")[0] == 200
        assert res_a.req("GET", "/api/research/pgs/401")[0] == 200  # read-only reference preview OK

        # #401 mutations remain strictly 403
        assert res_a.req("POST", "/api/research/pgs/401/contacts", {"channel": "phone", "outcome": "no_answer"})[0] == 403
        assert res_a.req("PATCH", f"/api/research/tasks/{t_401}", {"workflow_status": "CONTACTED"})[0] == 403
        assert res_a.req("PATCH", "/api/research/outreach-tracker/401", {"outreach_status": "contact_attempted"})[0] == 403

        # Non-existent PG returns 404
        assert adm.req("GET", "/api/research/pgs/999999")[0] == 404

        # Admin retains full oversight across all PGs (still masked in preview)
        for pid in (pg_a, pg_u, pg_n, 401):
            st, pa = adm.req("GET", f"/api/research/pgs/{pid}")
            assert st == 200
            _assert_absent(pa, [SENT_PHONE_A, SENT_EMAIL_A], f"admin preview {pid}")

        # 3. GET /api/admin/users API serialization & RBAC
        assert guest.req("GET", "/api/admin/users")[0] == 401
        assert usr.req("GET", "/api/admin/users")[0] == 403
        assert res_a.req("GET", "/api/admin/users")[0] == 403
        st, adm_users = adm.req("GET", "/api/admin/users")
        assert st == 200 and len(adm_users["items"]) >= 5
        for item in adm_users["items"]:
            assert set(item.keys()) == expected_keys, f"Unexpected key in /api/admin/users: {set(item.keys())}"
        _assert_absent(adm_users, ["password_hash", "password_salt", "gsub_"], "GET /api/admin/users")

        # 4. Free-text PII hygiene check across API responses, audit details & error responses
        st, ch = res_a.req("POST", f"/api/research/pgs/{pg_a}/contacts", {
            "channel": "phone",
            "contacted_role": "owner",
            "contact_target": SENT_TARGET,
            "outcome": "owner_responded",
            "response_summary": SENT_SUMMARY,
            "needs_confirmation": SENT_NEEDS,
        })
        assert st == 201
        # Tracker save with synthetic free-text sentinels in note & source.reference
        st, ot_ok = res_a.req("PATCH", f"/api/research/outreach-tracker/{pg_u}", {
            "outreach_status": "response_received",
            "checklist": {
                "girls_only": {
                    "status": "owner_confirmed",
                    "note": SENT_OT_NOTE,
                    "confirmed_at": "2026-12-29",
                    "source": {"type": "owner_direct", "reference": SENT_OT_REF},
                }
            },
        })
        assert st == 200
        # Trigger validation error response (must not echo sentinel values)
        st, err_resp = res_a.req("PATCH", f"/api/research/outreach-tracker/{pg_u}", {
            "outreach_status": "invalid_status",
            "checklist": {"girls_only": {"status": "owner_confirmed", "note": SENT_OT_NOTE}},
        })
        assert st == 400
        _assert_absent(err_resp, [SENT_OT_NOTE, SENT_OT_REF], "400 error response")

        # Research tasks & preview must NOT expose contact_target, response_summary, or needs_confirmation
        st, t_out = res_a.req("GET", "/api/research/tasks?pilot=ait")
        assert st == 200
        _assert_absent(t_out, [SENT_PHONE_A, SENT_EMAIL_A, SENT_TARGET, SENT_SUMMARY, SENT_NEEDS], "GET /api/research/tasks")
        st, p_out = res_a.req("GET", f"/api/research/pgs/{pg_a}")
        assert st == 200
        _assert_absent(p_out, [SENT_PHONE_A, SENT_EMAIL_A, SENT_TARGET, SENT_SUMMARY, SENT_NEEDS], "GET /api/research/pgs/:id")

        # Audit logs must NEVER contain raw phone/email/note/reference/summary sentinels
        st, logs = adm.req("GET", "/api/admin/audit-logs")
        assert st == 200
        _assert_absent(
            logs,
            [SENT_PHONE_A, SENT_EMAIL_A, SENT_TARGET, SENT_SUMMARY, SENT_NEEDS, SENT_OT_NOTE, SENT_OT_REF],
            "GET /api/admin/audit-logs",
        )

        print("ALL PREVIEW HARDENING, USER SERIALIZATION & PII HYGIENE TESTS PASSED.")
    finally:
        httpd.shutdown()
        httpd.server_close()
        _TMP.cleanup()


if __name__ == "__main__":
    run()
