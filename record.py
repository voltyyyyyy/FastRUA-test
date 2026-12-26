import json
import sys
import time
import urllib.request as u
import zipfile
from pathlib import Path

url = "http://127.0.0.1:18765/"
task = sys.argv[1] if len(sys.argv) > 1 else "dual"
assert task in ("single", "dual")


def state():
    return json.load(u.urlopen(url + "state", timeout=5))


while state()["result"] == "In progress":
    time.sleep(0.5)
folder = Path("sessions")
folder.mkdir(exist_ok=True)
name = folder / (task + time.strftime("-%Y%m%d-%H%M%S") + ".zip")
journal = Path("actions.jsonl")
offset = journal.stat().st_size
start = time.time()
u.urlopen(
    u.Request(url + task, headers={"X-Lab": "1"}, method="POST"), timeout=5
).close()
frames = []
last = None
with (
    zipfile.ZipFile(name, "w", zipfile.ZIP_DEFLATED) as z,
    u.urlopen(url + "feed", timeout=15) as r,
):
    while time.time() - start < 150:
        if r.readline().strip() != b"--pic":
            break
        r.readline()
        size = int(r.readline().split(b":")[1])
        r.readline()
        frame = r.read(size)
        r.readline()
        stamp = time.time()
        s = state()
        if (
            s["task"] != ("Cap removal" if task == "dual" else "Pick & place")
            or stamp - start < 0.35
        ):
            continue
        if frame != last:
            key = str(len(frames)) + ".jpg"
            z.writestr(key, frame)
            last = frame
        frames.append([stamp, key, s])
        if s["result"] in ("Success", "Failed · decision limit") or s[
            "status"
        ].startswith("Model error"):
            break
    with journal.open("rb") as f:
        f.seek(offset)
        events = [json.loads(x) for x in f if x.strip()]
    z.writestr(
        "session.json", json.dumps(dict(start=start, frames=frames, events=events))
    )
print(name, len(frames), len(events), s, flush=True)
Path("latest-session").write_text(str(name))
