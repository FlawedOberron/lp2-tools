#!/usr/bin/env python3
"""Sound emitters for a custom map (project.json "sounds", the editor's Sound emitters): a stock sound played at a point
by the xlive mod (src/mods/sounds.cpp, map.json "sound_emitters").

  project.json "sounds" = [{"sound": "PATH#NO" (the request's path, its entry), "pos": [x, y, z] (cm),
                            "radius": cm (0: anywhere), "loop": bool (default: the wave's own loop),
                            "interval": s, "jitter": s, "id": editor id}, ...]

The game's sounds are requests (rSoundRequest "SREQ" v0x12, Sound\\se\\...): u32 count at 8, then count 0xa0-byte
entries from 0x34 (+0x00 entry no, +0x08 kind: 0 unused, 1 one wave, 4 a random pick (rSoundRandom "DNRS": other
entries with weights), +0x20 low 16 bits: the wave in the package, +0x40 volume (100)); after them the paths of the
package (rSoundPackage "SPAC" v10: RIFF WAVE MS-ADPCM waves, a "smpl" chunk with loops = a looping wave) and the
random file. A map gets a request by carrying it and the files it names in its area arc (lp2mapc add_sounds).

The catalogue (sfx_catalog.json, written by `catalog`): every request whose files are all in one stock archive, with
its used entries ({"no", "kind", "wave", "secs", "loop"}), keyed by the request's path.

  lp2sfx.py catalog GAME                  (re)writes sfx_catalog.json
  lp2sfx.py preview GAME PATH#NO OUT.wav  the entry's wave as 16-bit PCM (ffmpeg); a random pick plays its first choice
  lp2sfx.py info GAME PATH                a request's entries
"""
import json, os, re, struct, subprocess, sys, tempfile, zlib

import arcx

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(HERE, "sfx_catalog.json")
TYPES = arcx.load_types()
REC = 0xA0
GROUPS = {"bg": "Ambience", "om": "Objects", "event": "Events", "mt": "Materials", "ak": "Akrid", "vs": "Vital suits",
          "wp": "Weapons", "hm": "Characters", "id": "Items", "hm_voice": "Voices", "pl_voice": "Voices",
          "vs_voice": "Voices"}


def parse_request(b):
    """{"entries": [{"no", "kind", "wave"}], "names": [paths after the entries]}"""
    if b[:4] != b"SREQ":
        raise ValueError("not a sound request")
    n = struct.unpack_from("<I", b, 8)[0]
    out = []
    for i in range(n):
        o = 0x34 + i * REC
        no, kind = struct.unpack_from("<I", b, o)[0], struct.unpack_from("<I", b, o + 8)[0]
        if kind:
            out.append({"no": no, "kind": kind, "wave": struct.unpack_from("<I", b, o + 0x20)[0] & 0xFFFF})
    tail = b[0x34 + n * REC:]
    names = [s.decode("latin-1") for s in re.findall(rb"[A-Za-z0-9_\\\-\.]{4,}", tail) if b"\\" in s]
    return {"entries": out, "names": names}


def parse_random(b):
    """{entry no: [(entry no, weight), ...]} for a request's random picks, in their order (rSoundRandom "DNRS" v2:
    u32 count at 8, then 0x8c-byte picks)"""
    if b[:4] != b"DNRS":
        return []
    n = struct.unpack_from("<I", b, 8)[0]
    picks = []
    for i in range(n):
        o = 12 + i * 0x8C + 8   # per pick 0x8c bytes: u32 -1, u32 index, 16 (no, weight) pairs, u32
        cur = []
        for k in range(16):
            no, w = struct.unpack_from("<II", b, o + k * 8)
            if w:
                cur.append((no, w))
        picks.append(cur)
    return picks


def waves(spac):
    """[(RIFF WAVE bytes, seconds, loops)] in package order. SPAC v10: u32 version, wave count, ?, ?, header end,
    table, data start (+4..+0x1c); RIFF headers (fmt, data with no payload, smpl) from 0x20; the waves' data back to
    back from the data start, in order."""
    if spac[:4] != b"SPAC":
        return []
    n, data = struct.unpack_from("<I", spac, 8)[0], struct.unpack_from("<I", spac, 0x1C)[0]
    out, o = [], 0x20
    for _ in range(n):
        if spac[o:o + 4] != b"RIFF":
            break
        p, chunks, size, rate, loop = o + 12, [], 0, 1, False
        while p + 8 <= data:
            cid, cs = spac[p:p + 4], struct.unpack_from("<I", spac, p + 4)[0]
            if cid == b"RIFF" or p >= data:
                break
            if cid == b"data":
                size = cs
                p += 8
                continue
            body = spac[p + 8:p + 8 + cs]
            if cid == b"fmt ":
                rate = struct.unpack_from("<I", body, 8)[0] or 1
            elif cid == b"smpl" and cs >= 60:   # a loop record whose end is past its start
                start, end = struct.unpack_from("<II", body, 36 + 8)
                loop = struct.unpack_from("<I", body, 28)[0] > 0 and end > start
            chunks.append(cid + struct.pack("<I", cs) + body + (b"\0" if cs & 1 else b""))
            p += 8 + cs + (cs & 1)
        payload = spac[data:data + size]
        data += size
        body = b"WAVE" + b"".join(chunks) + b"data" + struct.pack("<I", size) + payload
        out.append((b"RIFF" + struct.pack("<I", len(body)) + body, round(size / rate, 2), loop))
        o = p
    return out


def _arcs(game):
    for root, _, fs in os.walk(os.path.join(game, "nativePC")):
        for f in fs:
            if f.endswith(".arc"):
                yield os.path.join(root, f)


def _read(path):
    d = open(path, "rb").read()
    out = {}
    for n, th, cs, ds, fl, o in arcx.entries(d):
        out.setdefault(n.lower(), []).append((n, TYPES.get(th, f"0x{th:08x}"), (d, o, cs, ds)))
    return out


def _data(ref):
    d, o, cs, ds = ref
    return d[o:o + cs] if cs == ds else zlib.decompress(d[o:o + cs])


def deps(entries, path):
    """{(arc name, class): bytes}: the request `path` and the files it names, from one arc (None: incomplete)"""
    got = {}
    reqs = [(n, c, r) for n, c, r in entries.get(path.lower(), []) if c == "rSoundRequest"]
    if not reqs:
        return None
    n, c, r = reqs[0]
    b = _data(r)
    got[(n, c)] = b
    for name in parse_request(b)["names"]:
        hits = [(nn, cc, rr) for nn, cc, rr in entries.get(name.lower(), []) if cc != "rSoundRequest"]
        if not hits:
            return None
        for nn, cc, rr in hits:
            got[(nn, cc)] = _data(rr)
    return got


def _describe(got):
    req = next(b for (n, c), b in got.items() if c == "rSoundRequest")
    spac = next((b for (n, c), b in got.items() if c == "rSoundPackage"), b"")
    rnd = next((b for (n, c), b in got.items() if c == "rSoundRandom"), b"")
    wv = waves(spac)
    r = parse_request(req)
    by_no = {e["no"]: e for e in r["entries"]}
    picks = parse_random(rnd)
    rand_i = 0
    out = []
    for e in r["entries"]:
        q = {"no": e["no"], "kind": e["kind"]}
        if e["kind"] == 1 and e["wave"] < len(wv):
            q.update(wave=e["wave"], secs=wv[e["wave"]][1], loop=wv[e["wave"]][2])
        elif e["kind"] == 4:
            choices = picks[rand_i] if rand_i < len(picks) else []
            rand_i += 1
            q["choices"] = [no for no, w in choices if no in by_no]
            first = by_no.get(q["choices"][0]) if q["choices"] else None
            if first and first["kind"] == 1 and first["wave"] < len(wv):
                q.update(wave=first["wave"], secs=wv[first["wave"]][1], loop=wv[first["wave"]][2])
        out.append(q)
    return out


def catalog(game):
    cat, seen = {}, {}
    arcs = sorted(_arcs(game), key=os.path.getsize)
    for i, a in enumerate(arcs):
        try:
            ent = _read(a)
        except Exception:
            continue
        for key, items in ent.items():
            if key in cat or not any(c == "rSoundRequest" for _, c, _ in items):
                continue
            try:
                got = deps(ent, key)
            except Exception:
                got = None
            if not got:
                continue
            path = next(n for n, c, _ in items if c == "rSoundRequest")
            parts = path.split("\\")
            grp = parts[2].lower() if len(parts) > 3 else "other"
            ents = _describe(got)
            if not ents:
                continue
            cat[key] = {"path": path, "arc": os.path.relpath(a, game), "group": GROUPS.get(grp, grp.upper()),
                        "name": parts[-1], "size": sum(len(b) for b in got.values()), "entries": ents}
        if i % 200 == 0:
            print(f"  {i}/{len(arcs)} archives, {len(cat)} requests", file=sys.stderr)
    json.dump(dict(sorted(cat.items())), open(CATALOG, "w"), indent=0)
    return cat


def load_catalog():
    return json.load(open(CATALOG))


def split_key(sound):
    path, _, no = sound.rpartition("#")
    return path, int(no)


def resources(game, paths):
    """{(arc name, class): bytes} for every request path, each from its catalogue archive"""
    cat = load_catalog()
    by_arc, out = {}, {}
    for p in paths:
        e = cat.get(p.lower())
        if not e:
            raise SystemExit(f"sound {p} is not in sfx_catalog.json")
        by_arc.setdefault(e["arc"], []).append(p)
    for a, ps in sorted(by_arc.items()):
        ent = _read(os.path.join(game, a))
        for p in ps:
            got = deps(ent, p)
            if not got:
                raise SystemExit(f"sound {p}: its files are not all in {a}")
            out.update(got)
    return out


def preview(game, sound, out_wav):
    path, no = split_key(sound)
    got = resources(game, [path])
    spac = next((b for (n, c), b in got.items() if c == "rSoundPackage"), b"")
    entry = next((e for e in _describe(got) if e["no"] == no), None)
    if not entry or "wave" not in entry:
        raise SystemExit(f"{sound}: no wave to preview")
    riff = waves(spac)[entry["wave"]][0]
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.wav")
        open(src, "wb").write(riff)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-acodec", "pcm_s16le", out_wav], check=True)
    return out_wav


def emitters(p, log=print):
    """project.json "sounds" -> map.json "sound_emitters" (the catalogue fills the loop default)"""
    cat, out = None, []
    for s in p.get("sounds") or []:
        if not s.get("sound"):
            continue
        cat = cat or load_catalog()
        path, no = split_key(s["sound"])
        e = cat.get(path.lower())
        ent = next((q for q in (e or {}).get("entries", []) if q["no"] == no), None)
        if not ent:
            log(f"WARNING: sound {s['sound']} is not in the catalogue, left out")
            continue
        loop = s.get("loop")
        if loop is None:
            loop = bool(ent.get("loop"))
        out.append({"request": e["path"], "no": no, "pos": [float(v) for v in s["pos"]],
                    "radius": float(s.get("radius", 3000.0)), "loop": bool(loop),
                    "interval": float(s.get("interval", max(1.0, ent.get("secs", 1.0)))),
                    "jitter": float(s.get("jitter", 0.0))})
    return out


def main():
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "catalog":
        cat = catalog(a[1])
        print(f"{len(cat)} requests, {sum(len(e['entries']) for e in cat.values())} entries -> {CATALOG}")
    elif len(a) == 4 and a[0] == "preview":
        print(preview(a[1], a[2], a[3]))
    elif len(a) == 3 and a[0] == "info":
        e = load_catalog().get(a[2].lower())
        print(json.dumps(e, indent=1) if e else "not in the catalogue")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
