"""Exercise the seven Vendor MCP tools against the imported demo records."""
import asyncio

from fastmcp import Client

from .vendor_mcp_server import create_vendor_server


async def main():
    actor = dict(id="demo-reader", org="demo", role="buyer", demo=True)
    async with Client(create_vendor_server(actor)) as client:
        tools = {tool.name for tool in await client.list_tools()}
        assert tools == {"get_vendor_details", "search_vendors", "check_vendor_status",
                         "check_vendor_eligibility", "get_vendor_performance", "get_vendor_risk",
                         "compare_vendor_performance"}
        detail = (await client.call_tool("get_vendor_details", {"vendor_id": "V004"})).data
        assert detail["found"] and detail["vendor"]["vendor_id"] == "V004"
        found = (await client.call_tool("search_vendors", {"status": "Active", "limit": 2})).data
        assert len(found["vendors"]) <= 2 and all(v["status"] == "Active" for v in found["vendors"])
        status = (await client.call_tool("check_vendor_status", {"vendor_id": "V019"})).data
        assert status["status"] == "Blacklisted"
        eligibility = (await client.call_tool("check_vendor_eligibility", {"vendor_id": "V019", "rfq_id": "RFQ-HIST-001"})).data
        assert eligibility["decision"] == "ineligible" and "VENDOR_BLACKLISTED" in eligibility["reasonCodes"]
        active = (await client.call_tool("check_vendor_eligibility", {"vendor_id": "V004", "rfq_id": "RFQ-HIST-001"})).data
        assert active["decision"] == "needs_review" and active["eligible"] is None
        performance = (await client.call_tool("get_vendor_performance", {"vendor_id": "V004"})).data
        assert performance["found"] and performance["event_history_available"] is False
        risk = (await client.call_tool("get_vendor_risk", {"vendor_id": "V004"})).data
        assert risk["found"]
        compared = (await client.call_tool("compare_vendor_performance", {"vendor_ids": ["V004", "V008"]})).data
        assert len(compared["vendors"]) == 2 and not compared["missing"]
    try:
        create_vendor_server(dict(id="vendor", org="demo", role="vendor", demo=True))
    except PermissionError:
        pass
    else:
        raise AssertionError("Vendor accounts must not access the internal Vendor MCP")
    print("Vendor MCP smoke passed: seven tools, search, status, eligibility, performance, risk, and comparison.")


if __name__ == "__main__":
    asyncio.run(main())
