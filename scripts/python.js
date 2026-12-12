import { existsSync } from "node:fs";
import { spawn } from "node:child_process";
import { resolve } from "node:path";

const local = resolve(process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const child = spawn(process.env.PROCUREIQ_PYTHON || (existsSync(local) ? local : "python"), process.argv.slice(2), { stdio: "inherit", env: process.env });
child.on("error", () => { console.error("Python unavailable. Create .venv and install backend/requirements.txt."); process.exitCode = 1; });
child.on("exit", code => { process.exitCode = code ?? 1; });
