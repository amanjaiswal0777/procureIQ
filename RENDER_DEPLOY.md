# Redeploy ProcureIQ on Render without Docker

Use Render's **Python 3 native runtime** for the web service. Render includes Node and npm in its native environments, so the build command can compile the React frontend as well as install the Python backend. The `.python-version` and `.node-version` files select Python 3.12 and Node 22.

## Existing web service settings

Keep the existing Render Postgres database and back it up before changing service settings. Reusing its internal connection URL preserves the current RFQs, quotations, policy evidence, historical records, and account data.

| Render setting | Value |
| --- | --- |
| Runtime | `Python 3` |
| Root Directory | Repository root (leave blank if this repository is the service source) |
| Build Command | `sh scripts/render-build.sh` |
| Start Command | `sh scripts/render-start.sh` |
| Health Check Path | `/health` |

The build script installs `backend/requirements.lock.txt`, runs `npm ci`, and builds `dist`. The start script applies pending SQL migrations, seeds demo accounts when the demo passwords are configured, and starts FastAPI on `0.0.0.0:$PORT`. Seeding preserves existing account passwords. Do not use the local `npm start` command on Render because it binds to `127.0.0.1:8000`.

## Web environment variables

Set these in the Render web service Environment page; do not upload `.env`:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Existing Render Postgres **internal** connection URL. Use a database in the same region as the web service. |
| `MCP_DATABASE_URL` | Internal URL for a read-only database role. For a quick demo redeploy, the same internal URL as `DATABASE_URL` works because MCP connections force read-only transactions. A dedicated reader role is preferable. |
| `BETTER_AUTH_SECRET` | Keep the existing secret, at least 32 characters. |
| `PROCUREIQ_SECURE_COOKIES` | `1` for HTTPS. |
| `PROCUREIQ_DEMO` | `1` for the current synthetic demo data and MCP assistant. |
| `PROCUREIQ_DEMO_PROCUREMENT_PASSWORD` | A private password of at least 12 characters for `buyer@procureiq.test` and `approver@procureiq.test` on a new database. |
| `PROCUREIQ_DEMO_PASSWORD` | A different private password of at least 12 characters for the seeded vendor accounts. |
| `PROCUREIQ_MODEL_MODE` | `openai` if AI features should work. |
| `PROCUREIQ_MODEL` | The model name used by the existing deployment. |
| `OPENAI_API_KEY` | The existing API key if AI features should work. |

Render supplies `RENDER_EXTERNAL_URL` for the default `onrender.com` address, and the app accepts that exact origin automatically. If you also use a custom domain, set `PROCUREIQ_FRONTEND_ORIGINS` to its exact HTTPS origin. The browser uses the same service for the frontend and API.

## Analysis worker

Use a separate Render **Background Worker** from the same Git repository with the **Python 3 native runtime**:

| Render setting | Value |
| --- | --- |
| Root Directory | Repository root |
| Build Command | `python -m pip install -r backend/requirements.lock.txt` |
| Start Command | `python -m backend.worker` |

Set the same `DATABASE_URL`, `MCP_DATABASE_URL`, `PROCUREIQ_DEMO`, `PROCUREIQ_MODEL_MODE`, `PROCUREIQ_MODEL`, and `OPENAI_API_KEY` values on the worker. Without a running worker, analysis stays queued. Render background workers require a paid service plan. The worker does not need a public URL or `PORT`.

`PROCUREIQ_MCP_IDENTITY=demo-reader` is needed only for standalone stdio MCP use. `PROCUREIQ_SOURCE_DIR` is needed only if importing source documents again.

## Repository and data

- Push this repository to the Git branch connected to Render before deploying.
- `dist` is intentionally ignored by Git and is built by Render. `.env`, local logs, and output files are ignored and should not be uploaded.
- Keep the existing Postgres database URL if its data must remain. A new empty Render Postgres database gets migrations and demo accounts at startup when the password variables above are configured. Policy ingestion and historical data import still require the original source documents, which are not included in this repository.
- Render Postgres supplies the database; no container tooling is needed for deployment.

To import the private policy and synthetic historical source pack from a PC, keep `PROCUREIQ_SOURCE_DIR` pointed at the unpacked local folder. Save Render Postgres's **External Database URL** in the local, Git-ignored `.env` as `RENDER_DATABASE_URL`, then run `python scripts/import_to_render.py` from the repository root. This import updates historical and policy tables only; it does not copy local user accounts, RFQs, or submitted quotations. The Render web service itself does not need `PROCUREIQ_SOURCE_DIR`.

After deployment, check `/health` for `database: ok` and `index: lexical ready`, then verify sign-in, the assistant, and a new RFQ analysis. A new run should leave `Queued` and show both the current quotation verdict and historical vendor suggestion.
