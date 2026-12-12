import React, { useEffect, useState } from "react";
export function navigate(path) { window.history.pushState({}, "", path); window.dispatchEvent(new Event("routechange")); }
export function redirect(path) { navigate(path); }
export function notFound() { throw new Error("Page unavailable."); }
export function useRouter() { return { push: navigate, refresh: () => window.dispatchEvent(new Event("routechange")) }; }
export async function headers() { return new Headers(); }
export function Link({ href, children, ...props }) { return <a href={href} {...props} onClick={e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) { e.preventDefault(); navigate(href); } }}>{children}</a>; }
export default Link;
export function asyncView(load) {
    return function LoadedView(props) {
        const [state, setState] = useState({});
        useEffect(() => { let active = true; load(props).then(node => { if (active) setState({ node }); }).catch(error => { if (active) setState({ error }); }); return () => { active = false; }; }, []);
        if (state.error) return <p className="notice error" role="alert">{state.error.message}</p>;
        return state.node ?? <p role="status">Loading workspace…</p>;
    };
}
