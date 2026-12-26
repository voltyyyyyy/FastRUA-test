"""Exercise the harness and simulated contacts without downloading model weights."""

import gzip
import json
from pathlib import Path

import numpy as np
from rua_harness.runtime.conversation import Conversation

from sim import Lab


def test_scene(dual):
    name = "dual" if dual else "single"
    lab = Lab(dual)
    for _ in range(350):
        lab.step_sim()
    assert lab.m.nu == (34 if dual else 17)
    data = json.load(gzip.open(Path("examples") / (name + ".json.gz")))
    actions = [e for e in data["events"] if e["kind"] == "action"]
    assert len(actions) == (5 if dual else 6)
    # Fixed reference poses remove wall-clock-dependent drift in the two grasps.
    for x, y, z, pitch, i, closed in (
        [
            (0.38, 0, 0.075, 0, 0, 0),
            (0.38, 0, 0.075, 0, 0, 1),
            (0.38, 0, 0.24, 90, 1, 0),
            (0.38, 0, 0.17, 90, 1, 0),
            (0.38, 0, 0.17, 90, 1, 1),
            (0.38, 0, 0.27, 90, 1, 1),
        ]
        if dual
        else [
            (0.38, 0, 0.15, 90, 0, 0),
            (0.38, 0, 0.04, 90, 0, 0),
            (0.38, 0, 0.04, 90, 0, 1),
            (0.38, 0, 0.15, 90, 0, 1),
            (0.38, 0.16, 0.15, 90, 0, 1),
            (0.38, 0.16, 0.05, 90, 0, 1),
            (0.38, 0.16, 0.05, 90, 0, 0),
        ]
    ):
        for _ in lab.dispatch("move", [i, x, y, z, pitch, 0, closed], {}):
            lab.step_sim()
    assert lab.state()["success"], lab.state()
    print(name, lab.state())


if __name__ == "__main__":
    c = Conversation("Smoke test")
    c.user("Observation", [c.picture(np.zeros((32, 32, 3), dtype=np.uint8), "scene")])
    assert c.wire()
    for dual in [False, True]:
        test_scene(dual)
