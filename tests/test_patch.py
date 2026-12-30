"""Runs on a made-up archive, so no game files are needed."""
import os
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tlou_ps4_controls as t

W = lambda *a: struct.pack(">%dI" % len(a), *a)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def joypad():
    """Tiny file with the same structures and the counts the patcher expects."""
    d = bytearray(b"DC00" + bytes(12))

    def add(b):
        at = len(d)
        d.extend(b)
        return at

    text = add(b"\0\0\0\0R1\0L1\0SELECT\0\0\0") + 3
    while len(d) % 4:
        d.append(0)

    def cmd(*masks):
        arr = add(W(t.T_ARRAY) + b"".join(W(m, 4, 0) for m in masks)) + 4
        btn = add(W(t.T_BUTTONS, len(masks), arr)) + 4
        return add(W(t.T_COMMAND, btn, 0, 0, 0, 0, 0, 0, 0, text, 0, 0, 0)) + 4

    l1, l2, r1, r2 = (cmd(m) for m in (t.L1, t.L2, t.R1, t.R2))
    extra = [cmd(t.L1, t.R1) for _ in range(7)]
    sprint = [cmd(t.VIRTUAL_L2) for _ in range(4)]
    anyb = cmd(1, t.L1, t.L2, t.R1, t.R2)
    m = {t.C_L1: l1, t.C_L2: l2, t.C_R1: r1, t.C_R2: r2, t.C_PREV_PAGE: l1, t.C_NEXT_PAGE: r1,
         0x11: l1, 0x12: r1, 0x13: l2, 0x14: r2, 0x15: sprint[0], 0x16: anyb, 0x17: extra[0], 0x18: 0}
    k, v = add(W(*m)), add(W(*m.values()))
    add(W(t.T_MAP, len(m), k, v))
    return bytes(d)


def text():
    s = [(5, "Hold |L1| + |R1|, [L2] / |R2| L1".encode()), (t.S_FULLRES, b"|L1| Fullres"), (9, b"|L2|")]
    body, idx = b"", b""
    for h, x in s:
        idx += W(h, len(body))
        body += x + b"\0"
    return W(len(s)) + idx + body


def archive(path, files):
    datas = ["\n".join(files).encode()] + list(files.values())
    comp = [[zlib.compress(x[p:p + 65536], 9) for p in range(0, len(x), 65536)] for x in datas]
    sizes = [len(b) for c in comp for b in c]
    toc = 32 + 30 * len(datas) + 2 * len(sizes)
    off, first, ent = toc, 0, b""
    for x, c in zip(datas, comp):
        ent += bytes(16) + W(first) + len(x).to_bytes(5, "big") + off.to_bytes(5, "big")
        first += len(c)
        off += sum(map(len, c))
    with open(path, "wb") as f:
        f.write(b"PSAR" + W(0x10004) + b"zlib" + W(toc, 30, len(datas), 65536, 0) + ent)
        f.write(struct.pack(">%dH" % len(sizes), *sizes) + b"".join(b for c in comp for b in c))


class Test(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.src, self.dst = (os.path.join(self.dir.name, x) for x in ("in.psarc", "out.psarc"))
        self.files = {t.JOYPAD: joypad(), t.MESSAGES: W(1, t.C_L2, t.C_R1, 2, t.C_L2),
                      "build/main/text1/2.common": text() + b"x" * 70000, "other.txt": os.urandom(3000)}

    def tearDown(self):
        self.dir.cleanup()

    def test_build(self):
        archive(self.src, self.files)
        before = zlib.crc32(read(self.src))
        self.assertEqual(t.build(self.src, self.dst), (3, 5))
        self.assertEqual(before, zlib.crc32(read(self.src)))
        a = t.Psarc(self.dst)
        out = {n: a.read(i) for i, n in enumerate(a.names)}
        a.close()
        d = out[t.JOYPAD]
        n, k, v = struct.unpack(">3I", d[-12:])
        got = {t.be32(d, k + 4 * i): t.be32(d, v + 4 * i) for i in range(n)}
        mask = lambda c: [m for _, m in t.command_buttons(d, got[c])]
        want = {t.C_L1: [t.L1], t.C_L2: [t.L2], t.C_R1: [t.R1], t.C_R2: [t.R2],
                t.C_PREV_PAGE: [t.L1], t.C_NEXT_PAGE: [t.R1],
                0x11: [t.L2], 0x12: [t.R2], 0x13: [t.L1], 0x14: [t.R1], 0x15: [t.L1],
                0x16: [1, t.L1, t.L2, t.R1, t.R2], 0x17: [t.L2, t.R2]}
        self.assertEqual({c: mask(c) for c in want}, want)
        self.assertIn(b"Hold |L2| + |R2|, [L1] / |R1| L1\0|L1| Fullres\0|L1|", out["build/main/text1/2.common"])
        self.assertEqual(out[t.MESSAGES], W(1, t.C_L2_GAMEPLAY, t.C_USE_ITEM, 2, t.C_L2_GAMEPLAY))
        self.assertEqual(out["other.txt"], self.files["other.txt"])

    def test_refuses_patched_input(self):
        self.files[t.JOYPAD] = t.patch_joypad(self.files[t.JOYPAD])
        archive(self.src, self.files)
        with self.assertRaises(t.PatchError):
            t.build(self.src, self.dst)
        self.assertEqual(os.listdir(self.dir.name), ["in.psarc"])


if __name__ == "__main__":
    unittest.main()
