process.argv.splice(2, 0, "-m", "backend.manage", "verify");
await import("./python.js");
