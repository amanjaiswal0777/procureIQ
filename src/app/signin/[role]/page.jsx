import { asyncView } from "../../../browser/runtime.jsx";
import Link from "../../../browser/runtime.jsx";
import { notFound } from "../../../browser/runtime.jsx";
import { ArrowLeft } from "lucide-react";
import { Brand } from "../../brand.jsx";
import { AuthForm } from "./form.jsx";
import { ApprovalGate } from "../../workspace/approval-gate.jsx";
async function loadSignIn({ params, searchParams }) {
    const { role } = await params, s = await searchParams;
    if (!["vendor", "procurement"].includes(role))
        notFound();
    const register = s.register === "1" && role === "vendor";
    return <main className="auth-page"><Brand/>
    <section className="auth-card"><Link href="/" className="back"><ArrowLeft size={16}/> Change workspace</Link>
      <h1>{register ? "Register your company" : role === "vendor" ? "Vendor sign in" : "Procurement sign in"}</h1>
      <p>{register ? "Create your vendor account and send your company profile for review." : "Sign in with your workspace account."}</p>
      {s.error && <p role="alert" className="notice error">{s.error}</p>}
      {s.registered === "1" && <ApprovalGate onLoad/>}
      <AuthForm register={register} role={role}/>
      {role === "vendor" && <p>{register ? <Link href="/signin/vendor">Already registered? Sign in</Link> : <Link href="/signin/vendor?register=1">Register a vendor company</Link>}</p>}
    </section></main>;
}

export default asyncView(loadSignIn);
