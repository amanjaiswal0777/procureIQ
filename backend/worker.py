import asyncio
import logging
import sys
import time

import psycopg

from psycopg.types.json import Jsonb

from .agent import mcp_search, recommend_vendor, recommend_historical_vendor
from .auth import member, authorize
from .config import provider_configured
from .db import rows
from . import policy, historical, domain


async def work_one():
    rows("UPDATE analysis SET state='failed',result='{\"error\":\"Worker timed out after two attempts\"}' WHERE state='running' AND attempts>=2 AND started<now()-interval '2 minutes' RETURNING id")
    jobs = rows("""UPDATE analysis SET state='running',started=clock_timestamp(),attempts=attempts+1 WHERE id=(
        SELECT id FROM analysis WHERE state='queued' OR (state='running' AND attempts<2 AND started<now()-interval '2 minutes')
        ORDER BY created FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *""")
    if not jobs:
        return False
    job = jobs[0]
    start = time.monotonic()
    try:
        a = member(job["actor"])
        authorize(a, "buyer")
        r, bids, computed = policy.review_facts(a, job["rfq"], job["snapshot"])
        required = domain.lines(a, r["id"])
        past = historical.analysis_context(a, r, required)
        sources = policy.active_sources(a)
        query = '"approval matrix" OR "mandatory gates" OR "comparable quotations"'
        mode = "Python in-process lexical"
        if job["mode"] == "mcp":
            if not a["demo"] or not r["demo"]:
                raise PermissionError("MCP is restricted to the demo environment")
            try:
                selected = await mcp_search(a, query)
                mode = "Python MCP lexical"
            except Exception:
                selected = policy.search(a, query)
                mode = "Python lexical fallback (MCP unavailable)"
        else:
            selected = policy.search(a, query)
        expected = selected["chunks"] + policy.rule_sources(a)
        ids = list(dict.fromkeys(c["id"] for c in expected))[:20]
        resolved = policy.evidence(a, ids)
        citations = [c for c in resolved["chunks"] if any(s["id"] == c["policy"] and s["edition"] == c["edition"] for s in sources)
                     and any(all(e[k] == c[k] for k in ("id", "page", "edition", "policy")) for e in expected)]
        findings = policy.rules(r, bids, citations, required)
        commentary, verdict, verdict_error, provider_mode = None, None, None, "deterministic Python"
        if a["demo"] and r["demo"] and provider_configured():
            try:
                verdict = await recommend_vendor(r, bids, computed, findings, citations)
                if verdict:
                    provider_mode = "LangChain OpenAI anonymous verdict"
            except Exception as exc:
                verdict_error = "connection" if type(exc).__name__ in ("OpenAIConnectionError", "APIConnectionError", "APITimeoutError") else "model_error"
                logging.warning("Analysis %s LLM verdict unavailable (%s)", job["id"], type(exc).__name__)
        historical_verdict, historical_verdict_error = None, None
        if a["demo"] and r["demo"] and provider_configured():
            try:
                historical_verdict = await recommend_historical_vendor(past)
            except Exception as exc:
                historical_verdict_error = "connection" if type(exc).__name__ in ("OpenAIConnectionError", "APIConnectionError", "APITimeoutError") else "model_error"
                logging.warning("Analysis %s historical LLM suggestion unavailable (%s)", job["id"], type(exc).__name__)
        if sources != policy.active_sources(a):
            raise ValueError("Policy edition changed. Rerun analysis.")
        report = dict(version=1, ruleVersion="procurement-1.5", summary=computed["ranking"], sources=sources,
            citations=citations, findings=findings,
            quoteSummaries=[{"id": b["id"], "name": b["name"], "commercial": {"reference": b["commercial"]["reference"]}} for b in bids],
            comparison=computed, historical=past, retrievalMode=mode,
            elapsedMs=round((time.monotonic() - start) * 1000), providerMode=provider_mode, commentary=commentary,
            verdict=verdict, verdictError=verdict_error,
            historicalVerdict=historical_verdict, historicalVerdictError=historical_verdict_error)
        rows("UPDATE analysis SET state='complete',result=%s WHERE id=%s AND state='running' AND attempts=%s RETURNING id", (Jsonb(report), job["id"], job["attempts"]))
    except Exception as exc:
        logging.error("Analysis %s failed (%s)", job["id"], type(exc).__name__)
        rows("UPDATE analysis SET state='failed',result=%s WHERE id=%s AND state='running' AND attempts=%s RETURNING id", (Jsonb({"error": "Analysis could not be completed. Queue another run after checking data and service health."}), job["id"], job["attempts"]))
    return True


async def main():
    while True:
        try:
            worked = await work_one()
        except psycopg.OperationalError:
            logging.warning("Analysis worker cannot reach the database; retrying shortly.")
            worked = False
        if "--once" in sys.argv:
            break
        if not worked:
            await asyncio.sleep(1.5)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
