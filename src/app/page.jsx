import Link from "../browser/runtime.jsx";
import { ArrowRight, Building2, CheckCircle2, Layers3, ShieldCheck, Sparkles, Truck, Users } from "lucide-react";
import { Brand } from "./brand.jsx";

const internalFeatures = ["Create and manage RFQs", "Compare supplier quotations with AI insights", "Review policy evidence and record approvals", "Create purchase order drafts"];
const supplierFeatures = ["Vendor registration and onboarding", "View open RFQs and requirements", "Upload quotation PDFs and submit pricing", "Review and manage submitted quotations"];
const benefits = [
    { Icon: Sparkles, title: "AI-Powered Insights", copy: "Make informed sourcing decisions" },
    { Icon: ShieldCheck, title: "Secure Workspaces", copy: "Private quotations and role-based access" },
    { Icon: Users, title: "Collaborative Ecosystem", copy: "Connect procurement teams and suppliers" },
    { Icon: Layers3, title: "Connected Procurement", copy: "From sourcing to purchase order drafts" },
];

function PortalCard({ supplier = false }) {
    const Icon = supplier ? Truck : Building2;
    return <article className={`portal-card ${supplier ? "supplier-card" : "internal-card"}`}>
      <div className="portal-intro">
        <div className="portal-icon"><Icon size={48} strokeWidth={1.7}/></div>
        <div><span className="portal-access">{supplier ? "Supplier Access" : "Internal Access"}</span>
          <h2>{supplier ? "Supplier Portal" : "Internal Procurement Workspace"}</h2>
          <p className="portal-audience">{supplier ? "For external vendors" : "For company employees"}</p>
          <p className="portal-description">{supplier ? "Collaborate with us on sourcing opportunities, submit quotations and manage your supplier relationship." : "Manage procurement operations, from RFQs and sourcing to quotation evaluation and approvals."}</p>
        </div>
      </div>
      <ul className="portal-features">{(supplier ? supplierFeatures : internalFeatures).map(feature => <li key={feature}><CheckCircle2 size={21}/><span>{feature}</span></li>)}</ul>
      <Link className="portal-continue" href={supplier ? "/signin/vendor" : "/signin/procurement"}>{supplier ? "Continue to Supplier Portal" : "Continue to Internal Workspace"}<ArrowRight size={24}/></Link>
    </article>;
}

export default function Landing() {
    return <main className="procurement-landing">
      <header className="enterprise-header"><div className="enterprise-nav">
        <div className="enterprise-identity"><Brand/><span className="enterprise-tagline">Enterprise Procurement Intelligence Platform</span></div>
        <nav aria-label="Main navigation"><Link href="/about">About</Link><a href="#solutions">Solutions</a><Link href="/contact">Contact</Link></nav>
      </div></header>
      <div className="enterprise-main">
        <section className="enterprise-welcome" id="about" aria-labelledby="welcome-title">
          <h1 id="welcome-title">Procure<span>IQ</span></h1>
          <p className="enterprise-subtitle">Enterprise Procurement Intelligence Platform</p>
          <h2>Streamlining Procurement. Strengthening Partnerships.</h2>
          <p className="enterprise-description">A secure, AI-powered procurement ecosystem for internal teams and external suppliers.</p>
        </section>
        <section className="portal-grid" id="solutions" aria-label="Choose your workspace"><PortalCard/><PortalCard supplier/></section>
        <section className="enterprise-benefits" aria-label="Platform benefits">{benefits.map(({ Icon, title, copy }) => <div className="enterprise-benefit" key={title}><Icon size={34} strokeWidth={1.8}/><div><h3>{title}</h3><p>{copy}</p></div></div>)}</section>
        <footer className="enterprise-footer"><span>ProcureIQ · Procurement and supplier collaboration</span><span>Need access? <Link href="/signin/vendor?register=1">Register as a supplier</Link> or <Link href="/contact">contact us</Link>.</span></footer>
      </div>
    </main>;
}
