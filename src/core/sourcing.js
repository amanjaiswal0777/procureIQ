import { callBackend } from "./backend.js";
export const currencies = ["INR", "USD", "EUR", "GBP", "JPY", "CAD", "AUD", "SGD", "AED"];
export async function quotes(a, r) { return (await callBackend("reviewFacts", [r.id])).bids; }
export async function board(_actor, q = "") { return callBackend("board", [q]); }
export async function rfq(_actor, id) { return callBackend("rfq", [id]); }
export async function lines(r) { return callBackend("lines", [r.id, r.version]); }
export async function createRfq(_actor, input, demo = false) { return callBackend("createRfq", [input, demo]); }
export async function updateRfq(_actor, id, input) { return callBackend("updateRfq", [id, input]); }
export async function transition(_actor, id, action, reason, deadline) { return callBackend("transition", [id, action, reason, deadline]); }
export async function vendorState(_actor) { return callBackend("vendorState", []); }
export async function reviewVendor(_actor, id, reason) { return callBackend("reviewVendor", [id, reason]); }
export async function draft(_actor, id) { return callBackend("draft", [id]); }
export async function saveDraft(_actor, id, revision, fields, file) {
    let encoded = "";
    if (file) { for (let at = 0; at < file.body.length; at += 8192) encoded += String.fromCharCode(...file.body.subarray(at, at + 8192)); }
    return callBackend("saveDraft", [id, revision, fields, file ? { name: file.name, body: btoa(encoded) } : null]);
}
export async function submit(_actor, id, revision) { return callBackend("submit", [id, revision]); }
export async function ownQuotes(_actor) { return callBackend("ownQuotes", []); }
export async function attachment(_actor, id) { return callBackend("attachment", [id]); }
export async function calculate(_a, id, price) { return callBackend("quoteTotals", [id, price]); }
