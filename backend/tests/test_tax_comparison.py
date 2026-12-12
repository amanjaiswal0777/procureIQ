import unittest
from unittest.mock import patch

from backend.research_service import compare_submitted_tax, highest_historical_tax


class TaxComparisonTests(unittest.TestCase):
    def test_identifies_higher_rate_on_same_complete_rfq_line(self):
        actor = {"role": "buyer", "org": "demo", "demo": True}
        quoted = [
            {"rfq_id": "RFQ-1", "quote_id": "Q-1", "vendor_name": "Vendor A", "currency": "INR", "line": 1, "tax_rate": "18"},
            {"rfq_id": "RFQ-1", "quote_id": "Q-2", "vendor_name": "Vendor B", "currency": "INR", "line": 1, "tax_rate": "12"},
            {"rfq_id": "RFQ-2", "quote_id": "Q-3", "vendor_name": "Vendor C", "currency": "INR", "line": 1, "tax_rate": "0"},
        ]
        required = [{"rfq_id": "RFQ-1", "line": 1}, {"rfq_id": "RFQ-2", "line": 1}]
        with patch("backend.research_service.rows", side_effect=[quoted, required]):
            result = compare_submitted_tax(actor)
        self.assertEqual(result["findings"][0]["vendorName"], "Vendor A")
        self.assertEqual(result["findings"][0]["differencePoints"], "6")
        self.assertEqual(result["findings"][0]["peerQuotes"], ["Q-2"])

    def test_historical_tax_reports_amount_and_rate_separately(self):
        actor = {"role": "buyer", "org": "demo", "demo": True}
        def record(source_id, vendor, subtotal, tax):
            return {"source_id": source_id, "payload": {"original": {
                "subtotal_inr": str(subtotal), "discount_amount_inr": "0",
                "tax_amount_inr": str(tax), "grand_total_inr": str(subtotal + tax),
                "rfq_id": "RFQ-HIST-1", "vendor_id": vendor, "vendor_name": vendor}}}
        records = [record("QUO-HIST-1", "Vendor A", 1000, 180),
                   record("QUO-HIST-2", "Vendor B", 2000, 240)]
        with patch("backend.research_service._records", return_value=records):
            result = highest_historical_tax(actor)
        self.assertEqual(result["highestAmount"]["vendorName"], "Vendor B")
        self.assertEqual(result["highestRate"]["vendorName"], "Vendor A")
