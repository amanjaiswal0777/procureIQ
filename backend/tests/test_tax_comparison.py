import unittest
from unittest.mock import patch

from backend.research_service import compare_submitted_tax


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
