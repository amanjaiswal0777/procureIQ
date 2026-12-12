"""Read-only MCP tools for current quotations and the linked historical exports."""
import os
from decimal import Decimal
from typing import Annotated, Literal

from fastmcp import FastMCP
from pydantic import BaseModel, Field

from . import research_service as research
from .db import connection

Dataset = Literal["vendors", "rfqs", "quotes", "lines", "pdf", "orders", "receipts", "invoices"]
Operator = Literal["eq", "ne", "contains", "in", "gt", "gte", "lt", "lte"]
SourceId = Annotated[str, Field(pattern=r"^[\w-]{1,100}$")]


class RecordFilter(BaseModel):
    field: Annotated[str, Field(min_length=1, max_length=80)]
    operator: Operator
    value: Annotated[str, Field(max_length=200)]


def create_research_server(actor):
    research._allowed(actor)
    server = FastMCP("procureiq-research-demo")
    read_only = dict(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    @server.tool(annotations=read_only)
    def describe_sources() -> dict:
        """Discover the eight agent-facing CSV/PDF datasets, field names, row counts and join keys before broad questions. The manifest remains import-only."""
        with connection(True) as conn:
            return research.describe_sources(actor, conn)

    @server.tool(annotations=read_only)
    def search_historical_quotations(
        warranty_more_than: Annotated[int, Field(ge=0, le=600)] | None = None,
        warranty_less_than: Annotated[int, Field(ge=0, le=601)] | None = None,
        vendor_id: SourceId | None = None, rfq_id: SourceId | None = None,
        category: Annotated[str, Field(max_length=100)] | None = None,
        status: Annotated[str, Field(max_length=80)] | None = None,
        min_total_inr: Annotated[Decimal, Field(ge=0)] | None = None,
        max_total_inr: Annotated[Decimal, Field(ge=0)] | None = None,
        cursor: SourceId | None = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 50,
    ) -> dict:
        """Search historical quotations. Warranty bounds are strict: more_than=12 excludes 12; less_than=11 excludes 11. For exhaustive vendor lists use all vendorMatches entries."""
        with connection(True) as conn:
            return research.search_quotations(actor, warranty_more_than, warranty_less_than, vendor_id, rfq_id, category, status,
                                              min_total_inr, max_total_inr, cursor, limit, conn)

    @server.tool(annotations=read_only)
    def find_vendors_by_purchased_item(item: Annotated[str, Field(min_length=1, max_length=100)]) -> dict:
        """Find historical vendors by invoice item_description, joining vendor_id to the vendor master. Furniture also matches common furniture item names."""
        with connection(True) as conn:
            return research.vendors_by_purchased_item(actor, item, conn)

    @server.tool(annotations=read_only)
    def query_historical_records(
        dataset: Dataset, filters: Annotated[list[RecordFilter], Field(max_length=8)] | None = None,
        fields: Annotated[list[Annotated[str, Field(max_length=80)]], Field(max_length=15)] | None = None,
        cursor: SourceId | None = None, limit: Annotated[int, Field(ge=1, le=50)] = 20,
    ) -> dict:
        """Filter any imported dataset by exact field names. Operators: eq, ne, contains, in, gt, gte, lt, lte. Use describe_sources for fields; results are paged."""
        with connection(True) as conn:
            return research.query_records(actor, dataset, filters or [], fields, cursor, limit, conn)

    @server.tool(annotations=read_only)
    def summarize_historical_records(
        dataset: Dataset, operation: Literal["count", "sum", "avg", "min", "max"],
        field: Annotated[str, Field(max_length=80)] | None = None,
        group_by: Annotated[str, Field(max_length=80)] | None = None,
        filters: Annotated[list[RecordFilter], Field(max_length=8)] | None = None,
    ) -> dict:
        """Count or aggregate imported records by vendor, RFQ, status or another field; includes source IDs for audit."""
        with connection(True) as conn:
            return research.summarize_records(actor, dataset, filters or [], group_by, operation, field, conn)

    @server.tool(annotations=read_only)
    def get_historical_context(dataset: Dataset, source_id: SourceId) -> dict:
        """Get a source record and related vendor, RFQ, quotation, line, PO, receipt, invoice and PDF evidence by IDs."""
        with connection(True) as conn:
            return research.record_context(actor, dataset, source_id, conn)

    @server.tool(annotations=read_only)
    def search_submitted_quotations(
        warranty_more_than: Annotated[int, Field(ge=0, le=600)] | None = None,
        warranty_less_than: Annotated[int, Field(ge=0, le=601)] | None = None,
        rfq_id: SourceId | None = None,
        vendor_name: Annotated[str, Field(max_length=100)] | None = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 20,
    ) -> dict:
        """Search current submitted quotations, including open RFQs for buyers. Warranty bounds are strict; this is separate from historical CSV quotations."""
        with connection(True) as conn:
            return research.search_submitted_quotes(actor, warranty_more_than, warranty_less_than, rfq_id, vendor_name, limit, conn)

    @server.tool(annotations=read_only)
    def compare_submitted_tax(rfq_id: SourceId | None = None) -> dict:
        """Find submitted vendors quoting a higher tax rate than peers on the same RFQ line and currency. This does not establish the legally applicable rate."""
        with connection(True) as conn:
            return research.compare_submitted_tax(actor, rfq_id, conn)

    @server.tool(annotations=read_only)
    def highest_historical_tax() -> dict:
        """Find the largest recorded tax amount and effective tax rate in historical quotation masters, with vendor and quotation IDs."""
        with connection(True) as conn:
            return research.highest_historical_tax(actor, conn)

    return server


if __name__ == "__main__":
    if os.getenv("PROCUREIQ_MCP_IDENTITY") != "demo-reader" or not os.getenv("MCP_DATABASE_URL"):
        raise SystemExit("Research MCP requires demo-reader identity and a read-only database connection.")
    create_research_server(dict(id="demo-reader", org="demo", role="buyer", demo=True)).run(transport="stdio")
