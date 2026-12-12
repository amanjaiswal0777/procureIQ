import { asyncView } from "../../../browser/runtime.jsx";
import { redirect } from "../../../browser/runtime.jsx";
import { matching } from "../../../core/historical.js";
import { Badge, Title, viewer } from "../view.jsx";
async function loadHistory() {
    const a = await viewer();
    if (a.role === "vendor")
        redirect("/workspace");
    const data = await matching(a);
    return <><Title title="Historical matching" copy="Synthetic invoice replay against Policy 1.1, using evidence available on each invoice date."/>
    <div className="panel table-wrap">{data.length ? <table><thead><tr><th>Invoice / date</th><th>Purchase order</th><th>Eligible receipts</th><th>Available qty.</th><th>Price variance / limit (INR)</th><th>Outcome</th></tr></thead><tbody>{data.map(x => <tr key={x.invoice}><td><b>{x.invoice}</b><small>{x.asOf}</small></td><td>{x.po}</td><td>{x.receipts.join(", ") || "—"}</td><td>{x.available ?? "—"}</td><td>{x.variance ?? "—"} / {x.tolerance ?? "—"}</td><td><Badge>{x.issues.length ? "Review" : "Matched"}</Badge>{x.issues.length > 0 && <ul className="issues">{x.issues.map(s => <li key={s}>{s}</li>)}</ul>}</td></tr>)}</tbody></table> : <div className="empty">No transaction CSVs have been imported.</div>}</div></>;
}

export default asyncView(loadHistory);
