import { useRouter } from "../../../browser/runtime.jsx";
import { useState } from "react";
import { registerVendor } from "../../actions.js";
export function AuthForm({ register, role }) {
    const router = useRouter();
    const [error, setError] = useState(""), [pending, setPending] = useState(false);
    return <form className="form" onSubmit={register ? (event) => {
            const evidence = event.currentTarget.elements.namedItem("evidence").value;
            if (evidence.replace(/\s/g, "").length < 10) {
                event.preventDefault();
                setError("Onboarding evidence must contain at least 10 non-space characters.");
            }
        } : undefined} action={register ? registerVendor : async (fd) => {
            setPending(true);
            setError("");
            try {
                const res = await fetch("/auth/sign-in/email", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-ProcureIQ-Portal": role },
                    body: JSON.stringify({ email: fd.get("email"), password: fd.get("password") }),
                });
                if (!res.ok) {
                    if (res.status === 429) setError("Try again in a minute.");
                    else if (res.status >= 500) setError("Sign-in is temporarily unavailable.");
                    else setError("Invalid ID.");
                    return;
                }
                router.push("/workspace");
                router.refresh();
            }
            catch {
                setError("Sign-in is temporarily unavailable.");
            }
            finally {
                setPending(false);
            }
        }}>
  {register && <>
    <label>Legal business name<input name="company" required maxLength={120}/></label>
    <label>Primary contact<input name="name" required maxLength={100}/></label>
    <label>Business phone<input name="phone" type="tel" required maxLength={50}/></label>
    <label>Registered address<input name="registered" required maxLength={200}/></label>
    <label>Operating address<input name="operating" required maxLength={200}/></label>
    <label>Supplier category<input name="category" required maxLength={100}/></label>
    <label>Onboarding evidence references<textarea name="evidence" required maxLength={2000} placeholder="Registration and tax references, authorized signatory, certifications, declarations and capability. Use synthetic references in the demo."/></label>
  </>}
  <label>Business email<input name="email" type="email" required autoComplete="username"/></label>
  <label>Password<input name="password" type="password" required minLength={register ? 12 : undefined} maxLength={128} autoComplete={register ? "new-password" : "current-password"}/></label>
  {error && <p role="alert" className="notice error">{error}</p>}
  <button className="primary" disabled={pending}>{pending ? "Signing in…" : register ? "Submit registration" : "Sign in"}</button>
  </form>;
}
