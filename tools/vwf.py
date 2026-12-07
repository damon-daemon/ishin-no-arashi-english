"""Proportional (variable width) font for ASCII text: a hook in the program's one text printer.

The printer 0x8002d35c draws every character as a 12x12 glyph into the 8bpp canvas at 0x800d0000
(320 px a row) and moves the pen 12 px (ASCII was converted to full-width SJIS first). The hook
takes the single-byte path at 0x8002d3d8 (byte not '\\n', not an SJIS lead byte): bytes 0x20-0x7e
are drawn from our 8x12 1bpp font (tools/pixfont.py) with their own advance; everything else goes
back to the game's code.

A space ends a word: if the next word would pass the right margin, the pen goes to a new line
(word wrap; the game wraps by character). The game's own character wrap check (0x8002d660) still
runs after each character.

The code and font live in FONT.DAT's RAM (tools/font.py: loaded once at boot to 0x800e2c00).
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asm, pixfont, ui

BASE = 0x800e2c84                   # right after FONT.DAT's 0x84-byte header of half-width digits
HOOK_AT = 0x8002d3d8                # addiu v0, s0, -0x30 / sltiu v0, v0, 0xa (half-width digit test)
HOOK_ORIG = (0x2602ffd0, 0x2c42000a)
BACK = 0x8002d3e0                   # beqz v0 (after the two instructions above)
NEXT = 0x8002d6d4                   # s2++, next character
WRAPCHK = 0x8002d660                # the game's wrap check after a character (pen x in memory)
PEN_X, PEN_Y, LEFT, RIGHT = 0x800a8d68, 0x800a8d6c, 0x800a8d70, 0x800a8d60
CANVAS, ROW, CANVAS_H = 0x800d0000, 320, 240   # 0x800d0000..0x800e2c00
GP_COLOUR, GP_BG, GP_XADD, GP_LINEADD = 0xbfc, 0xc00, 0xc04, 0xc08
LINE_H = 12
SLACK = 0                           # text may pass the right margin by this much (the game wraps a
                                    # 12 px character when x + 6 > right margin: Japanese lines end at it)
# Windows whose right margin (0x8002d1f8(left, right) calls: 103 sites) is wider than the text area:
# Japanese lines were short enough. {site of 'ori a1, zero, right': new right}
MARGINS = {
    # scenario / tutorial dialogue (0x800495xx-0x80049bxx): portrait on the right (text 0x18..,
    # portrait ~247) and on the left (text 0x4c..; the frame's inner edge is ~300)
    **{s: 0xf0 for s in (0x80049700, 0x80049768, 0x800498a0, 0x800499d8, 0x80049a40, 0x80049b6c)},
    **{s: 0x128 for s in (0x80049460, 0x800497c8, 0x80049830, 0x80049a9c, 0x80049b04)},
    # help pages (0x80048c28: portrait, text 0x40..; 0x80048f44: 0x18..): page changes clear only up to
    # ~x 304 (letters past it stayed on the next page)
    0x80048c2c: 0x130, 0x80048f48: 0x130,
}
_G = pixfont.glyphs()
SPACE_ADV = pixfont.SPACE_ADV
WIDTHS = bytes(_G[chr(c)][1] for c in range(0x20, 0x7f))
BITMAPS = b''.join(_G[chr(c)][0] for c in range(0x20, 0x7f))


def width(s):
    """pixels of an ASCII string (text.fold form)."""
    return sum(WIDTHS[ord(c) - 0x20] for c in s if ' ' <= c <= '~')


def fits(s, w):
    """a line of w px holds s (the game's character wrap: x + 6 > right after any character but the last)"""
    return width(s) <= w + SLACK and (len(s) < 2 or width(s[:-1]) + 6 <= w + SLACK)


def wrap(s, w):
    """Lines of English (text.fold form, '\\n' = forced break) word-wrapped at w pixels, as the hook does."""
    out = []
    for para in s.replace('\\n', '\n').split('\n'):
        line = ''
        for word in para.split(' '):
            if not line:
                line = word
            elif fits(line + ' ' + word, w):
                line += ' ' + word
            else:
                out.append(line)
                line = word
        out.append(line)
    return out


def listing():
    hi, lo = asm.hi, asm.lo
    return [
        'vwf:',
        ('addiu', 'v0', 's0', -0x20),
        ('sltiu', 'v0', 'v0', 0x5f),
        ('bnez', 'v0', 'ascii'),
        ('lui', 't9', hi(PEN_X)),
        ('addiu', 'v0', 's0', -0x30),           # the two instructions the hook replaced
        ('j', BACK),
        ('sltiu', 'v0', 'v0', 0xa),
        'ascii:',
        ('lw', 't0', lo(PEN_X), 't9'),
        ('lui', 't8', 'HI_W'),
        ('addiu', 'v0', 'zero', 0x20),
        ('bne', 's0', 'v0', 'draw'),
        ('nop',),
        # space: none at the start of a line (after the game's character wrap or a '\n': pen x = left
        # margin; a pen left of the margin, e.g. the help footer, keeps its spaces)
        ('lw', 'a0', lo(LEFT), 't9'),
        ('nop',),
        ('bne', 'a0', 't0', 'measure'),
        ('nop',),
        ('j', NEXT),
        ('nop',),
        # t2 = pixels of the next word
        'measure:',
        ('addiu', 't1', 's2', 1),
        ('or', 't2', 'zero', 'zero'),
        ('or', 't4', 'zero', 'zero'),           # t4 = width of the word's last character
        'mloop:',
        ('lbu', 't3', 0, 't1'),
        ('nop',),
        ('addiu', 'v0', 't3', -0x21),
        ('sltiu', 'v0', 'v0', 0x5e),
        ('beqz', 'v0', 'mdone'),
        ('addu', 'v0', 't8', 't3'),
        ('lbu', 'v0', 'LO_W20', 'v0'),
        ('addiu', 't1', 't1', 1),
        ('or', 't4', 'v0', 'zero'),
        ('b', 'mloop'),
        ('addu', 't2', 't2', 'v0'),
        'mdone:',
        # the game's check wraps after a character when x + 6 > right: the word must also end 6 px
        # before the margin without its last character (or the game breaks it in the middle)
        ('subu', 't5', 't2', 't4'),
        ('addiu', 't5', 't5', 6),
        ('slt', 'v0', 't2', 't5'),
        ('beqz', 'v0', 'mfit'),
        ('nop',),
        ('or', 't2', 't5', 'zero'),
        'mfit:',
        ('lw', 'v1', lo(RIGHT), 't9'),
        ('addiu', 't2', 't2', SPACE_ADV),
        ('addu', 't2', 't2', 't0'),             # pen x after the space and the word
        ('addiu', 'v1', 'v1', SLACK),
        ('sltu', 'v0', 'v1', 't2'),
        ('beqz', 'v0', 'spadv'),
        ('nop',),
        # new line instead of the space
        ('lw', 'v1', lo(PEN_Y), 't9'),
        ('lhu', 't3', GP_LINEADD, 'gp'),
        ('sw', 'a0', lo(PEN_X), 't9'),
        ('addiu', 'v1', 'v1', LINE_H),
        ('addu', 'v1', 'v1', 't3'),
        ('sw', 'v1', lo(PEN_Y), 't9'),
        ('j', NEXT),
        ('addiu', 's4', 'zero', 1),             # a '\n' right after is absorbed (as after the game's wrap)
        'spadv:',                               # a space is drawn as a blank glyph: its
        ('b', 'draw'),                          # background clears the cell where the window is
        ('nop',),                               # opaque (lines the game overwrites in place)
        # draw s0 at the pen: 8 px wide 1bpp rows, columns < advance (ink = colour, else bg if opaque)
        'draw:',
        ('lw', 't1', lo(PEN_Y), 't9'),
        ('addu', 'v0', 't8', 's0'),
        ('lbu', 't2', 'LO_W20', 'v0'),          # advance
        ('sltiu', 'v1', 't1', CANVAS_H - LINE_H + 1),
        ('beqz', 'v1', 'adv'),                  # below the canvas (it ends where FONT.DAT starts,
        ('nop',),                               # i.e. this code): advance only, no pixels
        ('sll', 'v0', 't1', 2),
        ('addu', 'v0', 'v0', 't1'),
        ('sll', 'v0', 'v0', 6),                 # y * 320
        ('addu', 'v0', 'v0', 't0'),
        ('lui', 'v1', CANVAS >> 16),
        ('addu', 'a0', 'v0', 'v1'),
        ('addiu', 'v0', 's0', -0x20),
        ('sll', 'v1', 'v0', 1),
        ('addu', 'v1', 'v1', 'v0'),
        ('sll', 'v1', 'v1', 2),                 # * 12
        ('lui', 'a1', 'HI_G'),
        ('addiu', 'a1', 'a1', 'LO_G'),
        ('addu', 'a1', 'a1', 'v1'),
        ('lhu', 'a2', GP_COLOUR, 'gp'),
        ('lhu', 'a3', GP_BG, 'gp'),
        ('addiu', 't4', 'zero', 12),
        ('sltiu', 't3', 'a3', 0x100),           # bg < 0x100: opaque
        'row:',
        ('lbu', 't5', 0, 'a1'),
        ('or', 't6', 'zero', 'zero'),
        ('addiu', 'a1', 'a1', 1),
        'col:',
        ('andi', 'v0', 't5', 0x80),
        ('beqz', 'v0', 'nobit'),
        ('addu', 'v1', 'a0', 't6'),
        ('b', 'cnext'),
        ('sb', 'a2', 0, 'v1'),
        'nobit:',
        ('beqz', 't3', 'cnext'),
        ('nop',),
        ('sb', 'a3', 0, 'v1'),
        'cnext:',
        ('addiu', 't6', 't6', 1),
        ('sltu', 'v0', 't6', 't2'),
        ('bnez', 'v0', 'col'),
        ('sll', 't5', 't5', 1),
        ('addiu', 't4', 't4', -1),
        ('bnez', 't4', 'row'),
        ('addiu', 'a0', 'a0', ROW),
        'adv:',
        ('lhu', 'v0', GP_XADD, 'gp'),
        ('addu', 't0', 't0', 't2'),
        ('addu', 't0', 't0', 'v0'),
        ('j', WRAPCHK),
        ('sw', 't0', lo(PEN_X), 't9'),
        'W:',
    ]


def blob():
    """(bytes loaded at BASE, labels): code, widths of ' '..'~', 12-byte bitmaps."""
    lines = listing()
    assert lines[-1] == 'W:'
    lines = lines[:-1] + ui.listing(SPACE_ADV) + ['W:']
    labels = asm.labels(BASE, lines)
    w = labels['W']
    g = w + len(WIDTHS) + (-(w + len(WIDTHS)) % 4)
    sub = {'HI_W': asm.hi(w - 0x20), 'LO_W20': asm.lo(w - 0x20), 'HI_G': asm.hi(g), 'LO_G': asm.lo(g)}
    assert asm.hi(w - 0x20) == asm.hi(w + 0x7f)
    for name, va in labels.items():
        sub['hi:' + name], sub['lo:' + name] = asm.hi(va), asm.lo(va)
    res = [tuple(sub.get(x, x) if isinstance(x, str) and x in sub else x for x in ln)
           if isinstance(ln, tuple) else ln for ln in lines]
    code = asm.assemble(BASE, res)
    out = code + WIDTHS
    out += bytes(-len(out) % 4) + BITMAPS
    return out + bytes(-len(out) % 4), labels


def patch(exe):
    """the hook jump in the program (bytearray, file offsets)."""
    off = HOOK_AT - 0x80010000 + 0x800
    assert struct.unpack_from('<2I', exe, off) == HOOK_ORIG, 'hook site differs'
    exe[off:off + 8] = asm.assemble(HOOK_AT, [('j', BASE), ('nop',)])
    for at, right in MARGINS.items():
        o = at - 0x80010000 + 0x800
        w = struct.unpack_from('<I', exe, o)[0]
        assert w >> 16 == 0x3405, 'margin site %08x is not ori a1, zero, n' % at
        exe[o:o + 4] = struct.pack('<I', 0x34050000 | right)
    ui.patch(exe, blob()[1])
