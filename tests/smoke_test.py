"""
Namma Stay — End-to-End Automated Smoke & Security Test Suite.
Runs against an isolated temp SQLite DB on an ephemeral port.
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
os.environ["SQLITE_DB_PATH"] = str(TMP_DIR / "test.db")
os.environ["QUIET_LOGS"] = "1"
os.environ["DEMO_MODE"] = "true"
os.environ["EXPOSE_DEMO_OTP"] = "true"
os.environ["EXPOSE_DEMO_AUTH_TOKENS"] = "true"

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
                ctype = resp.headers.get("Content-Type", "")
                return resp.status, (json.loads(raw) if "application/json" in ctype else raw)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw


def run_tests() -> None:
    conn = db.get_connection()
    db.init_schema(conn)
    db.seed_database(conn)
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
        # 1. Static files & SPA shell
        st, html = guest.req("GET", "/")
        assert st == 200 and "Namma Stay" in html, f"Homepage failed: {st}"
        for asset in ["/css/styles.css", "/js/app.js", "/js/views.js", "/js/components.js", "/js/map.js", "/js/assistant.js", "/images/pg-common-area.jpg"]:
            ast, _ = guest.req("GET", asset)
            assert ast == 200, f"Asset missing: {asset} ({ast})"

        # 2. Health & Meta
        st, h = guest.req("GET", "/api/health")
        assert st == 200 and h["status"] == "ok"
        st, meta = guest.req("GET", "/api/meta")
        assert st == 200 and len(meta["localities"]) >= 8 and len(meta["amenities"]) >= 15

        # 3. Guest browsing: Search, Multi-filter, Sort
        st, all_pgs = guest.req("GET", "/api/pgs")
        assert st == 200 and len(all_pgs["items"]) == 8, f"Expected 8 approved demo PGs, got {len(all_pgs['items'])}"

        st, girls = guest.req("GET", "/api/pgs?gender=girls&food_included=1")
        assert st == 200 and all(p["gender_category"] == "girls" and p["food_included"] == 1 for p in girls["items"])

        st, filtered = guest.req("GET", "/api/pgs?max_rent=8000&amenities=wifi,drinking_water&sort=lowest_cost")
        assert st == 200 and len(filtered["items"]) >= 1

        # 4. Transparent pricing engine checks (including partial / Not disclosed!)
        st, detail = guest.req("GET", "/api/pgs/gulmohar-student-home-jayanagar-demo")
        assert st == 200
        pr = detail["item"]["pricing"]
        assert pr["is_partial"] is True and "Laundry" in pr["missing_items"], f"Missing items not flagged: {pr}"
        assert pr["estimated_monthly_total"] is None, "Insufficient data should not invent total!"

        st, full_d = guest.req("GET", "/api/pgs/banyan-courtyard-coliving-demo")
        assert st == 200
        assert full_d["item"]["pricing"]["estimated_monthly_total"] == 8200 + 600 + 500, f"Unexpected Banyan calc: {full_d['item']['pricing']}"
        assert full_d["item"]["pricing"]["base_sharing_label"] == "Triple Sharing", f"Expected Triple Sharing label: {full_d['item']['pricing']}"
        assert full_d["item"]["pricing"]["base_room_id"] is not None
        assert full_d["item"]["pricing"]["disclosed_recurring_count"] == 5
        assert full_d["item"]["pricing"]["total_recurring_fields"] == 5
        assert full_d["item"]["contact_available"] is False, "Demo listing must not fabricate contacts!"

        # 5. Side-by-side comparison (organic highlights)
        st, cmp = guest.req("GET", "/api/compare?ids=1,2,4,5")
        assert st == 200 and len(cmp["items"]) == 4
        assert cmp["highlights"]["lowest_rent_id"] is not None

        # 6. Guest blocked from protected endpoints
        for m, p, b in [
            ("GET", "/api/favorites", None),
            ("POST", "/api/favorites/1", {}),
            ("GET", "/api/owner/pgs", None),
            ("GET", "/api/admin/overview", None),
        ]:
            st, _ = guest.req(m, p, b)
            assert st == 401, f"Guest should be 401 on {m} {p}, got {st}"

        # 7. Email Auth: Register, Verify Email, Forgot/Reset Password
        st, reg = user_c.req("POST", "/api/auth/register", {
            "name": "Test Resident",
            "email": "resident.test@example.com",
            "password": "StrongPassword!1",
            "account_type": "user",
        })
        assert st == 201 and reg["demo_verify_token"]
        st, vf = user_c.req("POST", "/api/auth/verify-email", {"token": reg["demo_verify_token"]})
        assert st == 200 and vf["user"]["email_verified"] is True

        st, fg = user_c.req("POST", "/api/auth/forgot-password", {"email": "resident.test@example.com"})
        assert st == 200 and fg["demo_reset_token"]
        st, rs = user_c.req("POST", "/api/auth/reset-password", {"token": fg["demo_reset_token"], "new_password": "NewPassword!2"})
        assert st == 200
        st, lg = user_c.req("POST", "/api/auth/login", {"email": "resident.test@example.com", "password": "NewPassword!2"})
        assert st == 200

        # 8. Favorites + Review submission (pending moderation) + RBAC check
        st, _ = user_c.req("POST", "/api/favorites/1", {})
        assert st == 200
        st, favs = user_c.req("GET", "/api/favorites")
        assert st == 200 and len(favs["items"]) == 1

        st, rv = user_c.req("POST", "/api/pgs/1/reviews", {
            "cleanliness": 5, "food_quality": 4, "safety": 5,
            "staff_behaviour": 4, "facilities": 4, "value_for_money": 4,
            "comment": "Very transparent breakdown and clean rooms in this test.",
        })
        assert st == 201 and rv["status"] == "pending"

        # Regular user cannot access admin or owner endpoints
        st, _ = user_c.req("GET", "/api/admin/overview")
        assert st == 403
        st, _ = user_c.req("GET", "/api/owner/pgs")
        assert st == 403

        # 9. Phone OTP flow: send, cooldown 429, wrong OTP retry, valid OTP login
        otp_c = Client(base)
        st, o1 = otp_c.req("POST", "/api/auth/otp/send", {"phone": "9876543210"})
        assert st == 200 and len(o1["demo_otp"]) == 6
        st, _ = otp_c.req("POST", "/api/auth/otp/send", {"phone": "9876543210"})
        assert st == 429, "OTP cooldown must return 429"
        st, _ = otp_c.req("POST", "/api/auth/otp/verify", {"phone": "9876543210", "otp": "000000"})
        assert st == 401
        st, ov = otp_c.req("POST", "/api/auth/otp/verify", {"phone": "9876543210", "otp": o1["demo_otp"], "name": "OTP User"})
        assert st == 200 and ov["user"]["phone_verified"] is True

        # Google Sign-In honestly reports 501 when unconfigured
        st, g_resp = guest.req("POST", "/api/auth/google", {"id_token": ""})
        assert st == 501 and g_resp["configured"] is False

        # 10. Owner Portal: Submit new listing (starts pending, not verified!)
        st, _ = owner_c.req("POST", "/api/auth/login", {"email": "owner.demo@nammastay.example", "password": "OwnerPass#123"})
        assert st == 200
        st, created = owner_c.req("POST", "/api/owner/pgs", {
            "name": "Sunrise Test Stay",
            "city": "Bengaluru",
            "locality": "Koramangala",
            "address": "Test Road, Koramangala",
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
        assert st == 201 and created["item"]["approval_status"] == "pending" and created["item"]["verification_status"] == "pending"
        new_pg_id = created["item"]["id"]

        # Guest must NOT see unapproved listing yet
        st, _ = guest.req("GET", f"/api/pgs/{new_pg_id}")
        assert st == 404

        # 11. Admin Dashboard: Approve & verify listing + moderate review
        st, _ = admin_c.req("POST", "/api/auth/login", {"email": "admin.demo@nammastay.example", "password": "AdminPass#123"})
        assert st == 200
        st, ovw = admin_c.req("GET", "/api/admin/overview")
        assert st == 200 and ovw["stats"]["pending_approvals"] >= 2
        st, ap = admin_c.req("PATCH", f"/api/admin/pgs/{new_pg_id}", {
            "approval_status": "approved",
            "verification_status": "verified",
            "verification_notes": "Checked in automated test.",
        })
        assert st == 200 and ap["item"]["approval_status"] == "approved" and ap["item"]["verification_status"] == "verified"

        st, _ = guest.req("GET", f"/api/pgs/{new_pg_id}")
        assert st == 200

        # 12. AI Assistant grounding tests
        st, ai1 = guest.req("POST", "/api/assistant", {"message": "Show girls PG with food under ₹12,000"})
        assert st == 200 and ai1["mode"] == "grounded_db" and len(ai1["recommended_pgs"]) >= 1
        st, ai2 = guest.req("POST", "/api/assistant", {"message": "Explain this PG's pricing", "context_pg_id": full_d["item"]["id"]})
        assert st == 200 and "₹8,200" in ai2["reply"]
        st, ai3 = guest.req("POST", "/api/assistant", {"message": "How does Namma Stay work?"})
        assert st == 200 and "not a booking platform" in ai3["reply"].lower()
        st, ai4 = guest.req("POST", "/api/assistant", {"message": "Compare selected PGs", "compare_ids": [1, 2]})
        assert st == 200 and "side-by-side" in ai4["reply"].lower()

        print("ALL 12 END-TO-END TEST SUITES PASSED!")
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    run_tests()
