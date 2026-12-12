"""Read-only access to the imported synthetic vendor master."""
import re

from .auth import authorize
from .db import rows

FIELDS = ("vendor_id", "vendor_name", "category", "status", "on_time_delivery_pct",
          "quality_score_pct", "years_in_business", "risk_level", "city")


def _allowed(actor):
    authorize(actor, "buyer", "approver")
    if actor.get("org") != "demo" or not actor.get("demo"):
        raise PermissionError("Vendor MCP is restricted to the demo organization.")


def _profile(record):
    original = record["payload"]["original"]
    return {key: original.get(key) for key in FIELDS}


def get_vendor(actor, vendor_id, conn=None):
    _allowed(actor)
    found = rows("SELECT payload FROM historical WHERE org=%s AND dataset='vendors' AND source_id=%s",
                 (actor["org"], vendor_id), conn)
    return _profile(found[0]) if found else None


def search_vendors(actor, query="", category=None, city=None, status=None, cursor=None, limit=10, conn=None):
    _allowed(actor)
    if not 1 <= limit <= 20 or any(len(value) > 100 for value in (query, category or "", city or "")):
        raise ValueError("Search input is too long or the limit is invalid.")
    if status and status not in ("Active", "Inactive", "Blacklisted"):
        raise ValueError("Unknown vendor status.")
    found = rows("""SELECT source_id,payload FROM historical WHERE org=%s AND dataset='vendors'
        AND source_id>%s
        AND (%s='' OR payload->'original'->>'vendor_name' ILIKE %s)
        AND (%s::text IS NULL OR payload->'original'->>'category' ILIKE %s)
        AND (%s::text IS NULL OR payload->'original'->>'city' ILIKE %s)
        AND (%s::text IS NULL OR payload->'original'->>'status'=%s)
        ORDER BY source_id LIMIT %s""",
        (actor["org"], cursor or "", query, "%" + query + "%", category, "%" + (category or "") + "%",
         city, "%" + (city or "") + "%", status, status, limit + 1), conn)
    page = found[:limit]
    return {"vendors": [_profile(record) for record in page],
            "nextCursor": page[-1]["source_id"] if len(found) > limit else None}


def check_status(actor, vendor_id, conn=None):
    vendor = get_vendor(actor, vendor_id, conn)
    return {"found": vendor is not None, "vendor_id": vendor_id,
            "status": vendor["status"] if vendor else None}


def get_performance(actor, vendor_id, conn=None):
    vendor = get_vendor(actor, vendor_id, conn)
    return {"found": vendor is not None, "vendor_id": vendor_id,
            "on_time_delivery_pct": vendor["on_time_delivery_pct"] if vendor else None,
            "quality_score_pct": vendor["quality_score_pct"] if vendor else None,
            "source": "historical vendor master aggregates" if vendor else None,
            "event_history_available": False}


def get_risk(actor, vendor_id, conn=None):
    vendor = get_vendor(actor, vendor_id, conn)
    return {"found": vendor is not None, "vendor_id": vendor_id,
            "risk_level": vendor["risk_level"] if vendor else None,
            "source": "historical vendor master" if vendor else None}


def compare_performance(actor, vendor_ids, conn=None):
    _allowed(actor)
    if not 2 <= len(vendor_ids) <= 10 or len(set(vendor_ids)) != len(vendor_ids):
        raise ValueError("Choose 2 to 10 distinct vendor IDs.")
    vendors = [get_vendor(actor, vendor_id, conn) for vendor_id in vendor_ids]
    return {"vendors": [{"vendor_id": vendor["vendor_id"], "vendor_name": vendor["vendor_name"],
                         "status": vendor["status"], "on_time_delivery_pct": vendor["on_time_delivery_pct"],
                         "quality_score_pct": vendor["quality_score_pct"], "risk_level": vendor["risk_level"]}
                        for vendor in vendors if vendor],
            "missing": [vendor_id for vendor_id, vendor in zip(vendor_ids, vendors) if not vendor],
            "note": "Aggregate historical metrics only; no winner or current eligibility is determined."}


def check_eligibility(actor, vendor_id, rfq_id, conn=None):
    _allowed(actor)
    vendor = get_vendor(actor, vendor_id, conn)
    historical_rfq = rows("SELECT payload FROM historical WHERE org=%s AND dataset='rfqs' AND source_id=%s",
                          (actor["org"], rfq_id), conn)
    current_rfq = rows("""SELECT v.category FROM rfq r JOIN rfq_version v ON v.rfq=r.id AND v.version=r.version
        WHERE r.org=%s AND r.id=%s AND r.demo AND r.state<>'deleted'""", (actor["org"], rfq_id), conn)
    if not historical_rfq and not current_rfq:
        return {"found": False, "vendor_id": vendor_id, "rfq_id": rfq_id, "reasonCodes": ["RFQ_NOT_FOUND"]}
    if not vendor:
        return {"found": False, "vendor_id": vendor_id, "rfq_id": rfq_id, "reasonCodes": ["VENDOR_NOT_FOUND"]}
    status = vendor["status"]
    rfq_categories = (historical_rfq[0]["payload"]["original"].get("item_categories", "")
                      if historical_rfq else current_rfq[0]["category"])
    words = lambda value: {word for word in re.findall(r"[a-z0-9]+", value.lower()) if len(word) > 2}
    category_match = bool(words(vendor["category"] or "") & words(rfq_categories))
    blocked = status in ("Inactive", "Blacklisted")
    return {"found": True, "vendor_id": vendor_id, "rfq_id": rfq_id, "status": status,
            "categoryMatch": category_match, "eligible": False if blocked else None,
            "decision": "ineligible" if blocked else "needs_review",
            "reasonCodes": ["VENDOR_BLACKLISTED" if status == "Blacklisted" else "VENDOR_INACTIVE"] if blocked
                           else ["ACTIVE_STATUS", "COMPLIANCE_EVIDENCE_UNAVAILABLE"],
            "note": "Active status and category overlap do not establish final RFQ eligibility."}
