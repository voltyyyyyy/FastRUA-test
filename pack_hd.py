import base64
import gzip
import json
import os
from collections import Counter
from pathlib import Path

os.chdir(Path(__file__).parent)
sessions = {}
for name in ["single", "dual"]:
    s = json.load(gzip.open(name + ".json.gz"))
    for e in s["events"]:
        e["t"] = round(e["time"] - s["start"], 5)
    counts = Counter(e["kind"] for e in s["events"])
    print(name, counts, s["frames"][-1][0])
    assert (
        counts["success"] == 1
        and counts["action"] == counts["executed"] == counts["decision"]
    )
    for a in (e for e in s["events"] if e["kind"] == "action"):
        assert (
            next(
                e["t"]
                for e in s["events"]
                if e["kind"] == "executed" and e["call"] == a["call"]
            )
            >= a["t"]
        )
    sessions[name] = dict(
        events=s["events"],
        frames=[[f[0], f[2]] for f in s["frames"]],
        video=base64.b64encode(Path(name + "-labeled.mp4").read_bytes()).decode(),
    )
out = (
    Path("hd-template.html")
    .read_text(encoding="utf8")
    .replace(
        "DATA_PLACEHOLDER",
        json.dumps(sessions, separators=(",", ":")).replace("</", "<\\/"),
    )
)
Path("sessions-hd.html").write_text(out, encoding="utf8")
