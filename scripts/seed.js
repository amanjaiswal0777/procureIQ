process.argv.splice(2, 0, "-m", "backend.manage", "seed");
await import("./python.js");
