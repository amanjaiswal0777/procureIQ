import { callBackend } from "./backend.js";
export async function getOrder(_actor, id) { return callBackend("getOrder", [id]); }
export async function createOrder(_actor, id) { return callBackend("createOrder", [id]); }
