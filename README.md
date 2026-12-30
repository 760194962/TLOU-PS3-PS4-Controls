# The Last of Us (PS3): PS4-style controls

[中文说明](README.zh.md)

A small script that gives the PS3 version of *The Last of Us* the shoulder-button
layout of the PS4 version. It edits data in `patch1.psarc`: no EBOOT changes and no
cheat tool. On-screen button prompts are updated to match.

| Action | PS3 original | Patched |
|---|---|---|
| Aim | L1 | L2 |
| Fire, reload, throw, use item | R1 | R2 |
| Sprint, horse gallop | L2 | L1 |
| Listen mode, shoulder swap while aiming | R2 | R1 |
| Backpack pages | L1 / R1 | unchanged |
| Generic menu shoulder buttons (zoom) | L2 / R2 | meant to be unchanged |

## Requirements

- A PS3 that can replace files in `dev_hdd0/game` (custom firmware)
- The game updated to **version 1.11**
- Your own `patch1.psarc`. **No game files are included here**
- Python 3.8 or later

## Usage

1. Copy `/dev_hdd0/game/<TITLE ID>/USRDIR/patch1.psarc` from the console, and keep a backup.
2. Run:

   ```
   python tlou_ps4_controls.py patch1.psarc out/patch1.psarc
   ```

3. Copy `out/patch1.psarc` back over the one on the console.

To undo, restore your backup. The script never changes its input, stops if the data is
not what it expects, and reads the whole result back before finishing.

## Status

Tried on a real PS3 with **NPHA80243 v1.11**. Other regions are untested; the script
refuses to run if the bindings differ. MD5 of the original `patch1.psarc` it was tested
with: `0d6075dd1e018b0b7cf2e8080ae02829`. The patched file's MD5 can vary with your zlib
version, although the unpacked contents are the same.

- [x] Game runs with the patched file
- [x] Backpack pages stay on L1 / R1
- [x] No mismatch noticed between R1 prompts and behaviour
- [ ] Breaking free from a grab (expected: L1)
- [ ] Fast swim (expected: R2)
- [ ] Zoom when viewing documents (expected: L2 / R2)
- [ ] Horse gallop (expected: L1)
- [ ] Left Behind (as DLC)

### Other regions

RPCS3's patch list files these v1.11 releases under the same executable hash, so they
**may** work, but `patch1.psarc` itself has not been compared:

| Type | Title ID | Status |
|---|---|---|
| Digital | NPHA80243 | tested on a real PS3 |
| Digital | NPEA00435, NPUA80960, NPJA00096 | untested |
| Disc | BCES01584, BCES01585, BCUS98174, BCAS20270 | untested |
| Disc | BCJS37010 | untested; its update is a different size, so differences are most likely here |

Trying is low risk: if the bindings differ, the script stops without writing anything. Keep
your backup. Versions other than 1.11 and the standalone *Left Behind* are not supported.

The controls diagram in the options menu is not edited and may show the old layout.
Reports are welcome: please give your title ID, the scene, and which button responded.

## How it works

See [docs/joypad-format.md](docs/joypad-format.md).

## Credits

level3tjg's RPCS3 patch "Swap shoulder button / trigger controls" showed that a swap was
feasible on v1.11. This project uses a different method and none of its code.

Not affiliated with Sony or Naughty Dog. Code is under the [MIT License](LICENSE).
