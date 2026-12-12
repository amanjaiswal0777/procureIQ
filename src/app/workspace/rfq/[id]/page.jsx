import { asyncView } from "../../../../browser/runtime.jsx";
import Link from "../../../../browser/runtime.jsx";
import { notFound } from "../../../../browser/runtime.jsx";
import { useEffect, useState } from "react";
import { ChevronDown, FileUp, PenLine } from "lucide-react";
import { changeRfq, quoteDraft, quoteSubmit, draftOrder, recordDecision, runAnalysis } from "../../../actions.js";
import { activeSources, reviewFacts } from "../../../../core/policy.js";
import { approvalText, runs } from "../../../../core/analysis.js";
import { getOrder } from "../../../../core/purchase-order.js";
import { callBackend } from "../../../../core/backend.js";
import { calculate, currencies, draft, lines, ownQuotes, rfq, vendorState } from "../../../../core/sourcing.js";
import { Badge, ErrorNotice, Title, money, time, viewer } from "../../view.jsx";
import { ApprovalGate } from "../../approval-gate.jsx";
function Requirements({ r, required, actions }) {
    return <section className="panel padded">
    <h2>Requirements</h2><dl className="facts">
      <div><dt>Category</dt><dd>{r.category}</dd></div><div><dt>RFQ Submission Deadline</dt><dd>{time(r.deadline)}</dd></div><div><dt>Delivery location</dt><dd>{r.location}</dd></div><div><dt>Required delivery</dt><dd>{r.delivery}</dd></div><div><dt>Minimum warranty</dt><dd>{r.warranty} months</dd></div><div><dt>RFQ edition</dt><dd>{r.version}</dd></div>
    </dl>
    <h3>Technical specifications</h3><p className="preserve">{r.spec}</p>{r.terms && <><h3>Supplier terms</h3><p className="preserve">{r.terms}</p></>}
    <div className="table-wrap"><table><thead><tr><th>Line</th><th>Item</th><th>Quantity</th><th>Unit</th></tr></thead><tbody>{required.map(l => <tr key={l.line}><td>{l.line}</td><td>{l.item}</td><td>{Number(l.qty)}</td><td>{l.unit}</td></tr>)}</tbody></table></div>{actions && <div className="rfq-requirements-actions">{actions}</div>}
  </section>;
}
function AnalysisFindings({ findings, bids }) {
    const groups = new Map();
    for (const finding of findings) {
        if (!groups.has(finding.rule)) groups.set(finding.rule, []);
        groups.get(finding.rule).push(finding);
    }
    const vendors = new Map(bids.map(quote => [quote.id, quote]));
    return [...groups].map(([rule, entries]) => {
        const status = entries.some(entry => entry.result === "fail") ? "fail" : entries.some(entry => entry.result === "not_enough_evidence") ? "not_enough_evidence" : entries.some(entry => entry.result === "needs_review") ? "needs_review" : entries.some(entry => entry.result === "compared") ? "compared" : "pass";
        const rfqWide = rule === "Competitive coverage";
        return <div className="finding" key={rule}><b>{rule}</b>
          {rfqWide ? <p>{status === "pass" ? `${entries[0].records?.length || 0} submitted quotations meet the minimum count of three. Check that their item scope and terms are comparable.` : entries[0].detail}</p> : <ul>{entries.map((entry, index) => { const quote = vendors.get(entry.records?.[0]); const detail = rule === "Unit price" ? entry.detail.replace("This is a comparison, not price approval; confirm like-for-like scope, taxes, freight, terms and price reasonableness.", "").trimEnd() : rule === "Validity and exceptions" ? entry.detail.replace(/^Valid until /, "Quotation Validity Expiry: ").replace(/; submission deadline /, "; RFQ Submission Deadline: ") : entry.detail; return <li key={index}><b>{quote?.name || entry.records?.[0] || "RFQ"}</b>{quote && <> ({quote.commercial.reference})</>} — {detail} {!(rule === "Unit price" && entry.result === "compared") && <Badge>{entry.result.replaceAll("_", " ")}</Badge>}</li>; })}</ul>}
        </div>;
    });
}
function PolicyEvidence({ result }) {
    const citations = new Map((result.citations || []).map(citation => [citation.id, citation]));
    for (const id of [...(result.findings || []).map(finding => finding.citation), ...(result.commentary?.citationIds || [])]) {
        if (id && !citations.has(id)) citations.set(id, { id });
    }
    return <details className="finding analysis-section-dropdown"><summary><b>Policy evidence ({citations.size})</b><span className="quotation-toggle"><span className="show-label">View evidence</span><span className="hide-label">Hide evidence</span><ChevronDown size={18}/></span></summary>
      {citations.size ? <ul>{[...citations.values()].map(citation => <li key={citation.id}><Link href={"/workspace/evidence/" + citation.id}>{citation.policy || "Policy evidence"}{citation.section && ` · ${citation.section}`}{citation.page && ` · p. ${citation.page}`}</Link></li>)}</ul> : <p>No policy evidence was retrieved for this run.</p>}
    </details>;
}
function LiveAnalysis({ actor, rfqId, initialJobs, snapshot, sources, children }) {
    const [jobs, setJobs] = useState(initialJobs);
    const pending = jobs.some(job => job.state === "queued" || job.state === "running");
    useEffect(() => {
        if (!pending) return;
        let active = true;
        let inFlight = false;
        const timer = window.setInterval(async () => {
            if (inFlight) return;
            inFlight = true;
            try {
                const latest = await runs(actor, rfqId);
                if (active) setJobs(latest);
            } catch {
                // A temporary request failure should not stop status updates.
            } finally {
                inFlight = false;
            }
        }, 3000);
        return () => { active = false; window.clearInterval(timer); };
    }, [actor, rfqId, pending]);
    const current = jobs.find(job => job.state === "complete" && job.snapshot === snapshot && JSON.stringify(job.result?.sources) === JSON.stringify(sources));
    return children(jobs, current, pending);
}
async function loadVendor({ a, r, required, tab }) {
    const [state, d, submitted] = await Promise.all([vendorState(a), draft(a, r.id), ownQuotes(a).then(q => q.find(q => q.rfq === r.id))]);
    const path = "/workspace/rfq/" + r.id;
    const price = d?.price ?? {};
    let totals = null;
    if (price.prices)
        try {
            totals = await calculate(a, r.id, price);
        }
        catch {
            totals = null;
        }
    return <>
    <Requirements r={r} required={required}/>
    {submitted ? <section className="panel padded"><h2>Quotation submitted</h2><p>{submitted.commercial.reference} · {money(submitted.total, submitted.commercial.currency)} · {time(submitted.submitted)}</p><Link href="/workspace/quotations">View my quotations</Link></section> :
            !r.accepting ? <p className="notice">This RFQ is no longer accepting quotations.</p> :
                <>
      {state !== "active" && <p className="notice">You can prepare a quotation. Procurement must approve your onboarding before you can submit.</p>}
      {d && d.version !== r.version && <p className="notice">The deadline changed. Save and review your quotation for the current RFQ edition.</p>}
      {tab === "review" && totals && price.currency ? <section className="panel padded"><h2>Review quotation</h2>
        <dl className="facts"><div><dt>Reference</dt><dd>{price.reference}</dd></div><div><dt>Lead time</dt><dd>{price.delivery} days</dd></div><div><dt>Warranty</dt><dd>{price.warranty} months</dd></div><div><dt>Payment terms</dt><dd>{price.payment}</dd></div><div><dt>Quotation Validity Expiry</dt><dd>{price.validity}</dd></div><div><dt>Exceptions</dt><dd>{price.exceptions || "None declared"}</dd></div></dl>
        <table><thead><tr><th>Item</th><th>Unit price</th><th>Tax</th><th>Line total</th></tr></thead><tbody>{totals.priced.map((p, i) => <tr key={p.line}><td>{required[i].item}</td><td>{money(p.unit_price, price.currency)}</td><td>{p.tax_rate}%</td><td>{money(p.total, price.currency)}</td></tr>)}</tbody></table>
        <p className="quote-total">Total including tax <b>{money(totals.total, price.currency)}</b></p>
        <form action={quoteSubmit.bind(null, r.id)} className="flow-actions"><input name="revision" type="hidden" value={d?.revision ?? 0}/><Link href={path + "?tab=quote"} className="secondary">Edit quotation</Link><button className="primary" disabled={state !== "active" || d?.version !== r.version}>Submit final quotation</button></form>
      </section> : <>
        <section className="panel padded" id="upload"><h2><FileUp size={20}/> Upload quotation PDF</h2><p>Use a PDF to prefill available terms. Check the suggestions and fill in missing pricing and terms below.</p>
          {d?.attachment ? <p className="notice"><a href={"/api/attachments/" + d.attachment}>Download attached PDF</a> · PDF uploaded. Complete the quotation details below and submit for buyer review.</p> :
          <form className="flow-actions" action={quoteDraft.bind(null, r.id)}><input name="revision" type="hidden" value={d?.revision ?? 0}/><input type="file" aria-label="PDF quotation" name="pdf" accept="application/pdf,.pdf" required/><button className="secondary">Attach and extract</button></form>}
        </section>
        <section id="manual" className="panel padded"><h2><PenLine size={20}/> Fill in quotation form</h2><form className="form" action={quoteDraft.bind(null, r.id)}>
          <input name="revision" type="hidden" value={d?.revision ?? 0}/>
          <div className="form-grid"><label>Quotation reference<input name="reference" required defaultValue={price.reference}/></label>
            <label>Currency<select name="currency" required defaultValue={price.currency ?? ""}><option value="">Select currency</option>{currencies.map(c => <option key={c}>{c}</option>)}</select></label>
            <div className="help-field"><div className="help-label"><label htmlFor="quote-delivery">Delivery lead time (days after PO)</label><details className="field-help"><summary aria-label="What is delivery lead time?">i</summary><p>How many days after receiving the purchase order you expect to deliver the items.</p></details></div><input id="quote-delivery" name="delivery" type="number" min="1" required defaultValue={price.delivery}/></div>
            <label>Warranty (months)<input name="warranty" type="number" min="0" required defaultValue={price.warranty}/></label>
            <div className="help-field"><div className="help-label"><label htmlFor="quote-payment">Payment terms</label><details className="field-help"><summary aria-label="What are payment terms?">i</summary><p>When and how you expect to be paid. For example, Net 30 means payment is due 30 days after the invoice date.</p></details></div><input id="quote-payment" name="payment" required defaultValue={price.payment}/></div>
            <label>Quotation Validity Expiry<input name="validity" required type="date" defaultValue={price.validity}/></label>
          </div>
          <div className="table-wrap"><table><thead><tr><th>Item</th><th>Quantity</th><th>Unit price</th><th>Tax %</th></tr></thead><tbody>{required.map((l, i) => <tr key={l.line}><td>{l.item}</td><td>{Number(l.qty)} {l.unit}</td><td><input aria-label={"Unit price line " + l.line} name="unitPrice" type="number" required min="0" step=".01" defaultValue={price.prices?.[i]?.unitPrice}/></td><td><input aria-label={"Tax line " + l.line} name="tax" type="number" required min="0" max="100" step=".01" defaultValue={price.prices?.[i]?.tax}/></td></tr>)}</tbody></table></div>
          <label>Exceptions<textarea name="exceptions" defaultValue={price.exceptions} maxLength={1000}/></label>
          <button className="primary">Save and review</button>
        </form></section></>}
    </>}
  </>;
}
async function loadProcurement({ a, r, required, tab }) {
    const released = ["closed", "awarded", "cancelled"].includes(r.state), path = "/workspace/rfq/" + r.id;
    const canCompare = released || (r.state === "open" && a.role === "buyer");
    const canAnalyze = released || (r.state === "open" && a.role === "buyer");
    const tabs = ["closed", "awarded"].includes(r.state) ? ["overview", "compare", "analysis", "decision"] : canAnalyze ? ["overview", "compare", "analysis"] : ["overview"];
    const facts = (tab === "overview" && canCompare) || (tab === "compare" && canCompare) || (tab === "analysis" && canAnalyze) || (tab === "decision" && released) ? await reviewFacts(a, r.id) : null;
    const [jobs, sources] = canAnalyze && ["analysis", "decision"].includes(tab) ? await Promise.all([runs(a, r.id), activeSources(a)]) : [[], []];
    const current = jobs.find(j => j.state === "complete" && j.snapshot === facts?.computed.snapshot && JSON.stringify(j.result?.sources) === JSON.stringify(sources));
    const recorded = tab === "decision" ? await callBackend("view", ["award", r.id]) : [];
    const order = recorded.length ? await getOrder(a, r.id) : null;
    return <>
    <nav className="tabs">{tabs.map(t => <Link key={t} aria-current={tab === t ? "page" : undefined} href={path + "?tab=" + t}>{t}</Link>)}</nav>
    {tab === "overview" && <>
      <Requirements r={r} required={required} actions={a.role === "buyer" && r.state === "draft" ? <div className="flow-actions"><button form="rfq-controls" className="primary" name="action" value="publish">Publish RFQ</button><Link className="secondary" href={path + "/edit"}>Edit RFQ</Link></div> : null}/>
      {a.role === "buyer" && ["draft", "open"].includes(r.state) && <section className="panel padded"><h2>RFQ controls</h2>
        <p>{r.received} quotation{r.received === 1 ? "" : "s"} received. Open a quotation below for its full details.</p>
        <form id="rfq-controls" action={changeRfq.bind(null, r.id)} className="form">
          {r.state === "open" && r.accepting && <label>New deadline (IST)<input type="datetime-local" name="deadline"/></label>}
          <label>Reason for extension or cancellation (optional for cancellation)<textarea name="reason"/></label>
          <div className="flow-actions">{r.state === "open" && (r.accepting ? <button className="secondary" name="action" value="extend">Extend</button> : <button className="primary" name="action" value="close">Close and release bids</button>)}<button className="secondary danger" name="action" value="cancel">Cancel RFQ</button></div>
        </form>
      </section>}
      {a.role === "buyer" && <section className="panel padded"><h2>Delete RFQ</h2><p>Remove it from buyer and vendor workspaces. Quotations and audit history remain stored.</p><form action={changeRfq.bind(null, r.id)}><button className="secondary danger" name="action" value="delete">Delete RFQ</button></form></section>}
      <section className="panel padded"><h2>Submitted quotations</h2>
        {!facts?.bids.length ? <p>No quotations have been submitted yet.</p> : facts.bids.map(q => <details className="quotation-details" key={q.id}>
          <summary><span>{q.name}<small>{q.commercial.reference} · Submitted {time(q.submitted)}</small></span><span className="quotation-summary-actions"><b>{money(q.total, q.commercial.currency)}</b><span className="quotation-toggle"><span className="show-label">View details</span><span className="hide-label">Hide details</span><ChevronDown size={18}/></span></span></summary>
          <dl className="facts"><div><dt>Quotation ID</dt><dd>{q.id}</dd></div><div><dt>RFQ version</dt><dd>{q.version}</dd></div><div><dt>Delivery lead time</dt><dd>{q.commercial.delivery} days after PO</dd></div><div><dt>Warranty</dt><dd>{q.commercial.warranty} months</dd></div><div><dt>Payment terms</dt><dd>{q.commercial.payment}</dd></div><div><dt>Quotation Validity Expiry</dt><dd>{q.commercial.validity}</dd></div><div><dt>Exceptions</dt><dd>{q.commercial.exceptions || "None declared"}</dd></div></dl>
          <div className="table-wrap"><table><thead><tr><th>Item</th><th>Quantity</th><th>Unit price</th><th>Tax</th><th>Line total</th></tr></thead><tbody>{q.lines?.map(line => { const item = required.find(value => value.line === line.line); return <tr key={line.line}><td>{item?.item || `Line ${line.line}`}</td><td>{item ? `${Number(item.qty)} ${item.unit}` : "—"}</td><td>{money(line.unit_price, q.commercial.currency)}</td><td>{line.tax_rate}%</td><td>{money(line.total, q.commercial.currency)}</td></tr>; })}</tbody></table></div>
          {q.attachment && <p><a href={"/api/attachments/" + q.attachment}>Download submitted PDF</a></p>}
        </details>)}
      </section>
    </>}
    {tab === "compare" && facts && <section className="panel"><div className="panel-head"><h2>Quote comparison</h2></div>
    {!facts.bids.length ? <div className="empty">No quotations were submitted.</div> : <>
      {facts.computed.currencies.length > 1 && <p className="notice inset">Totals in different currencies are incomparable.</p>}
      <div className="table-wrap"><table><thead><tr><th>Criteria</th>{facts.bids.map(q => <th key={q.id}>{q.name}<small>{q.commercial.reference} · RFQ v{q.version}</small></th>)}</tr></thead><tbody>
        {required.map(l => <tr key={l.line}><td>{l.item}</td>{facts.bids.map(q => { const p = q.lines.find(x => x.line === l.line); return <td key={q.id}>{p ? <>{money(p.total, q.commercial.currency)}<small>{money(p.unit_price, q.commercial.currency)} per {l.unit} · {p.tax_rate}% tax</small></> : "Missing"} </td>; })}</tr>)}
        <tr><th>Total including tax</th>{facts.bids.map(q => <td key={q.id}><b>{money(q.total, q.commercial.currency)}</b></td>)}</tr>
        <tr><th>Price above lowest comparable total</th>{facts.computed.results.map(q => <td key={q.id}>{q.priceAboveLowestPct === null ? "Unavailable" : q.priceAboveLowestPct + "%"}<small>Within the same currency and RFQ lines; not an award ranking</small></td>)}</tr>
        <tr><th>Preliminary checks</th>{facts.computed.results.map(q => <td key={q.id}>{q.preliminaryChecks?.length ? <ul>{q.preliminaryChecks.map(check => <li key={check}>{check}</li>)}</ul> : "No arithmetic, line, validity, warranty, exception, or indicative delivery flags"}</td>)}</tr>
        <tr><th>Lead time</th>{facts.bids.map(q => <td key={q.id}>{q.commercial.delivery} days from PO</td>)}</tr>
        <tr><th>Earliest delivery variance</th>{facts.computed.results.map(q => <td key={q.id}>{q.deliveryVariance > 0 ? q.deliveryVariance + " days late" : q.deliveryVariance === 0 ? "On required date" : Math.abs(q.deliveryVariance) + " days early"}<small>Assumes PO at submission cutoff</small></td>)}</tr>
        <tr><th>Warranty</th>{facts.bids.map(q => <td key={q.id}>{q.commercial.warranty} months</td>)}</tr>
        <tr><th>Payment</th>{facts.bids.map(q => <td key={q.id}>{q.commercial.payment}</td>)}</tr>
        <tr><th>Validity</th>{facts.bids.map(q => <td key={q.id}>{q.commercial.validity}</td>)}</tr>
        <tr><th>Exceptions</th>{facts.bids.map(q => <td key={q.id}>{q.commercial.exceptions || "None declared"}</td>)}</tr>
        <tr><th>Attachment</th>{facts.bids.map(q => <td key={q.id}>{q.attachment ? <a href={"/api/attachments/" + q.attachment}>Download PDF</a> : "—"}</td>)}</tr>
      </tbody></table></div>
    </>}</section>}
    {tab === "analysis" && facts && <LiveAnalysis actor={a} rfqId={r.id} initialJobs={jobs} snapshot={facts.computed.snapshot} sources={sources}>{(jobs, current, pending) => <>
      <section className="panel padded"><div className="panel-head"><h2>Policy analysis</h2>{a.role === "buyer" && <form action={runAnalysis.bind(null, r.id)}><button className="primary" disabled={!facts.bids.length}>Run policy analysis</button></form>}</div>
        {r.state === "open" && <p className="notice">Preliminary analysis. New quotations can change the comparison; rerun analysis after submissions close.</p>}
        <p>Snapshot <code>{facts.computed.snapshot.slice(0, 16)}</code> · {facts.bids.length} submitted quotations</p>
        {pending && <p role="status">Analysis is in progress. Status updates automatically.</p>}
        {!jobs.length && <p>No analysis runs yet.</p>}
      </section>
      {jobs.map(j => <details key={j.id} className="panel padded analysis-dropdown" open={j.id === current?.id}><summary><span className="analysis-heading">Run {j.id.slice(0, 8)} <Badge>{j.state === "complete" && j.id !== current?.id ? "Superseded" : j.state}</Badge></span><span className="quotation-toggle"><span className="show-label">View analysis</span><span className="hide-label">Hide analysis</span><ChevronDown size={18}/></span></summary>
        <p>{time(j.created)} · {j.state === "complete" ? j.result?.retrievalMode : j.mode} · {j.attempts} attempt(s)</p>
        {j.state === "failed" && <p className="notice error">Analysis could not complete. Check service health and queue a new run.</p>}
        {j.state === "complete" && j.result && <>
          <p>{j.result.summary}</p>
          {j.result.verdict && <p className="notice"><b>Final LLM verdict: </b>{j.result.verdict.outcome === "select" ? `${j.result.verdict.vendors[0]?.name} recommended for buyer review.` : j.result.verdict.outcome === "tie" ? `${j.result.verdict.vendors.map(v => v.name).join(" and ")} tied.` : "No selection supported by the available evidence."} <a href={"#verdict-" + j.id} onClick={event => { event.preventDefault(); document.getElementById("verdict-" + j.id)?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>Read the reason</a></p>}
          {j.result.historicalVerdict?.outcome === "suggest" && <p className="notice"><b>Historical vendor suggestion: </b>{j.result.historicalVerdict.vendor.name} is suggested for buyer investigation. <a href={"#historical-verdict-" + j.id} onClick={event => { event.preventDefault(); document.getElementById("historical-verdict-" + j.id)?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>Read the justification</a></p>}
          {j.result.commentary && <div className="notice"><b>Model commentary · {j.result.commentary.model}</b><p>{j.result.commentary.commentary}</p></div>}
          {j.result.providerMode?.includes("fallback") && <p className="notice">{j.result.providerMode}</p>}
          <PolicyEvidence result={j.result}/>
          <AnalysisFindings findings={j.result.findings} bids={j.result.quoteSummaries || facts.bids}/>
          {j.result.historical && <details className="finding analysis-section-dropdown"><summary><b>Historical context</b><span className="quotation-toggle"><span className="show-label">View historical data</span><span className="hide-label">Hide historical data</span><ChevronDown size={18}/></span></summary><p>{j.result.historical.note}</p><p>Records reviewed: {Object.entries(j.result.historical.coverage).map(([name, count]) => `${name}: ${count}`).join(" · ")}</p>
            {j.result.historical.linked && <p>Linked evidence for matching items: {Object.entries(j.result.historical.linked).map(([name, count]) => `${name}: ${count}`).join(" · ")}</p>}
            {j.result.historical.matches.length ? <div className="table-wrap"><table><thead><tr><th>Prior item</th><th>Vendor history</th><th>Unit price</th><th>Linked records</th></tr></thead><tbody>{j.result.historical.matches.map(m => <tr key={m.sourceId}><td>{m.item}<small>{m.category}</small></td><td>{m.vendor || "Unknown"}<small>Risk: {m.vendorRisk || "unknown"} · Quality: {m.vendorQuality || "unknown"}%</small></td><td>{money(m.unitPriceInr, "INR")}</td><td>{m.sourceRefs ? Object.entries(m.sourceRefs).filter(([, refs]) => refs?.length).map(([name, refs]) => `${name}: ${Array.isArray(refs) ? refs.join(", ") : refs}`).join(" · ") : m.sourceId}<small>{m.quotedAt} · GRN: {m.grnInspections?.join(", ") || "none linked"} · Invoice status: {m.invoiceStatuses?.join(", ") || "none linked"}</small></td></tr>)}</tbody></table></div> : <p>No directly matching historical items were found.</p>}
          </details>}
          <div className="finding" id={"verdict-" + j.id}><b>Final LLM verdict</b>{j.result.verdict ? <>
            <Badge>{j.result.verdict.outcome === "select" ? "Recommendation" : j.result.verdict.outcome === "tie" ? "Tie" : "No selection"}</Badge>
            {j.result.verdict.vendors.length > 0 && <p><strong>{j.result.verdict.vendors.map(v => v.name).join(" and ")}</strong>{j.result.verdict.outcome === "tie" ? " are tied for recommendation." : " is recommended for buyer review."}</p>}
            <p>{j.result.verdict.reason}</p><p><small>Provisional comparison of anonymous price and delivery ranks. Technical fit, vendor eligibility, tax treatment, price reasonableness, and approvals still require human verification.</small></p><small>LLM: {j.result.verdict.model} · Human approval is required before an award.</small>
          </> : <p>{j.result.verdictError === "connection" ? "The model service could not be reached for this run. Review the findings and rerun after the connection is restored." : ["procurement-1.4", "procurement-1.5"].includes(j.result.ruleVersion) ? "LLM verdict unavailable for this run. Review the findings and rerun when the model is available." : "This earlier run has no LLM verdict. Run a new analysis to generate one."}</p>}
            <div className="historical-verdict" id={"historical-verdict-" + j.id}><h3>Historical vendor suggestion</h3>
              {j.result.historicalVerdict?.outcome === "suggest" ? <>
                <p><strong>{j.result.historicalVerdict.vendor.name}</strong> is suggested for buyer investigation.</p>
                <p>{j.result.historicalVerdict.reason}</p>
                <p><small>Historical source records: {j.result.historicalVerdict.evidenceIds.join(", ")}. Synthetic past data; confirm current scope, eligibility, pricing, and availability before inviting or selecting this vendor.</small></p>
                <small>LLM: {j.result.historicalVerdict.model}</small>
              </> : j.result.historicalVerdict ? <p>{j.result.historicalVerdict.reason}</p> : <p>{j.result.historicalVerdictError === "connection" ? "The model service could not be reached for the historical suggestion. Rerun analysis after the connection is restored." : "No historical LLM suggestion is available for this run. Run a new analysis to generate one."}</p>}
            </div>
          </div>
          <p><small>Rule version {j.result.ruleVersion} · {j.result.elapsedMs} ms · {j.snapshot.slice(0, 16)}</small></p>
        </>}
      </details>)}
    </>}</LiveAnalysis>}
    {tab === "decision" && facts && <section className="panel padded"><h2>Award decision</h2>
      {recorded.length ? recorded.map(w => <div key={w.run}><Badge>Awarded</Badge><h3>{w.name}</h3><p>{w.rationale}</p><small>{time(w.at)} · Analysis {w.run.slice(0, 8)}</small></div>) :
                !facts.bids.length ? <p>No quotations are available for award.</p> : !current ? <p>Complete a current policy analysis before recording approvals or an award.</p> :
                    <form className="form" action={recordDecision.bind(null, r.id)}>
        <input type="hidden" name="run" value={current.id}/>
        <label>Select quotation<select name="quote" required defaultValue=""><option value="">Choose a quotation</option>{facts.bids.map(q => <option value={q.id} key={q.id}>{q.name} · {money(q.total, q.commercial.currency)} · {approvalText(q)}</option>)}</select></label>
        <label>{a.role === "approver" ? "Approval evidence" : "Award rationale"}<textarea name="reason" required minLength={20} maxLength={2000} placeholder="Include reviewed budget, eligibility, technical scope, conflicts, and any competitive exception."/></label>
        {a.role === "approver" && <><div className="form-grid"><label>Budget available (INR)<input type="number" min="0" step=".01" name="budgetAmount" required/></label><label>Budget snapshot time (IST)<input name="budgetTime" type="datetime-local" required/></label><label>Budget evidence reference<input name="budgetRef" required minLength={3} maxLength={200}/></label></div><label className="confirm-check"><input type="checkbox" name="reviewConfirmed" required/> I checked the policy gates, vendor eligibility, technical scope, conflicts, and any required exception or specialist approvals.</label></>}
        <button className="primary" name="intent" value={a.role === "approver" ? "approval" : "award"}>{a.role === "approver" ? "Record approval" : "Record award"}</button>
      </form>}
      {recorded.length > 0 && (order ? <div className="finding"><h3>Purchase order draft {order.id}</h3><p>{order.payload.vendor} · {money(order.payload.total, order.payload.currency)} · {order.payload.deliveryLocation} · {order.payload.payment}</p>
        <div className="table-wrap"><table><thead><tr><th>Item</th><th>Quantity</th><th>Unit price</th><th>Tax</th><th>Total</th></tr></thead><tbody>{order.payload.lines.map((l, i) => <tr key={i}><td>{l.item}</td><td>{Number(l.qty)} {l.unit}</td><td>{money(l.unitPrice, order.payload.currency)}</td><td>{l.taxRate}%</td><td>{money(l.total, order.payload.currency)}</td></tr>)}</tbody></table></div>
        <p><small>Created {time(order.created)} · Draft only</small></p></div> : a.role === "buyer" && <form action={draftOrder.bind(null, r.id)}><button className="secondary">Generate purchase order draft</button></form>)}
    </section>}
  </>;
}
async function loadRfqPage({ params, searchParams }) {
    const a = await viewer(), { id } = await params, s = await searchParams;
    if (a.role === "vendor" && await vendorState(a) !== "active")
        return <><ApprovalGate onLoad/><Link href="/workspace">Back to RFQs</Link></>;
    const r = await rfq(a, id).catch(() => null);
    if (!r)
        notFound();
    const required = await lines(r);
    const tab = ["overview", "compare", "analysis", "decision", "quote", "review"].includes(s.tab ?? "") ? s.tab : "overview";
    return <><Link className="back" href="/workspace">← RFQ workspace</Link>
    <Title title={r.title} copy={r.id} action={<Badge>{r.state}</Badge>}/><ErrorNotice error={s.error}/>
    {a.role === "vendor" ? <Vendor {...{ a, r, required, tab }}/> : <Procurement {...{ a, r, required, tab }}/>}
  </>;
}

export default asyncView(loadRfqPage);
const Vendor = asyncView(loadVendor);
const Procurement = asyncView(loadProcurement);
