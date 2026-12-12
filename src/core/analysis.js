import { callBackend } from "./backend.js";
export const approvalText = q => q.commercial.currency === "INR" ? (q.requiredApprovals ?? []).join(", ") : "Currency review required";
export async function queue(_actor, id) { return callBackend("queue", [id]); }
export async function runs(_actor, id) { return callBackend("runs", [id]); }
export async function approve(_actor, id, quote, run, note, budget) { return callBackend("approve", [id, quote, run, note, budget]); }
export async function award(_actor, id, quote, run, reason) { return callBackend("award", [id, quote, run, reason]); }
