import xml.etree.ElementTree as E
from copy import deepcopy
from pathlib import Path

import mujoco as mj


def scene(dual, hd=False):
    root = E.parse("robot.xml").getroot()
    for mesh in root.iter("mesh"):
        if hd and "sg100/" in mesh.get("file"):
            mesh.set("file", mesh.get("file").replace("meshes_mujoco/", "visual/"))
        mesh.set(
            "file", str(Path(mesh.get("file").replace("../../", "assets/")).resolve())
        )
    root.find("option").attrib.update(
        gravity="0 0 -9.81", cone="elliptic", impratio="10"
    )
    w = root.find("worldbody")
    for b in w.iter("body"):
        b.set("gravcomp", "1")
    for g in w.iter("geom"):
        g.attrib.update(contype="2", conaffinity="1", friction="1.8 .005 .001")
    if dual:
        a = root.find("actuator")
        second = E.SubElement(w, "body", pos=".76 0 0", quat="0 0 0 1")
        for src, dst in [(w, second), (a, a)]:
            for child in list(src):
                if child is second:
                    continue
                copy = deepcopy(child)
                for el in copy.iter():
                    for k in ("name", "joint", "body"):
                        if k in el.attrib:
                            el.set(k, "B_" + el.get(k))
                dst.append(copy)
    E.SubElement(root, "visual").append(
        E.Element(
            "global",
            offwidth="1920" if hd else "960",
            offheight="1080" if hd else "600",
        )
    )
    w.append(
        E.Element("light", pos=".3 -.4 1.2", dir="0 .25 -1", diffuse=".85 .85 .85")
    )
    w.append(E.Element("geom", type="plane", size="1 1 .1", rgba=".17 .23 .30 1"))

    def obj(name, z, size, color, kind="cylinder"):
        body = E.SubElement(w, "body", name=name, pos=f".38 0 {z}")
        E.SubElement(body, "freejoint")
        E.SubElement(
            body,
            "geom",
            type=kind,
            size=size,
            rgba=color,
            mass=".045",
            friction="1.6 .003 .001",
        )

    if dual:
        obj("tube", 0.075, ".025 .075", ".2 .72 .95 1")
        obj("cap", 0.17, ".032 .02", "1 .45 .09 1")
        E.SubElement(
            E.SubElement(root, "equality"),
            "weld",
            name="seal",
            body1="tube",
            body2="cap",
        )
    else:
        obj("cube", 0.027, ".027 .027 .027", "1 .38 .05 1", "box")
        E.SubElement(
            w,
            "site",
            type="box",
            pos=".38 .16 .001",
            size=".06 .06 .001",
            rgba=".12 .95 .65 .6",
        )
    return mj.MjModel.from_xml_string(E.tostring(root, encoding="unicode"))
