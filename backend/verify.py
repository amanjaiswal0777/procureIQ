"""Explicit local demo integration check; creates a named verification RFQ."""
import os
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from fastmcp import Client

from . import auth, domain, decisions, policy
from .config import bridge_secret
from .db import rows
from .main import app
from .mcp_server import create_server
from .worker import work_one


async def verify():
    if os.getenv("PROCUREIQ_DEMO") != "1":
        raise ValueError("Verification requires the local demo environment")
    accounts = {}
    for email in ("buyer", "vendor-a", "vendor-b", "approver"):
        user = rows('SELECT id FROM "user" WHERE email=%s', (email + "@procureiq.test",))[0]
        accounts[email] = auth.member(user["id"])
    buyer, vendor, other, approver = [accounts[k] for k in ("buyer", "vendor-a", "vendor-b", "approver")]
    timestamp = datetime.now(timezone.utc)
    rfq_id = domain.create_rfq(buyer, dict(title="Python migration verification", category="Office furniture", spec="Adjustable chair for integration check",
        terms="Net 30", location="Delhi", deadline=(timestamp + timedelta(days=1)).isoformat(),
        delivery=(timestamp + timedelta(days=20)).date().isoformat(), warranty=12,
        lines=[dict(item="Chair", qty="3", unit="each")]), True)
    domain.transition(buyer, rfq_id, "publish")
    commercial = dict(reference="PYTHON-VERIFY", currency="INR", delivery=5, warranty=12, payment="Net 30",
        validity=(timestamp + timedelta(days=30)).date().isoformat(), exceptions="", prices=[dict(unitPrice="100", tax="18")])
    domain.save_draft(vendor, rfq_id, 0, commercial)
    assert domain.draft(other, rfq_id) is None
    quote_id = domain.submit(vendor, rfq_id, 1)
    assert domain.submit(vendor, rfq_id, 1) == quote_id
    assert any(b["id"] == quote_id for b in policy.review_facts(buyer, rfq_id)[1])
    # Move only this synthetic fixture to the cutoff to exercise closing without waiting a day.
    rows("UPDATE rfq_version SET deadline=now()-interval '1 second' WHERE rfq=%s RETURNING rfq", (rfq_id,))
    domain.transition(buyer, rfq_id, "close")
    computed = policy.review_facts(buyer, rfq_id)[2]
    async with Client(create_server(buyer)) as client:
        result = await client.call_tool("compare_quotations", {"rfqId": rfq_id, "snapshotId": computed["snapshot"]})
        assert result.data["results"][0]["total"] == "354.00"
    run_id = decisions.queue(buyer, rfq_id)
    for _ in range(30):
        await work_one()
        run = next(r for r in decisions.runs(buyer, rfq_id) if r["id"] == run_id)
        if run["state"] in ("complete", "failed"):
            break
    assert run["state"] == "complete", run
    assert run["result"]["sources"] == policy.active_sources(buyer)
    assert not any(f["result"] == "not_enough_evidence" for f in run["result"]["findings"])
    try:
        decisions.award(buyer, rfq_id, quote_id, run_id, "Review completed with required evidence.")
    except ValueError:
        pass
    else:
        raise AssertionError("Award must require independent approval")
    decisions.approve(approver, rfq_id, quote_id, run_id, "Verified budget, vendor eligibility and documented outreach exception for synthetic check.",
        dict(amount="1000.00", asOf=datetime.now(timezone.utc).isoformat(), reference="SYNTHETIC-PYTHON-VERIFY", confirmed=True))
    decisions.award(buyer, rfq_id, quote_id, run_id, "Authorized synthetic verification award with complete evidence and separate approval.")
    order_id = decisions.create_order(buyer, rfq_id)
    assert decisions.create_order(buyer, rfq_id) == order_id
    assert decisions.get_order(buyer, rfq_id)["payload"]["total"] == "354.00"
    # Exercise the actual HTTP auth and API boundary with existing seeded password hashes.
    with TestClient(app) as client:
        headers = {"x-procureiq-secret": bridge_secret(), "x-procureiq-portal": "procurement"}
        denied = client.post("/auth/sign-in/email", headers=headers, json=dict(email="vendor-a@procureiq.test", password=os.environ["PROCUREIQ_DEMO_PASSWORD"]))
        assert denied.status_code == 401 and not denied.headers.get("set-cookie")
        response = client.post("/auth/sign-in/email", headers=headers, json=dict(email="buyer@procureiq.test", password=os.environ["PROCUREIQ_DEMO_PROCUREMENT_PASSWORD"]))
        assert response.status_code == 200
        assert client.get("/auth/session", headers=headers).json()["role"] == "buyer"
        board = client.post("/api/board", headers=headers, json={"args": []})
        assert board.status_code == 200
        assert any(r["id"] == rfq_id for r in board.json())
        result = client.post("/api/reviewFacts", headers=headers, json={"args": [rfq_id]}).json()
        assert result["bids"][0]["requiredApprovals"] == ["Department Manager"]
        client.post("/auth/sign-out", headers=headers)
        assert client.get("/auth/session", headers=headers).json() is None
    print(f"Python integration passed: {rfq_id}, buyer access to submitted quotes, company isolation, MCP comparison, worker, independent approval, award, PO, portal sign-in and logout.")
