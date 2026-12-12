process.argv.splice(2, 0, "-m", "backend.worker");
await import("./python.js");
