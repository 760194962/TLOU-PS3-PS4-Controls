# Notes on `joypad.bin` (v1.11)

`patch1.psarc` holds `build/main/bin/dc1/joypad.bin`, a compiled Naughty Dog DC file that
maps named commands to buttons. All values are big-endian 32-bit words and pointers are
file offsets. Names marked "guessed" were recovered by hashing word combinations and are
not confirmed.

## Structures

Each structure is preceded by a type tag; pointers point just after the tag.

| Tag | Contents |
|---|---|
| `16094DD2` | map: count, pointer to keys (command hashes), pointer to values (command structs) |
| `D56574FE` | command: pointer to buttons, "all buttons" flag, ..., label (+0x20), blocking commands (+0x24) |
| `85645135` | button list: count, pointer to elements |
| `1ED2E0A2` | array data; a button element is mask, mode, float |

Mode appears to be 2 = held, 4 = pressed, 8 = released or tapped.

Hashes are CRC-32 with polynomial `04C11DB7`, most significant bit first, initial value 0
and no final xor. `l1` gives `7E7A48B6`.

## Button masks

| Mask | Button | Mask | Button |
|---|---|---|---|
| `001` `002` `004` `008` | d-pad up, down, left, right | `0100` | L1 |
| `010` | triangle | `0200` | L2 |
| `020` | cross | `0400` | R1 |
| `040` | square | `0800` | R2 |
| `080` | circle | `100000` | "virtual" L2 (inferred), used by sprint |

`200000` looks like the matching virtual R2. The script leaves it alone.

## What the script changes

1. Swaps L1/L2 and R1/R2 in 18 button elements. The one "any button" list is skipped.
2. Rebinds the 4 virtual L2 elements to L1. Without this, sprint stays on L2 with aim.
3. Points `l1`, `l2`, `r1`, `r2` and the backpack page commands (names guessed) at the
   opposite structs, so menus keep their original buttons.
4. Changes 3 hint triggers in `messages.bin` that waited for a generic `l2` or `r1`.
5. Swaps button icons such as `|L1|` in `text1/*.common`, except the "Fullres" menu line.

The EBOOT is encrypted and was not examined, so a screen that reads the pad directly would
keep its original buttons.
