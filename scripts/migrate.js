process.argv.splice(2, 0, "-m", "backend.manage", "migrate");
await import("./python.js");
