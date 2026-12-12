
export function sameOrigin(request) {
    try {
        return new URL(request.headers.get("origin")).host === request.headers.get("host");
    } catch { return false; }
}

// HTTP adapter only: Python owns sessions, SQL, and domain rules.
export async function backendFetch(path, options = {}) {
    let response;
    try {
        response = await fetch(path, {
            ...options, credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(60000),
            headers: { "Content-Type": "application/json", ...options.headers },
        });
    } catch {
        throw new Error("Python backend unavailable. Start npm run backend.");
    }
    if (!response.ok && !options.raw) {
        const error = await response.json().catch(() => ({}));
        throw new Error(typeof error.detail === "string" ? error.detail : "The backend could not complete this request.");
    }
    return options.raw ? response : response.json();
}

function revive(value) {
    if (Array.isArray(value)) return value.map(revive);
    if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([key, item]) => [key,
        ["deadline", "created", "started", "submitted", "at", "budget_as_of"].includes(key) && typeof item === "string" ? new Date(item) : revive(item)]));
    return value;
}

export async function callBackend(operation, args = []) {
    while (args.length && args.at(-1) === undefined) args.pop();
    return revive(await backendFetch("/api/" + operation, { method: "POST", body: JSON.stringify({ args }) }));
}
