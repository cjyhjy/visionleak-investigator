#!/bin/sh
set -eu
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo '请先安装 uv'; exit 1; }
command -v npm >/dev/null || { echo '请先安装 Node 26.7.0 和 npm'; exit 1; }
[ "$(node -v)" = v26.7.0 ] || { echo '请切换到 Node 26.7.0'; exit 1; }
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/.cache/uv}"
uv sync --frozen --extra agent --python 3.12.14
mkdir -p runs
if [ ! -d .deps/visionleak-core ]; then
  .venv/bin/python scripts/assemble_core.py .cache/core.zip
  .venv/bin/python scripts/bootstrap_core.py --archive .cache/core.zip --migrate-runtime --receipt runs/runtime.json
fi
.venv/bin/vli doctor > runs/doctor.json || { cat runs/doctor.json; exit 1; }
exec .venv/bin/python scripts/judge.py "$@"
