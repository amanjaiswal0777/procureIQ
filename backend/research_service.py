"""Bounded, source-linked questions over the imported synthetic procurement exports."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

from .auth import authorize
from .db import rows

DATASETS = ("vendors", "rfqs", "quotes", "lines", "pdf", "orders", "receipts", "invoices")
DEFAULT_FIELDS = {
    "vendors": ("vendor_id", "vendor_name", "category", "status", "risk_level", "city"),
    "rfqs": ("rfq_id", "rfq_title", "item_categories", "estimated_budget_inr", "sourcing_outcome"),
    "quotes": ("quotation_id", "rfq_id", "vendor_id", "vendor_name", "grand_total_inr", "warranty_months", "delivery_lead_time_days", "quotation_status"),
    "lines": ("quotation_line_id", "quotation_id", "rfq_id", "vendor_id", "item_description", "quantity_quoted", "unit_price_inr", "po_id_awarded"),
    "pdf": ("sha256", "pages", "differences"),
    "orders": ("po_id", "rfq_id", "vendor_id", "item_description", "total_amount_inr", "po_status", "delivery_due_date"),
    "receipts": ("grn_id", "po_id", "vendor_id", "quantity_accepted", "quantity_rejected", "inspection_result"),
    "invoices": ("invoice_id", "po_id", "vendor_id", "item_description", "total_amount_inr", "payment_status"),
}
RELATIONSHIPS = (
    "quotes.rfq_id -> rfqs.rfq_id; quotes.vendor_id -> vendors.vendor_id",
    "lines.quotation_id and pdf.source_id -> quotes.quotation_id; the manifest is used only for import validation",
    "lines.po_id_awarded -> orders.po_id; orders.rfq_id -> rfqs.rfq_id; orders.vendor_id -> vendors.vendor_id",
    "receipts.po_id and invoices.po_id -> orders.po_id; also verify vendor_id",
    "orders.legacy_rfq_id is an old reference; use orders.rfq_id as canonical",
)


def _allowed(actor):
    authorize(actor, "buyer", "approver")
    if actor.get("org") != "demo" or not actor.get("demo"):
        raise PermissionError("Research tools require the demo organization.")


def _records(actor, dataset, conn):
    _allowed(actor)
    if dataset not in DATASETS:
        raise ValueError("Unknown dataset.")
    return rows("SELECT source_id,payload,source FROM historical WHERE org=%s AND dataset=%s ORDER BY source_id",
                (actor["org"], dataset), conn)


def _value(row, field):
    return row["source_id"] if field == "source_id" else _original(row).get(field)


def _original(row):
    value = row["payload"].get("original", row["payload"])
    return {key: item for key, item in value.items() if key not in ("test_scenario", "expected_validation_result", "historical_vendor_eligibility_flag")}


def _comparable(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    try:
        return Decimal(str(value).replace(",", ""))
    except InvalidOperation:
        pass
    for fmt in ("%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(value), fmt).date()
        except ValueError:
            pass
    return str(value).casefold()


def _matches(value, operator, wanted):
    if operator == "contains":
        return str(wanted).casefold() in str(value or "").casefold()
    if operator == "eq":
        return str(value or "").casefold() == str(wanted).casefold()
    if operator == "ne":
        return str(value or "").casefold() != str(wanted).casefold()
    if operator == "in":
        return str(value or "").casefold() in {part.strip().casefold() for part in str(wanted).split(",")}
    left, right = _comparable(value), _comparable(wanted)
    if left is None or right is None or type(left) is not type(right):
        return False
    return {"gt": lambda: left > right, "gte": lambda: left >= right,
            "lt": lambda: left < right, "lte": lambda: left <= right}[operator]()


def _filtered(records, filters):
    available = {"source_id"} | {key for record in records for key in _original(record)}
    for item in filters:
        if item.field not in available:
            raise ValueError(f"Unknown field: {item.field}. Use describe_sources for field names.")
    return [record for record in records if all(_matches(_value(record, item.field), item.operator, item.value) for item in filters)]


def describe_sources(actor, conn):
    _allowed(actor)
    return {"sources": [{"dataset": dataset, "count": len(records),
                         "fields": sorted({key for record in records for key in _original(record)}),
                         "exampleSourceId": records[0]["source_id"] if records else None}
                        for dataset in DATASETS for records in [_records(actor, dataset, conn)]],
            "relationships": RELATIONSHIPS,
            "note": "Imported exports are historical evidence. A quotation's warranty belongs to that quotation, not to the vendor master."}


def vendors_by_purchased_item(actor, term, conn):
    """Find vendors supported by historical invoice item descriptions."""
    if not term or len(term) > 100:
        raise ValueError("Enter an item or category of at most 100 characters.")
    vendors = {row["source_id"]: row for row in _records(actor, "vendors", conn)}
    words = ("furniture", "chair", "chairs", "desk", "desks", "table", "tables", "sofa", "cabinet", "shelf", "shelves", "stool", "stools") if term.casefold() == "furniture" else (term.casefold(),)
    matches = {}
    for invoice in _records(actor, "invoices", conn):
        value = _original(invoice)
        description = value.get("item_description", "")
        if not any(re.search(r"\b" + re.escape(word) + r"\b", description, re.IGNORECASE) for word in words):
            continue
        vendor_id = value.get("vendor_id")
        vendor = vendors.get(vendor_id)
        if not vendor or invoice["payload"].get("linkIssues"):
            continue
        entry = matches.setdefault(vendor_id, {"vendorId": vendor_id, "vendorName": _original(vendor).get("vendor_name"),
            "vendorMasterStatus": _original(vendor).get("status"), "evidence": []})
        entry["evidence"].append({"invoiceId": invoice["source_id"], "itemDescription": description})
    return {"sourceType": "historical invoices", "term": term, "vendorMatches": list(matches.values()),
            "note": "Invoice items show past purchases, not a current product catalog or vendor eligibility."}


def query_records(actor, dataset, filters, fields, cursor, limit, conn):
    records = _records(actor, dataset, conn)
    selected = _filtered(records, filters)
    available = {"source_id"} | {key for record in records for key in _original(record)}
    chosen = fields or DEFAULT_FIELDS[dataset]
    if any(field not in available for field in chosen):
        raise ValueError("Unknown output field. Use describe_sources for field names.")
    page = [record for record in selected if not cursor or record["source_id"] > cursor][:limit]
    return {"dataset": dataset, "totalMatches": len(selected),
            "rows": [{"sourceId": record["source_id"], "source": record["source"],
                      "values": {field: _value(record, field) for field in chosen},
                      "linkIssues": record["payload"].get("linkIssues", [])} for record in page],
            "nextCursor": page[-1]["source_id"] if page and sum(record["source_id"] > page[-1]["source_id"] for record in selected) else None}


def summarize_records(actor, dataset, filters, group_by, operation, field, conn):
    all_records = _records(actor, dataset, conn)
    records = _filtered(all_records, filters)
    available = {"source_id"} | {key for record in all_records for key in _original(record)}
    if group_by and group_by not in available or field and field not in available:
        raise ValueError("Unknown field. Use describe_sources for field names.")
    if operation != "count" and not field:
        raise ValueError("A numeric field is required for this operation.")
    groups = {}
    for record in records:
        key = str(_value(record, group_by)) if group_by else "all"
        groups.setdefault(key, []).append(record)
    result = []
    for key, items in sorted(groups.items()):
        numeric = []
        if operation != "count":
            for item in items:
                value = _comparable(_value(item, field))
                if isinstance(value, Decimal):
                    numeric.append(value)
        aggregate = {"count": lambda: len(items), "sum": lambda: sum(numeric, Decimal(0)),
                     "avg": lambda: sum(numeric, Decimal(0)) / len(numeric) if numeric else None,
                     "min": lambda: min(numeric) if numeric else None,
                     "max": lambda: max(numeric) if numeric else None}[operation]()
        result.append({"group": key, "value": str(aggregate) if aggregate is not None else None,
                       "records": len(items), "numericRecords": len(numeric) if operation != "count" else None,
                       "sourceIds": [item["source_id"] for item in items[:20]]})
    return {"dataset": dataset, "operation": operation, "field": field, "groupBy": group_by,
            "matchedRecords": len(records), "groups": result[:50], "groupCount": len(result),
            "note": "Numeric aggregates skip missing or nonnumeric values. Source IDs are capped at 20 per group."}


def _warranty_matches(value, more_than, less_than):
    if value is None or value == "":
        return more_than is None and less_than is None
    months = Decimal(str(value))
    return (more_than is None or months > more_than) and (less_than is None or months < less_than)


def search_quotations(actor, warranty_more_than, warranty_less_than, vendor_id, rfq_id, category, status,
                      min_total_inr, max_total_inr, cursor, limit, conn):
    quotes = _records(actor, "quotes", conn)
    vendors = {r["source_id"]: r for r in _records(actor, "vendors", conn)}
    rfqs = {r["source_id"]: r for r in _records(actor, "rfqs", conn)}
    lines = _records(actor, "lines", conn)
    matched = []
    for quote in quotes:
        q = quote["payload"]["original"]
        if not _warranty_matches(q.get("warranty_months"), warranty_more_than, warranty_less_than):
            continue
        if vendor_id and q["vendor_id"] != vendor_id or rfq_id and q["rfq_id"] != rfq_id:
            continue
        if status and q["quotation_status"].casefold() != status.casefold():
            continue
        total = Decimal(q["grand_total_inr"])
        if min_total_inr is not None and total < min_total_inr or max_total_inr is not None and total > max_total_inr:
            continue
        related_lines = [line for line in lines if line["payload"]["original"].get("quotation_id") == quote["source_id"]]
        if category and not any(category.casefold() in line["payload"]["original"].get("item_category", "").casefold()
                                or category.casefold() in line["payload"]["original"].get("item_description", "").casefold()
                                for line in related_lines):
            continue
        vendor = vendors.get(q["vendor_id"])
        rfq = rfqs.get(q["rfq_id"])
        matched.append({"quotationId": quote["source_id"], "rfqId": q["rfq_id"], "rfqTitle": rfq["payload"]["original"].get("rfq_title") if rfq else None,
                        "vendorId": q["vendor_id"], "vendorName": q["vendor_name"],
                        "warrantyMonths": q["warranty_months"], "grandTotalInr": q["grand_total_inr"],
                        "deliveryLeadDays": q["delivery_lead_time_days"], "status": q["quotation_status"],
                        "vendorMasterStatus": vendor["payload"]["original"].get("status") if vendor else None,
                        "lineItems": [{"sourceId": line["source_id"], "item": line["payload"]["original"]["item_description"]} for line in related_lines],
                        "source": quote["source"], "linkIssues": quote["payload"].get("linkIssues", [])})
    page = [quote for quote in matched if not cursor or quote["quotationId"] > cursor][:limit]
    vendors = {}
    for quote in matched:
        item = vendors.setdefault(quote["vendorId"], {"vendorId": quote["vendorId"],
            "vendorName": quote["vendorName"], "vendorMasterStatus": quote["vendorMasterStatus"],
            "quotationIds": [], "warrantyMonths": []})
        item["quotationIds"].append(quote["quotationId"])
        item["warrantyMonths"].append(quote["warrantyMonths"])
    return {"sourceType": "historical quotations", "totalMatches": len(matched),
            "vendorMatches": list(vendors.values()), "quotations": page,
            "nextCursor": page[-1]["quotationId"] if page and any(q["quotationId"] > page[-1]["quotationId"] for q in matched) else None,
            "note": "Warranty is quotation-specific. Historical terms do not establish a current vendor offer."}


def record_context(actor, dataset, source_id, conn):
    _allowed(actor)
    if dataset not in DATASETS:
        raise ValueError("Unknown dataset.")
    records = {name: _records(actor, name, conn) for name in DATASETS}
    target = next((row for row in records[dataset] if row["source_id"] == source_id), None)
    if target is None:
        return {"found": False, "dataset": dataset, "sourceId": source_id}
    original = _original(target)
    vendor_id = source_id if dataset == "vendors" else original.get("vendor_id")
    rfq_id = source_id if dataset == "rfqs" else original.get("rfq_id")
    quote_id = source_id if dataset in ("quotes", "pdf") else original.get("quotation_id")
    po_id = source_id if dataset == "orders" else original.get("po_id")
    if quote_id:
        quote = next((row for row in records["quotes"] if row["source_id"] == quote_id), None)
        if quote:
            vendor_id, rfq_id = (_original(quote).get(key) for key in ("vendor_id", "rfq_id"))
    if po_id and not rfq_id:
        order = next((row for row in records["orders"] if row["source_id"] == po_id), None)
        if order:
            vendor_id, rfq_id = (_original(order).get(key) for key in ("vendor_id", "rfq_id"))
    vendor_ids = {vendor_id} if vendor_id else set()
    rfq_ids = {rfq_id} if rfq_id else set()
    quote_ids = {quote_id} if quote_id else set()
    order_ids = {po_id} if po_id else set()
    if dataset == "vendors":
        quote_ids.update(row["source_id"] for row in records["quotes"] if _original(row).get("vendor_id") == vendor_id)
        order_ids.update(row["source_id"] for row in records["orders"] if _original(row).get("vendor_id") == vendor_id)
    if dataset == "rfqs":
        quote_ids.update(row["source_id"] for row in records["quotes"] if _original(row).get("rfq_id") == rfq_id)
        order_ids.update(row["source_id"] for row in records["orders"] if _original(row).get("rfq_id") == rfq_id)
    for line in records["lines"]:
        value = _original(line)
        if value.get("quotation_id") in quote_ids or value.get("po_id_awarded") in order_ids:
            quote_ids.add(value["quotation_id"])
            if value.get("po_id_awarded"):
                order_ids.add(value["po_id_awarded"])
    for quote in records["quotes"]:
        if quote["source_id"] in quote_ids:
            value = _original(quote)
            vendor_ids.add(value["vendor_id"])
            rfq_ids.add(value["rfq_id"])
    for order in records["orders"]:
        if order["source_id"] in order_ids:
            value = _original(order)
            vendor_ids.add(value["vendor_id"])
            rfq_ids.add(value["rfq_id"])
    related = {}
    for name, group in records.items():
        if name == dataset:
            continue
        found = []
        for row in group:
            value = _original(row)
            linked = (name == "vendors" and row["source_id"] in vendor_ids or
                      name == "rfqs" and row["source_id"] in rfq_ids or
                      name in ("quotes", "pdf") and row["source_id"] in quote_ids or
                      name == "lines" and value.get("quotation_id") in quote_ids or
                      name == "orders" and row["source_id"] in order_ids or
                      name in ("receipts", "invoices") and value.get("po_id") in order_ids)
            if linked:
                found.append(row)
        if found:
            related[name] = {"count": len(found), "rows": [{"sourceId": row["source_id"], "source": row["source"],
                "original": _original(row), "linkIssues": row["payload"].get("linkIssues", [])} for row in found[:10]],
                "truncated": len(found) > 10}
    return {"found": True, "dataset": dataset, "sourceId": source_id, "source": target["source"],
            "original": original, "linkIssues": target["payload"].get("linkIssues", []), "related": related,
            "note": "Historical records; links follow canonical IDs and preserve any import link issues."}


def search_submitted_quotes(actor, warranty_more_than, warranty_less_than, rfq_id, vendor_name, limit, conn):
    _allowed(actor)
    found = rows("""SELECT q.id quote_id,r.id rfq_id,r.state,v.title rfq_title,c.name vendor_name,
        q.total::text total,q.commercial FROM quote q JOIN rfq r ON r.id=q.rfq
        JOIN rfq_version v ON v.rfq=r.id AND v.version=r.version JOIN company c ON c.id=q.company
        WHERE r.org=%s AND r.demo AND (r.state IN ('closed','awarded','cancelled') OR (r.state='open' AND %s='buyer'))
        AND (%s::text IS NULL OR r.id=%s) AND (%s::text IS NULL OR c.name ILIKE %s)
        ORDER BY r.id,q.id LIMIT 200""",
        (actor["org"], actor["role"], rfq_id, rfq_id, vendor_name, "%" + (vendor_name or "") + "%"), conn)
    matched = [dict(quoteId=row["quote_id"], rfqId=row["rfq_id"], rfqTitle=row["rfq_title"],
                    rfqState=row["state"], vendorName=row["vendor_name"], total=row["total"],
                    warrantyMonths=row["commercial"].get("warranty"),
                    deliveryLeadDays=row["commercial"].get("delivery"),
                    currency=row["commercial"].get("currency"))
               for row in found if _warranty_matches(row["commercial"].get("warranty"), warranty_more_than, warranty_less_than)]
    return {"sourceType": "current submitted quotations", "totalMatches": len(matched), "quotations": matched[:limit],
            "truncated": len(matched) > limit, "note": "Only submitted quotations; draft uploads and historical exports are separate."}


def compare_submitted_tax(actor, rfq_id=None, conn=None):
    """Compare quoted tax rates only on the same required line of one visible RFQ."""
    _allowed(actor)
    quoted = rows("""SELECT r.id rfq_id, q.id quote_id, c.name vendor_name,
        q.commercial->>'currency' currency, l.line, l.tax_rate::text tax_rate
        FROM quote q JOIN rfq r ON r.id=q.rfq JOIN company c ON c.id=q.company
        JOIN quote_line l ON l.quote=q.id
        WHERE r.org=%s AND r.demo AND (r.state IN ('closed','awarded','cancelled')
          OR (r.state='open' AND %s='buyer'))
          AND (%s::text IS NULL OR r.id=%s)
        ORDER BY r.id,q.id,l.line""", (actor["org"], actor["role"], rfq_id, rfq_id), conn)
    rfq_ids = sorted({row["rfq_id"] for row in quoted})
    required = rows("""SELECT r.id rfq_id, l.line FROM rfq r
        JOIN rfq_line l ON l.rfq=r.id AND l.version=r.version
        WHERE r.org=%s AND r.id=ANY(%s)""", (actor["org"], rfq_ids), conn) if rfq_ids else []
    required_by_rfq = {}
    for row in required:
        required_by_rfq.setdefault(row["rfq_id"], set()).add(row["line"])
    by_quote = {}
    for row in quoted:
        key = (row["rfq_id"], row["quote_id"])
        entry = by_quote.setdefault(key, {"rfqId": row["rfq_id"], "quoteId": row["quote_id"],
            "vendorName": row["vendor_name"], "currency": row["currency"], "lines": {}})
        entry["lines"][row["line"]] = Decimal(row["tax_rate"])
    eligible = [item for item in by_quote.values() if required_by_rfq.get(item["rfqId"])
                and set(item["lines"]) == required_by_rfq[item["rfqId"]]]
    findings = []
    for item in eligible:
        for line, rate in item["lines"].items():
            peers = [other for other in eligible if other["rfqId"] == item["rfqId"]
                     and other["quoteId"] != item["quoteId"] and other["currency"] == item["currency"]]
            if not peers:
                continue
            lowest = min(other["lines"][line] for other in peers)
            if rate > lowest:
                findings.append({"rfqId": item["rfqId"], "quoteId": item["quoteId"],
                    "vendorName": item["vendorName"], "line": line, "taxRate": str(rate),
                    "lowestPeerRate": str(lowest), "differencePoints": str(rate - lowest),
                    "peerQuotes": [other["quoteId"] for other in peers if other["lines"][line] == lowest]})
    findings.sort(key=lambda item: (-Decimal(item["differencePoints"]), item["rfqId"], item["quoteId"], item["line"]))
    rates = [{"rfqId": item["rfqId"], "quoteId": item["quoteId"], "vendorName": item["vendorName"],
              "line": line, "taxRate": str(rate)} for item in eligible for line, rate in item["lines"].items()]
    rates.sort(key=lambda item: (-Decimal(item["taxRate"]), item["rfqId"], item["quoteId"], item["line"]))
    return {"sourceType": "current submitted quotations", "comparedQuotes": len(eligible),
        "findings": findings, "rates": rates,
        "note": "Quoted tax rate differences are percentage points, not proof that a rate is legally incorrect. Check applicable tax treatment and tax-inclusive landed cost."}


def highest_historical_tax(actor, conn=None):
    """Report the largest recorded tax amount and effective rate in historical quotation masters."""
    matches = []
    for record in _records(actor, "quotes", conn):
        quote = record["payload"]["original"]
        try:
            subtotal = Decimal(str(quote["subtotal_inr"]))
            discount = Decimal(str(quote["discount_amount_inr"]))
            tax = Decimal(str(quote["tax_amount_inr"]))
            total = Decimal(str(quote["grand_total_inr"]))
            taxable = subtotal - discount
            if taxable <= 0 or tax < 0 or abs(taxable + tax - total) > Decimal("0.01"):
                continue
            if record["payload"].get("linkIssues"):
                continue
        except (KeyError, InvalidOperation, TypeError):
            continue
        matches.append({"quotationId": record["source_id"], "rfqId": quote["rfq_id"],
            "vendorId": quote["vendor_id"], "vendorName": quote["vendor_name"],
            "taxAmountInr": str(tax), "taxableBaseInr": str(taxable),
            "effectiveTaxRatePct": str((tax / taxable * 100).quantize(Decimal("0.01")))})
    if not matches:
        return {"sourceType": "historical quotations", "quotationCount": 0,
                "highestAmount": None, "highestRate": None}
    by_amount = max(matches, key=lambda item: (Decimal(item["taxAmountInr"]), item["quotationId"]))
    by_rate = max(matches, key=lambda item: (Decimal(item["effectiveTaxRatePct"]), item["quotationId"]))
    return {"sourceType": "historical quotations", "quotationCount": len(matches),
            "highestAmount": by_amount, "highestRate": by_rate,
            "note": "Recorded tax amounts and effective rates are from past quotations. Different RFQ scopes and taxable bases are not directly comparable."}
