# Fast-RUA on RM65 and SG100 in MuJoCo

Run a guided single-arm pick-and-place trial and a two-arm cap removal trial. Inspect the video, generated tokens, controller calls and returns together. Everything here controls simulation only.

## Watch the recorded trials

Download [the self-contained HD player](examples/sessions-hd.html) and open it in a browser. It loops the two runs and supports seeking by tool call, viewing token IDs and exporting JSONL. You can also run `python serve.py` from this checkout and open http://127.0.0.1:18766/.

| Trial | Labeled 1080p video | Recorded trajectory and events | Result |
| --- | --- | --- | --- |
| Pick and place | [MP4](examples/single-labeled.mp4) | [Gzip JSON](examples/single.json.gz) | 6 moves, 152 output tokens |
| Dual-arm cap removal | [MP4](examples/dual-labeled.mp4) | [Gzip JSON](examples/dual.json.gz) | 5 moves, 138 output tokens |

These are individual successful runs. They do not establish a success rate. The HD video is rendered from recorded joint and object positions at 30 fps. The original lower-bandwidth recordings are in `examples/*.zip` and `examples/sessions.html`.

## Install on the GPU workstation

The tested machine used Linux x86-64, Python 3.12, PyTorch 2.13.0 with CUDA 13.0, driver 610.57.04 and one RTX PRO 6000 Blackwell with 96 GB of VRAM per process. The BF16 model occupied roughly 53 GiB on that machine. Allow space for the 52 GiB checkpoint, Python environment, pip cache and recordings. Use a CUDA 13 compatible NVIDIA driver and EGL for headless rendering.

On Ubuntu with Python 3.12, install the system dependencies and clone the project on the remote machine.

```bash
sudo apt-get update
sudo apt-get install -y git python3.12-venv libegl1 libgl1 libglfw3 ffmpeg fonts-liberation
git clone https://github.com/voltyyyyyy/FastRUA-test.git
cd FastRUA-test
nvidia-smi
./setup.sh
```

The installer initializes the [Fast-RUA submodule](https://github.com/roboterax/Fast-RUA/tree/e1833be87b76a24d3c88aa76b9a32e22a8a583f8), creates `.venv`, installs the pinned primary packages and runs a CPU physics smoke test. That test sends reference poses through both controllers. It does not require the weights. To repeat it, run `./start.sh smoke`.

## Download the model directly to the remote machine

From the same remote checkout, run the following command. It uses the HF CLI and checks both shard sizes. Rerun it to resume an interrupted download.

```bash
./download.sh
```

The [Fast-RUA-27B-RL model](https://huggingface.co/Haodong082399/Fast-RUA-27B-RL/tree/5b1079a212feeb20c649c516d46acc64227d5a44) is pinned to the revision used in the example trials. The underlying command is

```bash
.venv/bin/hf download Haodong082399/Fast-RUA-27B-RL \
  --revision 5b1079a212feeb20c649c516d46acc64227d5a44 --local-dir checkpoint
```

The public download worked without a token. For higher rate limits, use `.venv/bin/hf auth login` on the workstation. Keep credentials and weights outside Git. Inference loads local files only.

## Run the live agent

```bash
CUDA_VISIBLE_DEVICES=0 ./start.sh live
```

The dashboard binds to the workstation loopback address. Start a tunnel in a separate terminal on your viewing machine, replacing the example destination with your SSH login.

```bash
ssh -N -L 127.0.0.1:18765:127.0.0.1:18765 user@workstation
```

For automatic reconnect on Windows, use `.\tunnel.ps1 -Remote user@workstation`. Open http://127.0.0.1:18765/. Pick and place starts automatically. Select either task to reset and run it again. **Pause policy** suspends command execution while physics keeps running. **Run policy** resumes. Stop the server with Ctrl+C.

The dashboard shows model commands and token IDs, inference latency, physics and render rates, object poses and task outcomes. The MJPEG stream is bandwidth-limited separately. The append-only `actions.jsonl` log is available from the dashboard. Thinking mode is disabled.

## Record and render both tasks

For high-latency links, capture locally on the GPU machine and transfer only the completed recordings. First stop the dashboard with Ctrl+C or assign another free GPU to capture. Each process loads its own checkpoint.

```bash
./start.sh capture
./start.sh render
```

- `capture.py` runs the two trials from scratch. It writes `single.json.gz`, `dual.json.gz` and `hd-events.jsonl` in the checkout. Each frame stores elapsed seconds, MuJoCo qpos and the observed scene. Each event includes a wall-clock timestamp. Copy the two trajectory files elsewhere before repeating capture if you want to keep that run.
- `hd.py` renders the poses with the detailed SG100 meshes. `labels.py` overlays controller calls and results using FFmpeg with libass and libx264. `pack_hd.py` builds the offline player `sessions-hd.html`. The labeled success export requires completed trials. Inspect the saved events for failed attempts.
- To rebuild the included HD example, copy `examples/single.json.gz` and `examples/dual.json.gz` into an empty output location at the checkout root, then run `./start.sh render`. This step needs MuJoCo rendering and FFmpeg but no model weights.
- For the lightweight live-feed recorder, leave the dashboard running and use `.venv/bin/python record.py single` or `.venv/bin/python record.py dual` in another remote shell. Each waits for the current trial and starts a fresh run. The resulting ZIP in `sessions/` contains JPEG frames and session metadata. Run `.venv/bin/python replay.py sessions/FILE.zip` to build a standalone replay. `retrieve.py` optionally resumes an SSH transfer from the default remote checkout at `~/FastRUA-test` using the `RUA_REMOTE` environment variable. Run `python retrieve.py single` and `python retrieve.py dual` on the viewing machine, then `python playlist.py`.

## What the controller measures

The upstream harness supplies its Conversation, Session and pose conversion APIs. This repository provides a custom Transformers inference loop and MuJoCo adapter. It uses simulator state, RGB observations and explicit task instructions including target coordinates and suggested waypoints. Treat the results as guided integration tests. The model emits one numeric command per decision. The adapter dispatches that command to the local `move` tool. The tool labels in the videos refer to these adapter calls.

```text
[arm, x, y, z, pitch, yaw, closed]
[0, 0.38, 0.0, 0.04, 90, 0, 1]
```

Positions are in world metres. Angles are degrees. A grip value of 1 closes the coordinated hand and 0 opens it. The controller checks the workspace, solves inverse kinematics, interpolates arm targets and coordinates the fingers. MuJoCo resolves contact. Each episode allows up to 16 model decisions.

- **Pick and place** requires a contact-supported lift and a settled cube inside the target with the hand open.
- **Cap removal** uses two copies of the RM65-B and right SG100. It adapts the [SkydivetoLab dual-arm task](https://haochengwang23.github.io/SkydivetoLab/tasks.html). A simulated weld releases during a pull when both hands have sufficient contacts. Success requires continued two-hand contact, an elevated cap and a supported tube. This simplified seal does not model screw threads or reproduce the original benchmark physics.
- **Assets** include the combined robot XML, RM65 meshes, SG100 collision hulls and detailed display meshes from the existing teleoperation workspace. Upstream Fast-RUA and checkpoint terms remain with their respective providers.
