import { asyncView } from "../../../browser/runtime.jsx";
import { redirect } from "../../../browser/runtime.jsx";
import { callBackend } from "../../../core/backend.js";
import { onboard } from "../../actions.js";
import { Badge, ErrorNotice, Title, viewer } from "../view.jsx";
async function loadVendors({ searchParams }) {
    const a = await viewer();
    if (a.role !== "buyer")
        redirect("/workspace");
    const [companies, historicalVendors] = await Promise.all([
        callBackend("view", ["vendors"]),
        callBackend("historical", [["vendors"]]).then(records => records.map(record => record.payload.original))
    ]);
    return <><Title title="Vendors" copy="Review registered companies and the historical vendor master."/><ErrorNotice error={(await searchParams).error}/>
    <section className="panel"><div className="panel-head"><h2>Historical vendor master ({historicalVendors.length})</h2></div>
      <p className="notice inset">These are synthetic historical vendor records. Their status and performance are historical; they are not registered portal accounts.</p>
      {historicalVendors.length ? <div className="table-wrap"><table><thead><tr><th>Vendor</th><th>Category</th><th>Status</th><th>On-time delivery</th><th>Quality</th><th>Risk</th><th>City</th><th>Years in business</th></tr></thead><tbody>
        {historicalVendors.map(v => <tr key={v.vendor_id}><td><b>{v.vendor_name}</b><small>{v.vendor_id}</small></td><td>{v.category}</td><td><Badge>{v.status}</Badge></td><td>{v.on_time_delivery_pct}%</td><td>{v.quality_score_pct}%</td><td>{v.risk_level}</td><td>{v.city}</td><td>{v.years_in_business}</td></tr>)}
      </tbody></table></div> : <p className="empty">No historical vendors have been imported.</p>}
    </section>
    <h2>Registered vendors ({companies.length})</h2>
    {companies.map(c => <section className="panel padded" key={c.id}><div className="panel-head"><h2>{c.name}</h2><Badge>{c.state}</Badge></div>
      {c.profile?.fixture ? <p>Demo vendor account</p> : <dl className="facts">{Object.entries(c.profile ?? {}).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{String(v)}</dd></div>)}</dl>}
      {c.state === "pending" && <form action={onboard.bind(null, c.id)} className="form"><label>Verified checks and evidence<textarea name="reason" required minLength={12} placeholder="Record registration, compliance, capabilities, and independent verification."/></label><button className="primary">Approve onboarding</button></form>}</section>)}</>;
}

export default asyncView(loadVendors);
