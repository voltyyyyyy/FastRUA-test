#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
.venv/bin/hf download Haodong082399/Fast-RUA-27B-RL \
    --revision 5b1079a212feeb20c649c516d46acc64227d5a44 --local-dir checkpoint
.venv/bin/python - <<'PY'
from pathlib import Path
import json
root = Path('checkpoint')
sizes = [49894746016,5740325304]
shards = sorted(set(json.loads((root/'model.safetensors.index.json').read_text())['weight_map'].values()))
if [ (root/p).stat().st_size for p in shards ] != sizes:
    raise SystemExit("Incomplete checkpoint. Run ./download.sh again.")
print("Verified checkpoint shard sizes.")
PY
