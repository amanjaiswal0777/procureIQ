"""Exercise the Finance MCP without exposing synthetic expected-answer labels."""
import asyncio

from fastmcp import Client

from .finance_mcp_server import create_finance_server


async def main():
    actor = dict(id="demo-reader", org="demo", role="buyer", demo=True)
    async with Client(create_finance_server(actor)) as client:
        names = {tool.name for tool in await client.list_tools()}
        assert names == {"get_invoice_details", "get_invoices", "validate_invoice",
                         "perform_three_way_matching", "get_matching_exceptions",
                         "get_payment_status", "get_budget_evidence"}
        detail = (await client.call_tool("get_invoice_details", {"invoice_id": "INV-001"})).data
        assert detail["found"] and detail["invoice"]["po_id"] == "PO-2026-032"
        assert "test_scenario" not in detail["invoice"] and "expected_validation_result" not in detail["invoice"]
        selected = (await client.call_tool("get_invoices", {"vendor_id": "V013"})).data
        assert selected["invoices"] and all(row["invoice"]["vendor_id"] == "V013" for row in selected["invoices"])
        validated = (await client.call_tool("validate_invoice", {"invoice_id": "INV-001"})).data
        assert validated["arithmetic"]["total"]["matches"]
        matched = (await client.call_tool("perform_three_way_matching", {"invoice_id": "INV-001"})).data
        assert matched["poId"] == "PO-2026-032" and matched["grnIds"] == ["GRN-2024-001"]
        assert matched["status"] == "requires_review" and matched["acceptedAvailableAsOfInvoice"] == "0"
        exceptions = (await client.call_tool("get_matching_exceptions", {"limit": 5})).data
        assert exceptions["totalExceptions"] > 0
        payment = (await client.call_tool("get_payment_status", {"invoice_id": "INV-001"})).data
        assert payment["recordedInvoiceStatus"] == "Pending" and not payment["paymentVerified"]
        budget = (await client.call_tool("get_budget_evidence", {})).data
        assert not budget["available"]
    try:
        create_finance_server(dict(id="vendor", org="demo", role="vendor", demo=True))
    except PermissionError:
        pass
    else:
        raise AssertionError("Vendor accounts must not access Finance MCP")
    print("Finance MCP smoke passed: invoices, arithmetic, PO-GRN matching, exceptions, payment and budget limits.")


if __name__ == "__main__":
    asyncio.run(main())
