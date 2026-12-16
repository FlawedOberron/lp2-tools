#!/usr/bin/env python3
"""Particle emitters for a custom map (project.json "effects", the editor's Effect emitters): stock effects placed
at points, as the stock maps place theirs (no xlive mod: the game's own files).

  project.json "effects" = [{"effect": "MAP:PATH", "pos": [x, y, z] (cm), "yaw": degrees, "tilt": [x, z] (degrees),
                             "vanish": 0 | 1, "loop": frames (0: the effect's own)}, ...]
  ("angle": [x, y, z] degrees instead of yaw / tilt also works)

How the game places them: the area's field set (rFieldSet "tool\\SceneBox\\<area>", XFS) lists cFieldSet entries:
mpEffect (an rEffectList), mPosition (vec4, cm), mAngle (vec4, radians: x, y, z), mGroupFlag, mLoopFrame,
mVanishType, mWindUpdateInterval. Desecration has 7 (falling ash), The Great Outdoors 13 (rain sheets, lens flare),
Back to the Island / Frozen Wasteland bubbles. The export used to empty it (lp2clean.fieldset: the base map's own).
An effect list comes from the stock map that has it, with everything it names (textures, models, sub-lists), into
the package's main arc, like the weather (lp2weather.resources).

The catalogue (effects_catalog.json, written by `catalog`): every effect list under effect\\efl_SCR in the stock online
maps' main arcs (the scenery effects: fire, smoke, steam, water, sparks, weather, lens flares), keyed MAP:PATH.
"placed": how many times the stock maps put it in a field set (known to work as a placed effect); the others are
the maps' scenery-list (ScrList) effects, which may follow the camera or need a scheduler (untested as placed).

  lp2effects.py catalog GAME          (re)writes effects_catalog.json
  lp2effects.py deps GAME MAP:PATH    an effect's resources and their size
"""
import copy, json, math, os, re, struct, sys, zlib

import arcx, xfsedit

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(HERE, "effects_catalog.json")
TYPES = arcx.load_types()
NAMES = {"00": "Desecration", "01": "Turbulent Jungle", "02": "Kraftwerk", "03": "The Great Outdoors",
         "04": "Dockyard Battle", "05": "Thunderpeal Precipice", "06": "Dual Complex", "07": "NEOS", "08": "Helix",
         "09": "Friction", "10": "Pirate Fortress", "11": "Back to the Island", "12": "Cube", "15": "Frozen Wasteland"}
TEMPLATE_MAP = "00"   # the field set whose class table and entry layout every export uses (Desecration has entries)


def _arc(game, m):
    return os.path.join(game, "nativePC", "arcXmlTmpPC", f"aArea_ONLINE_{m}.arc")


def _entries(game, m):
    d = open(_arc(game, m), "rb").read()
    out = {}
    for n, th, cs, ds, fl, o in arcx.entries(d):
        out.setdefault(n.lower(), []).append((n, TYPES.get(th, f"0x{th:08x}"), d[o:o + cs] if cs == ds else zlib.decompress(d[o:o + cs])))
    return out


def deps_in(entries, top):
    """{(arc name, class): bytes}: the effect list `top` and everything it names (path strings), from one arc"""
    out, todo = {}, [top.lower()]
    while todo:
        k = todo.pop()
        for n, cls, b in entries.get(k, []):
            if (n, cls) in out:
                continue
            out[(n, cls)] = b
            for s in re.findall(rb"[A-Za-z0-9_\\\-]{4,}", b):
                s = s.decode("latin-1").lower()
                if "\\" in s and s in entries:
                    todo.append(s)
    return out


def resources(game, keys):
    """{(arc name, class): bytes} for every effect key ("MAP:PATH"), each from its own stock map"""
    by_map, out = {}, {}
    for k in keys:
        m, path = k.split(":", 1)
        by_map.setdefault(m, []).append(path)
    for m, paths in sorted(by_map.items()):
        ent = _entries(game, m)
        for path in paths:
            got = deps_in(ent, path)
            if not got:
                raise SystemExit(f"effect {path} not in {_arc(game, m)}")
            out.update(got)
    return out


def _arc_names(path):
    with open(path, "rb") as h:
        head = h.read(8)
        n = struct.unpack_from("<H", head, 6)[0]
        t = h.read(80 * n)
    return {t[80 * i:80 * i + 64].split(b"\0")[0].decode("latin-1").lower() for i in range(n)}


def catalog(game):
    """every complete efl_SCR effect list: all it names is in its own map's arc or always loaded (aPowerOn: the
    shared effect\\efc_tex textures)"""
    items, placed, dropped = [], {}, []
    resident = _arc_names(os.path.join(game, "nativePC", "arcXmlTmpPC", "aPowerOn.arc"))
    for m in NAMES:
        ent = _entries(game, m)
        for n, cls, b in (e for v in ent.values() for e in v):
            if cls == "rFieldSet":
                x = xfsedit.parse(b)
                for s in x["root"].get("mFieldSet", []):
                    for e in s["mpArray"]:
                        r = e["mpEffect"][0]
                        if isinstance(r, list):
                            key = f"{m}:{r[1].lower()}"
                            placed[key] = placed.get(key, 0) + 1
        for n, cls, b in (e for v in ent.values() for e in v):
            if cls == "rEffectList" and n.lower().startswith("effect\\efl_scr\\"):
                got = deps_in(ent, n)
                missing = {s.decode("latin-1").lower() for v in got.values() for s in re.findall(rb"[A-Za-z0-9_\\\-]{4,}", v)
                           if b"\\" in s} - set(ent) - resident
                missing = {s for s in missing if s.startswith(("effect", "model", "sound"))}
                if missing:
                    dropped.append(f"{m}:{n} ({', '.join(sorted(missing)[:3])})")
                    continue
                items.append({"key": f"{m}:{n.lower()}", "map": m, "map_name": NAMES[m], "path": n,
                              "name": n.rsplit("\\", 1)[-1], "files": len(got),
                              "kb": round(sum(len(v) for v in got.values()) / 1024)})
    for it in items:
        it["placed"] = placed.get(it["key"], 0)
    items.sort(key=lambda it: (-min(it["placed"], 1), it["map"], it["name"].lower()))
    json.dump(items, open(CATALOG, "w"), indent=1)
    for d in dropped:
        print(f"left out (names files it can't have): {d}")
    return items


def fieldset(game, emitters):
    """the template map's field set with one entry per emitter (no 2D effects); emitters: project.json "effects" """
    ent = _entries(game, TEMPLATE_MAP)
    b = next(b for v in ent.values() for n, cls, b in v if cls == "rFieldSet")
    x = xfsedit.parse(b)
    fs = x["root"]["mFieldSet"][0]
    tmpl = fs["mpArray"][0]
    items = []
    for em in emitters:
        m, path = str(em["effect"]).split(":", 1)
        e = copy.deepcopy(tmpl)
        x_, y, z = (float(v) for v in em["pos"])
        tilt = em.get("tilt") or [0, 0]   # the editor's: yaw (gizmo) and tilt x / z, degrees
        ax, ay, az = (math.radians(float(v)) for v in (em.get("angle") or [tilt[0], em.get("yaw", 0), tilt[1]]))
        e["mpEffect"] = [["rEffectList", _real_path(game, m, path)]]
        e["mPosition"] = [struct.pack("<4f", x_, y, z, 0.0)]
        e["mAngle"] = [struct.pack("<4f", ax, ay, az, 0.0)]
        e["mGroupFlag"] = [0]
        e["mLoopFrame"] = [float(em.get("loop", 0))]
        e["mVanishType"] = [int(em.get("vanish", 0))]
        e["mWindUpdateInterval"] = [0.0]
        items.append(e)
    fs["mpArray"] = items
    for s in x["root"].get("mE2DSet", []):
        s["mpArray"] = []
    n = [0]

    def ids(o):   # object ids in file order
        o["_id"] = n[0]
        n[0] += 1
        for name, t, _s in x["classes"][o["_cls"]]:
            if t in (1, 2):
                for c in o[name]:
                    ids(c)
    ids(x["root"])
    return xfsedit.write(x)


_real = {}


def _real_path(game, m, path):
    """the arc's own spelling of an effect list path (the catalogue keys are lower case)"""
    if m not in _real:
        _real[m] = {k: v[0][0] for k, v in _entries(game, m).items()}
    return _real[m].get(path.lower(), path)


def main():
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "catalog":
        items = catalog(a[1])
        print(f"{len(items)} effects ({sum(1 for it in items if it['placed'])} placed by the stock maps) -> {CATALOG}")
    elif len(a) == 3 and a[0] == "deps":
        got = resources(a[1], [a[2]])
        for (n, cls), b in sorted(got.items()):
            print(f"{len(b):9d}  {cls:20s} {n}")
        print(f"{len(got)} files, {sum(len(b) for b in got.values()) / 1024:.0f} KB")
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main()
