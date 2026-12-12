import { useState } from "react";
import { AnswerContent } from "./answer-content.jsx";

export function AgentChat() {
    const [message, setMessage] = useState("");
    const [result, setResult] = useState(null);
    const [error, setError] = useState("");
    const [pending, setPending] = useState(false);
    async function ask(event) {
        event.preventDefault();
        setPending(true); setError(""); setResult(null);
        try {
            const response = await fetch("/agent/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message }) });
            const data = await response.json();
            if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The assistant could not answer this question.");
            setResult(data);
        } catch (failure) { setError(failure.message); }
        finally { setPending(false); }
    }
    return <section className="panel padded"><form className="form" onSubmit={ask}>
        <label>Your question<textarea value={message} onChange={e => setMessage(e.target.value)} required maxLength={3000} placeholder="Which vendors quoted more than 12 months of warranty? Say current or historical if you want one source."/></label>
        <button className="primary" disabled={pending}>{pending ? "Checking evidence…" : "Ask assistant"}</button>
    </form><div aria-live="polite">{error && <p className="notice error" role="alert">{error}</p>}
        {result && <><AnswerContent answer={result.answer}/><small>{result.mode}</small>
            {result.citations?.map(c => <details key={c.id}><summary>{c.policy} · {c.title} · page {c.page}</summary><p className="preserve">{c.body}</p><a href={"/workspace/evidence/" + c.id}>Open citation</a></details>)}
        </>}
    </div></section>;
}
