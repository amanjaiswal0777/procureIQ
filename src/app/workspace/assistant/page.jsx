import { asyncView } from "../../../browser/runtime.jsx";
import { redirect } from "../../../browser/runtime.jsx";
import { viewer, Title } from "../view.jsx";
import { AgentChat } from "./agent-chat.jsx";

async function loadAssistant() {
    const a = await viewer();
    if (a.role === "vendor") redirect("/workspace");
    return <><Title title="Procurement assistant" copy="Ask about policies, current quotations, and linked historical vendors, RFQs, orders, receipts, or invoices."/><AgentChat /></>;
}

export default asyncView(loadAssistant);
