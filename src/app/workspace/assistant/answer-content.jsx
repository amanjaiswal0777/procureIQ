function inline(text) {
    return text.split(/(\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*)/g).filter(Boolean).map((part, index) => {
        if (part.startsWith("**") && part.endsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
        if (part.startsWith("__") && part.endsWith("__")) return <strong key={index}>{part.slice(2, -2)}</strong>;
        if (part.startsWith("*") && part.endsWith("*")) return <em key={index}>{part.slice(1, -1)}</em>;
        return part.replaceAll("*", "");
    });
}

export function AnswerContent({ answer }) {
    const blocks = [];
    let paragraph = [], items = [];
    const flushParagraph = () => {
        if (paragraph.length) blocks.push(<p key={blocks.length}>{inline(paragraph.join(" "))}</p>);
        paragraph = [];
    };
    const flushList = () => {
        if (items.length) blocks.push(<ul key={blocks.length}>{items.map((item, index) => <li key={index}>{inline(item)}</li>)}</ul>);
        items = [];
    };
    for (const raw of answer.split(/\r?\n/)) {
        const line = raw.trim();
        if (!line) { flushParagraph(); flushList(); continue; }
        const heading = line.match(/^#{1,6}\s+(.+)$/);
        const bullet = line.match(/^[-*]\s+(.+)$/);
        if (heading) { flushParagraph(); flushList(); blocks.push(<h3 key={blocks.length}>{inline(heading[1])}</h3>); }
        else if (bullet) { flushParagraph(); items.push(bullet[1]); }
        else { flushList(); paragraph.push(line); }
    }
    flushParagraph(); flushList();
    return <div className="assistant-answer">{blocks}</div>;
}
