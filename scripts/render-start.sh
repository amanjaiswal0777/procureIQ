#!/bin/sh
set -eu
python -m backend.manage migrate
if [ "${PROCUREIQ_DEMO:-0}" = "1" ]; then
  if [ -n "${PROCUREIQ_DEMO_PASSWORD:-}" ] && [ -n "${PROCUREIQ_DEMO_PROCUREMENT_PASSWORD:-}" ]; then
    python -m backend.manage seed
  else
    echo "Demo accounts were not seeded. Set PROCUREIQ_DEMO_PASSWORD and PROCUREIQ_DEMO_PROCUREMENT_PASSWORD in Render." >&2
  fi
fi
exec python -m uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-10000}"
