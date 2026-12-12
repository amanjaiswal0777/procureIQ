import { useState } from "react";
import { Sparkles } from "lucide-react";
export function DraftAssistant({ onApply }) {
    const [notes, setNotes] = useState("");
    const [feedback, setFeedback] = useState("");
    return <details className="draft-helper">
    <summary><Sparkles size={17}/> Draft from buyer notes</summary>
    <label>Paste labeled notes
      <textarea value={notes} onChange={event => setNotes(event.target.value)} maxLength={6000} placeholder={"Title: Chairs for Studio B\nCategory: Furniture\nSpecifications: Adjustable lumbar support\nLine: Mesh task chair | 12 | each"}/>
    </label>
    <button className="secondary" type="button" onClick={() => setFeedback(onApply(notes))}>Fill blank fields</button>
    {feedback && <p role="status">{feedback}</p>}
  </details>;
}
