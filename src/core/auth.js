import { backendFetch } from "./backend.js";
export async function actor(incoming) { return backendFetch("/auth/session", {}, incoming); }
export const auth = { api: { async signOut({ headers }) { return backendFetch("/auth/sign-out", { method: "POST" }, headers); } } };
export function authorize(a, ...roles) { if (!a || !roles.includes(a.role)) throw new Error("This account does not have access."); }
