import { headers } from "../browser/runtime.jsx";
import { redirect } from "../browser/runtime.jsx";
import { actor, auth } from "../core/auth.js";
import { backendFetch } from "../core/backend.js";
import { createRfq, updateRfq, transition, saveDraft, submit, reviewVendor } from "../core/sourcing.js";
import { createOrder } from "../core/purchase-order.js";
import { queue, approve, award } from "../core/analysis.js";
const str = (x, key) => String(x.get(key) ?? "");
const bounded = (fd, k, max = 2000) => str(fd, k).slice(0, max);
const rfqPath = (id) => "/workspace/rfq/" + encodeURIComponent(id);
const errorText = (e) => {
    if (e instanceof Error && !("code" in e) && e.message.length < 180)
        return e.message;
    return "The workspace could not save your changes.";
};
async function account() {
    const a = await actor(await headers());
    if (!a)
        redirect("/");
    return a;
}
async function mutate(path, fn) {
    let to = path;
    try {
        to = (await fn()) ?? path;
    }
    catch (e) {
        to = path + (path.includes("?") ? "&" : "?") + "error=" + encodeURIComponent(errorText(e));
    }
    redirect(to);
}
export async function registerVendor(fd) {
    await mutate("/signin/vendor?register=1", async () => {
        const p = Object.fromEntries(fd);
        await backendFetch("/auth/register-vendor", { method: "POST", body: JSON.stringify(p) });
        return "/signin/vendor?registered=1";
    });
}
export async function logout() {
    await auth.api.signOut({ headers: await headers() });
    redirect("/");
}
export async function newRfq(_previous, fd) {
    const a = await account();
    let id;
    try {
        const quantities = fd.getAll("lineQuantity");
        const units = fd.getAll("lineUnit");
        const lineRows = fd.getAll("lineItem").map((item, index) => ({
            item: String(item).trim(),
            qty: String(quantities[index] ?? "").trim(),
            unit: String(units[index] ?? "").trim(),
        }));
        id = await createRfq(a, { ...Object.fromEntries(fd), lines: lineRows }, a.demo);
    }
    catch (e) {

        return { error: errorText(e) };
    }
    redirect(rfqPath(id));
}
export async function editRfq(id, fd) {
    const a = await account();
    await mutate(rfqPath(id), async () => {
        const quantities = fd.getAll("lineQuantity"), units = fd.getAll("lineUnit");
        const lines = fd.getAll("lineItem").map((item, index) => ({ item: String(item).trim(), qty: String(quantities[index] ?? "").trim(), unit: String(units[index] ?? "").trim() }));
        const deadline = str(fd, "deadline");
        await updateRfq(a, id, { ...Object.fromEntries(fd), deadline: deadline + ":00+05:30", lines });
    });
}
export async function changeRfq(id, fd) {
    const a = await account();
    await mutate(rfqPath(id), async () => {
        const action = str(fd, "action");
        const time = str(fd, "deadline");
        await transition(a, id, action, bounded(fd, "reason"), time ? time + ":00+05:30" : undefined);
        return action === "delete" ? "/workspace" : undefined;
    });
}
export async function quoteDraft(id, fd) {
    const a = await account();
    await mutate(rfqPath(id) + "?tab=quote", async () => {
        const revision = Number(fd.get("revision"));
        const uploaded = fd.get("pdf");
        if (uploaded instanceof File && uploaded.size) {
            if (uploaded.type !== "application/pdf" || uploaded.size > 5242880)
                throw new Error("Choose a PDF up to 5 MB.");
            const body = new Uint8Array(await uploaded.arrayBuffer());
            if (new TextDecoder().decode(body.subarray(0, 5)) !== "%PDF-")
                throw new Error("Invalid PDF signature.");
            await saveDraft(a, id, revision, null, { name: uploaded.name.replace(/[\r\n]/g, "").slice(0, 150), body });
        }
        else {
            const prices = fd.getAll("unitPrice").map((unitPrice, i) => ({ unitPrice, tax: fd.getAll("tax")[i] }));
            await saveDraft(a, id, revision, { ...Object.fromEntries(fd), prices });
            return rfqPath(id) + "?tab=review";
        }
    });
}
export async function quoteSubmit(id, fd) {
    const a = await account();
    await mutate(rfqPath(id) + "?tab=review", async () => {
        await submit(a, id, Number(fd.get("revision")));
        return "/workspace/quotations";
    });
}
export async function onboard(id, fd) {
    const a = await account();
    await mutate("/workspace/vendors", async () => { await reviewVendor(a, id, bounded(fd, "reason")); });
}
export async function runAnalysis(id) {
    const a = await account();
    await mutate(rfqPath(id) + "?tab=analysis", async () => { await queue(a, id); });
}
export async function recordDecision(id, fd) {
    const a = await account();
    await mutate(rfqPath(id) + "?tab=decision", async () => {
        const input = [a, id, str(fd, "quote"), str(fd, "run"), bounded(fd, "reason")];
        if (str(fd, "intent") === "approval") {
            const date = str(fd, "budgetTime");
            await approve(...input, { amount: str(fd, "budgetAmount"), asOf: date ? date + ":00+05:30" : "", reference: str(fd, "budgetRef"), confirmed: fd.get("reviewConfirmed") === "on" });
        }
        else
            await award(...input);
    });
}
export async function draftOrder(id) {
    const a = await account();
    await mutate(rfqPath(id) + "?tab=decision", async () => { await createOrder(a, id); });
}
