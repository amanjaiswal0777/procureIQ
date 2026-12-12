"""Deterministic read-only analysis of the synthetic sourcing exports."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .research_service import _original, _records

CENT = Decimal("0.01")
WEIGHTS = {"price": Decimal(35), "delivery": Decimal(25),
           "quality": Decimal(25), "warranty": Decimal(15)}


def _money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _find(actor, dataset, source_id, conn):
    return next((row for row in _records(actor, dataset, conn) if row["source_id"] == source_id), None)


def rfq_details(actor, rfq_id, conn):
    row = _find(actor, "rfqs", rfq_id, conn)
    return {"found": bool(row), "rfqId": rfq_id, "source": row["source"] if row else None,
            "rfq": _original(row) if row else None,
            "note": "Synthetic historical multi-lot RFQ; do not assume one RFQ has only one awarded PO."}


def quotations(actor, rfq_id, conn):
    rfq = rfq_details(actor, rfq_id, conn)
    if not rfq["found"]:
        return rfq
    found = [row for row in _records(actor, "quotes", conn) if _original(row).get("rfq_id") == rfq_id]
    return {"found": True, "rfqId": rfq_id, "count": len(found),
            "quotations": [{"sourceId": row["source_id"], "quotation": _original(row)} for row in found],
            "note": "Historical quotation masters only; compare equivalent line-item baskets before ranking totals."}


def quotation_details(actor, quotation_id, conn):
    row = _find(actor, "quotes", quotation_id, conn)
    if not row:
        return {"found": False, "quotationId": quotation_id}
    quote = _original(row)
    lines = [line for line in _records(actor, "lines", conn) if _original(line).get("quotation_id") == quotation_id]
    vendor = _find(actor, "vendors", quote["vendor_id"], conn)
    pdf = _find(actor, "pdf", quotation_id, conn)
    return {"found": True, "quotationId": quotation_id, "source": row["source"], "quotation": quote,
            "lineItems": [{"sourceId": line["source_id"], "line": _original(line), "linkIssues": line["payload"].get("linkIssues", [])} for line in lines],
            "vendorMaster": _original(vendor) if vendor else None,
            "pdfCheck": _original(pdf) if pdf else None,
            "linkIssues": row["payload"].get("linkIssues", []),
            "note": "Manifest is test-only and excluded from agent evidence."}


def validate_quotation(actor, quotation_id, conn):
    detail = quotation_details(actor, quotation_id, conn)
    if not detail["found"]:
        return detail
    quote = detail["quotation"]
    issues = list(detail["linkIssues"])
    checks = {}
    try:
        subtotal = _money(quote["subtotal_inr"])
        discount = _money(quote["discount_amount_inr"])
        tax = _money(quote["tax_amount_inr"])
        total = _money(quote["grand_total_inr"])
        expected = _money(subtotal - discount + tax)
        line_sum = sum((_money(line["line"]["line_total_inr"]) for line in detail["lineItems"]), Decimal(0))
        checks = {"headerArithmetic": {"recorded": str(total), "calculated": str(expected), "matches": abs(total - expected) <= CENT},
                  "lineReconciliation": {"recorded": str(total), "lineSum": str(line_sum), "matches": abs(total - line_sum) <= CENT}}
        if not checks["headerArithmetic"]["matches"]:
            issues.append("Quotation subtotal minus discount plus tax differs from grand total.")
        if not checks["lineReconciliation"]["matches"]:
            issues.append("Quotation line totals differ from grand total.")
    except (KeyError, ArithmeticError, ValueError):
        issues.append("Quotation financial fields are missing or invalid.")
    if not detail["lineItems"]:
        issues.append("No quotation line items were imported.")
    for line in detail["lineItems"]:
        value = line["line"]
        if value.get("rfq_id") != quote.get("rfq_id") or value.get("vendor_id") != quote.get("vendor_id"):
            issues.append("Line-item RFQ/vendor identity mismatch: " + line["sourceId"])
        issues.extend(line["linkIssues"])
    if detail["pdfCheck"] is None:
        issues.append("Quotation PDF check is missing.")
    elif detail["pdfCheck"].get("differences"):
        issues.append("PDF extraction differs from quotation master: " + ", ".join(detail["pdfCheck"]["differences"]))
    vendor = detail["vendorMaster"]
    if not vendor:
        issues.append("Vendor master record is missing.")
    status = vendor.get("status") if vendor else None
    at_sourcing = quote.get("vendor_master_status")
    restricted = status != "Active" or at_sourcing != "Active"
    return {"found": True, "quotationId": quotation_id, "rfqId": quote.get("rfq_id"),
            "vendorId": quote.get("vendor_id"), "vendorStatus": status, "statusAtSourcing": at_sourcing,
            "checks": checks, "issues": list(dict.fromkeys(issues)), "requiresEligibilityReview": restricted,
            "sourceIds": [quotation_id, *(line["sourceId"] for line in detail["lineItems"])],
            "note": "Synthetic reference validation. Active status and clean arithmetic do not prove technical compliance or authorize an award."}


def purchase_order(actor, po_id, conn):
    row = _find(actor, "orders", po_id, conn)
    return {"found": bool(row), "poId": po_id, "source": row["source"] if row else None,
            "order": _original(row) if row else None,
            "note": "Use po_id to join receipts and invoices; legacy_rfq_id is not a reliable invoice join."}


def goods_receipts(actor, po_id, conn):
    order = purchase_order(actor, po_id, conn)
    if not order["found"]:
        return order
    found = [row for row in _records(actor, "receipts", conn) if _original(row).get("po_id") == po_id]
    accepted = sum((Decimal(_original(row).get("quantity_accepted") or 0) for row in found), Decimal(0))
    rejected = sum((Decimal(_original(row).get("quantity_rejected") or 0) for row in found), Decimal(0))
    return {"found": True, "poId": po_id, "receipts": [{"sourceId": row["source_id"], "receipt": _original(row)} for row in found],
            "acceptedQuantity": str(accepted), "rejectedQuantity": str(rejected),
            "orderedQuantity": order["order"].get("quantity_ordered"),
            "note": "Aggregates all GRNs. Delivered quantity is not automatically accepted quantity."}


def evaluate_historical_rfq(actor, rfq_id, conn):
    rfq = rfq_details(actor, rfq_id, conn)
    if not rfq["found"]:
        return rfq
    found = quotations(actor, rfq_id, conn)["quotations"]
    weights_reference = rfq["rfq"].get("evaluation_weights_reference", "")
    weights_supported = all(text in weights_reference for text in
                            ("Price 35%", "Delivery 25%", "Quality 25%", "Warranty/Support 15%"))
    assessed = []
    baskets = defaultdict(list)
    for entry in found:
        quote_id = entry["sourceId"]
        detail = quotation_details(actor, quote_id, conn)
        check = validate_quotation(actor, quote_id, conn)
        quote = detail["quotation"]
        signature = tuple(sorted((line["line"]["item_description"].strip().casefold(),
                                  str(Decimal(line["line"]["quantity_quoted"]))) for line in detail["lineItems"]))
        ambiguous = len(signature) != len(set(signature))
        item = {"quotationId": quote_id, "vendorId": quote["vendor_id"], "vendorName": quote["vendor_name"],
                "rfqId": rfq_id, "basket": list(signature), "ambiguousLines": ambiguous,
                "totalInr": quote["grand_total_inr"], "leadDays": quote["delivery_lead_time_days"],
                "qualityAtSourcingPct": quote.get("vendor_quality_score_pct_at_sourcing"),
                "warrantyMonths": quote["warranty_months"], "validationIssues": check["issues"],
                "eligibilityReview": check["requiresEligibilityReview"], "vendorStatus": check["vendorStatus"],
                "lineSourceIds": [line["sourceId"] for line in detail["lineItems"]]}
        try:
            total, lead, quality, warranty = (Decimal(str(item[key])) for key in
                                              ("totalInr", "leadDays", "qualityAtSourcingPct", "warrantyMonths"))
            if total <= 0 or lead <= 0 or not 0 <= quality <= 100 or warranty < 0:
                item["validationIssues"].append("Price, lead time, quality, or warranty is outside the scoring range.")
        except (InvalidOperation, TypeError, ValueError):
            item["validationIssues"].append("Price, lead time, quality, or warranty is missing or invalid.")
        assessed.append(item)
        if signature and not ambiguous:
            baskets[signature].append(item)
    comparisons = []
    for signature, entries in baskets.items():
        if len(entries) < 2:
            continue
        comparable = [entry for entry in entries if not entry["validationIssues"] and not entry["eligibilityReview"]]
        result = {"basket": list(signature), "quotationIds": [entry["quotationId"] for entry in entries],
                  "excluded": [{"quotationId": entry["quotationId"], "issues": entry["validationIssues"],
                                "eligibilityReview": entry["eligibilityReview"]} for entry in entries if entry not in comparable]}
        if not weights_supported:
            result["status"] = "weights_unavailable"
        elif len(comparable) < 2:
            result["status"] = "insufficient_eligible_comparable_offers"
        else:
            minimum_total = min(Decimal(item["totalInr"]) for item in comparable)
            minimum_lead = min(Decimal(item["leadDays"]) for item in comparable)
            maximum_warranty = max(Decimal(item["warrantyMonths"]) for item in comparable)
            scored = []
            for item in comparable:
                total, lead = Decimal(item["totalInr"]), Decimal(item["leadDays"])
                quality, warranty = Decimal(item["qualityAtSourcingPct"]), Decimal(item["warrantyMonths"])
                parts = {"price": WEIGHTS["price"] * minimum_total / total,
                         "delivery": WEIGHTS["delivery"] * minimum_lead / lead if lead > 0 else Decimal(0),
                         "quality": WEIGHTS["quality"] * quality / 100,
                         "warranty": WEIGHTS["warranty"] * warranty / maximum_warranty if maximum_warranty > 0 else Decimal(0)}
                scored.append({"quotationId": item["quotationId"], "vendorId": item["vendorId"],
                               "score": str(sum(parts.values()).quantize(CENT)),
                               "components": {key: str(value.quantize(CENT)) for key, value in parts.items()}})
            result.update(status="illustrative_comparison", scores=sorted(scored, key=lambda item: Decimal(item["score"]), reverse=True))
        comparisons.append(result)
    return {"found": True, "rfqId": rfq_id, "quoteCount": len(assessed), "quotes": assessed,
            "comparableBaskets": comparisons, "weights": {key: str(value) for key, value in WEIGHTS.items()},
            "weightsSource": rfq_id + ": evaluation_weights_reference" if weights_supported else None,
            "rankingStatus": "illustrative_only_no_award_recommendation",
            "note": "Scores apply only to exact, unambiguous line-item baskets with at least two eligible validated offers. Synthetic 35/25/25/15 weights are illustrative; technical and approval evidence still needs human review. Other totals are not comparable across different lots."}
