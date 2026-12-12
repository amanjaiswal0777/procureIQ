"""Read-only Finance MCP over synthetic invoice, PO and GRN evidence."""
import os
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from . import finance_service
from .db import connection
from .historical import matching

ID = Annotated[str, Field(pattern=r"^[\w-]{1,100}$")]


def create_finance_server(actor):
    finance_service._allowed(actor)
    server = FastMCP("procureiq-finance-demo")
    read_only = dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    @server.tool(annotations=read_only)
    def get_invoice_details(invoice_id: ID) -> dict:
        """Read a historical invoice by ID, excluding internal test labels."""
        with connection(True) as conn:
            return finance_service.invoice_details(actor, invoice_id, conn)

    @server.tool(annotations=read_only)
    def get_invoices(vendor_id: ID | None = None, po_id: ID | None = None,
                     payment_status: Annotated[str, Field(max_length=40)] | None = None,
                     limit: Annotated[int, Field(ge=1, le=50)] = 20) -> dict:
        """Find synthetic historical invoices by vendor, PO or recorded payment status; do not infer verified settlement."""
        with connection(True) as conn:
            return finance_service.invoices(actor, vendor_id, po_id, payment_status, limit, conn)

    @server.tool(annotations=read_only)
    def validate_invoice(invoice_id: ID) -> dict:
        """Deterministically check invoice subtotal, tax, total and duplicate vendor invoice numbers."""
        with connection(True) as conn:
            return finance_service.validate_invoice(actor, invoice_id, conn)

    @server.tool(annotations=read_only)
    def perform_three_way_matching(invoice_id: ID) -> dict:
        """Compare invoice with its PO and all GRNs by po_id, using accepted quantity and the project's lower-of-0.5%-or-INR-500 net-price tolerance."""
        with connection(True) as conn:
            return finance_service.three_way_match(actor, invoice_id, conn)

    @server.tool(annotations=read_only)
    def get_matching_exceptions(limit: Annotated[int, Field(ge=1, le=50)] = 20) -> dict:
        """List deterministic historical three-way matching exceptions for finance review."""
        with connection(True) as conn:
            found = [item for item in matching(actor, conn) if item["issues"]]
            return {"totalExceptions": len(found), "exceptions": found[:limit], "truncated": len(found) > limit,
                    "note": "Synthetic history only. Test-harness expected outcomes are not exposed."}

    @server.tool(annotations=read_only)
    def get_payment_status(invoice_id: ID) -> dict:
        """Read the invoice CSV's recorded status; report that no independent payment ledger exists."""
        with connection(True) as conn:
            return finance_service.payment_status(actor, invoice_id, conn)

    @server.tool(annotations=read_only)
    def get_budget_evidence() -> dict:
        """Report whether budget allocations and transactions are available; do not fabricate an available balance."""
        return finance_service.budget_evidence(actor)

    return server


if __name__ == "__main__":
    if os.getenv("PROCUREIQ_MCP_IDENTITY") != "demo-reader" or not os.getenv("MCP_DATABASE_URL"):
        raise SystemExit("Finance MCP requires demo-reader identity and a read-only database connection.")
    create_finance_server(dict(id="demo-reader", org="demo", role="buyer", demo=True)).run(transport="stdio")
