import mujoco as mj
import numpy as np
from rua_harness.benches.pose import rotation_of
from rua_harness.runtime.session import Session
from scipy.optimize import least_squares

from display_scene import scene


class Lab(Session):
    def __init__(self, dual):
        super().__init__({})
        self.dual = dual
        self.m = m = scene(dual)
        self.d = d = mj.MjData(m)
        self.arms = 1 + int(dual)
        self.closed = [False] * self.arms
        self.lifted = False
        self.openhand = np.radians([90, -149, 0, 0, 0, 0, 0, 0, -179, 0, 0])
        self.grip = np.radians([90, -48, 55, 0, 78, 55, -78, 55, -179, 78, 55])
        for i in range(self.arms):
            j = 17 * i
            d.qpos[j : j + 17] = np.r_[[0, -0.6, -1.4, 0, -1.14, 0], self.openhand]
            d.qpos[j : j + 6] = (
                self.ik(i, [0.28, 0, 0.075], 0, 0)[0]
                if dual and i == 0
                else self.ik(i, [0.23 + 0.30 * i, 0, 0.25], 90, 0)[0]
            )
        d.ctrl[:] = d.qpos[: m.nu]
        mj.mj_forward(m, d)

    def palm(self, i):
        return ("B_" if i else "") + "sg100_base_link"

    def tcp(self, d, i):
        b = d.body(self.palm(i))
        r = b.xmat.reshape(3, 3)
        return b.xpos + r @ np.array([0, -0.115, 0.080]), r

    def ik(self, i, xyz, pitch, yaw):
        m = self.m
        test = mj.MjData(m)
        j = i * 17
        test.qpos[:] = self.d.qpos
        target = rotation_of(pitch, yaw, 90 if pitch < 45 else 0)[
            :, [1, 0, 2]
        ] * np.array([1, -1, 1])
        if i:
            target = rotation_of(0, 180, 0) @ target

        def err(q):
            test.qpos[j : j + 6] = q
            mj.mj_kinematics(m, test)
            p, r = self.tcp(test, i)
            return np.r_[p - xyz, 0.10 * (r - target).flatten()]

        bounds = m.jnt_range[j : j + 6].T
        best = None
        for seed in [
            test.qpos[j : j + 6].copy(),
            [0, 1, 1, 0, 1, 0],
            [3, -1, -1, 0, -1, 0],
            [0, -1, 1, 0, 2, 0],
        ]:
            res = least_squares(err, np.clip(seed, *bounds), bounds=bounds, max_nfev=90)
            if best is None or res.cost < best.cost:
                best = res
            if best.cost < 1e-7:
                break
        return best.x, float(np.linalg.norm(best.fun))

    def dispatch(self, name, args, kwargs):
        i, x, y, z, pitch, yaw, close = args
        if (
            name != "move"
            or i not in range(self.arms)
            or not np.isfinite(args).all()
            or close not in (0, 1)
        ):
            raise ValueError("invalid command")
        if not (
            0.1 < x < 0.68 and abs(y) < 0.38 and 0.015 <= z < 0.48 and 0 <= pitch <= 110
        ):
            raise ValueError("workspace")
        q, e = self.ik(i, [x, y, z], pitch, yaw)
        if e > 0.025:
            raise ValueError(f"IK error {e:.3f}")
        j = i * 17
        start = self.d.ctrl[j : j + 17].copy()
        end = np.r_[q, self.grip if close else self.openhand]
        if close and not self.closed[i] and np.linalg.norm(start[:6] - q) > 0.025:
            for k in range(400):
                t = min(1, (k + 1) / 260)
                self.d.ctrl[j : j + 6] = start[:6] + (q - start[:6]) * t * t * (
                    3 - 2 * t
                )
                yield
            start[:6] = q
        self.closed[i] = bool(close)
        if self.dual and i == 1:
            self.pulling = close and z > 0.20
        n = max(250, int(np.max(abs(end - start)) * 380))
        for k in range(n + 150):
            t = min(1, (k + 1) / n)
            self.d.ctrl[j : j + 17] = start + (end - start) * t * t * (3 - 2 * t)
            yield

    def contacts(self, name, i):
        m, d = self.m, self.d
        ids = set()
        for c in d.contact:
            a, b = m.geom_bodyid[c.geom]
            if b == m.body(name).id:
                a, b = b, a
            if (
                a == m.body(name).id
                and m.body(self.palm(i)).id <= b < m.body(self.palm(i)).id + 12
            ):
                ids.add(int(b))
        return len(ids)

    def step_sim(self):
        m, d = self.m, self.d
        mj.mj_step(m, d)
        if self.dual:
            if (
                d.eq_active[0]
                and getattr(self, "pulling", False)
                and all(self.closed)
                and self.contacts("tube", 0) >= 2
                and self.contacts("cap", 1) >= 2
                and self.tcp(d, 1)[0][2] > 0.18
            ):
                d.eq_active[0] = 0
        elif d.body("cube").xpos[2] > 0.067 and self.contacts("cube", 0) >= 2:
            self.lifted = True

    def state(self):
        d = self.d
        pos = lambda k: d.body(k).xpos.round(4).tolist()
        s = {k: pos(k) for k in (["tube", "cap"] if self.dual else ["cube"])}
        for i in range(self.arms):
            s["hand" + str(i)] = self.tcp(d, i)[0].round(4).tolist() + [
                int(self.closed[i])
            ]
        if self.dual:
            s["sealed"] = bool(d.eq_active[0])
            s["success"] = bool(
                not s["sealed"]
                and s["cap"][2] > 0.23
                and s["tube"][2] > 0.065
                and self.contacts("tube", 0) >= 2
                and self.contacts("cap", 1) >= 2
            )
        else:
            x, y, z = s["cube"]
            s["lifted"] = self.lifted
            s["success"] = bool(
                self.lifted
                and not self.closed[0]
                and abs(x - 0.38) < 0.033
                and abs(y - 0.16) < 0.033
                and z < 0.031
                and np.linalg.norm(d.qvel[-6:]) < 0.03
            )
        return s


if __name__ == "__main__":
    for dual in [False, True]:
        lab = Lab(dual)
        print(lab.state(), lab.d.qpos[:6], lab.m.nu)
        for _ in range(500):
            lab.step_sim()
        print(lab.state(), lab.ik(0, [0.38, 0, 0.035], 90, 0))
