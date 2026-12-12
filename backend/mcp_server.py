"""Read-only policy and procurement MCP tools bound to a trusted principal."""
import os
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from . import domain, policy, procurement_service
from .db import connection, rows
from .historical import history

ID = Annotated[str, Field(pattern=r"^[\w-]{1,80}$")]
SNAPSHOT = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def create_server(actor):
    policy.authorize(actor)
    if not actor.get("demo") or actor["org"] != "demo" or os.getenv("PROCUREIQ_DEMO") != "1":
        raise PermissionError("MCP is restricted to the demo environment")
    server = FastMCP("procureiq-demo")
    annotations = dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    def demo_rfq(rfq_id, conn):
        r = policy.rfq(actor, rfq_id, conn)
        if not r["demo"]:
            raise ValueError("RFQ unavailable.")
        return r

    @server.tool(annotations=annotations)
    def search_policy(query: Annotated[str, Field(min_length=1, max_length=300)],
                      category: Annotated[str, Field(pattern=r"^PROC-POL-\d{3}$")] | None = None,
                      asOf: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")] | None = None,
                      limit: Annotated[int, Field(ge=1, le=20)] = 6) -> dict:
        """Search active procurement policies and return source citations."""
        with connection(True) as conn:
            return policy.search(actor, query, limit, category, asOf, conn)

    @server.tool(annotations=annotations)
    def get_policy_evidence(ids: Annotated[list[Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]], Field(min_length=1, max_length=20)]) -> dict:
        """Resolve policy citation IDs to their original excerpts and physical PDF pages."""
        with connection(True) as conn:
            return policy.evidence(actor, ids, conn)

    @server.tool(annotations=annotations)
    def get_rfq_snapshot(rfqId: ID) -> dict:
        """Read an RFQ's current requirements without exposing vendor drafts."""
        with connection(True) as conn:
            r = demo_rfq(rfqId, conn)
            required = rows("SELECT line,item,qty::text,unit FROM rfq_line WHERE rfq=%s AND version=%s ORDER BY line", (r["id"], r["version"]), conn)
            return dict(rfqId=r["id"], version=r["version"], title=r["title"], state=r["state"], deadline=r["deadline"].isoformat(), notes=r["spec"], lines=required)

    @server.tool(annotations=annotations)
    def list_rfq_quotations(rfqId: ID, cursor: ID | None = None, limit: Annotated[int, Field(ge=1, le=20)] = 10) -> dict:
        """List submitted quotations available to the buyer; return the review snapshot."""
        with connection(True) as conn:
            demo_rfq(rfqId, conn)
            _, bids, computed = policy.review_facts(actor, rfqId, conn=conn)
            available = [b for b in bids if not cursor or b["id"] > cursor]
            page = available[:limit]
            return dict(snapshotId=computed["snapshot"], quotes=[dict(id=b["id"], vendor=b["name"], currency=b["commercial"]["currency"], total=str(b["total"]), version=b["version"]) for b in page], nextCursor=page[-1]["id"] if len(available) > len(page) else None)

    @server.tool(annotations=annotations)
    def compare_quotations(rfqId: ID, snapshotId: SNAPSHOT) -> dict:
        """Compare submitted quotations against an exact immutable snapshot."""
        with connection(True) as conn:
            demo_rfq(rfqId, conn)
            return policy.review_facts(actor, rfqId, snapshotId, conn)[2]

    @server.tool(annotations=annotations)
    def check_procurement_rules(rfqId: ID, snapshotId: SNAPSHOT) -> dict:
        """Check deterministic procurement rules with controlling policy citations."""
        with connection(True) as conn:
            demo_rfq(rfqId, conn)
            r, bids, _ = policy.review_facts(actor, rfqId, snapshotId, conn)
            return {"findings": policy.rules(r, bids, policy.rule_sources(actor, conn), domain.lines(actor, rfqId, conn=conn))}

    @server.tool(annotations=annotations)
    def get_vendor_history(vendorId: ID, lookback: Annotated[int, Field(ge=1, le=365)] = 365) -> dict:
        """Read historical vendor records; missing performance evidence remains incomplete."""
        with connection(True) as conn:
            return history(actor, vendorId, lookback, conn)

    @server.tool(annotations=annotations)
    def get_historical_rfq(rfq_id: ID) -> dict:
        """Read a synthetic historical RFQ and its original sourcing requirements and multi-lot context."""
        with connection(True) as conn:
            return procurement_service.rfq_details(actor, rfq_id, conn)

    @server.tool(annotations=annotations)
    def get_historical_quotations(rfq_id: ID) -> dict:
        """List historical quotation masters for an RFQ; do not compare unlike line-item baskets by total."""
        with connection(True) as conn:
            return procurement_service.quotations(actor, rfq_id, conn)

    @server.tool(annotations=annotations)
    def get_historical_quotation_details(quotation_id: ID) -> dict:
        """Read one quotation master, exact line items, vendor status and PDF extraction check."""
        with connection(True) as conn:
            return procurement_service.quotation_details(actor, quotation_id, conn)

    @server.tool(annotations=annotations)
    def validate_historical_quotation(quotation_id: ID) -> dict:
        """Check quotation header and line arithmetic, IDs, PDF agreement and vendor eligibility flags deterministically."""
        with connection(True) as conn:
            return procurement_service.validate_quotation(actor, quotation_id, conn)

    @server.tool(annotations=annotations)
    def evaluate_historical_rfq(rfq_id: ID) -> dict:
        """Group exact comparable baskets and compute illustrative 35/25/25/15 scores only for validated eligible offers; no award decision."""
        with connection(True) as conn:
            return procurement_service.evaluate_historical_rfq(actor, rfq_id, conn)

    @server.tool(annotations=annotations)
    def get_historical_purchase_order(po_id: ID) -> dict:
        """Read a historical PO by po_id, including canonical and legacy RFQ references."""
        with connection(True) as conn:
            return procurement_service.purchase_order(actor, po_id, conn)

    @server.tool(annotations=annotations)
    def get_historical_goods_receipts(po_id: ID) -> dict:
        """Read every GRN for a PO and aggregate accepted and rejected quantities."""
        with connection(True) as conn:
            return procurement_service.goods_receipts(actor, po_id, conn)

    return server


if __name__ == "__main__":
    if os.getenv("PROCUREIQ_MCP_IDENTITY") != "demo-reader" or not os.getenv("MCP_DATABASE_URL"):
        raise SystemExit("MCP requires explicit demo-reader identity and a read-only database connection.")
    create_server(dict(id="demo-reader", org="demo", role="buyer", demo=True)).run(transport="stdio")
