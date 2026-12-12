process.argv.splice(2, 0, "-m", "backend.manage", "eval");
await import("./python.js");
