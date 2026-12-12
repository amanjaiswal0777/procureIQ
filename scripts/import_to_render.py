"""Import the private source pack from this PC into Render Postgres."""
import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    local = dotenv_values(ROOT / ".env")
    target = local.get("RENDER_DATABASE_URL")
    source = local.get("PROCUREIQ_SOURCE_DIR")
    if not target or not source or not Path(source).is_dir():
        raise SystemExit("Set RENDER_DATABASE_URL and an existing PROCUREIQ_SOURCE_DIR in the local .env file.")
    parts = urlsplit(target)
    if parts.scheme not in ("postgres", "postgresql") or not (parts.hostname or "").endswith(".render.com"):
        raise SystemExit("RENDER_DATABASE_URL must be the External Database URL from Render Postgres > Connect.")
    query = dict(parse_qsl(parts.query))
    query["sslmode"] = "require"
    os.environ["DATABASE_URL"] = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    os.environ["PROCUREIQ_SOURCE_DIR"] = source

    from backend.db import rows
    try:
        before = rows("SELECT count(*) AS n FROM historical")[0]["n"]
    except Exception as exc:
        raise SystemExit(f"Could not connect to the Render database or find its migrated tables ({type(exc).__name__}).") from None
    from backend.import_data import main as import_data
    sys.argv = [sys.argv[0], "import"]
    import_data()
    after = rows("SELECT count(*) AS n FROM historical")[0]["n"]
    policies = rows("SELECT count(*) AS n FROM policy_chunk")[0]["n"]
    print(f"Render import verified: historical records {before} -> {after}; policy chunks {policies}.")


if __name__ == "__main__":
    main()
