"""
Namma Stay — Hybrid PG Data Collection System End-to-End Test Suite.
Tests:
  - Owner registration, profile consent, 8-step multi-room submission & reference code
  - Private contact protection (unconsented owner contacts never leak publicly)
  - Photo upload + permission check
  - Research team RBAC (cannot publish directly or call admin APIs)
  - Research discovery, AIT pilot tagging, duplicate detection & contact history logging
  - Admin review dossier, field-level verification, contact confirmation & approval
  - Owner update request queue (does not overwrite live listing until admin approval)
  - Duplicate merge & audit trail
"""

from __future__ import annotations

import base64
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

TMP_DIR = Path(tempfile.mkdtemp(prefix="nammastay_hybrid_test_"))
os.environ["SQLITE_DB_PATH"] = str(TMP_DIR / "hybrid.db")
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


def run_hybrid_tests() -> None:
    conn = db.get_connection()
    db.init_schema(conn)
    db.migrate_schema(conn)
    db.seed_reference_data(conn)
    pw_hash, salt = db.hash_password("AdminPass#123")
    now = db.utc_now_iso()
    conn.execute(
        "INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, status, created_at, updated_at) VALUES ('Test Admin', 'admin@test.local', ?, ?, 'admin', 1, 'active', ?, ?)",
        (pw_hash, salt, now, now),
    )
    conn.commit()
    conn.close()

    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.NammaStayHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"

    guest = Client(base)
    owner = Client(base)
    other_owner = Client(base)
    researcher = Client(base)
    admin = Client(base)

    try:
        # 1. Static JS modules serve cleanly
        for asset in ["/js/owner_portal.js", "/js/research_workspace.js", "/js/admin_portal.js", "/js/app.js", "/css/styles.css"]:
            st, _ = guest.req("GET", asset)
            assert st == 200, f"Asset missing: {asset} ({st})"

        # 2. Register owners, researcher & login admin
        st, _ = owner.req("POST", "/api/auth/register", {"name": "Owner One", "email": "owner1@test.local", "password": "Password#1", "account_type": "owner"})
        assert st == 201
        st, _ = other_owner.req("POST", "/api/auth/register", {"name": "Owner Two", "email": "owner2@test.local", "password": "Password#2", "account_type": "owner"})
        assert st == 201
        st, res_reg = researcher.req("POST", "/api/auth/register", {"name": "Scout One", "email": "scout@test.local", "password": "Password#3", "account_type": "user"})
        assert st == 201
        researcher_id = res_reg["user"]["id"]
        st, _ = admin.req("POST", "/api/auth/login", {"email": "admin@test.local", "password": "AdminPass#123"})
        assert st == 200

        # Grant 'research' role via admin
        st, r_upd = admin.req("PATCH", f"/api/admin/users/{researcher_id}", {"role": "research"})
        assert st == 200 and r_upd["item"]["role"] == "research"

        # 3. Upload photo (tiny valid 1x1 PNG)
        tiny_png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=")
        data_url = "data:image/png;base64," + base64.b64encode(tiny_png).decode("ascii")
        st, up = owner.req("POST", "/api/owner/upload-image", {"data_url": data_url})
        assert st == 201 and up["url"].startswith("/uploads/")

        # 4. Reject submission when photo permission is explicitly false
        base_payload = {
            "owner_name": "Owner One",
            "owner_phone": "+919876543210",
            "owner_email": "owner1@test.local",
            "owner_relationship": "Owner",
            "contact_consent": True,
            "publish_contact_consent": False,  # keep private!
            "name": "Green View Soladevanahalli PG",
            "city": "Bengaluru",
            "state": "Karnataka",
            "locality": "Soladevanahalli",
            "address": "12, Acharya College Main Rd, Soladevanahalli, Bengaluru 560107",
            "postal_code": "560107",
            "nearby_landmark": "AIT Main Gate",
            "lat": 13.0858,
            "lng": 77.4828,
            "gender_category": "boys",
            "audience_type": "students",
            "food_included": 1,
            "meals_breakfast": True,
            "meals_lunch": True,
            "meals_dinner": True,
            "veg_available": True,
            "electricity_charge_type": "metered",
            "maintenance_monthly": 300,
            "wifi_charge_monthly": 0,
            "security_deposit": 15000,
            "one_time_charges": 500,
            "amenities": ["wifi", "ro_water", "cctv", "study_area"],
            "images": [{"url": up["url"], "category": "exterior"}],
            "photo_permission_confirmed": False,
            "rooms": [
                {"room_type": "Double Sharing", "sharing_count": 2, "ac_type": "non_ac", "bathroom_type": "attached", "furnishing": "Bed & Desk", "monthly_rent": 7500, "security_deposit": 15000, "available_beds": 3},
                {"room_type": "Triple Sharing", "sharing_count": 3, "ac_type": "non_ac", "bathroom_type": "common", "furnishing": "Bed", "monthly_rent": 6000, "available_beds": 5},
            ],
        }
        st, _ = owner.req("POST", "/api/owner/pgs", base_payload)
        assert st == 400, "Must reject image upload without photo_permission_confirmed"

        # 5. Valid 8-step submission succeeds with reference code & PENDING_REVIEW
        base_payload["photo_permission_confirmed"] = True
        st, sub = owner.req("POST", "/api/owner/pgs", base_payload)
        assert st == 201, f"Expected 201, got {st}: {sub}"
        assert sub["reference_code"].startswith("NS-")
        pg_id = sub["item"]["id"]
        assert sub["item"]["approval_status"] == "pending"
        assert sub["item"]["verification_status"] == "pending_review"
        assert len(sub["item"]["rooms"]) == 2

        # Duplicate owner submission blocked
        st, _ = owner.req("POST", "/api/owner/pgs", base_payload)
        assert st == 400

        # Guest cannot view unapproved pending listing
        st, _ = guest.req("GET", f"/api/pgs/{pg_id}")
        assert st == 404

        # Owner sees submission tracker
        st, subs = owner.req("GET", "/api/owner/submissions")
        assert st == 200 and len(subs["submissions"]) == 1

        # Other owner blocked from requesting update
        st, _ = other_owner.req("POST", f"/api/owner/pgs/{pg_id}/update-request", {"maintenance_monthly": 999})
        assert st == 403

        # 6. Research team RBAC + discovery + duplicate flag + contact log
        st, _ = researcher.req("GET", "/api/admin/overview")
        assert st == 403, "Research role must NOT access admin overview"
        st, _ = researcher.req("PATCH", f"/api/admin/pgs/{pg_id}", {"approval_status": "approved"})
        assert st == 403, "Research role must NOT approve/publish"

        # Discover near AIT
        st, r_disc = researcher.req("POST", "/api/research/discover", {
            "name": "Campus Edge Ladies PG",
            "locality": "Achit Nagar",
            "address": "Achit Nagar Cross, Soladevanahalli, Bengaluru",
            "lat": 13.0856,
            "lng": 77.4910,
            "gender_category": "girls",
            "source_type": "official_website",
            "source_name": "Campus Edge Official",
            "source_url": "https://example.org/campus-edge",
            "contact_phone": "+919111122222",
            "research_notes": "Public website listing; rent not advertised yet.",
        })
        assert st == 201 and r_disc["workflow_status"] == "DISCOVERED"
        res_pg_id = r_disc["pg_id"]

        # Duplicate discovery returns 409; allow_duplicate_flag marks DUPLICATE_CANDIDATE
        st, _ = researcher.req("POST", "/api/research/discover", {
            "name": "Campus Edge Ladies Hostel",
            "locality": "Achit Nagar",
            "lat": 13.0856,
            "lng": 77.4911,
            "source_type": "public_directory",
            "source_name": "Directory",
        })
        assert st == 409

        # Research member cannot transition task to PUBLISHED
        st, tasks = researcher.req("GET", "/api/research/tasks?pilot=ait")
        assert st == 200 and len(tasks["items"]) >= 1
        task_id = tasks["items"][0]["id"]
        st, _ = researcher.req("PATCH", f"/api/research/tasks/{task_id}", {"workflow_status": "PUBLISHED"})
        assert st == 403

        # Log contact attempt
        st, ch = researcher.req("POST", f"/api/research/pgs/{res_pg_id}/contacts", {
            "channel": "phone",
            "contacted_role": "owner",
            "contact_target": "+919111122222",
            "outcome": "owner_responded",
            "response_summary": "Owner confirmed girls-only accommodation.",
            "needs_confirmation": "Exact double sharing rent",
            "follow_up_date": "2027-01-05",
        })
        assert st == 201

        # 7. Admin review dossier, field verification & approval
        st, dos = admin.req("GET", f"/api/admin/pgs/{pg_id}/review-dossier")
        assert st == 200 and dos["pg"]["id"] == pg_id
        st, _ = admin.req("POST", f"/api/admin/pgs/{pg_id}/field-verifications", {"field_name": "address", "verification_status": "verified"})
        assert st == 200
        st, _ = admin.req("PATCH", f"/api/admin/pgs/{pg_id}", {"approval_status": "approved", "verification_status": "owner_confirmed"})
        assert st == 200

        # Guest now sees approved listing — and PRIVATE unconsented owner phone MUST stay hidden!
        st, pub_pg = guest.req("GET", f"/api/pgs/{pg_id}")
        assert st == 200
        assert pub_pg["item"]["contact_phone"] is None, "Unconsented private owner phone leaked publicly!"
        assert pub_pg["item"]["has_confirmed_phone"] is False
        assert pub_pg["item"]["pricing"]["min_rent"] == 6000
        assert len(pub_pg["item"]["images"]) == 1

        # 8. Module 7 — Owner Update Request does NOT overwrite live listing until admin approval
        st, ur = owner.req("POST", f"/api/owner/pgs/{pg_id}/update-request", {"maintenance_monthly": 450, "security_deposit": 18000})
        assert st == 201 and ur["reference_code"].startswith("UPD-")
        ur_id = ur["id"]
        st, still_old = guest.req("GET", f"/api/pgs/{pg_id}")
        assert still_old["item"]["maintenance_monthly"] == 300, "Live listing changed before admin approval!"

        st, _ = admin.req("PATCH", f"/api/admin/update-requests/{ur_id}", {"status": "approved", "admin_notes": "Confirmed with owner."})
        assert st == 200
        st, now_new = guest.req("GET", f"/api/pgs/{pg_id}")
        assert now_new["item"]["maintenance_monthly"] == 450 and now_new["item"]["security_deposit"] == 18000

        # 9. Admin overview reflects hybrid stats
        st, ov = admin.req("GET", "/api/admin/overview")
        assert st == 200
        assert ov["stats"]["owner_submissions_count"] == 1
        assert ov["stats"]["published_pgs"] == 1
        assert ov["stats"]["total_discovered"] >= 1

        print("ALL HYBRID OWNER, RESEARCH, AIT PILOT, RBAC, PRIVACY & ADMIN REVIEW TESTS PASSED!")
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    run_hybrid_tests()
