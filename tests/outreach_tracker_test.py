"""
Namma Stay — Focused tests for AIT Girls PG Owner Outreach Tracker auditability & integrity:
  1. Legacy {status, note} records migrate & load without losing data.
  2. One field can be owner_confirmed with its own source/date while other 8 stay unchanged.
  3. Two fields can have distinct confirmation dates and structured sources.
  4. owner_confirmed without required date/source is rejected (no partial writes);
     retain_evidence_ack cannot bypass missing evidence validation.
  5. official_website and directory_claim do not count as owner_confirmed.
  6. Responder name and role persist independently across updates.
  7. Invalid role/date/source values are rejected without tracker or audit writes.
  8. Editing an owner_confirmed note without changing evidence requires explicit acknowledgement (400).
  9. Explicit retain_evidence_ack preserves old date/source & records acknowledgement in audit diff.
 10. Updating an owner_confirmed claim with new date/source updates cleanly & logs from->to
     for confirmed_at and source_type + boolean source_reference_changed/note_changed.
 11. Pure no-op saves return 200 (no_op=True) and create NO audit_logs row.
 12. Audit logs and GET responses contain no protected contacts, source.reference, or note text.
 13. Unauthenticated returns 401; unauthorized roles return 403; PG #401 remains read-only (403).
 14. pgs, property_contacts, field_verifications, contact_history, and research_tasks remain unchanged.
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

TMP_DIR = Path(tempfile.mkdtemp(prefix="nammastay_ot_test_"))
os.environ["SQLITE_DB_PATH"] = str(TMP_DIR / "outreach.db")
os.environ["QUIET_LOGS"] = "1"
os.environ["DEMO_MODE"] = "false"

from backend import db  # noqa: E402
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
                return resp.status, json.loads(raw) if "application/json" in resp.headers.get("Content-Type", "") else raw
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw


def _seed_user(conn, name: str, email: str, password: str, role: str) -> int:
    pw_hash, salt = db.hash_password(password)
    now = db.utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 1, 0, 'Bengaluru', '{}', 'active', ?, ?)
        """,
        (name, email, pw_hash, salt, role, now, now),
    )
    return cur.lastrowid


def run_tests() -> None:
    conn = db.get_connection()
    db.init_schema(conn)
    db.migrate_schema(conn)
    db.seed_reference_data(conn)

    _seed_user(conn, "Public User", "pub@test.local", "TestPass#123", "user")
    _seed_user(conn, "PG Owner", "owner@test.local", "TestPass#123", "owner")
    _seed_user(conn, "Researcher", "research@test.local", "TestPass#123", "research")
    _seed_user(conn, "Admin", "admin@test.local", "TestPass#123", "admin")

    now = db.utc_now_iso()
    for pid, slug, name, web, verif in [
        (401, "test-ref-401", "MyRoomie Flora", "https://example.com/flora", "source_listed"),
        (402, "test-trk-402", "Haven Stays Sapthagiri", "https://example.com/haven", "source_listed"),
        (406, "test-trk-406", "Innclave PG for Girls", None, "pending_review"),
    ]:
        conn.execute(
            """
            INSERT INTO pgs (
                id, slug, name, city, state, locality, lat, lng, gender_category,
                official_website, source_name, approval_status, verification_status,
                owner_confirmation_status, geo_validated, last_updated_at, created_at
            ) VALUES (?, ?, ?, 'Bengaluru', 'Karnataka', 'Chikkasandra', 13.0705, 77.5027, 'girls', ?, 'TestSrc', 'pending', ?, 'unconfirmed', 0, ?, ?)
            """,
            (pid, slug, name, web, verif, now, now),
        )
        conn.execute(
            """
            INSERT INTO research_tasks (pg_id, workflow_status, priority_pilot, source_type, research_notes, date_collected, updated_at, created_at)
            VALUES (?, 'DISCOVERED', 'ait', 'public_directory', 'seed note', ?, ?, ?)
            """,
            (pid, now, now, now),
        )

    conn.execute(
        """
        INSERT INTO property_contacts (pg_id, contact_type, value, label, confirmation_status, created_at, is_public_business, consent_to_publish)
        VALUES (402, 'phone', '+919876543210', 'Secret Phone', 'unconfirmed', ?, 1, 0),
               (402, 'email', 'secret-owner@example.com', 'Secret Email', 'unconfirmed', ?, 1, 0)
        """,
        (now, now),
    )
    conn.execute(
        "INSERT INTO field_verifications (pg_id, field_name, verification_status, verified_at) VALUES (402, 'locality', 'unverified', ?)",
        (now,),
    )
    conn.execute(
        "INSERT INTO contact_history (pg_id, channel, contacted_role, outcome, contacted_at, created_at) VALUES (402, 'phone', 'unknown', 'no_answer', ?, ?)",
        (now, now),
    )

    legacy_401 = {
        "girls_only": {"status": "official_website", "note": "Listed on official site"},
        "room_wise_rent": {"status": "official_website", "note": "Starting price only"},
    }
    legacy_402 = {
        "girls_only": {"status": "official_website", "note": "Official listing"},
        "amenities": {"status": "official_website", "note": "6 amenities on site"},
        "room_wise_rent": {"status": "missing", "note": "Undisclosed"},
    }
    legacy_406 = {
        "girls_only": {"status": "directory_claim", "note": "3rd party only"},
        "room_wise_rent": {"status": "directory_claim", "note": "Advertised only"},
    }
    conn.execute(
        "INSERT INTO owner_outreach_tracker (pg_id, is_reference, outreach_status, checklist_json, confirmation_notes, source_evidence, updated_at, created_at) VALUES (401, 1, 'not_contacted', ?, 'Ref locked', 'https://example.com/flora', ?, ?)",
        (json.dumps(legacy_401), now, now),
    )
    conn.execute(
        "INSERT INTO owner_outreach_tracker (pg_id, is_reference, outreach_status, checklist_json, confirmation_notes, source_evidence, updated_at, created_at) VALUES (402, 0, 'not_contacted', ?, 'Legacy note', 'https://example.com/haven', ?, ?)",
        (json.dumps(legacy_402), now, now),
    )
    conn.execute(
        "INSERT INTO owner_outreach_tracker (pg_id, is_reference, outreach_status, checklist_json, confirmation_notes, source_evidence, updated_at, created_at) VALUES (406, 0, 'not_contacted', ?, '', 'Directory', ?, ?)",
        (json.dumps(legacy_406), now, now),
    )
    conn.commit()
    db.migrate_schema(conn)

    snap_pgs = [tuple(r) for r in conn.execute("SELECT * FROM pgs ORDER BY id").fetchall()]
    snap_pc = [tuple(r) for r in conn.execute("SELECT * FROM property_contacts ORDER BY id").fetchall()]
    snap_fv = [tuple(r) for r in conn.execute("SELECT * FROM field_verifications ORDER BY id").fetchall()]
    snap_ch = [tuple(r) for r in conn.execute("SELECT * FROM contact_history ORDER BY id").fetchall()]
    snap_rt = [tuple(r) for r in conn.execute("SELECT * FROM research_tasks ORDER BY id").fetchall()]

    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.NammaStayHandler)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    try:
        guest, pub, owner, research, admin = Client(base), Client(base), Client(base), Client(base), Client(base)

        # Auth & RBAC
        assert guest.req("GET", "/api/research/outreach-tracker")[0] == 401
        assert guest.req("PATCH", "/api/research/outreach-tracker/402", {"outreach_status": "contact_attempted"})[0] == 401
        assert pub.req("POST", "/api/auth/login", {"email": "pub@test.local", "password": "TestPass#123"})[0] == 200
        assert owner.req("POST", "/api/auth/login", {"email": "owner@test.local", "password": "TestPass#123"})[0] == 200
        assert research.req("POST", "/api/auth/login", {"email": "research@test.local", "password": "TestPass#123"})[0] == 200
        assert admin.req("POST", "/api/auth/login", {"email": "admin@test.local", "password": "TestPass#123"})[0] == 200
        assert pub.req("GET", "/api/research/outreach-tracker")[0] == 403
        assert owner.req("GET", "/api/research/outreach-tracker")[0] == 403
        assert owner.req("PATCH", "/api/research/outreach-tracker/402", {"outreach_status": "contact_attempted"})[0] == 403

        # Legacy load & no PII leak
        st, data = research.req("GET", "/api/research/outreach-tracker")
        assert st == 200
        raw_get = json.dumps(data)
        assert "9876543210" not in raw_get and "secret-owner@example.com" not in raw_get
        by_id = {x["pg_id"]: x for x in data["items"]}
        assert by_id[402]["checklist"]["girls_only"] == {
            "status": "official_website",
            "note": "Official listing",
            "confirmed_at": None,
            "source": None,
        }
        assert by_id[402]["owner_confirmed_count"] == 0 and by_id[406]["owner_confirmed_count"] == 0

        # #401 remains locked
        assert admin.req("PATCH", "/api/research/outreach-tracker/401", {"outreach_status": "contact_attempted"})[0] == 403

        # Invalid inputs rejected with ZERO audit writes (incl. retain_evidence_ack cannot bypass missing evidence!)
        audit_before = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
        bad_cases = [
            ("owner_confirmed missing evidence", {"checklist": {"room_wise_rent": {"status": "owner_confirmed", "note": "x"}}}),
            ("ack cannot bypass missing date", {"checklist": {"room_wise_rent": {"status": "owner_confirmed", "retain_evidence_ack": True, "source": {"type": "owner_direct", "reference": "Call"}}}}),
            ("ack cannot bypass missing source", {"checklist": {"room_wise_rent": {"status": "owner_confirmed", "retain_evidence_ack": True, "confirmed_at": "2026-12-28"}}}),
            ("invalid source type", {"checklist": {"room_wise_rent": {"status": "owner_confirmed", "confirmed_at": "2026-12-28", "source": {"type": "rumor", "reference": "heard"}}}}),
            ("invalid date", {"checklist": {"girls_only": {"status": "official_website", "confirmed_at": "2026-02-30"}}}),
            ("invalid responder_role", {"responder_role": "broker"}),
        ]
        for label, payload in bad_cases:
            st, err = research.req("PATCH", "/api/research/outreach-tracker/402", payload)
            assert st == 400, f"{label}: expected 400, got {st} ({err})"
        assert conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == audit_before

        # First confirmation: room_wise_rent + responder
        st, r1 = research.req("PATCH", "/api/research/outreach-tracker/402", {
            "outreach_status": "response_received",
            "responder_name": "R. Kumar",
            "responder_role": "manager",
            "checklist": {
                "room_wise_rent": {
                    "status": "owner_confirmed",
                    "note": "Double 9500, Triple 7500",
                    "confirmed_at": "2026-12-20",
                    "source": {"type": "owner_direct", "reference": "Signed tariff sheet v1"},
                }
            },
        })
        assert st == 200 and r1["no_op"] is False
        assert r1["audit_diff"]["fields"]["room_wise_rent"] == {
            "status": {"from": "missing", "to": "owner_confirmed"},
            "note_changed": True,
            "confirmed_at": {"from": None, "to": "2026-12-20"},
            "source_type": {"from": None, "to": "owner_direct"},
            "source_reference_changed": True,
        }

        # Pure no-op save returns 200 (no_op=True) and writes NO audit_logs row
        cnt_before_noop = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
        st, noop = research.req("PATCH", "/api/research/outreach-tracker/402", {
            "outreach_status": "response_received",
            "responder_name": "R. Kumar",
            "responder_role": "manager",
            "checklist": {
                "room_wise_rent": {
                    "status": "owner_confirmed",
                    "note": "Double 9500, Triple 7500",
                    "confirmed_at": "2026-12-20",
                    "source": {"type": "owner_direct", "reference": "Signed tariff sheet v1"},
                }
            },
        })
        assert st == 200 and noop["no_op"] is True
        assert conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == cnt_before_noop

        # Editing owner_confirmed note WITHOUT changing evidence & WITHOUT ack -> 400 (no audit write)
        st, stale = research.req("PATCH", "/api/research/outreach-tracker/402", {
            "checklist": {
                "room_wise_rent": {
                    "status": "owner_confirmed",
                    "note": "Double Rs. 9,500; Triple Rs. 7,500",
                }
            }
        })
        assert st == 400 and stale.get("requires_evidence_ack") is True
        assert conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == cnt_before_noop

        # Wording-only ack retains old date/source & logs explicit evidence_retention_acknowledged=True
        st, ack_res = research.req("PATCH", "/api/research/outreach-tracker/402", {
            "checklist": {
                "room_wise_rent": {
                    "status": "owner_confirmed",
                    "note": "Double Rs. 9,500; Triple Rs. 7,500",
                    "retain_evidence_ack": True,
                }
            }
        })
        assert st == 200 and ack_res["no_op"] is False
        assert ack_res["item"]["checklist"]["room_wise_rent"]["confirmed_at"] == "2026-12-20"
        assert ack_res["item"]["checklist"]["room_wise_rent"]["source"]["reference"] == "Signed tariff sheet v1"
        assert ack_res["audit_diff"]["fields"]["room_wise_rent"] == {
            "note_changed": True,
            "evidence_retention_acknowledged": True,
        }

        # Changing underlying claim with new date & source updates cleanly & logs from->to
        st, upd_res = admin.req("PATCH", "/api/research/outreach-tracker/402", {
            "checklist": {
                "room_wise_rent": {
                    "status": "owner_confirmed",
                    "note": "Double 10,000; Triple 8,000",
                    "confirmed_at": "2026-12-29",
                    "source": {"type": "official_document", "reference": "Revised PDF p.2"},
                },
                "deposit_refund": {
                    "status": "owner_confirmed",
                    "note": "1 mo refundable",
                    "confirmed_at": "2026-12-28",
                    "source": {"type": "owner_direct", "reference": "Email confirmation"},
                },
            }
        })
        assert st == 200 and upd_res["no_op"] is False
        assert upd_res["item"]["responder_name"] == "R. Kumar"
        assert upd_res["item"]["responder_role"] == "manager"
        assert upd_res["audit_diff"]["fields"]["room_wise_rent"] == {
            "note_changed": True,
            "confirmed_at": {"from": "2026-12-20", "to": "2026-12-29"},
            "source_type": {"from": "owner_direct", "to": "official_document"},
            "source_reference_changed": True,
        }
        # Distinct dates preserved
        assert upd_res["item"]["checklist"]["room_wise_rent"]["confirmed_at"] == "2026-12-29"
        assert upd_res["item"]["checklist"]["deposit_refund"]["confirmed_at"] == "2026-12-28"

        # Completion strictly 2/9 = 22% (official_website fields NOT counted)
        _, data2 = research.req("GET", "/api/research/outreach-tracker")
        it402 = [x for x in data2["items"] if x["pg_id"] == 402][0]
        assert it402["owner_confirmed_count"] == 2 and it402["completion_pct"] == 22

        # Audit privacy: ZERO source references, note text, full checklist, or protected contacts
        logs = conn.execute("SELECT details FROM audit_logs WHERE action='update_outreach_tracker'").fetchall()
        assert len(logs) == 3, f"Expected exactly 3 audit rows (no-op skipped!), got {len(logs)}"
        for (details,) in logs:
            for forbidden in ("9876543210", "secret-owner@example.com", "Signed tariff sheet", "Revised PDF", "Email confirmation", "Double 9500", "Double 10,000", "1 mo refundable", '"checklist"'):
                assert forbidden not in details, f"Forbidden value '{forbidden}' found in audit log: {details}"

        # Zero side effects on pgs, property_contacts, field_verifications, contact_history, research_tasks
        assert [tuple(r) for r in conn.execute("SELECT * FROM pgs ORDER BY id").fetchall()] == snap_pgs
        assert [tuple(r) for r in conn.execute("SELECT * FROM property_contacts ORDER BY id").fetchall()] == snap_pc
        assert [tuple(r) for r in conn.execute("SELECT * FROM field_verifications ORDER BY id").fetchall()] == snap_fv
        assert [tuple(r) for r in conn.execute("SELECT * FROM contact_history ORDER BY id").fetchall()] == snap_ch
        assert [tuple(r) for r in conn.execute("SELECT * FROM research_tasks ORDER BY id").fetchall()] == snap_rt

        print("ALL 14 PRE-PILOT TRACKER INTEGRITY TESTS PASSED!")
    finally:
        httpd.shutdown()
        conn.close()


if __name__ == "__main__":
    run_tests()
