import { asyncView } from "../../../../../browser/runtime.jsx";
import Link from "../../../../../browser/runtime.jsx";
import { notFound } from "../../../../../browser/runtime.jsx";
import { editRfq } from "../../../../actions.js";
import { lines, rfq } from "../../../../../core/sourcing.js";
import { viewer, Title } from "../../../view.jsx";

async function load({ params }) {
    const a = await viewer(), { id } = await params;
    if (a.role !== "buyer") notFound();
    const r = await rfq(a, id).catch(() => null);
    if (!r || r.state !== "draft") notFound();
    const requested = await lines(r);
    const local = (value) => new Date(value).toLocaleString("sv-SE", { timeZone: "Asia/Kolkata" }).replace(" ", "T").slice(0, 16);
    return <><Link className="back" href={"/workspace/rfq/" + id}>← Back to RFQ</Link><Title title="Edit draft RFQ" copy={id}/>
      <form className="panel form wide" action={editRfq.bind(null, id)}>
        <div className="form-grid"><label>Title<input name="title" required minLength="3" maxLength="120" defaultValue={r.title}/></label><label>Category<input name="category" required minLength="2" maxLength="80" defaultValue={r.category}/></label><label>Delivery location<input name="location" required minLength="2" maxLength="200" defaultValue={r.location}/></label><label>Required delivery date<input name="delivery" type="date" required defaultValue={r.delivery}/></label><label>RFQ Submission Deadline (IST)<input name="deadline" type="datetime-local" required defaultValue={local(r.deadline)}/></label><label>Minimum warranty (months)<input name="warranty" type="number" min="0" max="600" required defaultValue={r.warranty}/></label></div>
        <label>Technical specifications<textarea name="spec" required minLength="5" maxLength="3000" defaultValue={r.spec}/></label><label>Supplier-facing terms<textarea name="terms" maxLength="3000" defaultValue={r.terms}/></label>
        {requested.map((line, i) => <fieldset key={line.line}><legend>Item {i + 1}</legend><label>Description<input name="lineItem" required minLength="2" maxLength="250" defaultValue={line.item}/></label><label>Quantity<input name="lineQuantity" required pattern="[0-9]{1,10}(\\.[0-9]{1,3})?" defaultValue={line.qty}/></label><label>Unit (for example, pieces or kg)<input name="lineUnit" required maxLength="30" pattern=".*[A-Za-z].*" title="Enter a unit name such as pieces, boxes, kg, or litres; not a number." defaultValue={line.unit}/></label></fieldset>)}
        <button className="primary">Save draft</button>
      </form>
    </>;
}
export default asyncView(load);
