import { callBackend } from "./backend.js";
export async function search(_actor, query, limit = 6, category, asOf) { return callBackend("search", [query, limit, category, asOf]); }
export async function evidence(_actor, ids) { return callBackend("evidence", [ids]); }
export async function activeSources(_actor) { return callBackend("activeSources", []); }
export async function ruleSources(_actor) { return callBackend("ruleSources", []); }
export async function reviewFacts(_actor, id, expected) { return callBackend("reviewFacts", [id, expected]); }
