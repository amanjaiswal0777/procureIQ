process.argv.splice(2, 0, "-m", "backend.manage", "smoke");
await import("./python.js");
