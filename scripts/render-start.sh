#!/bin/sh
set -eu
python -m backend.manage migrate
exec python -m uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-10000}"
