import { useActionState, useRef, useState } from "react";
import { Plus, X } from "lucide-react";
import { newRfq } from "../../actions.js";
import { DraftAssistant } from "./draft-assistant.jsx";
const emptyFields = {
    title: "", category: "", location: "", delivery: "", warranty: "0", spec: "", terms: "",
};
const emptyLine = { item: "", qty: "", unit: "" };
const maxLines = 30;
const labels = {
    title: "title", category: "category", location: "location", delivery: "delivery",
    warranty: "warranty", specifications: "spec", terms: "terms",
};
export function RfqForm() {
    const [result, action, pending] = useActionState(newRfq, { error: "" });
    const [fields, setFields] = useState(emptyFields);
    const [items, setItems] = useState([{ ...emptyLine, key: 0 }]);
    const nextKey = useRef(1);
    function field(name) {
        return { name, value: fields[name], onChange: (event) => {
                const value = event.target.value;
                setFields(current => ({ ...current, [name]: value }));
            } };
    }
    function item(key, name, value) {
        setItems(current => current.map(line => line.key === key ? { ...line, [name]: value } : line));
    }
    function addItem() {
        const key = nextKey.current++;
        setItems(current => current.length < maxLines ? [...current, { ...emptyLine, key }] : current);
    }
    function applyNotes(notes) {
        const updated = { ...fields };
        const suggested = [];
        let count = 0;
        for (const entry of notes.split(/\r?\n/)) {
            const separator = entry.indexOf(":");
            if (separator < 1)
                continue;
            const label = entry.slice(0, separator).trim().toLowerCase();
            const value = entry.slice(separator + 1).trim();
            if (!value)
                continue;
            if (label === "line") {
                const [item = "", qty = "", unit = ""] = value.split("|").map(part => part.trim());
                if (item)
                    suggested.push({ item, qty, unit });
                continue;
            }
            const key = Object.hasOwn(labels, label) ? labels[label] : undefined;
            if (!key || (updated[key] && !(key === "warranty" && updated.warranty === emptyFields.warranty)))
                continue;
            updated[key] = value;
            count++;
        }
        if (count)
            setFields(updated);
        const linesAreBlank = items.every(line => !line.item && !line.qty && !line.unit);
        if (linesAreBlank && suggested.length) {
            const imported = suggested.slice(0, maxLines).map(line => ({ ...line, key: nextKey.current++ }));
            setItems(imported);
            count += imported.length;
        }
        if (!count)
            return "No blank fields could be filled. Review the form and enter any missing items or quantities.";
        const existingLines = suggested.length && !linesAreBlank ? " Existing items were kept." : "";
        const overflow = linesAreBlank && suggested.length > maxLines ? " Only the first 30 items were added." : "";
        return "Review the suggested fields, quantities, and units before saving." + existingLines + overflow;
    }
    return <form className="panel form wide" action={action}>
    {result.error && <p className="notice error" role="alert">{result.error}</p>}
    <DraftAssistant onApply={applyNotes}/>
    <div className="form-grid">
      <label>Title<input {...field("title")} required minLength={3} maxLength={120}/></label>
      <label>Category<input {...field("category")} required minLength={2} maxLength={80}/></label>
      <label>Delivery location<input {...field("location")} required minLength={2} maxLength={200}/></label>
      <label>Required delivery date<input {...field("delivery")} type="date" required/></label>
      <label>Minimum warranty (months)<input {...field("warranty")} type="number" required min="0" max="600"/></label>
    </div>
    <p className="notice">The quotation submission deadline defaults to 7 days after you save this draft, or 5 pm IST the day before required delivery, whichever comes first. For delivery 15 days away, vendors have 7 days to submit quotations. The RFQ is not deleted when submissions close. You can change the deadline while the RFQ is a draft.</p>
    <label>Technical specifications<textarea {...field("spec")} required minLength={5} maxLength={3000}/></label>
    <label>Supplier-facing terms<textarea {...field("terms")} maxLength={3000}/></label>
    <section className="rfq-items" aria-labelledby="rfq-items-title">
      <h2 id="rfq-items-title">Requested items</h2>
      <p id="quantity-hint">Enter quantities like 12 or 2.5. Put the unit, such as each or kg, in its own field.</p>
      {items.map((line, index) => <fieldset className="rfq-item" key={line.key}>
        <legend>Item {index + 1}</legend>
        <label>Item description<input name="lineItem" value={line.item} onChange={e => item(line.key, "item", e.target.value)} placeholder="Ergonomic mesh chair" required minLength={2} maxLength={250}/></label>
        <label>Quantity<input name="lineQuantity" inputMode="decimal" value={line.qty} onChange={e => item(line.key, "qty", e.target.value)} placeholder="12" required maxLength={14} pattern={"[0-9]{1,10}(\\.[0-9]{1,3})?"} title="Use a number with up to three decimal places, such as 12 or 2.5." aria-describedby="quantity-hint"/></label>
        <label>Unit<select name="lineUnit" value={line.unit} onChange={e => item(line.key, "unit", e.target.value)} required><option value="">Select unit</option>{["pieces", "boxes", "sets", "kg", "grams", "litres", "metres"].map(unit => <option key={unit} value={unit}>{unit}</option>)}</select></label>
        {items.length > 1 && <button className="text-button rfq-remove" type="button" aria-label={"Remove item " + (index + 1)} onClick={() => setItems(current => current.length > 1 ? current.filter(row => row.key !== line.key) : current)}>
          <X size={17}/> Remove
        </button>}
      </fieldset>)}
      <button className="secondary" type="button" onClick={addItem} disabled={items.length >= maxLines}><Plus size={17}/> Add item</button>
    </section>
    <button className="primary" disabled={pending}>{pending ? "Saving…" : "Save RFQ draft"}</button>
  </form>;
}
