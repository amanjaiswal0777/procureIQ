import { asyncView } from "../../../../browser/runtime.jsx";
import { notFound } from "../../../../browser/runtime.jsx";
import { evidence } from "../../../../core/policy.js";
import { Title, viewer } from "../../view.jsx";
async function loadEvidence({ params }) {
    const a = await viewer();
    if (a.role === "vendor")
        notFound();
    const [c] = (await evidence(a, [(await params).id])).chunks;
    if (!c)
        notFound();
    return <><Title title={c.title} copy={c.policy + " · Edition " + c.edition + " · PDF page " + c.page}/>
  <article className="panel padded"><h2>{c.section}</h2><p>{c.body}</p><small>Evidence ID {c.id}</small></article></>;
}

export default asyncView(loadEvidence);
