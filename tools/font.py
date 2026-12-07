"""DAT1/FONT.DAT rebuilt: the game's glyphs still in use + our VWF code and font + free space for
moved program strings.

The game loads \\DAT1\\FONT.DAT;1 once at boot (0x80058f44 -> loader 0x80053734) to the fixed
address 0x800e2c00, whole sectors; the next buffer starts at 0x800f7c00, so the file may hold
0x15000 bytes. It stays resident and nothing else writes there.

Clean layout: 0x84 bytes of 8x12 half-width digits (and a block), 3,266 glyphs of 24 bytes
(12 rows, u16 LE, MSB = left, 12 px), one more glyph, the replacement glyph (unknown code), a
sorted u16 table of the 3,266 SJIS codes (index = glyph), 2 bytes.

New layout:  header 0x84 | VWF blob (tools/vwf.py) | kept glyphs | replacement | table + 0xffff
             | free (progstr pool) to the end of 0x15000.
The glyph pointers (set in 0x80058f44) and the table length of the binary search (0x80058df8) are
patched in the program. Kept glyphs: every non-kanji glyph (codes < 0x889f: punctuation, digits,
letters, kana, symbols) and every kanji still found in the built program and help file.
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asm, vwf

FILE = 'DAT1/FONT.DAT'
VA = 0x800e2c00
LIMIT = 0x800f7c00
HEAD = 0x84
GLYPH = 24
N = 3266
REPL_OFF, TABLE_OFF = 0x132cc, 0x132e4
COUNT_AT = 0x80058df8                    # ori a1, zero, 0xcc2 (the binary search's last index)
PTRS = {'glyphs': (0x80058f58, 0x80058f5c, 'a0'), 'repl': (0x80058f60, 0x80058f64, 'v1'),
        'table': (0x80058f68, 0x80058f6c, 'v0')}
FIRST_KANJI = 0x889f


def codes(clean):
    return struct.unpack_from('<%dH' % N, clean, TABLE_OFF)


def sjis_codes(*blobs):
    """every 2-byte SJIS code in the data, read from both byte alignments (generous)."""
    out = set()
    for b in blobs:
        for start in (0, 1):
            i = start
            while i < len(b) - 1:
                c = b[i]
                if 0x81 <= c <= 0x9f or 0xe0 <= c <= 0xfc:
                    out.add(c << 8 | b[i + 1])
                    i += 2
                else:
                    i += 1
    return out


def layout(clean, used):
    """-> (font bytes without the pool, {name: va}, kept count). used: set of SJIS codes."""
    cs = codes(clean)
    keep = [i for i, c in enumerate(cs) if c < FIRST_KANJI or c in used]
    code, _ = vwf.blob()
    out = bytearray(clean[:HEAD]) + code
    at = {'vwf': VA + HEAD, 'glyphs': VA + len(out)}
    for i in keep:
        out += clean[HEAD + GLYPH * i:HEAD + GLYPH * (i + 1)]
    at['repl'] = VA + len(out)
    out += clean[REPL_OFF:REPL_OFF + GLYPH]
    at['table'] = VA + len(out)
    out += struct.pack('<%dH' % len(keep), *[cs[i] for i in keep]) + b'\xff\xff'
    out += bytes(-len(out) % 4)
    at['pool'] = VA + len(out)
    assert VA + len(out) <= LIMIT
    return out, at, len(keep)


def patch(exe, at, kept):
    """point the program at the new glyphs / replacement / table; table length; VWF hook."""
    off = lambda va: va - 0x80010000 + 0x800
    for name, (l, u, reg) in PTRS.items():
        exe[off(l):off(l) + 4] = asm.assemble(l, [('lui', reg, at[name] >> 16)])
        exe[off(u):off(u) + 4] = asm.assemble(u, [('ori', reg, reg, at[name] & 0xffff)])
    assert struct.unpack_from('<I', exe, off(COUNT_AT))[0] == 0x34050cc2
    exe[off(COUNT_AT):off(COUNT_AT) + 4] = asm.assemble(COUNT_AT, [('ori', 'a1', 'zero', kept)])
    vwf.patch(exe)


def finish(base, pool_bytes):
    """base (layout) + the pool area as filled by progstr -> file bytes (trailing zeros cut)."""
    out = bytes(base) + bytes(pool_bytes)
    assert VA + len(out) <= LIMIT
    return out.rstrip(b'\0') + b'\0' * 4
