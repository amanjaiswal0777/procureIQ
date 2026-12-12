"""Check linked historical evidence and open submitted quotes through the reader role."""
import asyncio

from fastmcp import Client

from .agent import chat
from .research_mcp_server import create_research_server


async def main():
    actor = dict(id="demo-reader", org="demo", role="buyer", demo=True)
    async with Client(create_research_server(actor)) as client:
        names = {tool.name for tool in await client.list_tools()}
        assert names == {"describe_sources", "search_historical_quotations", "query_historical_records",
                         "summarize_historical_records", "get_historical_context", "search_submitted_quotations"}
        catalog = (await client.call_tool("describe_sources", {})).data
        counts = {source["dataset"]: source["count"] for source in catalog["sources"]}
        assert counts["quotes"] == 50 and counts["vendors"] == 20 and counts["lines"] == 54
        matched = (await client.call_tool("search_historical_quotations", {"warranty_more_than": 12, "limit": 50})).data
        assert matched["quotations"] and all(int(q["warrantyMonths"]) > 12 for q in matched["quotations"])
        assert all(q["vendorId"] and q["rfqId"] and q["lineItems"] for q in matched["quotations"])
        below = (await client.call_tool("search_historical_quotations", {"warranty_less_than": 11})).data
        assert below["totalMatches"] == 0 and below["vendorMatches"] == []
        twelve = (await client.call_tool("search_historical_quotations", {"warranty_less_than": 13})).data
        assert twelve["quotations"] and all(int(q["warrantyMonths"]) == 12 for q in twelve["quotations"])
        detail = (await client.call_tool("get_historical_context", {"dataset": "quotes", "source_id": "QUO-HIST-001"})).data
        assert detail["found"] and detail["related"]["vendors"]["count"] == 1
        assert detail["related"]["rfqs"]["count"] == 1 and detail["related"]["lines"]["count"] >= 1
        assert detail["related"]["orders"]["count"] >= 1 and detail["related"]["receipts"]["count"] >= 1
        order_id = detail["related"]["orders"]["rows"][0]["sourceId"]
        order = (await client.call_tool("get_historical_context", {"dataset": "orders", "source_id": order_id})).data
        assert order["related"]["quotes"]["count"] >= 1 and order["related"]["invoices"]["count"] >= 1
        filtered = (await client.call_tool("query_historical_records", {"dataset": "invoices", "filters": [
            {"field": "vendor_id", "operator": "eq", "value": "V013"}], "limit": 50})).data
        assert filtered["rows"] and all(row["values"]["vendor_id"] == "V013" for row in filtered["rows"])
        grouped = (await client.call_tool("summarize_historical_records", {"dataset": "quotes", "operation": "count", "group_by": "vendor_id"})).data
        assert sum(int(group["value"]) for group in grouped["groups"]) == 50
        live = (await client.call_tool("search_submitted_quotations", {"warranty_more_than": 12})).data
        assert all(quote["rfqState"] in ("open", "closed", "awarded") and quote["warrantyMonths"] > 12
                   for quote in live["quotations"])
        answer = await chat(actor, "list the vendors which are giving warranty more then 12 months")
        assert answer["mode"] == "MCP verified quotation search"
        assert "39 quotes from 17 vendors" in answer["answer"] and "QUO-HIST-050" in answer["answer"]
        assert all(vendor["vendorId"] in answer["answer"] for vendor in matched["vendorMatches"])
        strict_answer = await chat(actor, "list the vendor which is giving less than 11 month warranty")
        assert strict_answer["mode"] == "MCP verified quotation search"
        assert "None found." in strict_answer["answer"] and "12 months (" not in strict_answer["answer"]
        boundary = await chat(actor, "list the vendors which is giving warranty less than 12 month")
        assert "None found." in boundary["answer"] and "Less than 12 excludes exactly 12 months" in boundary["answer"]
        inclusive = await chat(actor, "list the vendors giving warranty at most 12 months")
        assert "11 quotes from 9 vendors" in inclusive["answer"] and "QUO-HIST-005" in inclusive["answer"]
    try:
        create_research_server(dict(id="vendor", org="demo", role="vendor", demo=True))
    except PermissionError:
        pass
    else:
        raise AssertionError("Vendor accounts must not access buyer research")
    print("Research MCP smoke passed: eight agent-facing sources, warranty search, linked records, filters, summaries, and live quotes.")


if __name__ == "__main__":
    asyncio.run(main())
