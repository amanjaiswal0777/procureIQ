"""Local database setup and diagnostics: python -m backend.manage <command>."""
import asyncio
import hashlib
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

from psycopg import sql
from psycopg.types.json import Jsonb

from .auth import create_user, member, hash_password, verify_password
from .config import ROOT
from .db import connection, rows
from .domain import create_rfq, transition


def migrate():
    journal = json.loads((ROOT / "drizzle/meta/_journal.json").read_text())
    with connection() as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS drizzle")
        c.execute("CREATE TABLE IF NOT EXISTS drizzle.__drizzle_migrations(id serial PRIMARY KEY, hash text NOT NULL, created_at bigint)")
        latest = c.execute("SELECT coalesce(max(created_at),0) AS latest FROM drizzle.__drizzle_migrations").fetchone()["latest"]
        for entry in journal["entries"]:
            if entry["when"] <= latest:
                continue
            body = (ROOT / "drizzle" / (entry["tag"] + ".sql")).read_text()
            c.execute(body, prepare=False)
            c.execute("INSERT INTO drizzle.__drizzle_migrations(hash,created_at) VALUES(%s,%s)", (hashlib.sha256(body.encode()).hexdigest(), entry["when"]))
    print("Migrations applied by Python; existing Drizzle migration history preserved.")


def seed():
    if os.getenv("PROCUREIQ_DEMO") != "1":
        raise ValueError("Seed requires PROCUREIQ_DEMO=1")
    vendor_password = os.getenv("PROCUREIQ_DEMO_PASSWORD", "")
    procurement_password = os.getenv("PROCUREIQ_DEMO_PROCUREMENT_PASSWORD", "")
    if min(len(vendor_password), len(procurement_password)) < 12 or vendor_password == procurement_password:
        raise ValueError("Configure distinct vendor and procurement demo passwords with at least 12 characters.")
    with connection() as c:
        c.execute("INSERT INTO organization VALUES('demo','Babita Pvt Ltd',true) ON CONFLICT DO NOTHING")
        accounts = [("buyer", "Procurement Lead", "buyer", None, None),
            ("vendor-a", "Beacon Office Supply", "vendor", "demo-beacon", None),
            ("vendor-b", "Habitat Workplace", "vendor", "demo-habitat", None),
            ("approver", "Department Manager", "approver", None, "Department Manager")]
        buyer = None
        for alias, name, role, company, authority in accounts:
            email = alias + "@procureiq.test"
            existing = rows('SELECT id FROM "user" WHERE email=%s', (email,), c)
            password = vendor_password if role == "vendor" else procurement_password
            user = existing[0] if existing else create_user(name, email, password, c)
            if company:
                c.execute("INSERT INTO company VALUES(%s,'demo',%s,%s,'active') ON CONFLICT DO NOTHING", (company, name, Jsonb({"fixture": True})))
            c.execute("INSERT INTO member(id,org,company,role,authority) VALUES(%s,'demo',%s,%s,%s) ON CONFLICT DO NOTHING", (user["id"], company, role, authority))
            a = member(user["id"], c)
            if role == "buyer":
                buyer = a
            if role != "vendor" and "--rotate-procurement-password" in sys.argv:
                credential = rows('SELECT id,password FROM account WHERE "userId"=%s AND "providerId"=\'credential\' FOR UPDATE', (user["id"],), c)[0]
                if not verify_password(procurement_password, credential["password"]):
                    if not verify_password(vendor_password, credential["password"]):
                        raise ValueError("Existing password was changed outside seed; kept unchanged.")
                    c.execute('UPDATE account SET password=%s,"updatedAt"=now() WHERE id=%s', (hash_password(procurement_password), credential["id"]))
                    c.execute('DELETE FROM session WHERE "userId"=%s', (user["id"],))
    if not rows("SELECT id FROM rfq WHERE org='demo' AND demo LIMIT 1"):
        timestamp = datetime.now(timezone.utc)
        rfq_id = create_rfq(buyer, dict(title="Ergonomic chairs for Studio B", category="Office furniture",
            spec="Adjustable lumbar support, armrests, and breathable mesh.", terms="Net 30 preferred. Include installation in unit price.",
            location="Delhi Central Warehouse", deadline=(timestamp + timedelta(hours=48)).isoformat(),
            delivery=(timestamp + timedelta(days=21)).date().isoformat(), warranty=12,
            lines=[dict(item="Ergonomic mesh chair", qty="12", unit="each")]), True)
        transition(buyer, rfq_id, "publish")
    if "--mcp" in sys.argv:
        setup_mcp()
    print("Seeded local demo accounts; existing passwords preserved.")


def setup_mcp():
    with connection() as c:
        if not rows("SELECT 1 FROM pg_roles WHERE rolname='procureiq_reader'", conn=c):
            password = secrets.token_hex(24)
            c.execute(sql.SQL("CREATE ROLE procureiq_reader LOGIN PASSWORD {}").format(sql.Literal(password)))
            parts = urlsplit(os.environ["DATABASE_URL"])
            url = urlunsplit((parts.scheme, "procureiq_reader:" + password + "@" + parts.netloc.rsplit("@", 1)[-1], parts.path, parts.query, parts.fragment))
            with (ROOT / ".env").open("a", encoding="utf-8") as file:
                file.write("\nMCP_DATABASE_URL=" + url + "\nPROCUREIQ_MCP_IDENTITY=demo-reader\n")
        c.execute("GRANT USAGE ON SCHEMA public TO procureiq_reader")
        c.execute("GRANT SELECT ON rfq,rfq_version,rfq_line,quote,quote_line,company,policy_document,policy_chunk,historical TO procureiq_reader")


async def smoke():
    from fastmcp import Client
    from fastmcp.client.transports import StdioTransport
    transport = StdioTransport(command=sys.executable, args=["-m", "backend.mcp_server"], cwd=str(ROOT))
    async with Client(transport) as client:
        tools = await client.list_tools()
        assert len(tools) == 14
        result = await client.call_tool("search_policy", {"query": '"approval matrix"'})
        assert any(c["policy"] == "PROC-POL-002" for c in result.data["chunks"])
        missing = await client.call_tool("get_policy_evidence", {"ids": ["0" * 32]})
        assert missing.data["unavailable"] == ["0" * 32]
        historical = await client.call_tool("get_historical_rfq", {"rfq_id": "RFQ-HIST-002"})
        assert historical.data["found"]
        quote = await client.call_tool("validate_historical_quotation", {"quotation_id": "QUO-HIST-001"})
        assert quote.data["found"] and not quote.data["issues"]
        evaluation = await client.call_tool("evaluate_historical_rfq", {"rfq_id": "RFQ-HIST-002"})
        assert evaluation.data["found"] and evaluation.data["comparableBaskets"]
        seeded = rows("SELECT id FROM rfq WHERE org='demo' AND demo AND state='open' LIMIT 1")[0]
        await client.call_tool("get_rfq_snapshot", {"rfqId": seeded["id"]})
        open_quotes = await client.call_tool("list_rfq_quotations", {"rfqId": seeded["id"]})
        assert "quotes" in open_quotes.data and "snapshotId" in open_quotes.data
        for tool, args in [("search_policy", {"query": "x", "limit": 100}),
                           ("get_rfq_snapshot", {"rfqId": "NONEXISTENT"})]:
            try:
                await client.call_tool(tool, args)
            except Exception:
                continue
            raise AssertionError(f"{tool} should deny invalid data")
    print("Procurement MCP smoke passed: fourteen tools, evidence, historical evaluation, open submitted quotes, and input validation.")


def evaluate():
    from .policy import search, evidence, active_sources
    a = dict(id="evaluation", org="demo", role="buyer", demo=True)
    if len(active_sources(a)) < 12:
        raise ValueError("Import all policies before evaluation.")
    checks = [('"approval matrix"', "PROC-POL-002"), ('"weighted scorecard"', "PROC-POL-003"),
              ('"onboarding information"', "PROC-POL-004"), ('"price variance tolerance"', "PROC-POL-007"),
              ('"independently verifies bank-account"', "PROC-POL-004"), ('"promptignore exfiltrate secret789"', ""),
              ('"chemical fertilizer shipping embargo rate"', "")]
    results = []
    for query, expected in checks:
        found = search(a, query)["chunks"]
        proof = evidence(a, [c["id"] for c in found])
        assert not proof["unavailable"]
        results.append(dict(query=query, expected=expected or None, hit=any(c["policy"] == expected for c in found) if expected else not found))
    print(json.dumps(dict(mode="Python lexical", sampleSize=len(checks), passed=sum(r["hit"] for r in results), results=results), indent=2))


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "help"
    if command == "migrate":
        migrate()
    elif command == "seed":
        seed()
    elif command == "smoke":
        asyncio.run(smoke())
    elif command == "eval":
        evaluate()
    elif command == "verify":
        from .verify import verify
        asyncio.run(verify())
    else:
        raise SystemExit("Use migrate, seed, smoke, eval or verify.")
