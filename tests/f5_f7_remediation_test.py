"""Focused regression tests for F5 & F7 remediation (F6 intentionally unimplemented).

Uses an isolated temporary SQLite DB and synthetic sentinel values only.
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

_TMP = tempfile.TemporaryDirectory(prefix="ns_f5_f7_test_")
os.environ["SQLITE_DB_PATH"] = str(Path(_TMP.name) / "f5f7.db")
os.environ["QUIET_LOGS"] = "1"
os.environ["DEMO_MODE"] = "false"

from backend import db as dbmod  # noqa: E402
from backend import server  # noqa: E402

SENT_DUP_PHONE = "+919000022201"
SENT_DUP_EMAIL = "dup-sentinel@example.invalid"
SENT_TASK_PHONE = "+919000022202"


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

    _seed_user(conn, "Admin", "adm@f5f7.local", "TestPass#123", "admin")
    res_a_id = _seed_user(conn, "Researcher A", "resa@f5f7.local", "TestPass#123", "research")
    res_b_id = _seed_user(conn, "Researcher B", "resb@f5f7.local", "TestPass#123", "research")
    _seed_user(conn, "Public User", "pub@f5f7.local", "TestPass#123", "user")

    # Duplicate pair A & B sharing phone and close coords
    dup_a = conn.execute(
        """
        INSERT INTO pgs (slug, name, city, state, locality, lat, lng, gender_category, contact_phone, contact_email, source_name, approval_status, verification_status, owner_confirmation_status, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
        VALUES ('dup-a', 'Sunrise Duplicate Test PG', 'Bengaluru', 'Karnataka', 'Soladevanahalli', 13.0850, 77.4830, 'girls', ?, ?, 'Public Directory', 'pending', 'pending_review', 'unconfirmed', 1, 0.1, '[]', ?, ?)
        """,
        (SENT_DUP_PHONE, SENT_DUP_EMAIL, now, now),
    ).lastrowid
    dup_b = conn.execute(
        """
        INSERT INTO pgs (slug, name, city, state, locality, lat, lng, gender_category, contact_phone, source_name, approval_status, verification_status, owner_confirmation_status, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
        VALUES ('dup-b', 'Sunrise Duplicate Test PG Two', 'Bengaluru', 'Karnataka', 'Soladevanahalli', 13.0851, 77.4831, 'girls', ?, 'Public Directory', 'pending', 'pending_review', 'unconfirmed', 1, 0.11, '[]', ?, ?)
        """,
        (SENT_DUP_PHONE, now, now),
    ).lastrowid
    conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, confirmation_status, is_public_business, consent_to_publish, created_at) VALUES (?, 'phone', ?, 'confirmed', 0, 0, ?)",
        (dup_b, SENT_DUP_PHONE, now),
    )

    # #401 locked reference PG + tracker row + research_task
    conn.execute(
        """
        INSERT INTO pgs (id, slug, name, city, state, locality, lat, lng, gender_category, source_name, approval_status, verification_status, owner_confirmation_status, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
        VALUES (401, 'ref-401', 'MyRoomie Flora', 'Bengaluru', 'Karnataka', 'Soladevanahalli', 13.0860, 77.4840, 'girls', 'Official', 'pending', 'source_listed', 'unconfirmed', 1, 0.27, '[]', ?, ?)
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

    # Assigned task A (with contact sentinel) and unassigned backlog task U
    pg_a = dup_a
    conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, confirmation_status, is_public_business, consent_to_publish, created_at) VALUES (?, 'phone', ?, 'unconfirmed', 0, 0, ?)",
        (pg_a, SENT_TASK_PHONE, now),
    )
    t_a = conn.execute(
        "INSERT INTO research_tasks (pg_id, assigned_to_user_id, workflow_status, priority_pilot, source_type, updated_at, created_at) VALUES (?, ?, 'DISCOVERED', 'ait', 'public_directory', ?, ?)",
        (pg_a, res_a_id, now, now),
    ).lastrowid
    t_u = conn.execute(
        "INSERT INTO research_tasks (pg_id, assigned_to_user_id, workflow_status, priority_pilot, source_type, updated_at, created_at) VALUES (?, NULL, 'DISCOVERED', 'ait', 'public_directory', ?, ?)",
        (dup_b, now, now),
    ).lastrowid
    conn.commit()
    conn.close()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.NammaStayHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    try:
        guest = Client(base)
        pub = Client(base)
        res_a = Client(base)
        res_b = Client(base)
        adm = Client(base)

        assert pub.req("POST", "/api/auth/login", {"email": "pub@f5f7.local", "password": "TestPass#123"})[0] == 200
        assert res_a.req("POST", "/api/auth/login", {"email": "resa@f5f7.local", "password": "TestPass#123"})[0] == 200
        assert res_b.req("POST", "/api/auth/login", {"email": "resb@f5f7.local", "password": "TestPass#123"})[0] == 200
        assert adm.req("POST", "/api/auth/login", {"email": "adm@f5f7.local", "password": "TestPass#123"})[0] == 200

        # 1. F5 RBAC on admin duplicate/dossier routes
        assert guest.req("GET", "/api/admin/duplicates")[0] == 401
        assert pub.req("GET", "/api/admin/duplicates")[0] == 403
        assert res_a.req("GET", "/api/admin/duplicates")[0] == 403
        assert res_a.req("GET", f"/api/admin/pgs/{dup_a}/review-dossier")[0] == 403

        # 2. F5 GET /api/admin/duplicates masks raw contact_phone and exposes contact_meta
        st, dups = adm.req("GET", "/api/admin/duplicates")
        assert st == 200 and len(dups["pairs"]) >= 1
        pair = next(p for p in dups["pairs"] if {p["a"]["id"], p["b"]["id"]} == {dup_a, dup_b})
        assert "contact_phone" not in pair["a"] and "contact_phone" not in pair["b"]
        assert pair["a"]["contact_meta"]["has_contact_phone"] is True
        assert pair["b"]["contact_meta"]["has_contact_phone"] is True
        assert pair["b"]["contact_meta"]["confirmed_count"] == 1
        assert pair["b"]["contact_meta"]["consented_count"] == 0
        raw_dups = json.dumps(dups)
        assert SENT_DUP_PHONE not in raw_dups and SENT_DUP_EMAIL not in raw_dups, "F5 leak in /api/admin/duplicates"

        # 3. F5 GET /api/admin/pgs/:id/review-dossier strips contact_phone from duplicates[]
        st, dos = adm.req("GET", f"/api/admin/pgs/{dup_a}/review-dossier")
        assert st == 200 and len(dos["duplicates"]) >= 1
        d_item = next(x for x in dos["duplicates"] if x["id"] == dup_b)
        assert "contact_phone" not in d_item
        assert d_item["contact_meta"]["has_contact_phone"] is True
        assert d_item["contact_meta"]["confirmed_count"] == 1
        assert SENT_DUP_PHONE not in json.dumps(dos["duplicates"]), "F5 leak in dossier duplicates[]"
        # Legitimate Admin contact access on top-level dos["contacts"] preserved
        assert any(c["value"] == SENT_TASK_PHONE for c in dos["contacts"])

        # 4. F7 #401 locked-reference guard (blocks both research & admin)
        assert res_a.req("POST", "/api/research/pgs/401/contacts", {"channel": "phone", "outcome": "no_answer"})[0] == 403
        assert adm.req("POST", "/api/research/pgs/401/contacts", {"channel": "phone", "outcome": "no_answer"})[0] == 403
        assert res_a.req("PATCH", f"/api/research/tasks/{t_401}", {"workflow_status": "DATA_COLLECTED"})[0] == 403
        assert adm.req("PATCH", f"/api/research/tasks/{t_401}", {"workflow_status": "DATA_COLLECTED"})[0] == 403

        # 5. F7 task scoping & cross-user isolation
        st, tasks_a = res_a.req("GET", "/api/research/tasks?pilot=ait")
        assert st == 200
        ids_a = {x["id"] for x in tasks_a["items"]}
        assert t_a in ids_a and t_u in ids_a
        assert SENT_TASK_PHONE not in json.dumps(tasks_a)

        st, tasks_b = res_b.req("GET", "/api/research/tasks?pilot=ait")
        assert st == 200
        ids_b = {x["id"] for x in tasks_b["items"]}
        assert t_a not in ids_b, "Researcher B must NOT see Researcher A's assigned task!"
        assert t_u in ids_b
        assert SENT_TASK_PHONE not in json.dumps(tasks_b)

        # Researcher B cannot modify or log contacts on Researcher A's task
        assert res_b.req("PATCH", f"/api/research/tasks/{t_a}", {"workflow_status": "CONTACTED"})[0] == 403
        assert res_b.req("POST", f"/api/research/pgs/{pg_a}/contacts", {"channel": "phone", "outcome": "no_answer"})[0] == 403

        # Researcher A can update own task, CANNOT reassign to Researcher B
        assert res_a.req("PATCH", f"/api/research/tasks/{t_a}", {"workflow_status": "DATA_COLLECTED"})[0] == 200
        assert res_a.req("PATCH", f"/api/research/tasks/{t_a}", {"assigned_to_user_id": res_b_id})[0] == 403

        # Admin keeps full oversight & can see all tasks and reassign
        st, tasks_adm = adm.req("GET", "/api/research/tasks?pilot=ait")
        assert st == 200 and {t_a, t_u, t_401}.issubset({x["id"] for x in tasks_adm["items"]})
        assert SENT_TASK_PHONE not in json.dumps(tasks_adm)
        assert adm.req("PATCH", f"/api/research/tasks/{t_a}", {"assigned_to_user_id": res_b_id})[0] == 200

        # 6. Zero raw PII in audit logs
        st, logs = adm.req("GET", "/api/admin/audit-logs")
        assert st == 200
        raw_logs = json.dumps(logs)
        for s in (SENT_DUP_PHONE, SENT_DUP_EMAIL, SENT_TASK_PHONE):
            assert s not in raw_logs, "PII leaked into audit_logs!"

        print("ALL F5 & F7 REGRESSION TESTS PASSED (6/6 groups).")
    finally:
        httpd.shutdown()
        httpd.server_close()
        _TMP.cleanup()


if __name__ == "__main__":
    run()
