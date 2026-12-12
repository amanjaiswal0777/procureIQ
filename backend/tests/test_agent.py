import unittest
from unittest.mock import patch

from fastmcp import FastMCP
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from backend.agent import HistoricalVerdict, Verdict, _warranty_filter, chat, recommend_vendor, recommend_historical_vendor


class ToolModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


class AgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_plain_twelve_month_warranty_question_uses_quotation_search(self):
        message = "list the user which is providing 12 month warranty"
        self.assertEqual(_warranty_filter(message),
            ({"warranty_less_than": 13, "warranty_more_than": 11}, "exactly 12 months"))
        with patch("backend.agent.warranty_answer", return_value={"answer": "Quotation result", "citations": [], "mode": "MCP verified quotation search"}) as lookup:
            result = await chat({"role": "buyer"}, message)
        self.assertEqual(result["mode"], "MCP verified quotation search")
        lookup.assert_awaited_once()

    async def test_subjective_tax_question_uses_quotation_comparison(self):
        message = "who is worst vendor in terms of tax"
        with patch("backend.agent.tax_comparison_answer", return_value={"answer": "Vendor A quotes 18%", "citations": [], "mode": "MCP verified tax comparison"}) as lookup:
            result = await chat({"role": "buyer"}, message)
        self.assertIn("Vendor A", result["answer"])
        lookup.assert_awaited_once()

    async def test_historical_suggestion_uses_matching_vendor_and_source(self):
        class FakeHistoricalModel:
            def with_structured_output(self, schema):
                return self
            async def ainvoke(self, messages):
                self.messages = messages
                return HistoricalVerdict(outcome="suggest", vendorId="V-1", evidenceIds=["LINE-1"],
                    reason="The prior chair quotation contains a matching item in LINE-1, making this vendor worth reviewing.")
        past = {"matches": [{"sourceId": "LINE-1", "quoteId": "Q-OLD", "item": "Chair", "category": "Furniture",
            "score": 2, "vendor": "Past Supplier", "vendorStatus": "Active", "vendorRisk": "Low",
            "vendorQuality": "92", "awarded": True, "grnInspections": ["Accepted"], "invoiceStatuses": [],
            "sourceRefs": {"vendor": "V-1"}}]}
        fake_model = FakeHistoricalModel()
        with patch("backend.agent.provider_configured", return_value=True), patch("backend.agent.model", return_value=fake_model), patch.dict("os.environ", {"PROCUREIQ_MODEL": "test-model"}):
            result = await recommend_historical_vendor(past)
        self.assertEqual(result["vendor"], {"id": "V-1", "name": "Past Supplier"})
        self.assertEqual(result["evidenceIds"], ["LINE-1"])
        self.assertIn("LINE-1", str(fake_model.messages))

    async def test_historical_suggestion_rejects_unlinked_evidence(self):
        class FakeHistoricalModel:
            def with_structured_output(self, schema):
                return self
            async def ainvoke(self, messages):
                return HistoricalVerdict(outcome="suggest", vendorId="V-1", evidenceIds=["OTHER"],
                    reason="This would cite a source that does not belong to the suggested historical vendor.")
        past = {"matches": [{"sourceId": "LINE-1", "item": "Chair", "category": "Furniture", "score": 1,
            "vendor": "Past Supplier", "vendorStatus": "Active", "sourceRefs": {"vendor": "V-1"}}]}
        with patch("backend.agent.provider_configured", return_value=True), patch("backend.agent.model", return_value=FakeHistoricalModel()):
            with self.assertRaises(ValueError):
                await recommend_historical_vendor(past)

    async def test_verdict_preserves_a_supported_tie(self):
        class FakeVerdictModel:
            def with_structured_output(self, schema):
                self.schema = schema
                return self
            async def ainvoke(self, messages):
                self.messages = messages
                return Verdict(outcome="tie", quoteIds=["C1", "C2"], reason="Both candidates have the same total and delivery lead time; neither has a supported advantage.")
        rfq = dict(id="RFQ-X", title="Chairs", delivery="2030-01-15", spec="Chair", terms="Net 30", warranty=0)
        bids = [dict(id=id, name=name, total="100.00", lines=[], commercial=dict(currency="INR", delivery=5,
                validity="2030-01-15", exceptions="")) for id, name in (("q1", "Vendor A"), ("q2", "Vendor B"))]
        comparison = dict(results=[dict(id=id, lineCoverage=True, lineReconciled=True, currency="INR", warranty=0,
            total="100.00", delivery=5, deliveryVariance=0, priceAboveLowestPct="0.00", preliminaryChecks=[])
            for id in ("q1", "q2")])
        fake_model = FakeVerdictModel()
        with patch("backend.agent.provider_configured", return_value=True), patch("backend.agent.model", return_value=fake_model), patch.dict("os.environ", {"PROCUREIQ_MODEL": "test-model"}):
            verdict = await recommend_vendor(rfq, bids, comparison, [], [])
        self.assertEqual(verdict["outcome"], "tie")
        self.assertEqual([vendor["name"] for vendor in verdict["vendors"]], ["Vendor A", "Vendor B"])
        self.assertNotIn("Vendor A", str(fake_model.messages))
        self.assertNotIn("RFQ-X", str(fake_model.messages))
        self.assertNotIn("100.00", str(fake_model.messages))

    async def test_langchain_calls_mcp_and_returns_citations(self):
        server = FastMCP("test-evidence")
        citation = dict(id="a" * 32, policy="PROC-POL-002", edition="1.1", title="Approval matrix", page=2, section="Approvals", body="Fixture evidence")

        @server.tool()
        def search_policy(query: str) -> dict:
            """Search policy evidence."""
            return {"chunks": [citation], "mode": "lexical"}

        fake = ToolModel(responses=[
            AIMessage(content="", tool_calls=[dict(name="search_policy", args={"query": "approval matrix"}, id="call-1", type="tool_call")]),
            AIMessage(content="Review the approval matrix, PROC-POL-002 page 2.")])
        with patch("backend.agent.provider_configured", return_value=True), patch("backend.agent.model", return_value=fake), patch("backend.agent.create_server", return_value=server):
            result = await chat(dict(id="buyer", org="demo", role="buyer", demo=True), "What approval is required?")
        self.assertEqual(result["mode"], "LangChain + MCP")
        self.assertEqual(result["citations"], [citation])
        self.assertIn("page 2", result["answer"])

    async def test_local_mode_returns_original_evidence_without_model(self):
        with patch("backend.agent.provider_configured", return_value=False), patch("backend.agent.mcp_search", return_value={"chunks": []}) as search:
            result = await chat(dict(role="buyer"), "missing evidence")
        self.assertEqual(result["citations"], [])
        self.assertIn("No matching", result["answer"])
        search.assert_awaited_once()
