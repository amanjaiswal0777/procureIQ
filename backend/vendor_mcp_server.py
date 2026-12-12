"""Read-only Vendor MCP for the imported synthetic vendor master."""
import os
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from . import vendor_service
from .db import connection

VENDOR_ID = Annotated[str, Field(pattern=r"^V\d{3}$")]
RFQ_ID = Annotated[str, Field(pattern=r"^[\w-]{1,80}$")]
TEXT = Annotated[str, Field(max_length=100)]


def create_vendor_server(actor):
    vendor_service._allowed(actor)
    server = FastMCP("procureiq-vendors-demo")
    read_only = dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    @server.tool(annotations=read_only)
    def get_vendor_details(vendor_id: VENDOR_ID) -> dict:
        """Get the historical vendor master profile for a vendor ID such as V004."""
        with connection(True) as conn:
            vendor = vendor_service.get_vendor(actor, vendor_id, conn)
            return {"found": vendor is not None, "vendor": vendor}

    @server.tool(annotations=read_only)
    def search_vendors(query: TEXT = "", category: TEXT | None = None, city: TEXT | None = None,
                       status: Annotated[str, Field(pattern=r"^(Active|Inactive|Blacklisted)$")] | None = None,
                       cursor: VENDOR_ID | None = None, limit: Annotated[int, Field(ge=1, le=20)] = 10) -> dict:
        """Search historical vendors by name, category, city, and status with pagination."""
        with connection(True) as conn:
            return vendor_service.search_vendors(actor, query, category, city, status, cursor, limit, conn)

    @server.tool(annotations=read_only)
    def check_vendor_status(vendor_id: VENDOR_ID) -> dict:
        """Read the recorded Active, Inactive, or Blacklisted vendor status."""
        with connection(True) as conn:
            return vendor_service.check_status(actor, vendor_id, conn)

    @server.tool(annotations=read_only)
    def check_vendor_eligibility(vendor_id: VENDOR_ID, rfq_id: RFQ_ID) -> dict:
        """Apply status rules for an RFQ; active vendors still need human eligibility review."""
        with connection(True) as conn:
            return vendor_service.check_eligibility(actor, vendor_id, rfq_id, conn)

    @server.tool(annotations=read_only)
    def get_vendor_performance(vendor_id: VENDOR_ID) -> dict:
        """Read aggregate delivery and quality percentages from the vendor master."""
        with connection(True) as conn:
            return vendor_service.get_performance(actor, vendor_id, conn)

    @server.tool(annotations=read_only)
    def get_vendor_risk(vendor_id: VENDOR_ID) -> dict:
        """Read the recorded historical vendor risk classification."""
        with connection(True) as conn:
            return vendor_service.get_risk(actor, vendor_id, conn)

    @server.tool(annotations=read_only)
    def compare_vendor_performance(vendor_ids: Annotated[list[VENDOR_ID], Field(min_length=2, max_length=10)]) -> dict:
        """Compare recorded aggregate metrics for 2 to 10 vendors without ranking a winner."""
        with connection(True) as conn:
            return vendor_service.compare_performance(actor, vendor_ids, conn)

    return server


if __name__ == "__main__":
    if os.getenv("PROCUREIQ_MCP_IDENTITY") != "demo-reader" or not os.getenv("MCP_DATABASE_URL"):
        raise SystemExit("Vendor MCP requires demo-reader identity and a read-only database connection.")
    create_vendor_server(dict(id="demo-reader", org="demo", role="buyer", demo=True)).run(transport="stdio")
