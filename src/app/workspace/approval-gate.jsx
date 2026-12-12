import { useState } from "react";
import { X, Clock3 } from "lucide-react";

export const approvalMessage = "Please wait for approval from the buyers before opening RFQs.";

export function ApprovalGate({ children, className, onLoad = false }) {
    const [open, setOpen] = useState(onLoad);
    return <>
        {children && <button type="button" className={className} onClick={() => setOpen(true)}>{children}</button>}
        {open && <div className="approval-overlay" onClick={() => setOpen(false)}>
            <section className="approval-dialog" role="dialog" aria-modal="true" aria-labelledby="approval-title" aria-describedby="approval-copy" onClick={event => event.stopPropagation()}>
                <button type="button" className="approval-close" aria-label="Close message" onClick={() => setOpen(false)}><X size={20}/></button>
                <span className="approval-icon"><Clock3 size={24}/></span>
                <h2 id="approval-title">Approval pending</h2>
                <p id="approval-copy">{approvalMessage}</p>
            </section>
        </div>}
    </>;
}
