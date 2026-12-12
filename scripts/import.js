process.argv.splice(2, 0, "-m", "backend.import_data");
await import("./python.js");
