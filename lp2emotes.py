#!/usr/bin/env python3
"""LP2 emotes ("Custom Appeal"): the stock catalogue, and the per-frame flags of a motion (hand poses and more).

  lp2emotes.py table GAME OUT.json     the 120 stock emotes: id, motion, names, category (from the DX11 exe + MsgMyPage)
  lp2emotes.py flags BANK.lmt INDEX    a motion's flag runs (block 0), decoded

Catalogue (DX11 Steam exe; notes/emotes-plan.md has the code addresses):
  emote id 0-119 (u8; 0x77 is the last, checks are "< 0x78") -> motion number from an 8-byte table at 0x15234d0:
  u16 motion, u16 0, u32 a Japanese description string. Motion 0x7NN = bank hmf8_7000, slot NN (0x40-0xdb used).
  Emotes 0x53-0x56 loop (FUN_00c56970). Seven categories (MsgMyPage 255-261), emote counts 25 15 13 17 19 16 15 in
  id order; an emote's name is MsgMyPage 267 + id. Owned emotes: 128 bits in the save (sGame +0x509c8, MSB first).
  Each player equips 8 (cPlayer +0x49c, u8 ids).

Motion flags (LMT v0x38 motion header, 0x150 bytes): four blocks at +0x30, +0x78, +0xc0, +0x108, each u16 remap[32],
u32 count, u32 offset -> count x (u32 bits, u32 frames): runs that add up to the motion's frames. Block 0 holds the
states below (names from the exe's debug table, DX11 0x9b48b0); block 2 one-frame pulses (sounds / effects, ids via
its remap). "LEFT" / "RIGHT" are the game's: its left hand is the character tool's +X hand (groups 201, 203-207).
"""
import json, os, struct, sys

FLAGS = {
    0x10000: "SHOOT", 0x20000: "TARGET_CURSOR", 0x40000: "COUNTER", 0x80000: "GOODJOB_TIMING",
    0x100000: "OPEN_RIGHT_HAND", 0x200000: "GOODJOB_LEFT_HAND", 0x400000: "OPEN_LEFT_HAND",
    0x800000: "FIST_LEFT_HAND", 0x1000000: "VICTORY_LEFT_HAND", 0x2000000: "POINT_LEFT_HAND",
    0x4000000: "WEAPON_DISP_OFF", 0x8000000: "BLEND_CUT", 0x10000000: "CANCEL_LV4", 0x20000000: "CANCEL_LV3",
    0x40000000: "CANCEL_LV2", 0x80000000: "CANCEL_LV1",
}
# the character tool's hand groups: -X hand (game right) 200 grip / 202 open; +X hand (game left) 201 grip, 203 open,
# 204 fist, 205 peace, 206 point, 207 thumb
RIGHT_OPEN = 0x100000
LEFT_POSES = [(0x200000, "Thumb", 207), (0x400000, "Open", 203), (0x800000, "Fist", 204), (0x1000000, "Peace", 205),
              (0x2000000, "Point", 206)]
HAND_MASK = 0x3F00000
WEAPON_OFF = 0x4000000

EXE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unpack", "LP2DX11.exe.unpacked.exe")
TABLE_VA, COUNT = 0x15234D0, 120
CAT_COUNTS = (25, 15, 13, 17, 19, 16, 15)
CAT_MSG, NAME_MSG = 255, 267
BLOCKS = (0x30, 0x78, 0xC0, 0x108)


def hands(bits):
    """block 0 bits -> (-X hand group, +X hand group, weapon hidden)"""
    left = next((g for b, _, g in LEFT_POSES if bits & b), 201)
    return (202 if bits & RIGHT_OPEN else 200), left, bool(bits & WEAPON_OFF)


def flag_runs(b, o, block=0):
    """motion at offset o -> [(bits, frames)] of a flag block"""
    cnt, eo = struct.unpack_from("<II", b, o + BLOCKS[block] + 0x40)
    return [struct.unpack_from("<II", b, eo + 8 * k) for k in range(cnt)] if eo else []


def per_frame(runs, frames):
    out = []
    for bits, n in runs:
        out += [bits] * n
    return (out + [out[-1] if out else 0] * frames)[:frames]


def _va_off(exe, va):
    pe = struct.unpack_from("<I", exe, 0x3C)[0]
    n, opt = struct.unpack_from("<H", exe, pe + 6)[0], struct.unpack_from("<H", exe, pe + 20)[0]
    for i in range(n):
        o = pe + 24 + opt + i * 40
        vs, rva, rs, ro = struct.unpack_from("<IIII", exe, o + 8)
        if 0x400000 + rva <= va < 0x400000 + rva + max(vs, rs):
            return va - 0x400000 - rva + ro
    raise ValueError(hex(va))


def messages(path):
    """rFlashMessage -> {language: [texts]}"""
    f = open(path, "rb").read()
    at = 12 + struct.unpack_from("<I", f, 8)[0] + 1
    out = {}
    while at + 8 <= len(f):
        lang, cnt = struct.unpack_from("<II", f, at)
        at += 8
        msgs = []
        for _ in range(cnt):
            n = struct.unpack_from("<I", f, at)[0]
            msgs.append(f[at + 4:at + 4 + n].decode("utf8", "replace"))
            at += 4 + n + 1
        out[lang] = msgs
    return out


def table(game):
    import arcx
    exe = open(EXE, "rb").read()
    arc = open(os.path.join(game, "nativePC", "arcLp2Xml", "ID_FCORE_SK_PC.arc"), "rb").read()
    msg = None
    for name, th, cs, ds, fl, o in arcx.entries(arc):
        if name.lower().endswith("msgmypage"):
            import zlib
            raw = arc[o:o + cs] if cs == ds else zlib.decompress(arc[o:o + cs])
            import tempfile
            with tempfile.NamedTemporaryFile(delete=False) as t:
                t.write(raw)
            msg = messages(t.name)
            os.unlink(t.name)
            break
    en, jp = msg[1], msg[0]
    cats, emotes, first = [], [], 0
    for c, n in enumerate(CAT_COUNTS):
        cats.append(dict(id=c, msg=CAT_MSG + c, name=en[CAT_MSG + c], name_jp=jp[CAT_MSG + c], first=first, count=n))
        first += n
    base = _va_off(exe, TABLE_VA)
    for i in range(COUNT):
        motion, _, p = struct.unpack_from("<HHI", exe, base + 8 * i)
        so = _va_off(exe, p)
        desc = exe[so:exe.index(b"\0", so)].decode("cp932", "replace").strip("『』")
        cat = next(c["id"] for c in cats if c["first"] <= i < c["first"] + c["count"])
        emotes.append(dict(id=i, motion=motion, bank="hmf8_%x000" % (motion >> 8), slot=motion & 0xFF,
                           name=en[NAME_MSG + i], name_jp=jp[NAME_MSG + i], desc_jp=desc, category=cat,
                           loop=0x53 <= i <= 0x56))
    return dict(categories=cats, emotes=emotes)


def main():
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "table":
        t = table(a[1])
        json.dump(t, open(a[2], "w"), ensure_ascii=False, indent=1)
        print(f"{len(t['emotes'])} emotes, {len(t['categories'])} categories -> {a[2]}")
    elif len(a) == 3 and a[0] == "flags":
        b = open(a[1], "rb").read()
        o = struct.unpack_from("<I", b, 8 + 4 * int(a[2], 0))[0]
        f = 0
        for bits, n in flag_runs(b, o):
            names = [v for k, v in FLAGS.items() if bits & k]
            print(f"frames {f}-{f + n - 1}: {bits:#010x} {' '.join(names)}")
            f += n
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
