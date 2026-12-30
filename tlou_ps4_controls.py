#!/usr/bin/env python3
"""Give The Last of Us (PS3, v1.11) the PS4 shoulder-button layout.

Reads your own patch1.psarc and writes a patched copy. The input is never
modified. Needs Python 3.8+ and nothing else.

    python tlou_ps4_controls.py patch1.psarc out/patch1.psarc
"""
import argparse
import os
import re
import shutil
import struct
import sys
import zlib

JOYPAD = "build/main/bin/dc1/joypad.bin"
MESSAGES = "build/main/bin/dc1/messages.bin"
TEXT = re.compile(r"build/main/text1/\d+\.common$")

L1, L2, R1, R2 = 0x100, 0x200, 0x400, 0x800
VIRTUAL_L2 = 0x100000          # what on-foot sprint is bound to
SWAP = {L1: L2, L2: L1, R1: R2, R2: R1}

# DC type tags
T_BUTTONS, T_ARRAY, T_COMMAND, T_MAP = 0x85645135, 0x1ED2E0A2, 0xD56574FE, 0x16094DD2

# Command hashes (CRC-32, poly 04C11DB7, MSB first, init 0, no final xor)
C_L1, C_L2, C_R1, C_R2 = 0x7E7A48B6, 0x73396E6F, 0x01B52F51, 0x0CF60988
C_PREV_PAGE, C_NEXT_PAGE = 0xE9F32781, 0xA4D91661
C_L2_GAMEPLAY = 0xA589D1E5     # same button as "l2", but swapped with gameplay
C_USE_ITEM = 0x83A0DAD9        # same button as "r1", but swapped with gameplay
S_FULLRES = 0x8E6DDF3D         # "|L1| Fullres - |START| Next": a menu, keep as is

EXPECT_BINDINGS, EXPECT_SPRINT, EXPECT_HINTS = 18, 4, 3


class PatchError(Exception):
    pass


def check(ok, why):
    if not ok:
        raise PatchError(why)


def be32(buf, off):
    return struct.unpack_from(">I", buf, off)[0]


class Psarc:
    BLOCK = 65536

    def __init__(self, path):
        self.f = open(path, "rb")
        head = self.f.read(32)
        check(len(head) == 32 and head[:4] == b"PSAR", "not a PSARC archive")
        comp, toc_len, entry, self.count, block, flags = struct.unpack(">4s5I", head[8:32])
        check(comp == b"zlib" and entry == 30 and block == self.BLOCK, "unsupported PSARC variant")
        check(not flags & 4, "encrypted PSARC TOC")
        toc = self.f.read(toc_len - 32)
        self.entries = []
        for i in range(self.count):
            e = toc[i * 30:i * 30 + 30]
            self.entries.append((be32(e, 16), int.from_bytes(e[20:25], "big"),
                                 int.from_bytes(e[25:30], "big")))
        self.sizes_at = 32 + self.count * 30
        table = toc[self.count * 30:]
        self.sizes = struct.unpack(">%dH" % (len(table) // 2), table[:len(table) // 2 * 2])
        self.names = [""] + self.read(0).decode("latin1").split("\n")
        check(len(self.names) == self.count, "manifest does not match the TOC")

    def stored(self, i):
        first, size, _ = self.entries[i]
        n = (size + self.BLOCK - 1) // self.BLOCK
        return [self.sizes[first + j] or self.BLOCK for j in range(n)]

    def read(self, i):
        _, size, off = self.entries[i]
        self.f.seek(off)
        out = bytearray()
        for clen in self.stored(i):
            raw, want = self.f.read(clen), min(self.BLOCK, size - len(out))
            if len(raw) != want or raw[:2] in (b"\x78\xda", b"\x78\x9c", b"\x78\x01"):
                try:
                    raw = zlib.decompress(raw)
                except zlib.error:
                    check(len(raw) == want, "cannot decompress an archive block")
            check(len(raw) == want, "bad archive block length")
            out += raw
        return bytes(out)

    def close(self):
        self.f.close()


def command_buttons(d, cmd):
    """Return [(mask offset, mask)] for a joypad-command struct."""
    check(be32(d, cmd - 4) == T_COMMAND, "unexpected joypad.bin layout")
    ref = be32(d, cmd)
    check(be32(d, ref - 4) == T_BUTTONS, "unexpected joypad.bin layout")
    n, base = be32(d, ref), be32(d, ref + 4)
    return [(base + 12 * i, be32(d, base + 12 * i)) for i in range(n)]


def patch_joypad(data):
    d = bytearray(data)
    swap, sprint = set(), set()
    for o in range(0, len(d) - 11, 4):
        if be32(d, o) != T_BUTTONS:
            continue
        n, base = be32(d, o + 4), be32(d, o + 8)
        check(0 < n < 10 and base + 12 * n <= len(d) and be32(d, base - 4) == T_ARRAY,
              "unexpected joypad.bin layout")
        offs = [base + 12 * i for i in range(n)]
        if set(SWAP) <= {be32(d, x) for x in offs}:
            continue                       # "any button" lists stay as they are
        swap |= {x for x in offs if be32(d, x) in SWAP}
        sprint |= {x for x in offs if be32(d, x) == VIRTUAL_L2}
    check((len(swap), len(sprint)) == (EXPECT_BINDINGS, EXPECT_SPRINT),
          "found %d shoulder / %d sprint bindings, expected %d / %d "
          "(already patched, or not v1.11?)"
          % (len(swap), len(sprint), EXPECT_BINDINGS, EXPECT_SPRINT))

    # Main command map: the one that holds the generic l1/l2/r1/r2 commands.
    slots = None
    for o in range(0, len(d) - 15, 4):
        if be32(d, o) == T_MAP:
            n, k, v = be32(d, o + 4), be32(d, o + 8), be32(d, o + 12)
            if 0 < n < 1000 and k + 4 * n <= len(d) and v + 4 * n <= len(d):
                m = {be32(d, k + 4 * i): v + 4 * i for i in range(n)}
                if {C_L1, C_L2, C_R1, C_R2, C_PREV_PAGE, C_NEXT_PAGE} <= set(m):
                    check(slots is None, "more than one main command map")
                    slots = m
    check(slots is not None, "main command map not found")
    old = {c: be32(d, slots[c]) for c in (C_L1, C_L2, C_R1, C_R2)}
    for c, mask in ((C_L1, L1), (C_L2, L2), (C_R1, R1), (C_R2, R2)):
        b = command_buttons(d, old[c])
        check(len(b) == 1 and b[0][1] == mask, "generic button command is not what was expected")
    check(be32(d, slots[C_PREV_PAGE]) == old[C_L1] and be32(d, slots[C_NEXT_PAGE]) == old[C_R1],
          "page commands are not bound as expected")

    for o in swap:
        struct.pack_into(">I", d, o, SWAP[be32(d, o)])
    for o in sprint:
        struct.pack_into(">I", d, o, L1)

    # Menus keep their buttons: after the swap, the struct that used to mean
    # L2 means L1 and so on, so point the menu commands at the opposite one.
    for c, src in ((C_L1, C_L2), (C_PREV_PAGE, C_L2), (C_L2, C_L1),
                   (C_R1, C_R2), (C_NEXT_PAGE, C_R2), (C_R2, C_R1)):
        struct.pack_into(">I", d, slots[c], old[src])

    # Button labels used only by swapped commands.
    labels = b"\0R1\0L1\0SELECT\0"
    check(d.count(labels) == 1, "button labels not found")
    at = d.index(labels)
    d[at:at + len(labels)] = b"\0R2\0L2\0SELECT\0"
    return bytes(d)


def patch_messages(data):
    """Three hints wait for a generic l2/r1 press; make them follow gameplay."""
    d, hits = bytearray(data), 0
    for o in range(0, len(d) - 3, 4):
        new = {C_L2: C_L2_GAMEPLAY, C_R1: C_USE_ITEM}.get(be32(d, o))
        if new:
            struct.pack_into(">I", d, o, new)
            hits += 1
    check(hits == EXPECT_HINTS, "found %d hint triggers, expected %d" % (hits, EXPECT_HINTS))
    return bytes(d)


def patch_text(data):
    """Swap the |L1| style button icons. Returns (data, number changed)."""
    n = be32(data, 0)
    check(4 + 8 * n <= len(data), "unexpected text file layout")
    strings = {be32(data, 4 + 8 * i): 4 + 8 * n + be32(data, 8 + 8 * i) for i in range(n)}
    keep = strings.get(S_FULLRES, -1)
    keep_end = data.index(b"\0", keep) if keep >= 0 else -1
    changed = 0

    def flip(m):
        nonlocal changed
        if keep <= m.start() < keep_end:
            return m[0]
        changed += 1
        return m[1] + m[2] + (b"2" if m[3] == b"1" else b"1") + m[4]

    return re.sub(rb"([|\[])([LR])([12])([|\]])", flip, data), changed


def deflate(block):
    best = None
    for mem in range(6, 10):
        for strategy in (0, 1):
            c = zlib.compressobj(9, zlib.DEFLATED, 15, mem, strategy)
            z = c.compress(block) + c.flush()
            if best is None or len(z) < len(best):
                best = z
    return best


def build(src, dst):
    check(not os.path.exists(dst), "output already exists: %s" % dst)
    arc = Psarc(src)
    try:
        return build_from(arc, src, dst)
    finally:
        arc.close()


def build_from(arc, src, dst):
    new, icons = {}, 0
    for i, name in enumerate(arc.names):
        if name == JOYPAD:
            new[i] = patch_joypad(arc.read(i))
        elif name == MESSAGES:
            new[i] = patch_messages(arc.read(i))
        elif TEXT.match(name):
            data, n = patch_text(arc.read(i))
            icons += n
            if n:
                new[i] = data
    done = {arc.names[i] for i in new}
    check(JOYPAD in done and MESSAGES in done, "this is not the v1.11 patch1.psarc")

    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    tmp = dst + ".tmp"
    try:
        shutil.copyfile(src, tmp)
        with open(tmp, "r+b") as f:
            for i, data in new.items():
                first, size, off = arc.entries[i]
                check(len(data) == size, "internal error: size changed")
                blocks = [deflate(data[p:p + arc.BLOCK]) for p in range(0, size, arc.BLOCK)]
                check(all(len(b) < arc.BLOCK for b in blocks), "block does not compress")
                if sum(map(len, blocks)) > sum(arc.stored(i)):
                    off = f.seek(0, 2)         # does not fit in place: append it
                    f.seek(32 + 30 * i + 25)
                    f.write(off.to_bytes(5, "big"))
                f.seek(off)
                f.write(b"".join(blocks))
                f.seek(arc.sizes_at + 2 * first)
                f.write(struct.pack(">%dH" % len(blocks), *map(len, blocks)))
        out = Psarc(tmp)                       # read everything back
        try:
            check(out.names == arc.names, "verification failed: file list")
            for i in range(arc.count):
                check(out.read(i) == (new[i] if i in new else arc.read(i)),
                      "verification failed: %s" % arc.names[i])
        finally:
            out.close()
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return len(new), icons


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input", help="your original v1.11 patch1.psarc")
    ap.add_argument("output", help="where to write the patched copy")
    a = ap.parse_args()
    try:
        files, icons = build(a.input, a.output)
    except (PatchError, OSError, struct.error, zlib.error) as e:
        sys.exit("error: %s" % e)
    print("OK: %d files changed, %d button icons swapped, all other files verified identical."
          % (files, icons))


if __name__ == "__main__":
    main()
