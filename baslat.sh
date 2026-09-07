#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ -x .venv/bin/python ]]; then
  ekg_python=.venv/bin/python
else
  ekg_python=python3
fi
echo 'EKG uygulaması: http://127.0.0.1:8000/ — durdurmak için Ctrl+C'
exec "$ekg_python" -m uvicorn api:app --host 127.0.0.1 --port 8000
