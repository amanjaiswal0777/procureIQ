"""Bounded, repeatable import of the existing private CSV and PDF pack."""
import csv
import hashlib
import io
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

from psycopg.types.json import Jsonb

from .db import connection
from .pdf import read_pdf, candidates

FILES = [("vendors", "vendors_20.csv", "vendor_id"), ("rfqs", "procureiq_historical_rfqs_10.csv", "rfq_id"),
    ("quotes", "procureiq_vendor_quotations_50(quotation master).csv", "quotation_id"),
    ("lines", "procureiq_vendor_quotation_line_items.csv", "quotation_line_id"),
    ("manifest", "procureiq_vendor_quotation_manifest.csv", "quotation_id"), ("orders", "purchase_orders_50.csv", "po_id"),
    ("receipts", "goods_receipt_notes_50.csv", "grn_id"), ("invoices", "invoices_50.csv", "invoice_id")]


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "inventory"
    if action not in ("inventory", "validate", "import", "reindex"):
        raise ValueError("Use inventory, validate, import or reindex.")
    if not os.getenv("PROCUREIQ_SOURCE_DIR"):
        raise ValueError("Set PROCUREIQ_SOURCE_DIR to the unpacked source folder.")
    root = Path(os.environ["PROCUREIQ_SOURCE_DIR"]).resolve()
    policy_dir, quote_dir = "ProcureIQ_Policy_Pack_v1.1", "ProcureIQ_50_Vendor_Quotation_PDFs"
    report = dict(missing=[], rejected=[], review=[], discovered={}, imported=0, unchanged=0)

    def read(name, maximum):
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Source path must remain inside the configured source directory")
        if path.stat().st_size > maximum:
            raise ValueError("Input exceeds size limit.")
        return path.read_bytes()

    def failed(name, exc):
        report["missing" if isinstance(exc, FileNotFoundError) else "rejected"].append(name if isinstance(exc, FileNotFoundError) else name + ": " + str(exc))

    records, entries = {}, []
    csv.field_size_limit(30000)
    for dataset, file, key in FILES:
        try:
            data = list(csv.DictReader(io.StringIO(read(file, 4 * 1024 * 1024).decode("utf-8-sig"))))
            if len(data) > 5000:
                raise ValueError("Row limit exceeded.")
            report["discovered"][dataset] = len(data)
            keys, duplicates = {}, set()
            for row in data:
                record_id = row.get(key)
                if not record_id or not re.fullmatch(r"[\w-]{1,100}", record_id):
                    report["rejected"].append(file + ": invalid ID")
                    continue
                if record_id in keys or record_id in duplicates:
                    report["rejected"].append(file + ": duplicate " + record_id)
                    keys.pop(record_id, None)
                    duplicates.add(record_id)
                    continue
                keys[record_id] = row
            records[dataset] = keys
        except Exception as exc:
            failed(file, exc)

    def get(dataset, record_id):
        return records.get(dataset, {}).get(record_id)

    for dataset, file, _ in FILES:
        for record_id, row in records.get(dataset, {}).items():
            links = []
            if row.get("vendor_id") and dataset != "vendors" and not get("vendors", row["vendor_id"]):
                links.append("Unknown vendor")
            if dataset in ("quotes", "lines", "manifest", "orders") and not get("rfqs", row.get("rfq_id")):
                links.append("Unknown canonical RFQ")
            if dataset in ("receipts", "invoices"):
                order = get("orders", row.get("po_id"))
                if not order or order["vendor_id"] != row["vendor_id"]:
                    links.append("Unresolved order/vendor join")
                if dataset == "invoices" and order and row["rfq_id"] not in (order["rfq_id"], order.get("legacy_rfq_id")):
                    links.append("Invoice RFQ differs from canonical and legacy PO references")
            if dataset in ("lines", "manifest"):
                quote = get("quotes", row.get("quotation_id"))
                if not quote or quote["rfq_id"] != row["rfq_id"] or quote["vendor_id"] != row["vendor_id"]:
                    links.append("Unresolved quotation join")
            if links:
                report["review"].append(record_id + ": " + "; ".join(links))
            entries.append(dict(dataset=dataset, id=record_id, source=file, payload=dict(original=row, linkIssues=links)))
    policies = []
    for number in range(12):
        matches = sorted((root / policy_dir).glob(f"{number:02d}_*.pdf"))
        if len(matches) != 1:
            report["missing"].append(f"{policy_dir}/{number:02d}_*.pdf (expected one)")
            continue
        source = policy_dir + "/" + matches[0].name
        try:
            data = read(source, 5 * 1024 * 1024)
            pages = read_pdf(data)
            policy_id = f"PROC-POL-{number:03d}" if number else "PACK-INDEX"
            if number and (not pages or policy_id not in pages[0]["text"] or not re.search(r"Version\s+1\.1", pages[0]["text"])):
                raise ValueError("Policy ID or edition mismatch")
            policies.append(dict(id=policy_id, title=matches[0].stem[3:].replace("_", " "), checksum=digest(data), source=source, pages=pages))
            for page in pages:
                if len(page["text"].strip()) < 30:
                    report["review"].append(f"{source} p{page['page']}: unreadable")
        except Exception as exc:
            failed(source, exc)
    report["discovered"]["policyPdfs"] = len(policies)
    for record_id, manifest in records.get("manifest", {}).items():
        quote = get("quotes", record_id)
        name = manifest.get("source_document")
        if not quote or quote["source_document"] != name or quote["vendor_id"] != manifest["vendor_id"] or quote["rfq_id"] != manifest["rfq_id"] or name != record_id + ".pdf":
            report["rejected"].append(record_id + ": PDF manifest/master identity mismatch")
            continue
        source = quote_dir + "/" + name
        try:
            data = read(source, 5 * 1024 * 1024)
            pages = read_pdf(data)
            extracted = candidates(pages)
            if extracted.get("sourceId", {}).get("value") != record_id:
                raise ValueError("PDF identifier could not be verified")
            columns = dict(reference="quotation_number", currency="currency", delivery="delivery_lead_time_days", warranty="warranty_months", payment="payment_terms")
            differences = [key for key, col in columns.items() if extracted.get(key, {}).get("value") != quote[col]]
            if not extracted.get("total") or Decimal(extracted["total"]["value"].replace(",", "")) != Decimal(quote["grand_total_inr"]):
                differences.append("total")
            if differences:
                report["review"].append(record_id + ": PDF vs CSV: " + ", ".join(differences))
            entries.append(dict(dataset="pdf", source=source, id=record_id, payload=dict(sha256=digest(data), extracted=extracted, differences=differences, pages=len(pages))))
        except Exception as exc:
            failed(source, exc)
    report["discovered"]["quotePdfs"] = sum(e["dataset"] == "pdf" for e in entries)
    if action in ("import", "reindex"):
        with connection() as c:
            c.execute("INSERT INTO organization VALUES('demo','Babita Pvt Ltd',true) ON CONFLICT DO NOTHING")
            if action == "import":
                for entry in entries:
                    result = c.execute("""INSERT INTO historical VALUES('demo',%s,%s,%s,%s,%s)
                        ON CONFLICT(org,dataset,source_id) DO UPDATE SET payload=excluded.payload,source=excluded.source,digest=excluded.digest
                        WHERE historical.digest<>excluded.digest""", (entry["dataset"], entry["id"], Jsonb(entry["payload"]), entry["source"], digest(compact(entry["payload"]))))
                    report["imported" if result.rowcount else "unchanged"] += 1
            for p in policies:
                result = c.execute("INSERT INTO policy_document VALUES('demo',%s,'1.1',%s,'2026-12-08',true,%s,%s) ON CONFLICT(org,id,edition) DO NOTHING", (p["id"], p["title"], p["checksum"], p["source"]))
                found = c.execute("SELECT checksum FROM policy_document WHERE org='demo' AND id=%s AND edition='1.1'", (p["id"],)).fetchone()
                if found["checksum"] != p["checksum"]:
                    report["rejected"].append(p["source"] + ": changed bytes under existing edition")
                    continue
                report["imported" if result.rowcount else "unchanged"] += 1
                seen = set()
                for page in p["pages"]:
                    normalized = re.sub(r"^.*CONTROLLED POLICY LIBRARY.*$|^.*Synthetic demonstration only.*$|^Page \d+\s*$", "", page["text"], flags=re.I | re.M).strip()
                    if len(normalized) < 30 or normalized in seen:
                        continue
                    seen.add(normalized)
                    for index, section in enumerate(re.split(r"\n(?=\d+\.\s+[A-Z])", normalized)):
                        words = section.strip().split()
                        for at in range(0, len(words), 330):
                            body = " ".join(words[at:at + 380])
                            chunk_id = digest(":".join(map(str, [p["id"], p["checksum"], page["page"], index, at, "clauses-v1"])))[:32]
                            c.execute("INSERT INTO policy_chunk(id,org,policy,edition,page,section,body) VALUES(%s,'demo',%s,'1.1',%s,%s,%s) ON CONFLICT DO NOTHING",
                                      (chunk_id, p["id"], page["page"], section.split("\n")[0][:140], body))
                            if at + 380 >= len(words):
                                break
    print(json.dumps({**report, "sourceMode": "unpacked copies; archives are not opened"}, indent=2))
    if report["missing"] or report["rejected"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
