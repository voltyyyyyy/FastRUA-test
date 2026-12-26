import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

os.chdir(Path(__file__).parent)


def stamp(t):
    cs = round(t * 100)
    return f"0:{cs // 6000:02}:{cs // 100 % 60:02}.{cs % 100:02}"


for name in sys.argv[1:]:
    s = json.load(gzip.open(name + ".json.gz"))
    lines = [
        """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Call,Arial,36,&H00C7EFFF,&H00FFFFFF,&H001E160F,&H001E160F,-1,0,0,0,100,100,0,0,3,11,0,7,32,32,30,1
Style: Result,Arial,36,&H00CEED85,&H00FFFFFF,&H001E160F,&H001E160F,-1,0,0,0,100,100,0,0,3,11,0,7,32,32,30,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"""
    ]

    def label(a, b, text, style="Call"):
        if b > a:
            lines.append(f"Dialogue: 0,{stamp(a)},{stamp(b)},{style},,0,0,0,,{text}")

    calls = [e for e in s["events"] if e["kind"] == "action"]
    results = [e for e in s["events"] if e["kind"] == "executed"]
    if (
        not calls
        or [a["call"] for a in calls] != [r["call"] for r in results]
        or not any(e["kind"] == "success" for e in s["events"])
    ):
        raise ValueError(
            f"{name} did not complete all moves successfully. Inspect the saved events before exporting."
        )
    label(0, calls[0]["time"] - s["start"], "FAST-RUA    /    Awaiting first command")
    for i, (a, r) in enumerate(zip(calls, results)):
        t = a["time"] - s["start"]
        end = r["time"] - s["start"]
        title = f"TOOL CALL  {i + 1:02}    /    move()    /    Arm {a['arm']}    /    {a['grip']}"
        label(t, end, title)
        nxt = (
            calls[i + 1]["time"] - s["start"]
            if i + 1 < len(calls)
            else s["frames"][-1][0] + 1.6
        )
        label(
            end,
            nxt,
            f"RETURN  {i + 1:02}    /    Executed"
            + ("    /    Trial successful" if i + 1 == len(calls) else ""),
            "Result",
        )
    Path(name + ".ass").write_text("\n".join(lines), encoding="utf8")
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            name + "-hd.mp4",
            "-vf",
            "ass=" + name + ".ass",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-movflags",
            "+faststart",
            name + "-labeled.mp4",
        ],
        check=True,
    )
