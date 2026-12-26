import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from display_scene import mj, scene

os.chdir(Path(__file__).parent)
for task in sys.argv[1:]:
    s = json.load(gzip.open(task + ".json.gz"))
    f = s["frames"]
    print(task, f[-1][2], len(f), flush=True)
    m = scene(task == "dual", hd=True)
    d = mj.MjData(m)
    cam = mj.MjvCamera()
    mj.mjv_defaultCamera(cam)
    cam.lookat[:] = [0.38, 0, 0.19] if task == "dual" else [0.27, 0.06, 0.19]
    cam.distance = 1.10 if task == "dual" else 0.95
    cam.azimuth = 104
    cam.elevation = -24
    t = np.array([x[0] for x in f])
    with mj.Renderer(m, height=1080, width=1920) as r:
        proc = subprocess.Popen(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pixel_format",
                "rgb24",
                "-video_size",
                "1920x1080",
                "-framerate",
                "30",
                "-i",
                "-",
                "-vcodec",
                "libx264",
                "-crf",
                "16",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                task + "-hd.mp4",
            ],
            stdin=subprocess.PIPE,
        )
        for n in range(int((t[-1] + 1.6) * 30)):
            i = np.searchsorted(t, n / 30).clip(0, len(f) - 1)
            d.qpos[:] = f[i][1]
            mj.mj_forward(m, d)
            r.update_scene(d, camera=cam)
            rgb = r.render()
            proc.stdin.write(rgb.tobytes())
        proc.stdin.close()
        assert proc.wait() == 0
    print(task, "rendered", flush=True)
