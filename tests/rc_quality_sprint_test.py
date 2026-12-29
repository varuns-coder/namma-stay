"""
Regression tests for the local release-quality sprint:
1. Public verification-history privacy (verification_notes, verification_history, field_verifications).
2. Website consent behavior on synthetic records (confirmed_website gating vs. approved official_website).
3. Pending listing exclusion across public endpoints.
Runs strictly against an isolated temp copy of data/namma_stay.db (zero mutations to live DB).
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="ns_rc_sprint_"))
    tmp_db = tmp_dir / "namma_stay.db"
    shutil.copy2(ROOT / "data" / "namma_stay.db", tmp_db)

    os.environ["SQLITE_DB_PATH"] = str(tmp_db)
    os.environ["DEMO_MODE"] = "false"
    os.environ["QUIET_LOGS"] = "1"

    sys.path.insert(0, str(ROOT))
    from backend import db as db_mod
    from backend import server as srv_mod

    _c_chk = db_mod.get_connection()
    _db_file = _c_chk.execute("PRAGMA database_list").fetchone()[2]
    _c_chk.close()
    assert Path(_db_file).resolve() == tmp_db.resolve(), f"Expected temp DB, got {_db_file}"

    # Ensure isolated admin session user for protected-endpoint verification
    admin_email = "rc.sprint.admin@test.invalid"
    admin_pw = "SprintTest#9876"
    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    pw_hash, salt = db_mod.hash_password(admin_pw)
    now = db_mod.utc_now_iso()
    conn.execute(
        "INSERT INTO users (name, email, password_hash, password_salt, role, email_verified, phone_verified, city, preferences_json, status, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, 'admin', 1, 0, 'Bengaluru', '{}', 'active', ?, ?)",
        ("RC Sprint Admin", admin_email, pw_hash, salt, now, now),
    )

    # Synthetic Case A: no pg.official_website, unconsented confirmed property_contacts website
    def add_syn_pg(slug: str, name: str, official_web: str | None) -> int:
        cur = conn.execute(
            "INSERT INTO pgs (slug, name, city, state, locality, lat, lng, gender_category, approval_status, verification_status, "
            "owner_confirmation_status, verification_notes, official_website, source_name, publish_contact_consent, geo_validated, "
            "is_demo, created_at, last_updated_at) "
            "VALUES (?, ?, 'Bengaluru', 'Karnataka', 'Indiranagar', 12.978, 77.640, 'not_disclosed', 'approved', 'source_listed', "
            "'unconfirmed', 'INTERNAL_SENTINEL_NOTE_DO_NOT_LEAK', ?, 'Synthetic Test', 0, 1, 0, ?, ?)",
            (slug, name, official_web, now, now),
        )
        return int(cur.lastrowid)

    syn_a = add_syn_pg("syn-web-a", "Synthetic Web A", None)
    conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, label, confirmation_status, is_public_business, consent_to_publish, created_at) "
        "VALUES (?, 'website', 'https://unconsented-a.example', 'Site', 'confirmed', 0, 0, ?)",
        (syn_a, now),
    )
    conn.execute(
        "INSERT INTO verification_records (pg_id, verification_status, method, evidence, admin_notes, created_at) "
        "VALUES (?, 'source_listed', 'internal_check', 'internal-ref', 'INTERNAL_VR_SENTINEL', ?)",
        (syn_a, now),
    )
    conn.execute(
        "INSERT INTO field_verifications (pg_id, field_name, verified_value, verification_status, method, verified_at, notes) "
        "VALUES (?, 'address', 'secret', 'verified', 'admin_check', ?, 'INTERNAL_FV_SENTINEL')",
        (syn_a, now),
    )
    conn.execute(
        "INSERT INTO property_sources (pg_id, source_name, source_type, source_url, advertised_rent_note, collected_at, notes, created_at) "
        "VALUES (?, 'Synthetic Official Source', 'official_website', 'https://syn-source.example', 'Starting from ₹9,000/mo', ?, 'INTERNAL_PS_NOTE_SENTINEL_DO_NOT_LEAK', ?)",
        (syn_a, now, now),
    )

    # Synthetic Case B: no pg.official_website, CONSENTED confirmed property_contacts website
    syn_b = add_syn_pg("syn-web-b", "Synthetic Web B", None)
    conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, label, confirmation_status, is_public_business, consent_to_publish, created_at) "
        "VALUES (?, 'website', 'https://consented-b.example', 'Site', 'confirmed', 1, 1, ?)",
        (syn_b, now),
    )

    # Synthetic Case C: approved pg.official_website + conflicting unconsented property_contacts website
    syn_c = add_syn_pg("syn-web-c", "Synthetic Web C", "https://approved-c.example")
    conn.execute(
        "INSERT INTO property_contacts (pg_id, contact_type, value, label, confirmation_status, is_public_business, consent_to_publish, created_at) "
        "VALUES (?, 'website', 'https://unconsented-override-c.example', 'Site', 'confirmed', 0, 0, ?)",
        (syn_c, now),
    )

    # Record expected count of approved OSM listings with official_website
    osm_web_ids = [
        r["id"]
        for r in conn.execute(
            "SELECT id FROM pgs WHERE approval_status='approved' AND source_name='OpenStreetMap (ODbL)' "
            "AND official_website IS NOT NULL AND official_website != ''"
        ).fetchall()
    ]
    pending_ids = [
        r["id"] for r in conn.execute("SELECT id FROM pgs WHERE approval_status != 'approved'").fetchall()
    ]
    expected_ait_ids = {
        r["id"] for r in conn.execute("SELECT id FROM pgs WHERE approval_status = 'approved' AND near_ait = 1").fetchall()
    }
    conn.commit()
    conn.close()

    port = free_port()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), srv_mod.NammaStayHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"

    try:
        def req(opener, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
            data = json.dumps(body).encode("utf-8") if body is not None else None
            r = urllib.request.Request(
                f"{base}{path}",
                data=data,
                method=method,
                headers={"Content-Type": "application/json"} if data is not None else {},
            )
            try:
                with opener.open(r, timeout=15) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                raw = e.read().decode("utf-8", errors="replace")
                return e.code, json.loads(raw)

        anon = urllib.request.build_opener()
        cj = http.cookiejar.CookieJar()
        adm = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

        # 1. Public #384 verification privacy (preserving physically_verified!)
        st, d384 = req(anon, "GET", "/api/pgs/384")
        assert st == 200
        pg384 = d384["item"]
        assert pg384["verification_status"] == "physically_verified", "#384 must stay physically_verified"
        assert pg384["owner_confirmation_status"] == "owner_confirmed", "#384 owner_confirmation_status untouched"
        assert pg384["verification_notes"] is None, "Public #384 verification_notes must be suppressed"
        assert "verification_history" not in pg384, "Public #384 must omit verification_history"
        assert "field_verifications" not in pg384, "Public #384 must omit field_verifications"
        assert "pending admin approval" not in json.dumps(d384).lower(), "Stale note must not leak in JSON"
        assert "admin_check" not in json.dumps(d384).lower(), "admin_check must not leak in JSON"
        assert pg384["official_website"], "#384 approved official website must remain visible"
        assert pg384["confirmed_website"] == pg384["official_website"]

        # 2. Public AI Assistant on #384 must not echo stale verification notes
        st, ares = req(anon, "POST", "/api/assistant", {"message": "Is this PG verified?", "context_pg_id": 384})
        assert st == 200
        alow = json.dumps(ares).lower()
        assert "pending admin approval" not in alow and "admin_check" not in alow and "source_listed (" not in alow

        # 3. Synthetic verification & property_sources.notes sentinels suppressed publicly, retained for Admin/Research
        st, da = req(anon, "GET", f"/api/pgs/{syn_a}")
        assert st == 200
        da_txt = json.dumps(da)
        for sentinel in (
            "INTERNAL_SENTINEL_NOTE_DO_NOT_LEAK",
            "INTERNAL_VR_SENTINEL",
            "INTERNAL_FV_SENTINEL",
            "INTERNAL_PS_NOTE_SENTINEL_DO_NOT_LEAK",
            "admin_check",
        ):
            assert sentinel not in da_txt, f"Sentinel leaked publicly: {sentinel}"
        assert "verification_history" not in da["item"]
        assert "field_verifications" not in da["item"]
        assert len(da["item"]["property_sources"]) == 1
        ps_pub = da["item"]["property_sources"][0]
        assert "notes" not in ps_pub, "Public property_sources must omit internal notes"
        assert ps_pub["source_name"] == "Synthetic Official Source"
        assert ps_pub["source_url"] == "https://syn-source.example"
        assert ps_pub["advertised_rent_note"] == "Starting from ₹9,000/mo"

        # 4. Synthetic website consent tests
        assert da["item"]["confirmed_website"] is None, "Case A: unconsented website must stay None"
        st, db_res = req(anon, "GET", f"/api/pgs/{syn_b}")
        assert st == 200 and db_res["item"]["confirmed_website"] == "https://consented-b.example", "Case B: consented website must show"
        st, dc_res = req(anon, "GET", f"/api/pgs/{syn_c}")
        assert st == 200
        assert dc_res["item"]["official_website"] == "https://approved-c.example", "Case C: approved official_website preserved"
        assert dc_res["item"]["confirmed_website"] == "https://approved-c.example", "Case C: unconsented contact row must NOT override"

        # 5. All 12 approved OSM listings with official_website keep their link intact
        assert len(osm_web_ids) == 12, f"Expected 12 OSM website listings, got {len(osm_web_ids)}"
        for oid in osm_web_ids:
            st, od = req(anon, "GET", f"/api/pgs/{oid}")
            assert st == 200 and od["item"]["official_website"], f"OSM PG #{oid} lost official_website"
            assert od["item"]["verification_notes"] is None
            assert "verification_history" not in od["item"]
            assert "field_verifications" not in od["item"]

        # 6. Public /api/collections/acharya-institute matches exact approved DB set & strips internals
        st, ait_res = req(anon, "GET", "/api/collections/acharya-institute")
        assert st == 200
        actual_ait_ids = {it["id"] for it in ait_res["items"]}
        assert len(actual_ait_ids) >= 24, f"Expected >=24 approved AIT listings, got {len(actual_ait_ids)}"
        assert actual_ait_ids == expected_ait_ids, f"AIT set mismatch: extra={actual_ait_ids - expected_ait_ids}, missing={expected_ait_ids - actual_ait_ids}"
        assert actual_ait_ids.isdisjoint(pending_ids), "Pending listing leaked into AIT collection"
        for it in ait_res["items"]:
            assert it["verification_notes"] is None
            assert "verification_history" not in it and "field_verifications" not in it
        ait_txt = json.dumps(ait_res).lower()
        assert "pending admin approval" not in ait_txt and "closed down" not in ait_txt

        # 6b. Newly approved #387, #388, #391 suppress internal property_sources.notes while keeping public provenance
        for pid in (387, 388, 391):
            st, pd = req(anon, "GET", f"/api/pgs/{pid}")
            assert st == 200, f"Expected approved PG #{pid} to return 200, got {st}"
            p_item = pd["item"]
            assert p_item["verification_notes"] is None
            assert "verification_history" not in p_item and "field_verifications" not in p_item
            assert p_item["property_sources"], f"Expected public property_sources on #{pid}"
            for ps in p_item["property_sources"]:
                assert "notes" not in ps, f"Public property_sources.notes leaked on #{pid}"
                assert ps.get("source_name") and ps.get("source_url")
            pd_low = json.dumps(pd, ensure_ascii=False).lower()
            assert "pending admin approval" not in pd_low, f"Stale approval note leaked on #{pid}"
            assert "source_listed (" not in pd_low, f"Internal workflow label leaked on #{pid}"

        # 7. Pending listings remain excluded across public endpoints
        for pid in pending_ids:
            st, _ = req(anon, "GET", f"/api/pgs/{pid}")
            assert st == 404, f"Pending PG #{pid} returned HTTP {st}"
        st, cmp_res = req(anon, "GET", "/api/compare?ids=384,376,401,402")
        assert st == 200 and [x["id"] for x in cmp_res["items"]] == [384, 376]

        # 8. Authenticated Admin & Research endpoints STILL receive internal verification data
        st, _ = req(adm, "POST", "/api/auth/login", {"email": admin_email, "password": admin_pw})
        assert st == 200
        st, dos = req(adm, "GET", "/api/admin/pgs/384/review-dossier")
        assert st == 200
        assert dos["pg"]["verification_notes"] and "SOURCE_LISTED" in dos["pg"]["verification_notes"]
        assert len(dos["pg"]["verification_history"]) == 6
        assert len(dos["field_verifications"]) == 8
        st, rpv = req(adm, "GET", "/api/research/pgs/384")
        assert st == 200
        assert rpv["pg"]["verification_notes"] and "SOURCE_LISTED" in rpv["pg"]["verification_notes"]
        assert len(rpv["pg"]["verification_history"]) == 6
        assert len(rpv["pg"]["field_verifications"]) == 8
        st, dosa = req(adm, "GET", f"/api/admin/pgs/{syn_a}/review-dossier")
        assert st == 200
        dosa_txt = json.dumps(dosa)
        assert "INTERNAL_SENTINEL_NOTE_DO_NOT_LEAK" in dosa_txt
        assert "INTERNAL_VR_SENTINEL" in dosa_txt
        assert "INTERNAL_FV_SENTINEL" in dosa_txt
        assert "INTERNAL_PS_NOTE_SENTINEL_DO_NOT_LEAK" in dosa_txt
        assert dosa["pg"]["property_sources"][0]["notes"] == "INTERNAL_PS_NOTE_SENTINEL_DO_NOT_LEAK"

        # Confirm Admin & Research still retain property_sources.notes on #387, #388, #391
        for pid in (387, 388, 391):
            st, d_adm = req(adm, "GET", f"/api/admin/pgs/{pid}/review-dossier")
            assert st == 200 and any(s.get("notes") for s in d_adm["sources"])
            assert any("notes" in s for s in d_adm["pg"]["property_sources"])
            st, r_adm = req(adm, "GET", f"/api/research/pgs/{pid}")
            assert st == 200 and any(s.get("notes") for s in r_adm["sources"])
            assert any("notes" in s for s in r_adm["pg"]["property_sources"])

        print("ALL RELEASE-QUALITY SPRINT TESTS PASSED (9/9 groups).")
    finally:
        httpd.shutdown()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
