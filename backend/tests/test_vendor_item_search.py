import unittest
from unittest.mock import patch

from backend.research_service import vendors_by_purchased_item


class VendorItemSearchTests(unittest.TestCase):
    def test_furniture_invoice_joins_to_vendor_and_excludes_broken_links(self):
        def record(source_id, original, issues=None):
            return {"source_id": source_id, "payload": {"original": original, "linkIssues": issues or []}}

        data = {
            "vendors": [record("V008", {"vendor_name": "Office Furnishings", "status": "active"})],
            "invoices": [
                record("INV-001", {"vendor_id": "V008", "item_description": "Ergonomic office chair"}),
                record("INV-002", {"vendor_id": "V008", "item_description": "Paper cartons"}),
                record("INV-003", {"vendor_id": "V008", "item_description": "Desk"}, ["Unresolved order/vendor join"]),
            ],
        }
        with patch("backend.research_service._records", side_effect=lambda actor, dataset, conn: data[dataset]):
            result = vendors_by_purchased_item({}, "furniture", None)
        self.assertEqual(result["vendorMatches"], [{"vendorId": "V008", "vendorName": "Office Furnishings",
            "vendorMasterStatus": "active", "evidence": [{"invoiceId": "INV-001", "itemDescription": "Ergonomic office chair"}]}])
