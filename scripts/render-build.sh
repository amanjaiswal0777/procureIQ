#!/bin/sh
set -eu
python -m pip install -r backend/requirements.lock.txt
npm ci
npm run build
