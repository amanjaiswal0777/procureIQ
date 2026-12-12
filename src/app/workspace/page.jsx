import { asyncView } from "../../browser/runtime.jsx";
import Link from "../../browser/runtime.jsx";
import { ArrowUpRight, ClipboardList, Plus, Search } from "lucide-react";
import { board, vendorState } from "../../core/sourcing.js";
import { Badge, Title, time, viewer } from "./view.jsx";
import { ApprovalGate } from "./approval-gate.jsx";
async function loadBoard({ searchParams }) {
    const s = await searchParams, a = await viewer(), vendor = a.role === "vendor";
    const [rfqs, state] = await Promise.all([board(a, s.q), vendor ? vendorState(a) : null]);
    return <>
    {s.entry && s.entry !== (vendor ? "vendor" : "procurement") && <div className="notice">You signed in to a {vendor ? "vendor" : "procurement"} account. <Link href="/workspace">Open your authorized workspace</Link></div>}
    <Title title={vendor ? "RFQs" : "RFQ workspace"} copy={vendor ? "Browse open opportunities and review cancelled RFQs." : "Manage sourcing events from draft through award."} action={a.role === "buyer" && <Link className="primary" href="/workspace/new"><Plus size={18}/> New RFQ</Link>}/>
    {!vendor && <div className="metrics">{[["Draft", rfqs.filter(r => r.state === "draft").length], ["Open", rfqs.filter(r => r.state === "open").length], ["Closed", rfqs.filter(r => r.state === "closed").length], ["Awarded", rfqs.filter(r => r.state === "awarded").length]].map(([l, n]) => <div key={l}><div><ClipboardList size={17}/>{l}</div><b>{n}</b></div>)}</div>}
    <section className="panel"><div className="panel-head"><h2>{vendor ? "Available opportunities" : "Sourcing events"}</h2><form className="search"><Search size={17}/><input aria-label="Search RFQs" name="q" defaultValue={s.q} placeholder="Search title, category or ID"/><button className="text-button">Search</button></form></div>
    {rfqs.length ? <div className="table-wrap"><table><thead><tr><th>Request for quotation</th><th>Category</th><th>RFQ Submission Deadline</th>{!vendor && <th>Quotes</th>}<th>Status</th><th /></tr></thead>
      <tbody>{rfqs.map(r => <tr key={r.id}><td>{vendor && state !== "active" ? <ApprovalGate className="row-title gate-link">{r.title}</ApprovalGate> : <Link className="row-title" href={"/workspace/rfq/" + r.id}>{r.title}</Link>}<small>{r.id}</small></td><td>{r.category}</td><td>{time(r.deadline)}</td>{!vendor && <td>{r.received}</td>}<td><Badge>{r.state}</Badge></td><td>{vendor && state !== "active" ? <ApprovalGate className="icon-link gate-link" aria-label={"View " + r.title}><ArrowUpRight size={18}/></ApprovalGate> : <Link className="icon-link" aria-label={"View " + r.title} href={"/workspace/rfq/" + r.id}><ArrowUpRight size={18}/></Link>}</td></tr>)}</tbody>
    </table></div> : <div className="empty">No RFQs match this view.</div>}</section>
  </>;
}

export default asyncView(loadBoard);
