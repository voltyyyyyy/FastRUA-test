#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/harness/harness/src${PYTHONPATH:+:$PYTHONPATH}"
export MUJOCO_GL="${MUJOCO_GL:-egl}"
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
case "${1:-live}" in
    live|capture) program="${1:-live}.py" ;;
    smoke) exec .venv/bin/python smoke.py ;;
    render)
        .venv/bin/python hd.py single dual
        .venv/bin/python labels.py single dual
        exec .venv/bin/python pack_hd.py ;;
    *) echo 'Usage: ./start.sh [smoke|live|capture|render]' >&2; exit 2 ;;
esac
test -s checkpoint/model-00001-of-00002.safetensors && test -s checkpoint/model-00002-of-00002.safetensors || { echo 'Run ./download.sh first' >&2; exit 1; }
exec .venv/bin/python -u "$program"
