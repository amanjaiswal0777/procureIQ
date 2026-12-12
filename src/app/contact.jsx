import Link from "../browser/runtime.jsx";
import { ArrowLeft, ArrowRight, Building2, Mail, MapPin, Phone } from "lucide-react";
import { Brand } from "./brand.jsx";

export default function Contact() {
    return <main className="procurement-landing contact-page">
      <header className="enterprise-header"><div className="enterprise-nav">
        <div className="enterprise-identity"><Brand/><span className="enterprise-tagline">Enterprise Procurement Intelligence Platform</span></div>
        <nav aria-label="Main navigation"><Link href="/">Home</Link><Link href="/signin/vendor?register=1">Supplier registration</Link></nav>
      </div></header>
      <section className="contact-main">
        <Link className="contact-back" href="/"><ArrowLeft size={17}/> Back to home</Link>
        <div className="contact-heading"><span>GET IN TOUCH</span><h1>Contact us</h1><p>Reach the Babita Pvt Ltd procurement team for help with sourcing and supplier access.</p></div>
        <div className="contact-grid">
          <div className="contact-intro"><div className="contact-mark"><Building2 size={38}/></div><h2>Babita Pvt Ltd</h2><p>Enterprise procurement and supplier collaboration in Delhi.</p><div className="contact-note">The extra contact details below are sample data for this demo.</div></div>
          <div className="contact-details">
            <div><span className="contact-icon"><MapPin size={24}/></span><div><h3>Office location</h3><p>Delhi, India</p><small>Sample address: Connaught Place, New Delhi 110001</small></div></div>
            <div><span className="contact-icon"><Phone size={24}/></span><div><h3>Phone</h3><p>99585073**</p><small>The number is masked in this demo.</small></div></div>
            <div><span className="contact-icon"><Mail size={24}/></span><div><h3>Email</h3><p>contact@babita.example</p><small>Sample email address for display only.</small></div></div>
          </div>
        </div>
        <div className="contact-next"><div><b>Joining as a supplier?</b><p>Create an account to view RFQs and submit quotations.</p></div><Link href="/signin/vendor?register=1">Register your company <ArrowRight size={19}/></Link></div>
      </section>
    </main>;
}
