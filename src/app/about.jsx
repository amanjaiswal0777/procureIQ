import Link from "../browser/runtime.jsx";
import { ArrowLeft, ArrowRight, Building2, FileText, Scale, Users } from "lucide-react";
import { Brand } from "./brand.jsx";

const highlights = [
    { Icon: FileText, title: "Clear sourcing", copy: "Bring RFQs, supplier quotations, and comparison details into one workspace." },
    { Icon: Scale, title: "Thoughtful evaluation", copy: "Review pricing, policy checks, and supporting evidence before decisions are made." },
    { Icon: Users, title: "Connected teams", copy: "Give procurement staff and suppliers a shared place to work through each opportunity." },
];

export default function About() {
    return <main className="procurement-landing contact-page about-page">
      <header className="enterprise-header"><div className="enterprise-nav">
        <div className="enterprise-identity"><Brand/><span className="enterprise-tagline">Enterprise Procurement Intelligence Platform</span></div>
        <nav aria-label="Main navigation"><Link href="/">Home</Link><Link href="/contact">Contact</Link></nav>
      </div></header>
      <section className="contact-main">
        <Link className="contact-back" href="/"><ArrowLeft size={17}/> Back to home</Link>
        <div className="contact-heading"><span>ABOUT US</span><h1>Better procurement, together.</h1><p>Babita Pvt Ltd uses ProcureIQ to make sourcing easier to follow for internal teams and suppliers.</p></div>
        <div className="about-story">
          <div className="about-story-mark"><Building2 size={38}/></div>
          <div><span>OUR STORY</span><h2>Meet Babita Pvt Ltd</h2><p>Based in Delhi, Babita Pvt Ltd is presented here as a procurement team focused on clear requests, fair supplier comparisons, and practical decisions. ProcureIQ brings its sourcing workflow into one place, from creating an RFQ to reviewing quotations and preparing approvals.</p><small>This company description is sample content for this demo.</small></div>
        </div>
        <div className="about-section-title"><span>WHAT WE FOCUS ON</span><h2>A simpler way to work with suppliers</h2></div>
        <div className="about-highlights">{highlights.map(({ Icon, title, copy }) => <article key={title}><div className="about-highlight-icon"><Icon size={26}/></div><h3>{title}</h3><p>{copy}</p></article>)}</div>
        <div className="contact-next"><div><b>Want to connect?</b><p>Find our contact details or explore the supplier portal.</p></div><Link href="/contact">Contact us <ArrowRight size={19}/></Link></div>
      </section>
    </main>;
}
