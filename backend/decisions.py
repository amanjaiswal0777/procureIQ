from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from psycopg.types.json import Jsonb

from .auth import authorize
from .db import connection, rows
from .domain import audit, rfq, lines
from .policy import review_facts, active_sources, approval_band


def queue(a, rfq_id):
    authorize(a, "buyer")
    with connection() as c:
        rfq(a, rfq_id, c, True)
        _, bids, computed = review_facts(a, rfq_id, conn=c)
        if not bids:
            raise ValueError("Submit at least one quotation before running analysis.")
        existing = rows("SELECT id FROM analysis WHERE rfq=%s AND snapshot=%s AND state IN ('queued','running')", (rfq_id, computed["snapshot"]), c)
        if existing:
            return existing[0]["id"]
        import os
        run = str(uuid4())
        mode = "mcp" if a["demo"] and os.getenv("PROCUREIQ_ANALYSIS_MODE") == "mcp" else "local"
        c.execute("INSERT INTO analysis(id,rfq,actor,snapshot,mode,state) VALUES(%s,%s,%s,%s,%s,'queued')", (run, rfq_id, a["id"], computed["snapshot"], mode))
        audit(a, rfq_id, "analysis_queued", {"run": run, "mode": mode}, c)
        return run


def runs(a, rfq_id):
    authorize(a, "buyer", "approver")
    rfq(a, rfq_id)
    return rows("SELECT * FROM analysis WHERE rfq=%s ORDER BY created DESC LIMIT 20", (rfq_id,))


def context(a, rfq_id, quote_id, run_id, conn):
    r = rfq(a, rfq_id, conn, True)
    _, bids, computed = review_facts(a, rfq_id, conn=conn)
    chosen = next((q for q in bids if q["id"] == quote_id), None)
    found = rows("SELECT * FROM analysis WHERE rfq=%s AND id=%s AND state='complete'", (rfq_id, run_id), conn)
    run = found[0] if found else None
    if r["state"] != "closed" or not chosen or not run or not run["result"] or run["snapshot"] != computed["snapshot"] or run["result"]["sources"] != active_sources(a, conn):
        raise ValueError("A current completed review is required.")
    company = rows("SELECT state FROM company WHERE org=%s AND id=%s FOR SHARE", (a["org"], chosen["company"]), conn)
    commercial = chosen["commercial"]
    if not company or company[0]["state"] != "active" or commercial["currency"] != "INR" or commercial["validity"] < datetime.now(timezone.utc).date().isoformat() or commercial["warranty"] < r["warranty"]:
        raise ValueError("Quotation fails eligibility, currency, validity, or warranty checks.")
    if any(f["result"] == "not_enough_evidence" for f in run["result"]["findings"]):
        raise ValueError("Policy evidence is incomplete. Import the active edition and rerun analysis.")
    return r, chosen, run, approval_band(chosen["total"])


def approve(a, rfq_id, quote_id, run_id, note, budget):
    authorize(a, "approver")
    if len(note.strip()) < 20:
        raise ValueError("Record the budget, eligibility, and exception evidence reviewed.")
    with connection() as c:
        r, chosen, _, required = context(a, rfq_id, quote_id, run_id, c)
        import re
        if not re.fullmatch(r"\d{1,16}(\.\d{1,2})?", budget.get("amount", "")) or budget.get("confirmed") is not True or not 3 <= len(budget.get("reference", "")) <= 200:
            raise ValueError("Confirm the review and enter a valid budget reference and amount.")
        as_of = datetime.fromisoformat(budget["asOf"])
        if not as_of.tzinfo or not 0 <= (datetime.now(timezone.utc) - as_of).total_seconds() <= 86400 or Decimal(budget["amount"]) < chosen["total"]:
            raise ValueError("Approval requires a sufficient INR budget snapshot from the last 24 hours.")
        if not a.get("authority") or a["authority"] not in required or a["id"] == r["owner"]:
            raise ValueError("Approval authority is unavailable for this commitment.")
        c.execute("""INSERT INTO approval(quote,run,authority,actor,evidence,budget_amount,budget_as_of,budget_reference,review_confirmed)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,true) ON CONFLICT(quote,run,authority) DO UPDATE SET
            evidence=excluded.evidence,budget_amount=excluded.budget_amount,budget_as_of=excluded.budget_as_of,
            budget_reference=excluded.budget_reference WHERE approval.actor=excluded.actor""",
            (quote_id, run_id, a["authority"], a["id"], note[:2000], budget["amount"], as_of, budget["reference"]))
        audit(a, rfq_id, "approval_recorded", dict(quoteId=quote_id, runId=run_id, authority=a["authority"], budget=budget, review=note[:2000]), c)


def award(a, rfq_id, quote_id, run_id, reason):
    authorize(a, "buyer")
    if len(reason.strip()) < 20:
        raise ValueError("Record the award rationale and review evidence.")
    with connection() as c:
        _, chosen, _, required = context(a, rfq_id, quote_id, run_id, c)
        approvals = current_approvals(quote_id, run_id, chosen["total"], c)
        if not all(role in {p["authority"] for p in approvals} for role in required):
            raise ValueError("Record all separate approvals with a current budget check before awarding.")
        c.execute("INSERT INTO award(rfq,quote,actor,run,rationale) VALUES(%s,%s,%s,%s,%s)", (rfq_id, quote_id, a["id"], run_id, reason[:2000]))
        c.execute("UPDATE rfq SET state='awarded' WHERE id=%s", (rfq_id,))
        audit(a, rfq_id, "award_recorded", dict(quoteId=quote_id, runId=run_id), c)


def current_approvals(quote_id, run_id, total, conn):
    return rows("SELECT actor,authority,at,budget_reference FROM approval WHERE quote=%s AND run=%s AND review_confirmed AND budget_amount>=%s AND budget_as_of BETWEEN now()-interval '24 hours' AND now()", (quote_id, run_id, total), conn)


def get_order(a, rfq_id):
    authorize(a, "buyer", "approver")
    result = rows("SELECT p.id,p.created,p.payload FROM purchase_order_draft p JOIN rfq r ON r.id=p.rfq WHERE r.org=%s AND r.id=%s AND r.state<>'deleted'", (a["org"], rfq_id))
    return result[0] if result else None


def create_order(a, rfq_id):
    authorize(a, "buyer")
    with connection() as c:
        r = rfq(a, rfq_id, c, True)
        if r["state"] != "awarded":
            raise ValueError("Record an authorized award first.")
        prior = rows("SELECT id FROM purchase_order_draft WHERE rfq=%s", (rfq_id,), c)
        if prior:
            return prior[0]["id"]
        awarded = rows("SELECT w.quote,w.run,ar.result FROM award w JOIN analysis ar ON ar.id=w.run WHERE w.rfq=%s", (rfq_id,), c)[0]
        _, bids, _ = review_facts(a, rfq_id, conn=c)
        q = next((q for q in bids if q["id"] == awarded["quote"]), None)
        if not q or q["commercial"]["currency"] != "INR" or awarded["result"]["sources"] != active_sources(a, c):
            raise ValueError("Policy or quotation evidence requires review.")
        company = rows("SELECT state FROM company WHERE org=%s AND id=%s FOR SHARE", (a["org"], q["company"]), c)
        if company[0]["state"] != "active" or q["commercial"]["validity"] < datetime.now(timezone.utc).date().isoformat():
            raise ValueError("Vendor or quotation validity requires review.")
        approvals = current_approvals(q["id"], awarded["run"], q["total"], c)
        if not all(role in {p["authority"] for p in approvals} for role in approval_band(q["total"])):
            raise ValueError("A current verified budget and all approvals are required to generate the purchase order draft.")
        required = lines(a, rfq_id, q["version"], c)
        order_id = "POD-" + str(uuid4())[:12].upper()
        commercial = q["commercial"]
        payload = dict(vendor=q["name"], currency=commercial["currency"], total=str(q["total"]), deliveryLocation=r["location"],
            payment=commercial["payment"], quote=q["id"], deliveryLeadDays=commercial["delivery"], warrantyMonths=commercial["warranty"],
            exceptions=commercial["exceptions"], rfqVersion=q["version"], analysisRun=awarded["run"],
            approvals=[{**p, "at": p["at"].isoformat()} for p in approvals], lines=[])
        for line in required:
            p = next((p for p in q["lines"] if p["line"] == line["line"]), None)
            if not p:
                raise ValueError("Quotation line evidence is incomplete.")
            payload["lines"].append(dict(item=line["item"], qty=line["qty"], unit=line["unit"], unitPrice=p["unit_price"], taxRate=p["tax_rate"], total=p["total"]))
        c.execute("INSERT INTO purchase_order_draft(id,rfq,actor,payload) VALUES(%s,%s,%s,%s)", (order_id, rfq_id, a["id"], Jsonb(payload)))
        audit(a, rfq_id, "purchase_order_drafted", dict(id=order_id, quote=q["id"], run=awarded["run"]), c)
        return order_id
