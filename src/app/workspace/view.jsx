import { actor } from "../../core/auth.js";
import { headers } from "../../browser/runtime.jsx";
import { redirect } from "../../browser/runtime.jsx";
export async function viewer() {
    const a = await actor(await headers());
    if (!a)
        redirect("/");
    return a;
}
export const time = (d) => new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(d) + " IST";
export const money = (s, c) => new Intl.NumberFormat("en-IN", { style: "currency", currency: c, maximumFractionDigits: 2, minimumFractionDigits: 2 }).format(s);
export function Badge({ children }) { return <span className={"badge " + children.toLowerCase().replaceAll(" ", "-")}>{children}</span>; }
export function ErrorNotice({ error }) { return error ? <p role="alert" className="notice error">{error}</p> : null; }
export function Title({ title, copy, action }) {
    return <div className="title"><div><h1>{title}</h1>{copy && <p>{copy}</p>}</div>{action}</div>;
}
