import gzip
import json
import threading
import time
from pathlib import Path

import live
from sim import Lab, mj

live.events.clear()
live.journal = Path("hd-events.jsonl")
threading.Thread(target=live.model, daemon=True).start()
for i in range(600):
    if live.state["status"] == "Model ready":
        break
    if live.state["status"].startswith("Model error"):
        raise RuntimeError(live.state)
    time.sleep(1)
else:
    raise TimeoutError()
for dual in (False, True):
    task = "dual" if dual else "single"
    lab = Lab(dual)
    cam = mj.MjvCamera()
    mj.mjv_defaultCamera(cam)
    cam.lookat[:] = [0.38, 0, 0.19] if dual else [0.29, 0.06, 0.20]
    cam.distance = 1.18 if dual else 0.96
    cam.azimuth = 100
    cam.elevation = -28
    render = mj.Renderer(lab.m, height=500, width=800)
    history = []
    pending = False
    motion = None
    frames = []
    stable = 0
    live.events.clear()
    t0 = time.time()
    last = t0
    draw = 0
    live.emit("trial", task=task)
    while time.time() - t0 < 100:
        if live.state["status"].startswith("Model error"):
            raise RuntimeError(live.state)
        now = time.time()
        if not live.answers.empty():
            token, raw, ms = live.answers.get()
            pending = False
            try:
                a = json.loads(live.re.search(r"\[[^\[\]]+\]", raw).group())
                assert len(a) == 7 and all(type(x) in (int, float) for x in a)
                a[0] = int(a[0])
                motion = lab.dispatch("move", a, {})
                history.append([a, "ok"])
                live.emit(
                    "action",
                    arm=a[0],
                    xyz=a[1:4],
                    pitch=a[4],
                    yaw=a[5],
                    grip="Close" if a[6] else "Open",
                    tool="move",
                    call=len(history),
                )
            except Exception as e:
                history.append(["invalid", "return numeric array"])
                live.emit("rejected", message=str(e))
        for _ in range(min(50, int((now - last) / 0.002))):
            if motion is not None:
                try:
                    next(motion)
                except (StopIteration, ValueError) as e:
                    motion = None
                    if isinstance(e, ValueError):
                        history[-1][1] = str(e)
                    live.emit(
                        "rejected" if isinstance(e, ValueError) else "executed",
                        message=str(e),
                        scene=lab.state(),
                        call=len(history),
                    )
            lab.step_sim()
            last += 0.002
        if now - last > 0.2:
            last = now
        if now - draw >= 1 / 32:
            draw = now
            obs = lab.state()
            frames.append([round(now - t0, 4), lab.d.qpos.round(7).tolist(), obs])
            stable = stable + 1 if obs["success"] else 0
            if not pending and motion is None:
                if stable >= 12:
                    live.emit("success", scene=obs)
                    break
                if len(history) >= 16:
                    live.emit("failed", scene=obs)
                    break
                if not stable and lab.d.time > 0.6:
                    render.update_scene(lab.d, camera=cam)
                    live.requests.put(
                        (int(dual), dual, obs, render.render().copy(), history.copy())
                    )
                    pending = True
        time.sleep(0.001)
    render.close()
    with gzip.open(task + ".json.gz", "wt") as f:
        json.dump(
            dict(task=task, start=t0, frames=frames, events=live.events),
            f,
            separators=(",", ":"),
        )
    print(task, len(frames), obs, flush=True)
