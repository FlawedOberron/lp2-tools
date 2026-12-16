#!/usr/bin/env python3
"""LP1 PC message file (MSG1, nativePC/message/mes_*/msg_*.msg) -> numbered lines. Records from 0x40 are 6 bytes:
u16 character, u16 font glyph, u16 width; character 1 ends a message, other codes below 0x20 print as {hex}.
  lp1msg.py FILE.msg"""
import struct, sys
d = open(sys.argv[1], "rb").read()
out, cur = [], []
for i in range(0x40, len(d) - 5, 6):
    c, g, w = struct.unpack_from("<HHH", d, i)
    if c == 1:
        out.append("".join(cur)); cur = []
    elif c == 0x0a or c == 2:
        cur.append(" / ")
    elif c >= 0x20:
        cur.append(chr(c))
    else:
        cur.append("{%x}" % c)
for n, s in enumerate(out):
    print(n, s)
