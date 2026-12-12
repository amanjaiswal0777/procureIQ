import { asyncView } from "../../../browser/runtime.jsx";
import Link from "../../../browser/runtime.jsx";
import { redirect } from "../../../browser/runtime.jsx";
import { ownQuotes } from "../../../core/sourcing.js";
import { Badge, Title, money, time, viewer } from "../view.jsx";
async function loadQuotations() {
    const a = await viewer();
    if (a.role !== "vendor")
        redirect("/workspace");
    const bids = await ownQuotes(a);
    return <><Title title="My quotations" copy="Submitted quotations for your company."/><div className="panel table-wrap">{bids.length ? <table><thead><tr><th>RFQ</th><th>Reference</th><th>Total</th><th>Submitted</th><th>Status</th><th>PDF</th></tr></thead><tbody>{bids.map(q => <tr key={q.id}><td><Link href={"/workspace/rfq/" + q.rfq}>{q.title}</Link><small>{q.rfq}</small></td><td>{q.commercial.reference}</td><td>{money(q.total, q.commercial.currency)}</td><td>{time(q.submitted)}</td><td><Badge>{q.released ? "Awarded" : "Submitted"}</Badge></td><td>{q.attachment ? <a href={"/api/attachments/" + q.attachment}>Download PDF</a> : "—"}</td></tr>)}</tbody></table> : <div className="empty">Your company hasn’t submitted any quotations.</div>}</div></>;
}

export default asyncView(loadQuotations);
