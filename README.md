# ProcureIQ

React frontend built with Parcel 2, with a Python FastAPI backend for authentication, procurement workflows, PostgreSQL, LangChain agents, and MCP tools.

## Development

Requires Node 22.12+, Python 3.12+, and a PostgreSQL connection. Run from the repository root:

```powershell
npm.cmd ci
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.lock.txt
node scripts/setup-env.js "C:/path/to/unpacked/procurement/document"
# Set DATABASE_URL to a running PostgreSQL database
npm.cmd run db:migrate
npm.cmd run data -- import
npm.cmd run seed -- --mcp
```

In separate terminals:

```powershell
npm.cmd run backend:dev
npm.cmd run dev
npm.cmd run worker
```

Open http://127.0.0.1:3000. Parcel proxies `/api`, `/auth`, `/agent`, and `/health` to Python on port 8000 using `.proxyrc.json`. React handles navigation and fetches data in the browser. Python owns sessions and all database operations. No backend credentials are bundled into the frontend.

## Production

```powershell
npm.cmd run build
npm.cmd start
```

FastAPI serves the generated `dist` assets and React route fallback at http://127.0.0.1:8000. Run the worker separately. Set `PROCUREIQ_FRONTEND_ORIGINS` to a comma-separated list of exact allowed browser origins when deploying, and set `PROCUREIQ_SECURE_COOKIES=1` for HTTPS.

For a Render redeploy without Docker, use the native Python runtime and follow [RENDER_DEPLOY.md](RENDER_DEPLOY.md). The native build command installs Python dependencies and builds the frontend with npm. Analysis requires a separate background worker.

Existing `.env`, database records, password hashes, and SQL migration history are preserved. On Linux/macOS use `.venv/bin/python` for direct Python commands; the npm launcher detects either platform automatically.

## Demo and AI configuration

`buyer@procureiq.test` and `approver@procureiq.test` use `PROCUREIQ_DEMO_PROCUREMENT_PASSWORD`. Vendors `vendor-a@procureiq.test` and `vendor-b@procureiq.test` use `PROCUREIQ_DEMO_PASSWORD`. Vendor registration requires onboarding review before submitting quotations. Buyers publish RFQs, can review quotations and queue preliminary analysis while an RFQ is open, then close it after the deadline and record awards after independent approval.

The assistant follows React → FastAPI → LangChain → Python FastMCP. Configure `PROCUREIQ_MODEL_MODE=openai`, `PROCUREIQ_MODEL`, and `OPENAI_API_KEY` for generated answers. Local mode returns original evidence through MCP. `MCP_DATABASE_URL` is the read-only connection configured by `seed -- --mcp`; `PROCUREIQ_MCP_IDENTITY=demo-reader` enables standalone stdio use. MCP is restricted to synthetic demo data. Buyers can compare submitted quotations and run preliminary analysis while an RFQ is open; analysis includes relevant synthetic historical records and should be rerun after new submissions. Awards still require a closed RFQ. See `mcp.example.json` for external client configuration.

The assistant connects to four read-only MCP servers. Procurement MCP covers live RFQs and policy evidence and now validates and groups historical quotations by matching item baskets before illustrative 35/25/25/15 comparisons. Vendor MCP exposes seven tools for the imported 20-vendor master: profile lookup, search, status, preliminary eligibility, performance, risk, and comparison. Finance MCP validates historical invoices, checks duplicates, compares PO, accepted GRNs and invoice, and reports invoice status. Research MCP provides filters, summaries, and ID-based joins across historical vendor, RFQ, quotation master, line item, PO, GRN and invoice exports, PDF checks, and current submitted quotations. The eighth CSV, the quotation manifest, is used only for import validation; its test labels are not business evidence. Historical data is synthetic. No budget or payment ledger was supplied, so the assistant cannot verify balances or payment clearance. Live buyer comparisons flag incomplete lines, arithmetic, validity, warranty, exceptions, and indicative delivery; they do not decide awards. Run `npm.cmd run mcp:smoke`, `npm.cmd run vendor:mcp:smoke`, `npm.cmd run research:mcp:smoke`, and `npm.cmd run finance:mcp:smoke` to check these tools. A dedicated `procureiq_reader` database role is preferred for standalone MCP; creating it with `seed -- --mcp` requires PostgreSQL `CREATEROLE` privileges. The Python database connector forces MCP sessions to read-only transactions.

## Checks

```powershell
npm.cmd test
npm.cmd run build
npm.cmd run verify
npm.cmd run mcp:smoke
npm.cmd run rag:eval
node scripts/browser-smoke.js
```

The browser check requires a running production server and installed Microsoft Edge. Set `PROCUREIQ_TEST_URL` to test another origin. It creates a named synthetic RFQ. Backend verification also creates a named fixture. Unit tests use a fake model; live model quality and provider availability require separate verification.

`src/browser` contains the React entry and browser navigation/loading helpers; `src/app` contains the existing screens; `src/core` contains browser HTTP adapters; `backend` contains all Python backend and AI code. SQL migrations remain in `drizzle`. `.env` and `private` inputs are ignored.
