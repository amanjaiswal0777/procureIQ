import base64
import hashlib
import os
import re
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from .auth import authorize, create_user
from .db import connection, rows
from . import policy

CURRENCIES = ["INR", "USD", "EUR", "GBP", "JPY", "CAD", "AUD", "SGD", "AED"]
BASE = """SELECT r.*,v.title,v.category,v.spec,v.terms,v.location,v.deadline,v.delivery::text,
    v.warranty,v.commitment_group,(r.state='open' AND v.deadline>clock_timestamp()) accepting,
    (SELECT count(*) FROM quote q WHERE q.rfq=r.id) received
    FROM rfq r JOIN rfq_version v ON v.rfq=r.id AND v.version=r.version"""


def now():
    return datetime.now(timezone.utc)


def audit(a, rfq_id, event, details, conn):
    conn.execute("INSERT INTO audit(org,rfq,actor,event,details) VALUES(%s,%s,%s,%s,%s)",
                 (a["org"], rfq_id, a["id"], event, Jsonb(details)))


class Line(BaseModel):
    item: str = Field(min_length=2, max_length=250)
    qty: str = Field(pattern=r"^\d{1,10}(\.\d{1,3})?$")
    unit: str = Field(min_length=1, max_length=30)

    @field_validator("unit")
    @classmethod
    def named_unit(cls, value):
        if not any(character.isalpha() for character in value):
            raise ValueError("Unit must be a measurement name such as pieces, boxes, or kg")
        return value.strip()

    @field_validator("qty")
    @classmethod
    def positive(cls, value):
        if Decimal(value) <= 0:
            raise ValueError("Quantity must be positive")
        return value


class Requirement(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    category: str = Field(min_length=2, max_length=80)
    spec: str = Field(min_length=5, max_length=3000)
    terms: str = Field(default="", max_length=3000)
    location: str = Field(min_length=2, max_length=200)
    delivery: date
    deadline: datetime
    warranty: int = Field(ge=0, le=600)
    lines: list[Line] = Field(min_length=1, max_length=30)

    @field_validator("deadline")
    @classmethod
    def aware(cls, value):
        if value.tzinfo is None:
            raise ValueError("Deadline needs a timezone")
        return value


class Price(BaseModel):
    unitPrice: str = Field(pattern=r"^\d{1,10}(\.\d{1,2})?$")
    tax: str = Field(pattern=r"^\d{1,10}(\.\d{1,2})?$")

    @field_validator("tax")
    @classmethod
    def tax_range(cls, value):
        if Decimal(value) > 100:
            raise ValueError("Tax must be at most 100%")
        return value


class Quotation(BaseModel):
    reference: str = Field(min_length=1, max_length=100)
    currency: str
    delivery: int = Field(ge=1, le=3650)
    warranty: int = Field(ge=0, le=600)
    payment: str = Field(min_length=1, max_length=200)
    validity: date
    exceptions: str = Field(default="", max_length=1000)
    prices: list[Price] = Field(min_length=1, max_length=30)

    @field_validator("currency")
    @classmethod
    def currency_allowed(cls, value):
        if value not in CURRENCIES:
            raise ValueError("Unsupported currency")
        return value


def board(a, query=""):
    return rows(BASE + " WHERE r.org=%s AND r.state<>'deleted' AND (%s<>'vendor' OR ((r.state='open' AND v.deadline>clock_timestamp()) OR r.state='cancelled')) AND concat_ws(' ',v.title,v.category,r.id) ILIKE %s ORDER BY r.created DESC LIMIT 100", (a["org"], a["role"], "%" + query[:100] + "%"))


def rfq(a, rfq_id, conn=None, lock=False):
    if a["role"] == "vendor" and vendor_state(a, conn) != "active":
        raise PermissionError("Please wait for approval from the buyers before opening RFQs.")
    found = rows(BASE + " WHERE r.org=%s AND r.id=%s AND r.state<>'deleted' AND (%s<>'vendor' OR r.state IN ('open','cancelled') OR EXISTS(SELECT 1 FROM quote q WHERE q.rfq=r.id AND q.company=%s))" + (" FOR UPDATE OF r" if lock else ""),
                 (a["org"], rfq_id, a["role"], a.get("company")), conn)
    if not found:
        raise ValueError("RFQ unavailable.")
    return found[0]


def lines(a, rfq_id, version=None, conn=None):
    r = rfq(a, rfq_id, conn)
    return rows("SELECT line,item,qty::text,unit FROM rfq_line WHERE rfq=%s AND version=%s ORDER BY line", (r["id"], version or r["version"]), conn)


def default_submission_deadline(delivery, created=None):
    try:
        delivery_date = date.fromisoformat(str(delivery))
    except ValueError as exc:
        raise ValueError("Enter a required delivery date.") from exc
    created = created or now()
    ist = timezone(timedelta(hours=5, minutes=30))
    day_before_delivery = datetime.combine(delivery_date - timedelta(days=1), time(17), ist)
    deadline = min(created + timedelta(days=7), day_before_delivery)
    if deadline <= created:
        raise ValueError("Choose a later delivery date so vendors have time to submit quotations.")
    return deadline


def create_rfq(a, value, demo=False):
    authorize(a, "buyer")
    if not value.get("deadline"):
        value = {**value, "deadline": default_submission_deadline(value.get("delivery", "")).isoformat()}
    v = Requirement.model_validate(value)
    rfq_id = "RFQ-" + str(uuid4())[:8].upper()
    with connection() as c:
        c.execute("INSERT INTO rfq(id,org,owner,state,demo) VALUES(%s,%s,%s,'draft',%s)", (rfq_id, a["org"], a["id"], bool(demo and a["demo"])))
        c.execute("INSERT INTO rfq_version VALUES(%s,1,%s,%s,%s,%s,%s,%s,%s,%s,%s)", (rfq_id, v.title, v.category, v.spec, v.terms, v.location, v.deadline, v.delivery, v.warranty, rfq_id))
        for index, line in enumerate(v.lines, 1):
            c.execute("INSERT INTO rfq_line VALUES(%s,1,%s,%s,%s,%s)", (rfq_id, index, line.item, line.qty, line.unit))
        audit(a, rfq_id, "rfq_created", {}, c)
    return rfq_id


def update_rfq(a, rfq_id, value):
    authorize(a, "buyer")
    v = Requirement.model_validate(value)
    with connection() as c:
        r = rfq(a, rfq_id, c, True)
        if r["state"] != "draft":
            raise ValueError("Only draft RFQs can be edited.")
        version = r["version"] + 1
        c.execute("INSERT INTO rfq_version SELECT rfq,%s,title,category,spec,terms,location,deadline,delivery,warranty,commitment_group FROM rfq_version WHERE rfq=%s AND version=%s", (version, rfq_id, r["version"]))
        c.execute("UPDATE rfq_version SET title=%s,category=%s,spec=%s,terms=%s,location=%s,deadline=%s,delivery=%s,warranty=%s WHERE rfq=%s AND version=%s", (v.title, v.category, v.spec, v.terms, v.location, v.deadline, v.delivery, v.warranty, rfq_id, version))
        c.execute("DELETE FROM rfq_line WHERE rfq=%s AND version=%s", (rfq_id, version))
        for index, line in enumerate(v.lines, 1):
            c.execute("INSERT INTO rfq_line VALUES(%s,%s,%s,%s,%s,%s)", (rfq_id, version, index, line.item, line.qty, line.unit))
        c.execute("UPDATE rfq SET version=%s WHERE id=%s", (version, rfq_id))
        audit(a, rfq_id, "rfq_draft_edited", {"version": version}, c)
    return rfq_id


def transition(a, rfq_id, action, reason="", deadline=None):
    authorize(a, "buyer")
    with connection() as c:
        r = rfq(a, rfq_id, c, True)
        if action == "delete":
            c.execute("UPDATE rfq SET state='deleted' WHERE id=%s", (rfq_id,))
            c.execute("UPDATE analysis SET state='failed',result=%s WHERE rfq=%s AND state IN ('queued','running')", (Jsonb({"error": "RFQ deleted by procurement."}), rfq_id))
            audit(a, rfq_id, "rfq_deleted", {"previousState": r["state"]}, c)
            return
        if action == "extend":
            value = datetime.fromisoformat(deadline)
            if not value.tzinfo or not r["accepting"] or value <= r["deadline"] or value.date().isoformat() > r["delivery"] or len(reason.strip()) < 8:
                raise ValueError("Enter a later deadline before delivery and explain the extension.")
            c.execute("INSERT INTO rfq_version SELECT rfq,version+1,title,category,spec,terms,location,%s,delivery,warranty,commitment_group FROM rfq_version WHERE rfq=%s AND version=%s", (value, rfq_id, r["version"]))
            c.execute("INSERT INTO rfq_line SELECT rfq,version+1,line,item,qty,unit FROM rfq_line WHERE rfq=%s AND version=%s", (rfq_id, r["version"]))
            c.execute("UPDATE rfq SET version=version+1 WHERE id=%s", (rfq_id,))
            audit(a, rfq_id, "deadline_extended", {"from": r["deadline"].isoformat(), "to": deadline, "reason": reason[:2000]}, c)
            return
        target = None
        if action == "publish" and r["state"] == "draft" and r["deadline"] > now() and r["deadline"].date().isoformat() <= r["delivery"]:
            target = "open"
        elif action == "close" and r["state"] == "open" and not r["accepting"]:
            target = "closed"
        elif action == "cancel" and r["state"] in ("draft", "open"):
            target = "cancelled"
        if not target:
            raise ValueError("This RFQ action is unavailable for its current status.")
        c.execute("UPDATE rfq SET state=%s WHERE id=%s", (target, rfq_id))
        audit(a, rfq_id, "rfq_" + target, {"reason": reason[:2000]}, c)


def vendor_state(a, conn=None, lock=False):
    authorize(a, "vendor")
    found = rows("SELECT state FROM company WHERE org=%s AND id=%s" + (" FOR SHARE" if lock else ""), (a["org"], a["company"]), conn)
    return found[0]["state"] if found else None


def review_vendor(a, company, reason):
    authorize(a, "buyer")
    if len(reason.strip()) < 12:
        raise ValueError("Record the onboarding checks and sources.")
    with connection() as c:
        result = c.execute("UPDATE company SET state='active' WHERE org=%s AND id=%s AND state='pending'", (a["org"], company))
        if not result.rowcount:
            raise ValueError("Pending vendor unavailable.")
        audit(a, None, "vendor_activated", {"company": company, "reason": reason[:2000]}, c)


def draft(a, rfq_id, conn=None):
    authorize(a, "vendor")
    found = rows("SELECT d.* FROM quote_draft d JOIN rfq r ON r.id=d.rfq WHERE r.org=%s AND d.rfq=%s AND d.company=%s", (a["org"], rfq_id, a["company"]), conn)
    return found[0] if found else None


def calculate(required, price):
    if len(required) != len(price["prices"]):
        raise ValueError("Price every RFQ line.")
    money = lambda v: v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    priced = []
    for line, p in zip(required, price["prices"]):
        net = money(Decimal(line["qty"]) * Decimal(p["unitPrice"]))
        tax = money(net * Decimal(p["tax"]) / 100)
        priced.append(dict(line=line["line"], unit_price=p["unitPrice"], tax_rate=p["tax"], tax=str(tax), total=str(net + tax)))
    total = sum((Decimal(p["total"]) for p in priced), Decimal(0))
    if total <= 0:
        raise ValueError("The total must be positive.")
    return dict(priced=priced, total=str(total))


def save_draft(a, rfq_id, revision, fields=None, file=None):
    authorize(a, "vendor")
    with connection() as c:
        r, prev = rfq(a, rfq_id, c, True), draft(a, rfq_id, c)
        if not r["accepting"]:
            raise ValueError("RFQ no longer accepts quotations.")
        if (prev["revision"] if prev else 0) != revision:
            raise ValueError("This draft changed. Reload it and try again.")
        if rows("SELECT id FROM quote WHERE rfq=%s AND company=%s", (rfq_id, a["company"]), c):
            raise ValueError("Your company already submitted a quotation.")
        attachment = prev["attachment"] if prev else None
        price = dict(prev["price"]) if prev else {}
        if file:
            from .pdf import read_pdf, candidates
            body = base64.b64decode(file["body"], validate=True)
            pages = read_pdf(body, 25)
            extracted = candidates(pages)
            attachment = str(uuid4())
            c.execute("INSERT INTO attachment VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
                      (attachment, a["org"], a["company"], rfq_id, re.sub(r"[\r\n]", "", file["name"])[:150], hashlib.sha256(body).hexdigest(), body, Jsonb(extracted)))
            for key in ("reference", "currency", "delivery", "payment", "warranty", "validity"):
                if key in extracted and key not in price:
                    price[key] = extracted[key]["value"]
        else:
            price = Quotation.model_validate(fields).model_dump(mode="json")
            calculate(lines(a, rfq_id, conn=c), price)
            deadline_date = r["deadline"].astimezone(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
            if price["validity"] < deadline_date:
                raise ValueError(f"Quote valid until must be {deadline_date} or later (the RFQ submission deadline date in IST).")
        c.execute("INSERT INTO quote_draft VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(rfq,company) DO UPDATE SET version=excluded.version,revision=excluded.revision,price=excluded.price,attachment=excluded.attachment",
                  (rfq_id, a["company"], r["version"], revision + 1, Jsonb(price), attachment))
        audit(a, rfq_id, "quotation_pdf_attached" if file else "quotation_draft_saved", {"revision": revision + 1}, c)


def submit(a, rfq_id, revision):
    authorize(a, "vendor")
    with connection() as c:
        r = rfq(a, rfq_id, c, True)
        existing = rows("SELECT id FROM quote WHERE company=%s AND rfq=%s", (a["company"], rfq_id), c)
        if existing:
            return existing[0]["id"]
        if vendor_state(a, c, True) != "active":
            raise ValueError("Procurement must approve onboarding before submission.")
        d = draft(a, rfq_id, c)
        if not r["accepting"] or not d or d["version"] != r["version"] or d["revision"] != revision:
            raise ValueError("RFQ closed or draft changed. Review the latest version.")
        price = Quotation.model_validate(d["price"]).model_dump(mode="json")
        deadline_date = r["deadline"].astimezone(timezone(timedelta(hours=5, minutes=30))).date().isoformat()
        if price["validity"] < deadline_date:
            raise ValueError(f"Quote valid until must be {deadline_date} or later (the RFQ submission deadline date in IST).")
        calculated = calculate(lines(a, rfq_id, conn=c), price)
        commercial = {k: v for k, v in price.items() if k != "prices"}
        quote_id = str(uuid4())
        inserted = c.execute("""INSERT INTO quote(id,rfq,company,version,actor,attachment,commercial,total)
            SELECT %s,r.id,%s,r.version,%s,%s,%s,%s FROM rfq r JOIN rfq_version v ON v.rfq=r.id AND v.version=r.version
            WHERE r.id=%s AND r.state='open' AND v.deadline>clock_timestamp() RETURNING id""",
            (quote_id, a["company"], a["id"], d["attachment"], Jsonb(commercial), calculated["total"], rfq_id))
        if not inserted.rowcount:
            raise ValueError("The submission deadline passed.")
        for p in calculated["priced"]:
            c.execute("INSERT INTO quote_line VALUES(%s,%s,%s,%s,%s,%s,%s)", (quote_id, rfq_id, r["version"], p["line"], p["unit_price"], p["tax_rate"], p["total"]))
        c.execute("DELETE FROM quote_draft WHERE rfq=%s AND company=%s", (rfq_id, a["company"]))
        audit(a, rfq_id, "quotation_submitted", {"quote": quote_id, "version": r["version"]}, c)
    return quote_id


def own_quotes(a):
    authorize(a, "vendor")
    return rows("""SELECT q.*,v.title,(aw.quote IS NOT NULL) released FROM quote q JOIN rfq r ON r.id=q.rfq
        JOIN rfq_version v ON v.rfq=q.rfq AND v.version=q.version LEFT JOIN award aw ON aw.quote=q.id
        WHERE r.org=%s AND r.state<>'deleted' AND q.company=%s ORDER BY q.submitted DESC""", (a["org"], a["company"]))


def attachment(a, attachment_id):
    found = rows("""SELECT f.body,f.name FROM attachment f JOIN rfq r ON r.id=f.rfq WHERE f.org=%s AND f.id=%s
        AND r.state<>'deleted' AND ((%s='vendor' AND f.company=%s) OR (((%s='buyer' AND r.state IN ('open','closed','awarded','cancelled'))
        OR (%s='approver' AND r.state IN ('closed','awarded','cancelled')))
        AND EXISTS(SELECT 1 FROM quote q WHERE q.attachment=f.id)))""", (a["org"], attachment_id, a["role"], a.get("company"), a["role"], a["role"]))
    return dict(name=found[0]["name"], body=base64.b64encode(found[0]["body"]).decode()) if found else None


def register_vendor(value):
    required = {"company": (2, 120), "name": (2, 100), "email": (3, 254), "password": (12, 128),
                "registered": (3, 200), "operating": (3, 200), "phone": (6, 50), "category": (2, 100), "evidence": (10, 2000)}
    for key, (minimum, maximum) in required.items():
        if not isinstance(value.get(key), str) or not minimum <= len(value[key].strip()) <= maximum:
            raise ValueError("Check " + key + " and try again.")
    email = value["email"].lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Enter a valid business email.")
    if os.getenv("PROCUREIQ_DEMO") != "1" or email.endswith("@procureiq.test"):
        raise ValueError("Use a separate synthetic business email to register in the local demo.")
    with connection() as c:
        user = create_user(value["name"], email, value["password"], c)
        company = str(uuid4())
        profile = {k: v for k, v in value.items() if k not in ("password", "company")}
        profile["legalName"] = value["company"]
        c.execute("INSERT INTO company VALUES(%s,'demo',%s,%s,'pending')", (company, value["company"], Jsonb(profile)))
        c.execute("INSERT INTO member(id,org,company,role) VALUES(%s,'demo',%s,'vendor')", (user["id"], company))
        audit(dict(id=user["id"], org="demo"), None, "vendor_registered", {"company": company}, c)


def view(a, name, rfq_id=None):
    authorize(a, "buyer", "approver")
    if name == "vendors":
        authorize(a, "buyer")
        return rows("SELECT id,name,state,profile FROM company WHERE org=%s ORDER BY state DESC,name LIMIT 100", (a["org"],))
    rfq(a, rfq_id)
    if name == "changes":
        return rows('SELECT a.event,a.at,u.name FROM audit a JOIN "user" u ON u.id=a.actor WHERE a.rfq=%s AND a.org=%s ORDER BY a.id DESC LIMIT 30', (rfq_id, a["org"]))
    if name == "award":
        return rows("SELECT c.name,w.rationale,w.at,w.run FROM award w JOIN quote q ON q.id=w.quote JOIN company c ON c.id=q.company WHERE w.rfq=%s", (rfq_id,))
    raise ValueError("View unavailable.")
