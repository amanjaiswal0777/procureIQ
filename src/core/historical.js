import { callBackend } from "./backend.js";
export async function historical(_actor, datasets) { return callBackend("historical", [datasets]); }
export async function history(_actor, id, lookback = 365) { return callBackend("history", [id, lookback]); }
export async function matching(_actor) { return callBackend("matching", []); }
