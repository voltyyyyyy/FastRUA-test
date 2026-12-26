import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

base = Path(__file__).parent
task = sys.argv[1]
assert task in ["single", "dual"]
p = base / (task + ".tmp")
for i in range(12):
    if p.exists() and zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            assert z.testzip() is None
        p.replace(base / (task + ".zip"))
        print("Verified", task, flush=True)
        break
    offset = p.stat().st_size if p.exists() else 0
    print("Resuming", task, offset, flush=True)
    with p.open("ab") as f:
        subprocess.run(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ServerAliveInterval=7",
                "-o",
                "ServerAliveCountMax=3",
                "-o",
                "ConnectTimeout=20",
                os.environ["RUA_REMOTE"],
                f'cd ~/FastRUA-test || exit 1; file=$(ls -t sessions/{task}-*.zip | head -1); [ -n "$file" ] && tail -c +{offset + 1} "$file"',
            ],
            stdout=f,
        )
    time.sleep(1)

else:
    raise RuntimeError("Recording transfer incomplete")
