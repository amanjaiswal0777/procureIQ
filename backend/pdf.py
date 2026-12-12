import io
import re

from pypdf import PdfReader


def read_pdf(data, max_pages=60):
    if len(data) > 5 * 1024 * 1024 or data[:5] != b"%PDF-":
        raise ValueError("Choose a valid PDF up to 5 MB.")
    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) > max_pages:
        raise ValueError("PDF exceeds the page limit.")
    return [{"page": index, "text": (page.extract_text() or "")[:45000]} for index, page in enumerate(reader.pages, 1)]


def candidates(pages):
    keys = dict(reference=r"Quotation No\.:\s*([^\n]+?)(?:\s{2,}|$)", currency=r"Currency:\s*([A-Z]{3})\b",
        delivery=r"Promised lead time:\s*(\d+)", warranty=r"Warranty:\s*(\d+)", payment=r"Payment terms:\s*([^\n]+)",
        validity=r"Valid Until:\s*(\d{4}-\d\d-\d\d)", total=r"Grand Total[\s\n]*[^\d\n]*([\d,]+\.\d{2})", sourceId=r"Quotation ID:\s*([\w-]+)")
    result = {}
    for key, pattern in keys.items():
        matches = [{"page": p["page"], "value": m.group(1).strip()} for p in pages for m in re.finditer(pattern, p["text"], re.I | re.M)]
        if matches and len({m["value"] for m in matches}) == 1:
            result[key] = matches[0]
    return result
