# Parcel migration checks

The frontend now builds with Parcel and runs as browser-side React. Next.js, its configuration, server components, and API routes were removed. Python serves the production assets, authenticates browser sessions, checks mutation origins, and supplies attachment downloads.

The Parcel production build, ESLint syntax checks, and Python regression tests are available before each deployment. The production build uses `--no-scope-hoist` for compatibility with the installed frontend dependencies.

Run `npm test` for the Python regression tests and `npm run build` for the Parcel production build. Run `node scripts/browser-smoke.js` with Python serving `dist` to check real browser rendering, sign-in, navigation, RFQ tabs, MCP evidence lookup, and RFQ creation. The browser script uses headless Microsoft Edge and creates a synthetic verification RFQ.

`npm run verify` checks Python procurement workflows; `npm run mcp:smoke` checks standalone MCP; `npm run rag:eval` checks policy retrieval. These use the local demo database. No live provider call is required for unit tests.
