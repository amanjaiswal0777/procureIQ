import { asyncView } from "../../../browser/runtime.jsx";
import Link from "../../../browser/runtime.jsx";
import { redirect } from "../../../browser/runtime.jsx";
import { Title, viewer } from "../view.jsx";
import { RfqForm } from "./rfq-form.jsx";
async function loadNew() {
    if ((await viewer()).role !== "buyer")
        redirect("/workspace");
    return <>
    <Link className="back" href="/workspace">← RFQ workspace</Link>
    <Title title="Create RFQ" copy="Define the requirements and save the RFQ as a draft."/>
    <RfqForm />
  </>;
}

export default asyncView(loadNew);
