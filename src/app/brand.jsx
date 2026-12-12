import Link from "../browser/runtime.jsx";

const logo = document.querySelector('link[rel="icon"]').href;

export function Brand({ href = "/" }) {
    return <Link href={href} className="brand"><img className="brand-logo" src={logo} alt="" width="42" height="42"/>Procure<b>IQ</b></Link>;
}
