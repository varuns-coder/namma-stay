"""Regression tests for student-facing Namma Stay experience:
- Public API privacy (no unconsented contacts)
- Pending-property exclusion (search, detail, compare, AIT collection)
- Search, filter, sort & gender='not_disclosed' accuracy
- Comparison highlights, max-4 cap & partial-cost honesty
- Static UI sanity checks on student-facing UX improvements

Uses an isolated temp SQLite DB only; never touches data/namma_stay.db or seed DB.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = tempfile.TemporaryDirectory(prefix="ns_student_test_")
os.environ["SQLITE_DB_PATH"] = str(Path(_TMP.name) / "student.db")
os.environ["QUIET_LOGS"] = "1"
os.environ["DEMO_MODE"] = "false"

from backend import db as dbmod  # noqa: E402
from backend import server  # noqa: E402

SENT_PHONE = "+919000044401"
SENT_EMAIL = "student-sentinel@example.invalid"


def _get(base: str, path: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(base + path, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def run() -> None:
    conn = dbmod.get_connection()
    dbmod.init_schema(conn)
    dbmod.migrate_schema(conn)
    dbmod.seed_reference_data(conn)
    now = dbmod.utc_now_iso()

    # Approved PG 1: Girls, near AIT (0.5 km), disclosed rent + partial recurring, unconsented phone/email
    pg1 = conn.execute(
        """
        INSERT INTO pgs (slug, name, city, state, locality, address, lat, lng, gender_category,
                         food_included, electricity_charge_type, security_deposit, one_time_charges,
                         source_name, contact_phone, contact_email, publish_contact_consent,
                         approval_status, verification_status, owner_confirmation_status,
                         geo_validated, near_ait, distance_from_ait_km, ait_walking_distance_km,
                         images_json, last_updated_at, created_at)
        VALUES ('stu-alpha', 'Alpha Girls Residency', 'Bengaluru', 'Karnataka', 'Soladevanahalli', '1st Main', 13.084, 77.484, 'girls',
                1, 'metered', 15000, 1000,
                'OpenStreetMap (ODbL)', ?, ?, 0,
                'approved', 'source_listed', 'unconfirmed',
                1, 1, 0.5, 0.6,
                '[]', ?, ?)
        """,
        (SENT_PHONE, SENT_EMAIL, now, now),
    ).lastrowid
    conn.execute(
        "INSERT INTO pg_rooms (pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, availability_status) VALUES (?, 'Double Sharing', 2, 'non_ac', 'attached', 8000, 'Available')",
        (pg1,),
    )

    # Approved PG 2: Unknown gender ('not_disclosed'), near AIT (1.8 km), higher rent, approx pin (geo_validated=0)
    pg2 = conn.execute(
        """
        INSERT INTO pgs (slug, name, city, state, locality, address, lat, lng, gender_category,
                         source_name, approval_status, verification_status, owner_confirmation_status,
                         geo_validated, near_ait, distance_from_ait_km,
                         images_json, last_updated_at, created_at)
        VALUES ('stu-beta', 'Beta Student Homes', 'Bengaluru', 'Karnataka', 'Chikkasandra', '2nd Cross', 13.073, 77.495, 'not_disclosed',
                'OpenStreetMap (ODbL)', 'approved', 'source_listed', 'unconfirmed',
                0, 1, 1.8, '[]', ?, ?)
        """,
        (now, now),
    ).lastrowid
    conn.execute(
        "INSERT INTO pg_rooms (pg_id, room_type, sharing_count, ac_type, bathroom_type, monthly_rent, availability_status) VALUES (?, 'Single Occupancy', 1, 'non_ac', 'common', 11000, 'Available')",
        (pg2,),
    )

    # Approved PG 3, 4, 5 for max-4 compare cap test
    extra_ids = []
    for idx in (3, 4, 5):
        eid = conn.execute(
            """
            INSERT INTO pgs (slug, name, city, state, locality, lat, lng, gender_category,
                             source_name, approval_status, verification_status, owner_confirmation_status,
                             geo_validated, near_ait, distance_from_ait_km, images_json, last_updated_at, created_at)
            VALUES (?, ?, 'Bengaluru', 'Karnataka', 'Soladevanahalli', 13.085, 77.485, 'boys',
                    'OpenStreetMap (ODbL)', 'approved', 'source_listed', 'unconfirmed',
                    0, 1, 0.9, '[]', ?, ?)
            """,
            (f"stu-extra-{idx}", f"Extra Boys PG {idx}", now, now),
        ).lastrowid
        extra_ids.append(eid)

    # Pending AIT record (MUST NEVER appear publicly!)
    pg_pend = conn.execute(
        """
        INSERT INTO pgs (slug, name, city, state, locality, lat, lng, gender_category,
                         source_name, contact_phone, approval_status, verification_status,
                         owner_confirmation_status, geo_validated, near_ait, distance_from_ait_km,
                         images_json, last_updated_at, created_at)
        VALUES ('stu-pending', 'Secret Pending AIT PG', 'Bengaluru', 'Karnataka', 'Soladevanahalli', 13.085, 77.483, 'girls',
                'Public Directory', ?, 'pending', 'pending_review', 'unconfirmed', 0, 1, 0.2, '[]', ?, ?)
        """,
        (SENT_PHONE, now, now),
    ).lastrowid
    conn.commit()
    conn.close()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.NammaStayHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    try:
        # 1. Pending record excluded everywhere publicly
        st, plist = _get(base, "/api/pgs?near_ait=1")
        assert st == 200
        assert all(it["id"] != pg_pend for it in plist["items"]), "Pending PG leaked into /api/pgs!"
        assert SENT_PHONE not in json.dumps(plist) and SENT_EMAIL not in json.dumps(plist)

        assert _get(base, f"/api/pgs/{pg_pend}")[0] == 404

        st, col = _get(base, "/api/collections/acharya-institute")
        assert st == 200
        assert all(it["id"] != pg_pend for it in col["items"]), "Pending PG leaked into AIT collection!"
        assert SENT_PHONE not in json.dumps(col) and SENT_EMAIL not in json.dumps(col)

        # 2. Search, gender='not_disclosed', radius & sorting
        st, q_res = _get(base, "/api/collections/acharya-institute?q=Alpha")
        assert st == 200 and [it["id"] for it in q_res["items"]] == [pg1]

        st, nd_res = _get(base, "/api/collections/acharya-institute?gender=not_disclosed")
        assert st == 200 and [it["id"] for it in nd_res["items"]] == [pg2]

        st, g_res = _get(base, "/api/collections/acharya-institute?gender=girls")
        assert st == 200 and pg2 not in [it["id"] for it in g_res["items"]], "not_disclosed leaked into girls filter!"

        st, rad_res = _get(base, "/api/collections/acharya-institute?max_ait_km=1")
        assert st == 200 and pg2 not in [it["id"] for it in rad_res["items"]]

        st, sort_res = _get(base, "/api/collections/acharya-institute?sort=lowest_cost")
        assert st == 200 and sort_res["items"][0]["id"] == pg1

        # 3. Pricing honesty: partial total excludes deposit & one-time fees
        st, det1 = _get(base, f"/api/pgs/{pg1}")
        assert st == 200
        pr1 = det1["item"]["pricing"]
        assert pr1["min_rent"] == 8000
        assert pr1["security_deposit"] == 15000
        assert pr1["one_time_charges"] == 1000
        assert pr1["is_partial"] is True
        assert pr1["estimated_monthly_total"] == 8000  # must NOT fold deposit/one-time into monthly total!
        assert det1["item"]["contact_phone"] is None and det1["item"]["contact_email"] is None

        # 4. Comparison: excludes pending, highlights organic lowest rent, enforces max-4 cap
        st, cmp_res = _get(base, f"/api/compare?ids={pg1},{pg2},{pg_pend}")
        assert st == 200
        assert [it["id"] for it in cmp_res["items"]] == [pg1, pg2]
        assert cmp_res["highlights"]["lowest_rent_id"] == pg1
        assert SENT_PHONE not in json.dumps(cmp_res)

        st, cmp_cap = _get(base, f"/api/compare?ids={pg1},{pg2},{','.join(map(str, extra_ids))}")
        assert st == 200 and len(cmp_cap["items"]) == 4

        # 5. Static frontend UX checks
        views_txt = (ROOT / "frontend/js/views.js").read_text(encoding="utf-8")
        comp_txt = (ROOT / "frontend/js/components.js").read_text(encoding="utf-8")
        map_txt = (ROOT / "frontend/js/map.js").read_text(encoding="utf-8")
        assert views_txt.count("class=\"ait-spotlight\"") == 1, "Duplicate AIT spotlight still present on homepage!"
        assert "demo coordinates" not in views_txt.lower(), "Stale 'demo coordinates' text still present!"
        assert "geoConfidenceBadge" in comp_txt and "geoConfidenceBadge" in views_txt and "geoConfidenceBadge" in map_txt
        assert "VERIFICATION_GUIDE" in comp_txt and "VERIFICATION_GUIDE" in views_txt
        assert 'id="ait-f-q"' in views_txt

        print("ALL STUDENT EXPERIENCE & PUBLIC PRIVACY REGRESSION TESTS PASSED.")
    finally:
        httpd.shutdown()
        httpd.server_close()
        _TMP.cleanup()


if __name__ == "__main__":
    run()
