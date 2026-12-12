process.argv.splice(2, 0, "-m", "backend.mcp_server");
await import("./python.js");
