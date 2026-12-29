"""Focused regression tests for the local-only Listing Action Queue.

Uses an isolated temp SQLite DB and synthetic sentinel values only.
Never modifies data/namma_stay.db or backend/seed_bengaluru.db.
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

_TMP = tempfile.TemporaryDirectory(prefix="ns_action_q_")
os.environ["SQLITE_DB_PATH"] = str(Path(_TMP.name) / "aq.db")
os.environ["QUIET_LOGS"] = "1"
os.environ["DEMO_MODE"] = "false"

from backend import db as dbmod  # noqa: E402
from backend import server  # noqa: E402

SENT_PHONE = "+919000055501"
SENT_EMAIL = "aq-secret@example.invalid"
SENT_NOTE = "Internal check note SENTINEL_AQ_NOTE_XYZ"
SENT_REF = "https://example.invalid/SENTINEL_AQ_REF_XYZ"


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
        INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 1, 0, 'Bengaluru', '{}', 'active', ?, ?)
        """,
        (name, email, pw_h, salt, role, now, now),
    ).lastrowid


def run() -> None:
    conn = dbmod.get_connection()
    dbmod.init_schema(conn)
    dbmod.migrate_schema(conn)
    dbmod.seed_reference_data(conn)
    now = dbmod.utc_now_iso()

    _seed_user(conn, "Admin", "adm@aq.local", "TestPass#123", "admin")
    res_a_id = _seed_user(conn, "Researcher A", "resa@aq.local", "TestPass#123", "research")
    _seed_user(conn, "Researcher B", "resb@aq.local", "TestPass#123", "research")
    _seed_user(conn, "Owner", "own@aq.local", "TestPass#123", "owner")
    _seed_user(conn, "User", "usr@aq.local", "TestPass#123", "user")

    # Seed the exact 6 priority approved AIT PG records before re-running migrate_schema()
    for pid, name, loc, dist, ver, own_conf in [
        (376, "New Metro Boys Pg", "Acharya College Main Road", 0.32, "source_listed", "unconfirmed"),
        (384, "MLV PG Services Pvt Ltd", "Soladevanahalli", 0.18, "physically_verified", "owner_confirmed"),
        (380, "Zolo Camaro", "MSPP Colony", 0.60, "source_listed", "unconfirmed"),
        (374, "Acharya Boys Hostel", "Acharya College Main Road", 0.40, "source_listed", "unconfirmed"),
        (367, "Arvind Institute Girls Hostel", "MSPP Colony", 0.61, "source_listed", "unconfirmed"),
        (379, "Arvind Instititute Girls Hostel", "Achit Nagar", 1.39, "source_listed", "unconfirmed"),
    ]:
        conn.execute(
            """
            INSERT INTO pgs (id, slug, name, city, state, locality, lat, lng, gender_category,
                             source_name, contact_phone, contact_email, publish_contact_consent,
                             approval_status, verification_status, owner_confirmation_status,
                             geo_validated, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
            VALUES (?, ?, ?, 'Bengaluru', 'Karnataka', ?, 13.085, 77.484, 'not_disclosed',
                    'OpenStreetMap (ODbL)', ?, ?, 0,
                    'approved', ?, ?, 1, 1, ?, '[]', ?, ?)
            """,
            (pid, f"aq-pg-{pid}", name, loc, SENT_PHONE, SENT_EMAIL, ver, own_conf, dist, now, now),
        )
        conn.execute(
            "INSERT INTO property_contacts (pg_id, contact_type, value, confirmation_status, is_public_business, consent_to_publish, created_at) VALUES (?, 'phone', ?, 'unconfirmed', 0, 0, ?)",
            (pid, SENT_PHONE, now),
        )
        # Assign #376 to Researcher A; leave other 5 unassigned backlog
        assignee = res_a_id if pid == 376 else None
        conn.execute(
            "INSERT INTO research_tasks (pg_id, assigned_to_user_id, workflow_status, priority_pilot, source_type, updated_at, created_at) VALUES (?, ?, 'PUBLISHED', 'ait', 'osm', ?, ?)",
            (pid, assignee, now, now),
        )
    # Re-run idempotent migrate_schema to seed listing_action_queue
    dbmod.migrate_schema(conn)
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

        assert usr.req("POST", "/api/auth/login", {"email": "usr@aq.local", "password": "TestPass#123"})[0] == 200
        assert own.req("POST", "/api/auth/login", {"email": "own@aq.local", "password": "TestPass#123"})[0] == 200
        assert res_a.req("POST", "/api/auth/login", {"email": "resa@aq.local", "password": "TestPass#123"})[0] == 200
        assert res_b.req("POST", "/api/auth/login", {"email": "resb@aq.local", "password": "TestPass#123"})[0] == 200
        assert adm.req("POST", "/api/auth/login", {"email": "adm@aq.local", "password": "TestPass#123"})[0] == 200

        # 1. Auth & RBAC: guest -> 401, user/owner -> 403
        assert guest.req("GET", "/api/research/action-queue")[0] == 401
        assert guest.req("PATCH", "/api/research/action-queue/376", {"internal_review_notes": "x"})[0] == 401
        assert usr.req("GET", "/api/research/action-queue")[0] == 403
        assert own.req("GET", "/api/research/action-queue")[0] == 403
        assert usr.req("PATCH", "/api/research/action-queue/376", {"internal_review_notes": "x"})[0] == 403
        assert own.req("PATCH", "/api/research/action-queue/376", {"internal_review_notes": "x"})[0] == 403

        # 2. Exact 6 seeded items in priority order + live status kept separate + zero PII
        st, adm_q = adm.req("GET", "/api/research/action-queue")
        assert st == 200
        assert [it["pg_id"] for it in adm_q["items"]] == [376, 384, 380, 374, 367, 379]
        raw_q = json.dumps(adm_q)
        assert SENT_PHONE not in raw_q and SENT_EMAIL not in raw_q
        item_376 = adm_q["items"][0]
        assert item_376["recommendation"] == "candidate_for_removal_review"
        assert item_376["actual_approval_status"] == "approved"
        assert item_376["actual_verification_status"] == "source_listed"

        # 3. Research task scoping: Researcher A sees #376; Researcher B does NOT see or edit #376
        st, q_a = res_a.req("GET", "/api/research/action-queue")
        assert st == 200 and 376 in [it["pg_id"] for it in q_a["items"]]
        st, q_b = res_b.req("GET", "/api/research/action-queue")
        assert st == 200 and 376 not in [it["pg_id"] for it in q_b["items"]]
        assert res_b.req("PATCH", "/api/research/action-queue/376", {"internal_review_notes": "hijack"})[0] == 403

        # 4. Disallowed mutation keys rejected with 400
        for bad_body in [
            {"approval_status": "rejected"},
            {"verification_status": "physically_verified"},
            {"owner_confirmation_status": "owner_confirmed"},
            {"recommendation": "retain"},
            {"priority_rank": 99},
            {"monthly_rent": 5000},
            {"contact_phone": SENT_PHONE},
            {"consent_to_publish": 1},
        ]:
            assert res_a.req("PATCH", "/api/research/action-queue/376", bad_body)[0] == 400, f"Must reject {bad_body}"

        # 5. Legitimate internal note + evidence reference save, non-PII audit log, no-op skip
        st, save1 = res_a.req("PATCH", "/api/research/action-queue/376", {
            "internal_review_notes": SENT_NOTE,
            "evidence_references": SENT_REF,
        })
        assert st == 200 and save1["no_op"] is False
        st, save2 = res_a.req("PATCH", "/api/research/action-queue/376", {
            "internal_review_notes": SENT_NOTE,
            "evidence_references": SENT_REF,
        })
        assert st == 200 and save2["no_op"] is True

        st, logs = adm.req("GET", "/api/admin/audit-logs")
        assert st == 200
        aq_logs = [l for l in logs["items"] if l["action"] == "update_action_queue_note"]
        assert len(aq_logs) == 1, "No-op save must not insert an audit row!"
        assert SENT_NOTE not in aq_logs[0]["details"] and SENT_REF not in aq_logs[0]["details"]
        det = json.loads(aq_logs[0]["details"])
        assert det == {"pg_id": 376, "notes_changed": True, "evidence_refs_changed": True}

        # 6. Public APIs never expose queue fields or internal notes
        for pub_path in ["/api/pgs?near_ait=1", "/api/pgs/376", "/api/collections/acharya-institute", "/api/compare?ids=376,384"]:
            st, pres = guest.req("GET", pub_path)
            assert st == 200
            raw_p = json.dumps(pres)
            assert SENT_NOTE not in raw_p and SENT_REF not in raw_p
            assert "listing_action_queue" not in raw_p and "internal_review_notes" not in raw_p
            assert SENT_PHONE not in raw_p and SENT_EMAIL not in raw_p

        # 7. Underlying PG status/contact/consent untouched
        st, pg_after = guest.req("GET", "/api/pgs/376")
        assert st == 200
        assert pg_after["item"]["approval_status"] == "approved"
        assert pg_after["item"]["verification_status"] == "source_listed"
        assert pg_after["item"]["owner_confirmation_status"] == "unconfirmed"
        assert pg_after["item"]["contact_phone"] is None

        print("ALL LISTING ACTION QUEUE TESTS PASSED (7/7 groups).")
    finally:
        httpd.shutdown()
        httpd.server_close()
        _TMP.cleanup()


if __name__ == "__main__":
    run()
