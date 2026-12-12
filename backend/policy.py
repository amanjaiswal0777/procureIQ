"""Read-only, organization-scoped evidence and deterministic review calculations."""
import hashlib
import json
import re
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from .db import rows

SELECT = "c.id,c.edition,c.policy,d.title,c.page,c.section,left(c.body,1400) body"


def has_exceptions(value):
    normalized = re.sub(r"[\s./-]+", "", value or "").casefold()
    return normalized not in ("", "na", "none", "nil", "noexception", "noexceptions", "notapplicable")


def authorize(actor):
    if actor.get("role") not in ("buyer", "approver"):
        raise PermissionError("This account does not have access.")


def search(actor, query, limit=6, category=None, asOf=None, conn=None):
    authorize(actor)
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 300 or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("Enter a query up to 300 characters and a limit between 1 and 20.")
    return {"mode": "lexical", "chunks": rows(f"""
        SELECT {SELECT} FROM policy_chunk c JOIN policy_document d
        ON (d.org,d.id,d.edition)=(c.org,c.policy,c.edition)
        WHERE c.org=%s AND d.active AND d.effective<=coalesce(%s::date,CURRENT_DATE)
        AND (%s::text IS NULL OR c.policy=%s)
        AND c.tokens @@ websearch_to_tsquery('english',%s)
        ORDER BY ts_rank_cd(c.tokens,websearch_to_tsquery('english',%s)) DESC,c.policy,c.page,c.id
        LIMIT %s""", (actor["org"], asOf, category, category, query[:300], query[:300], limit), conn)}


def evidence(actor, ids, conn=None):
    authorize(actor)
    chunks = rows(f"""SELECT {SELECT} FROM policy_chunk c JOIN policy_document d
        ON (d.org,d.id,d.edition)=(c.org,c.policy,c.edition)
        WHERE c.org=%s AND c.id=ANY(%s) ORDER BY c.policy,c.page,c.id""",
        (actor["org"], ids[:20]), conn)
    return {"chunks": chunks, "unavailable": [i for i in ids if i not in {c['id'] for c in chunks}]}


def active_sources(actor, conn=None):
    authorize(actor)
    return rows("SELECT id,edition,checksum FROM policy_document WHERE org=%s AND active AND effective<=CURRENT_DATE ORDER BY id", (actor["org"],), conn)


def rule_sources(actor, conn=None):
    return [c for policy, section in [("PROC-POL-003", "RFQ setup"),
            ("PROC-POL-003", "Mandatory gates"), ("PROC-POL-003", "Normalization and scoring rules"),
            ("PROC-POL-002", "Standard approval matrix")]
            for c in search(actor, f'"{section}"', 4, policy, conn=conn)["chunks"]]


def approval_band(total):
    value = Decimal(total)
    for maximum, roles in [
        (100000, ["Department Manager"]),
        (500000, ["Department Manager", "Procurement Manager"]),
        (2000000, ["Department Head", "Procurement Head", "Finance Manager"]),
        (4000000, ["Business Unit Head", "Procurement Head", "Finance Controller"])]:
        if value <= maximum:
            return roles
    return ["Business Unit Head", "CFO", "Procurement Head"]


def rfq(actor, rfq_id, conn=None):
    authorize(actor)
    found = rows("""SELECT r.*,v.title,v.category,v.spec,v.terms,v.location,v.deadline,
        v.delivery::text,v.warranty FROM rfq r JOIN rfq_version v ON v.rfq=r.id AND v.version=r.version
        WHERE r.org=%s AND r.id=%s AND r.state<>'deleted'""", (actor["org"], rfq_id), conn)
    if not found:
        raise ValueError("RFQ unavailable.")
    return found[0]


def snapshot(r, bids):
    raw = json.dumps([r["id"], r["version"], [b["id"] for b in bids]], separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def compare(r, bids, required=None):
    required_lines = {line["line"] for line in required} if required is not None else None
    results = []
    for b in bids:
        commercial = b["commercial"]
        delivery = (r["deadline"] + timedelta(days=commercial["delivery"])).date()
        lines = b["lines"] or []
        submitted_lines = {line["line"] for line in lines}
        line_total = sum((Decimal(line["total"]) for line in lines), Decimal(0))
        total = Decimal(b["total"])
        checks = []
        if required_lines is not None and (submitted_lines != required_lines or len(lines) != len(required_lines)):
            checks.append("Quotation lines do not cover the current RFQ requirements.")
        if abs(line_total - total) > Decimal("0.01"):
            checks.append("Line totals do not reconcile with the quotation total.")
        if date.fromisoformat(commercial["validity"]) < r["deadline"].date():
            checks.append("Quotation validity ends before the submission deadline.")
        if commercial["warranty"] < r["warranty"]:
            checks.append("Warranty is below the RFQ minimum.")
        if has_exceptions(commercial["exceptions"]):
            checks.append("Vendor exceptions need review.")
        if delivery > date.fromisoformat(r["delivery"]):
            checks.append("Indicative delivery is later than required; assumes the PO is issued at the submission deadline.")
        results.append(dict(id=b["id"], vendor=b["name"], total=str(b["total"]),
            currency=commercial["currency"], delivery=commercial["delivery"],
            deliveryVariance=(delivery - date.fromisoformat(r["delivery"])).days,
            warranty=commercial["warranty"], exceptions=commercial["exceptions"], lines=lines,
            preliminaryChecks=checks, lineReconciled=abs(line_total - total) <= Decimal("0.01"),
            lineCoverage=required_lines is None or (submitted_lines == required_lines and len(lines) == len(required_lines)),
            termReview=has_exceptions(commercial["exceptions"]) or commercial["warranty"] < r["warranty"],
            requiredApprovals=approval_band(b["total"]) if commercial["currency"] == "INR" else []))
    lowest_by_currency = {}
    for result in results:
        if result["lineCoverage"] and result["lineReconciled"]:
            currency = result["currency"]
            lowest_by_currency[currency] = min(lowest_by_currency.get(currency, Decimal(result["total"])), Decimal(result["total"]))
    for result in results:
        lowest = lowest_by_currency.get(result["currency"])
        result["priceAboveLowestPct"] = (str(((Decimal(result["total"]) / lowest - 1) * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
                                          if lowest and result["lineCoverage"] and result["lineReconciled"] else None)
    return dict(snapshot=snapshot(r, bids), currencies=list(dict.fromkeys(b["commercial"]["currency"] for b in bids)),
        results=results, ranking="Preliminary comparison only: verify technical scope, delivery, quality, support, eligibility, budget, and approvals.")


def review_facts(actor, rfq_id, expected=None, conn=None):
    authorize(actor)
    r = rfq(actor, rfq_id, conn)
    if r["state"] not in ("closed", "awarded", "cancelled") and not (r["state"] == "open" and actor["role"] == "buyer"):
        raise PermissionError("Quotation contents are unavailable for this RFQ.")
    bids = rows("""SELECT q.*,c.name,(SELECT jsonb_agg(jsonb_build_object('line',l.line,
        'unit_price',l.unit_price::text,'tax_rate',l.tax_rate::text,'total',l.total::text) ORDER BY l.line)
        FROM quote_line l WHERE l.quote=q.id) lines FROM quote q JOIN company c ON c.id=q.company
        WHERE q.rfq=%s ORDER BY q.id""", (rfq_id,), conn)
    required = rows("SELECT line FROM rfq_line WHERE rfq=%s AND version=%s ORDER BY line", (rfq_id, r["version"]), conn)
    computed = compare(r, bids, required)
    if expected and computed["snapshot"] != expected:
        raise ValueError("Snapshot unavailable.")
    return r, bids, computed


def rules(r, bids, citations, required=None):
    findings = []

    def add(rule, policy, section, result, detail, records):
        citation = next((c for c in citations if c["policy"] == policy and section in c["section"]), None)
        findings.append(dict(rule=rule, result=result if citation else "not_enough_evidence", detail=detail,
            records=records, citation=citation["id"] if citation else None, edition=citation["edition"] if citation else None))

    groups = {}
    for b in bids:
        currency = b["commercial"]["currency"]
        groups[currency] = groups.get(currency, 0) + 1
    coverage_met = max(groups.values(), default=0) >= 3
    add("Competitive coverage", "PROC-POL-003", "RFQ setup", "pass" if coverage_met else "needs_review",
        "At least three submitted quotations share a currency; verify that their item scope and terms are comparable." if coverage_met else
        "Three comparable bids normally required. Document outreach and obtain an authorized exception when coverage is below three.", [b["id"] for b in bids])
    required_by_line = {line["line"]: line for line in required} if required is not None else None
    required_lines = set(required_by_line) if required_by_line is not None else None
    lowest_unit_prices = {}
    for b in bids:
        currency = b["commercial"]["currency"]
        for line in b.get("lines") or []:
            price = Decimal(str(line["unit_price"]))
            if price > 0:
                key = (currency, line["line"])
                lowest_unit_prices[key] = min(lowest_unit_prices.get(key, price), price)
    for b in bids:
        c = b["commercial"]
        quote_lines = b.get("lines") or []
        submitted = {line["line"] for line in quote_lines}
        coverage = required_lines is not None and submitted == required_lines and len(quote_lines) == len(required_lines)
        add("Line coverage", "PROC-POL-003", "RFQ setup", "pass" if coverage else "needs_review",
            "All required RFQ lines are priced." if coverage else "Check that every required RFQ line is priced; incomplete or unavailable scope needs review.", [b["id"]])
        estimated_delivery = (r["deadline"] + timedelta(days=c["delivery"])).date()
        required_delivery = date.fromisoformat(r["delivery"])
        add("Delivery lead time", "PROC-POL-003", "Mandatory", "needs_review",
            f"Quoted {c['delivery']} days after PO. If the PO is issued at the submission deadline, delivery is {estimated_delivery.isoformat()} "
            f"({'later than' if estimated_delivery > required_delivery else 'by'} the required {required_delivery.isoformat()} date). Confirm the actual PO date and delivery commitment.", [b["id"]])
        tax_details = ", ".join(f"line {line['line']}: {line['tax_rate']}%" for line in quote_lines)
        arithmetic_issues = []
        for line in quote_lines:
            requirement = required_by_line.get(line["line"]) if required_by_line is not None else None
            if requirement is None:
                continue
            net = (Decimal(str(requirement["qty"])) * Decimal(str(line["unit_price"]))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            tax = (net * Decimal(str(line["tax_rate"])) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if abs(net + tax - Decimal(str(line["total"]))) > Decimal("0.01"):
                arithmetic_issues.append(str(line["line"]))
        add("Tax", "PROC-POL-003", "RFQ setup", "needs_review",
            f"Quoted tax rates: {tax_details or 'no lines available'}. "
            + (f"Price, quantity and tax do not match the quoted line total on line(s) {', '.join(arithmetic_issues)}. " if arithmetic_issues else "")
            + "Verify the applicable rates and compare tax-inclusive landed costs on the same scope; the policy does not specify a universal tax rate.", [b["id"]])
        price_details = ", ".join(
            f"line {line['line']}: {c['currency']} {line['unit_price']}"
            + (f" (lowest submitted in {c['currency']}: {lowest_unit_prices[(c['currency'], line['line'])]})"
               if (c['currency'], line['line']) in lowest_unit_prices else "") for line in quote_lines)
        comparable_prices = coverage and bool(quote_lines) and all(Decimal(str(line["unit_price"])) > 0 for line in quote_lines)
        add("Unit price", "PROC-POL-003", "Normalization and scoring rules", "compared" if comparable_prices else "needs_review",
            f"{price_details or 'No line prices available'}. "
            + ("Unit prices are available for every required line." if comparable_prices else "Required line prices are missing or invalid."), [b["id"]])
        line_total = sum((Decimal(str(line["total"])) for line in quote_lines), Decimal(0))
        reconciled = abs(line_total - Decimal(str(b["total"]))) <= Decimal("0.01")
        add("Quotation total", "PROC-POL-003", "RFQ setup", "pass" if reconciled else "needs_review",
            f"Line totals {c['currency']} {line_total} {'reconcile with' if reconciled else 'do not reconcile with'} quoted total {c['currency']} {b['total']}.", [b["id"]])
        warranty_met = c["warranty"] >= r["warranty"]
        add("Warranty", "PROC-POL-003", "Mandatory gates", "pass" if warranty_met else "fail",
            f"Quoted warranty {c['warranty']} months {'meets' if warranty_met else 'is below'} the RFQ minimum of {r['warranty']} months.", [b["id"]])
        valid = date.fromisoformat(c["validity"]) >= r["deadline"].date()
        declared_exceptions = has_exceptions(c["exceptions"])
        add("Validity and exceptions", "PROC-POL-003", "RFQ setup", "needs_review" if not valid or declared_exceptions else "pass",
            f"Quotation Validity Expiry: {c['validity']}; RFQ Submission Deadline: {r['deadline'].date().isoformat()}. "
            + (f"Exceptions: {c['exceptions'].strip()}; review deviations." if declared_exceptions else "No vendor exceptions declared.")
            + (" Quotation validity expires before the RFQ submission deadline." if not valid else ""), [b["id"]])
        detail = "Required for quoted commitment: " + ", ".join(approval_band(b["total"])) if c["currency"] == "INR" else "An approved INR commitment is required for the policy matrix."
        add("Approval authority", "PROC-POL-002", "Standard approval", "needs_review", detail, [b["id"]])
    return findings
