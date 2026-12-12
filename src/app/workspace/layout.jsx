import { asyncView, headers, redirect } from "../../browser/runtime.jsx";
import Link from "../../browser/runtime.jsx";
import { ClipboardList, Files, Users, GitCompare, LogOut, ArrowUpRight, Search, RefreshCw, Sparkles, ShieldCheck, LayoutGrid } from "lucide-react";
import { Brand } from "../brand.jsx";
import { actor } from "../../core/auth.js";
import { logout } from "../actions.js";

async function loadWorkspace({ children }) {
    const a = await actor(await headers());
    if (!a) { redirect("/"); return null; }
    const vendor = a.role === "vendor";
    const path = window.location.pathname;
    const links = [
        { href: "/workspace", label: vendor ? "Open RFQs" : "RFQ workspace", Icon: LayoutGrid },
        ...(vendor ? [{ href: "/workspace/quotations", label: "My quotations", Icon: Files }] : [
            ...(a.role === "buyer" ? [{ href: "/workspace/vendors", label: "Vendors", Icon: Users }] : []),
            { href: "/workspace/history", label: "Historical matching", Icon: GitCompare },
            { href: "/workspace/assistant", label: "AI assistant", Icon: Sparkles },
        ]),
    ];
    const roleLabel = vendor ? "Supplier workspace" : a.role === "approver" ? "Approval workspace" : "Procurement workspace";
    return <div className="workspace"><aside className="sidebar">
      <Brand href="/workspace"/>
      <div className="workspace-role">{vendor ? "VENDOR PORTAL" : "PROCUREMENT PORTAL"}</div>
      <nav aria-label="Workspace navigation">{links.map(({ href, label, Icon }) => <Link key={href} href={href} aria-current={(href === "/workspace" ? path === href || path.startsWith("/workspace/rfq/") || path === "/workspace/new" || path.startsWith("/workspace/evidence/") : path === href) ? "page" : undefined}><Icon size={21}/>{label}</Link>)}</nav>
      <div className="sidebar-bottom">
        <div className="workspace-tip"><ShieldCheck size={27}/><b>Your sourcing, connected.</b><p>{vendor ? "Discover opportunities and keep your quotations in one place." : "Review the evidence. Make informed procurement decisions."}</p><Link href={vendor || a.role !== "buyer" ? "/workspace" : "/workspace/new"}>{vendor || a.role !== "buyer" ? "Explore RFQs" : "Create an RFQ"}<ArrowUpRight size={17}/></Link></div>
        <Link href="/" className="back">Home <ArrowUpRight size={14}/></Link>
        <form action={logout}><button className="text-button"><LogOut size={17}/> Sign out</button></form>
      </div>
    </aside><main className="work-main"><header className="topbar">
      <div className="workspace-profile"><span className="workspace-avatar" aria-hidden="true">{vendor ? <Users size={24}/> : <ClipboardList size={24}/>}</span><div><b>{roleLabel}</b><span>Babita Pvt Ltd</span></div></div>
      <div className="workspace-tools"><form className="workspace-search" action="/workspace" role="search"><Search size={21}/><input name="q" aria-label="Search all RFQs" placeholder="Search RFQs..." defaultValue={new URLSearchParams(window.location.search).get("q") || ""}/></form><button className="workspace-refresh" type="button" aria-label="Refresh workspace" title="Refresh workspace" onClick={() => window.dispatchEvent(new Event("routechange"))}><RefreshCw size={23}/></button></div>
    </header><div className="workspace-context"><span><i/>{vendor ? "Supplier portal" : "Procurement portal"}</span><span>India Standard Time (IST)</span></div><section className="work-content">{children}</section></main></div>;
}
export default asyncView(loadWorkspace);
