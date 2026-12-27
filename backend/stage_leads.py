"""
Idempotent loader for staging Acharya Institute of Technology (AIT) research leads
into the Admin Pending Review queue.

- Never publishes unconfirmed research leads (approval_status='pending', verification_status='pending_review').
- Keeps all phone/email leads in property_contacts with confirmation_status='unconfirmed'
  so they NEVER appear as Call/WhatsApp buttons on public cards until admin-confirmed.
- Links Chethana PG's unconfirmed research numbers to the EXISTING OpenStreetMap row (way/726189286).
- Merges Haven Stays / Havens Stays spelling variants onto single lead records.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import db, ingest  # noqa: E402


def stage_ait_leads(leads_path: Path | None = None) -> dict:
    path = leads_path or (ROOT / "data" / "ait_discovery_leads.json")
    raw = json.loads(path.read_text(encoding="utf-8"))

    conn = db.get_connection()
    try:
        db.init_schema(conn)
        db.migrate_schema(conn)
        db.seed_reference_data(conn)

        candidates = ingest.load_feed_file(path, "AIT Research Lead (Pending Confirmation)")
        res = ingest.ingest_records(
            conn,
            candidates,
            source_name="AIT Research Lead (Pending Confirmation)",
            approval_status="pending",
            verification_status="pending_review",
        )

        # Keep unconfirmed phone/email strictly out of public pgs columns on pending leads
        for item in raw.get("items", []):
            ext_id = item["source_external_id"]
            conn.execute(
                "UPDATE pgs SET contact_phone = NULL, contact_email = NULL, verification_status = CASE WHEN approval_status = 'pending' THEN 'pending_review' ELSE verification_status END WHERE source_external_id = ?",
                (ext_id,),
            )
            row = conn.execute("SELECT id FROM pgs WHERE source_external_id = ?", (ext_id,)).fetchone()
            if not row:
                continue
            pg_id = row["id"]
            for phone in item.get("lead_phones", []):
                db.add_property_contact(
                    conn, pg_id, "phone", phone,
                    label="Unconfirmed research lead",
                    source_name="User/Directory Research Lead",
                    source_url=item.get("source_url"),
                    confirmation_status="unconfirmed",
                )
            for email in item.get("lead_emails", []):
                db.add_property_contact(
                    conn, pg_id, "email", email,
                    label="Public business email (confirm)",
                    source_name="Official Website",
                    source_url=item.get("source_url"),
                    confirmation_status="unconfirmed",
                )
            if item.get("official_website"):
                db.add_property_contact(
                    conn, pg_id, "website", item["official_website"],
                    label="Official website",
                    source_name="Official Website",
                    source_url=item["official_website"],
                    confirmation_status="confirmed",
                )
            db.log_verification_record(
                conn,
                pg_id,
                "pending_review",
                method="research_lead_import",
                admin_notes=item.get("verification_notes") or "Staged for admin/owner confirmation before publishing.",
            )

        # Attach unconfirmed research phone numbers to existing OSM records without duplicating
        osm_contacts_added = 0
        for ex in raw.get("existing_osm_contact_leads", []):
            erow = conn.execute(
                "SELECT id FROM pgs WHERE source_external_id = ?",
                (ex["source_external_id"],),
            ).fetchone()
            if not erow:
                continue
            for phone in ex.get("phones", []):
                before = conn.execute("SELECT COUNT(*) FROM property_contacts").fetchone()[0]
                db.add_property_contact(
                    conn, erow["id"], "phone", phone,
                    label="Unconfirmed research lead (existing OSM listing)",
                    source_name="User Research Lead",
                    confirmation_status="unconfirmed",
                )
                after = conn.execute("SELECT COUNT(*) FROM property_contacts").fetchone()[0]
                osm_contacts_added += (after - before)

        conn.commit()
        return {
            "ingest": res,
            "osm_existing_contacts_queued": osm_contacts_added,
            "live_approved_total": conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status = 'approved'").fetchone()[0],
            "live_approved_ait": conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status = 'approved' AND near_ait = 1").fetchone()[0],
            "pending_review_leads": conn.execute("SELECT COUNT(*) FROM pgs WHERE approval_status = 'pending'").fetchone()[0],
            "unconfirmed_contacts_total": conn.execute("SELECT COUNT(*) FROM property_contacts WHERE confirmation_status = 'unconfirmed'").fetchone()[0],
            "confirmed_websites_total": conn.execute("SELECT COUNT(*) FROM property_contacts WHERE confirmation_status = 'confirmed' AND contact_type = 'website'").fetchone()[0],
        }
    finally:
        conn.close()


if __name__ == "__main__":
    print(json.dumps(stage_ait_leads(), indent=2))
