from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import re

from .auth import authorize
from .db import rows


def analysis_context(a, r, required):
    datasets = ["vendors", "rfqs", "quotes", "lines", "orders", "receipts", "invoices", "pdf"]
    records = historical(a, datasets)
    counts = dict(Counter(row["dataset"] for row in records))
    indexed = {name: {} for name in datasets}
    for row in records:
        indexed[row["dataset"]][row["source_id"]] = row
    receipts_by_order, invoices_by_order = {}, {}
    for name, grouped in (("receipts", receipts_by_order), ("invoices", invoices_by_order)):
        for row in indexed[name].values():
            item = row["payload"]["original"]
            grouped.setdefault(item["po_id"], []).append(row)
    terms = {word for text in [r["category"], *(line["item"] for line in required)]
             for word in re.findall(r"[a-z0-9]+", text.lower()) if len(word) > 2}
    related = []
    for row in indexed["lines"].values():
        if row["payload"].get("linkIssues"):
            continue
        item = row["payload"]["original"]
        words = set(re.findall(r"[a-z0-9]+", (item.get("item_description", "") + " " + item.get("item_category", "")).lower()))
        score = len(terms & words)
        if not score:
            continue
        quote_row = indexed["quotes"].get(item["quotation_id"])
        quote = quote_row["payload"]["original"] if quote_row else {}
        vendor_row = indexed["vendors"].get(item["vendor_id"])
        vendor = vendor_row["payload"]["original"] if vendor_row else {}
        order_id = item.get("po_id_awarded")
        order_row = indexed["orders"].get(order_id)
        if order_row and (order_row["payload"].get("linkIssues") or order_row["payload"]["original"]["vendor_id"] != item["vendor_id"]):
            order_row = None
        receipt_rows = [entry for entry in receipts_by_order.get(order_id, []) if not entry["payload"].get("linkIssues") and entry["payload"]["original"]["vendor_id"] == item["vendor_id"]] if order_row else []
        invoice_rows = [entry for entry in invoices_by_order.get(order_id, []) if not entry["payload"].get("linkIssues") and entry["payload"]["original"]["vendor_id"] == item["vendor_id"]] if order_row else []
        rfq_row = indexed["rfqs"].get(item["rfq_id"])
        pdf_row = indexed["pdf"].get(item["quotation_id"])
        refs = dict(line=row["source_id"], quote=quote_row["source_id"] if quote_row else None,
                    rfq=rfq_row["source_id"] if rfq_row else None, vendor=vendor_row["source_id"] if vendor_row else None,
                    pdf=pdf_row["source_id"] if pdf_row else None,
                    order=order_row["source_id"] if order_row else None,
                    grns=[entry["source_id"] for entry in receipt_rows], invoices=[entry["source_id"] for entry in invoice_rows])
        related.append(dict(sourceId=row["source_id"], quoteId=item["quotation_id"], item=item["item_description"],
                            category=item["item_category"], unitPriceInr=item["unit_price_inr"],
                            quoteTotalInr=quote.get("grand_total_inr"), vendor=vendor.get("vendor_name") or quote.get("vendor_name"),
                            vendorRisk=vendor.get("risk_level"), vendorQuality=vendor.get("quality_score_pct"),
                            vendorStatus=vendor.get("status"),
                            quotedAt=quote.get("quotation_date"), awarded=item.get("is_awarded_line"),
                            grnInspections=[entry["payload"]["original"].get("inspection_result") for entry in receipt_rows],
                            invoiceStatuses=[entry["payload"]["original"].get("payment_status") for entry in invoice_rows],
                            sourceRefs=refs, score=score))
    related.sort(key=lambda row: (-row["score"], row["sourceId"]))
    selected = related[:12]
    linked = {name: set() for name in datasets}
    for match in selected:
        for name, source in match["sourceRefs"].items():
            key = {"line": "lines", "quote": "quotes", "rfq": "rfqs", "vendor": "vendors", "order": "orders", "grns": "receipts", "invoices": "invoices"}.get(name, name)
            linked[key].update(source if isinstance(source, list) else [source] if source else [])
    return dict(coverage={name: counts.get(name, 0) for name in datasets}, linked={name: len(ids) for name, ids in linked.items()}, matches=selected,
                note="Synthetic historical records are context only. Compare scope, quantity, date, and eligibility before using prior prices.")


def historical(a, datasets, conn=None):
    authorize(a, "buyer", "approver")
    return rows("SELECT dataset,source_id,payload FROM historical WHERE org=%s AND dataset=ANY(%s) ORDER BY dataset,source_id LIMIT 10000", (a["org"], datasets), conn)


def history(a, vendor_id, lookback=365, conn=None):
    all_records = historical(a, ["orders", "vendors"], conn)
    if not any(v["dataset"] == "vendors" and v["source_id"] == vendor_id for v in all_records):
        raise ValueError("Historical vendor unavailable.")
    orders = [o for o in all_records if o["dataset"] == "orders"]
    latest = max((o["payload"]["original"]["po_date"] for o in orders), default=None)
    cutoff = date.fromisoformat(latest) - timedelta(days=lookback) if latest else date.min
    relevant = [o for o in orders if o["payload"]["original"]["vendor_id"] == vendor_id and date.fromisoformat(o["payload"]["original"]["po_date"]) >= cutoff and not o["payload"]["linkIssues"]]
    return dict(id=vendor_id, asOf=latest, lookback=lookback, sampleCount=len(relevant), records=[o["source_id"] for o in relevant[:50]], incomplete=True)


def matching(a, conn=None):
    all_records = historical(a, ["invoices", "orders", "receipts"], conn)
    orders = {x["source_id"]: x["payload"]["original"] for x in all_records if x["dataset"] == "orders"}
    invoices = sorted((x for x in all_records if x["dataset"] == "invoices"), key=lambda x: (x["payload"]["original"]["invoice_date"], x["source_id"]))
    duplicates = Counter((x["payload"]["original"]["vendor_id"], x["payload"]["original"]["invoice_number"]) for x in invoices)
    billed, results = {}, []
    money = lambda n: n.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    for invoice in invoices:
        i = invoice["payload"]["original"]
        issues = list(invoice["payload"]["linkIssues"])
        p = orders.get(i["po_id"])
        out = dict(invoice=invoice["source_id"], po=i["po_id"], asOf=i["invoice_date"], receipts=[], issues=issues, available=None, variance=None, tolerance=None)
        results.append(out)
        if duplicates[(i["vendor_id"], i["invoice_number"])] > 1:
            issues.append("Duplicate vendor invoice number.")
        if not p or p["vendor_id"] != i["vendor_id"] or p["item_description"] != i["item_description"]:
            issues.append("No reliable single-line PO match.")
            continue
        receipts = [x for x in all_records if x["dataset"] == "receipts" and not x["payload"]["linkIssues"] and
                    x["payload"]["original"]["po_id"] == i["po_id"] and x["payload"]["original"]["vendor_id"] == i["vendor_id"] and
                    x["payload"]["original"]["item_description"] == p["item_description"] and x["payload"]["original"]["receipt_date"] <= i["invoice_date"]]
        out["receipts"] = [x["source_id"] for x in receipts]
        try:
            required = Decimal(i["quantity_invoiced"])
            received = sum((Decimal(g["payload"]["original"]["quantity_accepted"]) for g in receipts), Decimal(0))
            available = max(Decimal(0), min(Decimal(p["quantity_ordered"]), received) - billed.get(i["po_id"], 0))
            expected = money(required * Decimal(p["unit_price_inr"]))
            variance = money(abs(expected - Decimal(i["subtotal_inr"])))
            tolerance = money(min(expected * Decimal("0.005"), Decimal(500)))
            out.update(available=str(available), variance=str(variance), tolerance=str(tolerance))
            if not receipts:
                issues.append("No accepted receipt evidence as of invoice date.")
            if required <= 0 or required > available:
                issues.append("Quantity exceeds available accepted quantity or is invalid.")
            if variance > tolerance:
                issues.append("Net price outside policy tolerance.")
            if i["currency"] != p["currency"] or i["currency"] != "INR":
                issues.append("Incomparable currency.")
            if Decimal(i["tax_rate_pct"]) != Decimal(p["tax_rate_pct"]):
                issues.append("Tax rate discrepancy.")
            if i["payment_terms"] != p["payment_terms"]:
                issues.append("Payment terms differ.")
            if "clos" in p["po_status"].lower() or "cancel" in p["po_status"].lower():
                issues.append("Source PO is " + p["po_status"] + "; historical status at intake is unverified.")
            if not issues:
                billed[i["po_id"]] = billed.get(i["po_id"], Decimal(0)) + required
        except (ArithmeticError, ValueError, KeyError):
            issues.append("Numeric source data is missing or invalid.")
    return results
