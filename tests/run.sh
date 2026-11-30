#!/bin/sh
# Runs all tests in Docker. Set TEND_URL to test a published site instead of a local server.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$ROOT/tests/.out"
exec docker run --rm --ipc=host \
  -e TEND_URL="${TEND_URL:-}" -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$ROOT:/repo:ro" -v "$ROOT/tests/.out:/repo/tests/.out" -w /repo \
  mcr.microsoft.com/playwright/python:v1.49.0-noble \
  sh -c 'python -c "import playwright" 2>/dev/null || pip install -q --disable-pip-version-check --root-user-action=ignore playwright==1.49.0; exec python tests/run.py'
