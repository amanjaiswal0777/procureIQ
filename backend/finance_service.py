"""Deterministic, read-only finance checks over the synthetic invoice export."""
from decimal import Decimal, ROUND_HALF_UP

from .historical import matching
from .research_service import _allowed, _original, _records

CENT = Decimal("0.01")


def _money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _find(actor, dataset, source_id, conn):
    return next((record for record in _records(actor, dataset, conn) if record["source_id"] == source_id), None)


def invoice_details(actor, invoice_id, conn):
    invoice = _find(actor, "invoices", invoice_id, conn)
    if not invoice:
        return {"found": False, "invoiceId": invoice_id}
    return {"found": True, "invoiceId": invoice_id, "source": invoice["source"],
            "invoice": _original(invoice), "linkIssues": invoice["payload"].get("linkIssues", []),
            "note": "Historical synthetic invoice. Test-scenario and expected-result labels are excluded."}


def invoices(actor, vendor_id, po_id, payment_status, limit, conn):
    records = _records(actor, "invoices", conn)
    selected = [record for record in records if
                (not vendor_id or _original(record).get("vendor_id") == vendor_id) and
                (not po_id or _original(record).get("po_id") == po_id) and
                (not payment_status or _original(record).get("payment_status", "").casefold() == payment_status.casefold())]
    return {"totalMatches": len(selected), "invoices": [{"sourceId": record["source_id"], "invoice": _original(record)}
            for record in selected[:limit]], "truncated": len(selected) > limit}


def validate_invoice(actor, invoice_id, conn):
    source = invoice_details(actor, invoice_id, conn)
    if not source["found"]:
        return source
    invoice = source["invoice"]
    issues = list(source["linkIssues"])
    checks = {}
    try:
        quantity = Decimal(invoice["quantity_invoiced"])
        unit_price = Decimal(invoice["unit_price_inr"])
        subtotal = _money(invoice["subtotal_inr"])
        tax_rate = Decimal(invoice["tax_rate_pct"])
        tax = _money(invoice["tax_amount_inr"])
        total = _money(invoice["total_amount_inr"])
        expected_subtotal = _money(quantity * unit_price)
        expected_tax = _money(subtotal * tax_rate / 100)
        expected_total = _money(subtotal + tax)
        checks = {"subtotal": {"recorded": str(subtotal), "calculated": str(expected_subtotal), "matches": abs(subtotal - expected_subtotal) <= CENT},
                  "tax": {"recorded": str(tax), "calculated": str(expected_tax), "matches": abs(tax - expected_tax) <= CENT},
                  "total": {"recorded": str(total), "calculated": str(expected_total), "matches": abs(total - expected_total) <= CENT}}
        if quantity <= 0 or unit_price < 0 or not 0 <= tax_rate <= 100:
            issues.append("Invalid quantity, unit price, or tax rate.")
        issues.extend(f"{name.title()} arithmetic mismatch." for name, value in checks.items() if not value["matches"])
    except (KeyError, ArithmeticError, ValueError):
        issues.append("Required numeric invoice data is missing or invalid.")
    duplicates = [record["source_id"] for record in _records(actor, "invoices", conn)
                  if _original(record).get("vendor_id") == invoice.get("vendor_id") and
                     _original(record).get("invoice_number") == invoice.get("invoice_number")]
    if len(duplicates) > 1:
        issues.append("Duplicate invoice number for this vendor.")
    return {"found": True, "invoiceId": invoice_id, "vendorId": invoice.get("vendor_id"),
            "poId": invoice.get("po_id"), "arithmetic": checks, "duplicateInvoiceIds": duplicates if len(duplicates) > 1 else [],
            "issues": issues, "valid": not issues,
            "note": "Invoice arithmetic and duplicate check only; payment eligibility also requires PO, GRN, policy and human approval review."}


def three_way_match(actor, invoice_id, conn):
    validated = validate_invoice(actor, invoice_id, conn)
    if not validated.get("found"):
        return validated
    invoice = _find(actor, "invoices", invoice_id, conn)
    value = _original(invoice)
    po_id = value.get("po_id")
    order = _find(actor, "orders", po_id, conn)
    receipts = [record for record in _records(actor, "receipts", conn) if _original(record).get("po_id") == po_id]
    match = next((item for item in matching(actor, conn) if item["invoice"] == invoice_id), None)
    issues = list(dict.fromkeys([*validated["issues"], *(match["issues"] if match else ["No matching result."])]))
    accepted = sum((Decimal(_original(record).get("quantity_accepted") or 0) for record in receipts), Decimal(0))
    rejected = sum((Decimal(_original(record).get("quantity_rejected") or 0) for record in receipts), Decimal(0))
    if order and _original(order).get("vendor_id") != value.get("vendor_id"):
        issues.append("PO vendor does not match invoice vendor.")
    return {"found": True, "invoiceId": invoice_id, "vendorId": value.get("vendor_id"),
            "poId": po_id, "poFound": order is not None, "grnIds": [record["source_id"] for record in receipts],
            "poQuantity": _original(order).get("quantity_ordered") if order else None,
            "invoiceQuantity": value.get("quantity_invoiced"), "acceptedQuantityAllReceipts": str(accepted),
            "rejectedQuantityAllReceipts": str(rejected),
            "acceptedAvailableAsOfInvoice": match["available"] if match else None,
            "netPriceVarianceInr": match["variance"] if match else None,
            "netPriceToleranceInr": match["tolerance"] if match else None,
            "issues": issues, "status": "requires_review" if issues else "matched_for_review",
            "note": "PO-GRN-invoice comparison uses po_id and accepted GRN quantities as of the invoice date. Historical status timing and approvals remain unverified; this is not payment clearance."}


def payment_status(actor, invoice_id, conn):
    source = invoice_details(actor, invoice_id, conn)
    if not source["found"]:
        return source
    return {"found": True, "invoiceId": invoice_id,
            "recordedInvoiceStatus": source["invoice"].get("payment_status"),
            "paymentVerified": False, "paymentReference": None,
            "note": "No independent payment ledger or payment reference was supplied. The invoice CSV status is historical and unverified."}


def budget_evidence(actor):
    _allowed(actor)
    return {"available": False, "reason": "No budget allocation or transaction export was supplied. A budget balance cannot be calculated from RFQ estimates or invoice totals."}
