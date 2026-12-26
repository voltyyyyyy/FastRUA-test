import io
import json
import queue
import re
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import torch
from PIL import Image
from rua_harness.runtime.conversation import Conversation

from sim import Lab, mj

control = queue.Queue()
requests = queue.Queue()
answers = queue.Queue()
state = dict(
    task="Pick & place", status="Starting", world={}, result="Starting", turn=0
)
frame = b""
journal = Path("actions.jsonl")
events = []
lock = threading.Lock()


def emit(kind, **data):
    row = dict(kind=kind, time=time.time(), **data)
    with lock:
        with journal.open("a") as f:
            f.write(json.dumps(row) + "\n")
        events.append(row)


if journal.exists():
    for line in journal.read_text().splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
else:
    for name in ["single.log", "dual-first.log", "dual-pass.log"]:
        if not Path(name).exists():
            continue
        for line in Path(name).read_text(errors="replace").splitlines():
            match = re.match(r"^\d+ (\{.*\}) (\[.*\]) (\d+)", line)
            if match:
                emit(
                    "archived",
                    source=name,
                    raw=match[2],
                    ms=int(match[3]),
                    scene=match[1],
                )


class TokenStream:
    def __init__(self, processor):
        self.tok = processor.tokenizer
        self.prompt = True
        self.ids = []

    def put(self, tokens):
        if self.prompt:
            self.prompt = False
            return
        for item in tokens.flatten().tolist():
            self.ids.append(item)
            emit(
                "token",
                id=item,
                piece=self.tok.convert_ids_to_tokens(item),
                text=self.tok.decode(self.ids, skip_special_tokens=False),
            )

    def end(self):
        pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        if self.headers.get("X-Lab") != "1" or self.path not in [
            "/single",
            "/dual",
            "/pause",
            "/run",
        ]:
            return self.send_error(403)
        control.put(self.path[1:])
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/events?") or self.path == "/actions.jsonl":
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Type",
                "application/json" if "?" in self.path else "application/x-ndjson",
            )
            self.end_headers()
            if "?" in self.path:
                n = self.path.split("?")[-1]
                self.wfile.write(
                    json.dumps(events[int(n) if n.isdecimal() else 0 :][:500]).encode()
                )
            else:
                self.wfile.write(journal.read_bytes())
            return
        if self.path not in ["/", "/state", "/feed"]:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Type",
            {
                "/": "text/html; charset=utf-8",
                "/state": "application/json",
                "/feed": "multipart/x-mixed-replace; boundary=pic",
            }[self.path],
        )
        self.end_headers()
        if self.path == "/":
            return self.wfile.write(Path("index.html").read_bytes())
        if self.path == "/state":
            return self.wfile.write(json.dumps(state).encode())
        try:
            last = None
            while True:
                if frame and frame is not last:
                    last = frame
                    self.wfile.write(
                        b"--pic\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(last)).encode()
                        + b"\r\n\r\n"
                        + last
                        + b"\r\n"
                    )
                time.sleep(0.18)
        except OSError:
            pass


def model():
    try:
        from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration

        state["status"] = "Waiting for checkpoint"
        if len(list(Path("checkpoint").glob("model-*.safetensors"))) < 2:
            raise FileNotFoundError("Run ./download.sh before inference")
        state["status"] = "Loading Fast-RUA 27B-RL"
        processor = AutoProcessor.from_pretrained("checkpoint", local_files_only=True)
        net = Qwen3_5ForConditionalGeneration.from_pretrained(
            "checkpoint",
            device_map={"": 0},
            dtype=torch.bfloat16,
            local_files_only=True,
        ).eval()
        state["status"] = "Model ready"
        while True:
            token, dual, obs, image, history = requests.get()
            t = time.monotonic()
            state["status"] = "Inferring"
            emit(
                "decision",
                task="Cap removal" if dual else "Pick & place",
                turn=len(history) + 1,
                scene=obs,
            )
            goal = (
                "First move open arm 0 to tube center then close there. Arm 0 hold blue tube at z=.075 from side (pitch 0 yaw 0), arm 1 grasp orange cap at z=.17 from above (pitch 90 yaw 0), approach open, descend open, then close then raise cap to z=.27. Both must maintain contact."
                if dual
                else "Pick orange cube and release on green target [0.38,0.16,0.027]. Use arm 0 pitch 90 yaw 0. Open above cube, descend open to z=.04, close at same pose, lift closed to .15, carry closed above target, lower closed to .05, open there."
            )
            conv = Conversation(
                "You are a robot controller. Output only one JSON array [arm,x,y,z,pitch,yaw,closed] with seven numbers. Coordinates absolute world metres, angles degrees, closed=1 or open=0. Never output multiple actions."
            )
            conv.user(
                goal
                + " Hand state [x,y,z,closed]. Current observation "
                + json.dumps(obs)
                + " Previous commands and results: "
                + str(history[-9:]),
                [conv.picture(image, "Live view")],
            )
            msgs = conv.wire()
            for msg in msgs:
                if isinstance(msg["content"], str):
                    msg["content"] = [dict(type="text", text=msg["content"])]
                if isinstance(msg["content"], list):
                    for p in msg["content"]:
                        if p["type"] == "image_url":
                            p.clear()
                            p.update(type="image", image=Image.fromarray(image))
            inp = processor.apply_chat_template(
                msgs,
                add_generation_prompt=True,
                tokenize=True,
                return_dict=True,
                return_tensors="pt",
                enable_thinking=False,
            ).to("cuda:0")
            with torch.inference_mode():
                out = net.generate(
                    **inp,
                    streamer=TokenStream(processor),
                    max_new_tokens=96,
                    do_sample=False,
                )
            raw = processor.decode(
                out[0, inp.input_ids.shape[1] :], skip_special_tokens=True
            ).strip()
            ms = round((time.monotonic() - t) * 1000)
            print(token, obs, raw, ms, flush=True)
            emit("output", raw=raw, ms=ms)
            answers.put((token, raw, ms))
    except Exception as exc:
        emit("error", message=str(exc))
        traceback.print_exc()
        state["status"] = "Model error: " + str(exc)[:180]


def main():
    global frame
    server = ThreadingHTTPServer(("127.0.0.1", 18765), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=model, daemon=True).start()
    dual = False
    token = 0
    running = True
    while True:
        lab = Lab(dual)
        emit("trial", task="Cap removal" if dual else "Pick & place")
        cam = mj.MjvCamera()
        mj.mjv_defaultCamera(cam)
        cam.lookat[:] = [0.38, 0, 0.19] if dual else [0.29, 0.06, 0.20]
        cam.distance = 1.18 if dual else 0.96
        cam.azimuth = 100
        cam.elevation = -28
        state.update(
            task="Cap removal" if dual else "Pick & place",
            turn=0,
            result="In progress",
            command="",
        )
        render = mj.Renderer(lab.m, height=500, width=800)
        start = last = draw = time.monotonic()
        steps = frames = 0
        history = []
        motion = None
        pending = False
        stable = 0
        while True:
            if not control.empty():
                event = control.get()
                token += 1
                pending = False
                emit("control", action=event)
                running = event != "pause"
                if event in ("single", "dual"):
                    dual = event == "dual"
                    render.close()
                    break
                state["result"] = "Running" if running else "Paused"
            if not answers.empty():
                key, raw, ms = answers.get()
                if key == token:
                    pending = False
                    state.update(
                        command=raw,
                        latency=ms,
                        turn=state["turn"] + 1,
                        status="Executing",
                    )
                    try:
                        a = json.loads(re.search(r"\[[^\[\]]+\]", raw).group())
                        if (
                            len(a) != 7
                            or any(type(x) not in (int, float) for x in a)
                            or a[0] not in (0, 1)
                        ):
                            raise ValueError()
                        a[0] = int(a[0])
                        motion = lab.dispatch("move", a, {})
                        emit(
                            "action",
                            arm=a[0],
                            xyz=a[1:4],
                            pitch=a[4],
                            yaw=a[5],
                            grip="Close" if a[6] else "Open",
                        )
                        history.append([a, "ok"])
                    except Exception:
                        emit("rejected", message="Expected seven numeric arguments")
                        history.append(["invalid", "return numeric array"])
                else:
                    emit("discarded", message="Scene or policy changed")
            now = time.monotonic()
            for _ in range(min(50, int((now - last) / 0.002))):
                if motion is not None and running:
                    try:
                        next(motion)
                    except (StopIteration, ValueError) as e:
                        motion = None
                        if isinstance(e, ValueError):
                            history[-1][1] = str(e)
                        emit(
                            "rejected" if isinstance(e, ValueError) else "executed",
                            message=str(e),
                            scene=lab.state(),
                        )
                        state["status"] = "Observing"
                lab.step_sim()
                steps += 1
                last += 0.002
            if now - last > 0.2:
                last = now
            if now - draw >= 0.05:
                draw = now
                render.update_scene(lab.d, camera=cam)
                image = render.render()
                buf = io.BytesIO()
                Image.fromarray(image).resize((560, 350)).save(buf, "JPEG", quality=55)
                frame = buf.getvalue()
                frames += 1
                obs = lab.state()
                state["world"] = obs
                stable = stable + 1 if obs["success"] else 0
                if stable >= 8 and running and motion is None:
                    emit("success", scene=obs)
                    running = False
                    state.update(result="Success", status="Complete")
                    token += 1
                    pending = False
                if (
                    running
                    and motion is None
                    and not pending
                    and not stable
                    and lab.d.time > 0.6
                ):
                    if state["turn"] >= 16:
                        emit("failed", scene=obs)
                        state.update(result="Failed · decision limit", status="Stopped")
                        running = False
                    else:
                        pending = True
                        requests.put((token, dual, obs, image.copy(), history.copy()))
                if now - start >= 1:
                    state.update(
                        hz=round(steps / (now - start)),
                        fps=round(frames / (now - start), 1),
                    )
                    steps = frames = 0
                    start = now
            time.sleep(0.001)


if __name__ == "__main__":
    main()
