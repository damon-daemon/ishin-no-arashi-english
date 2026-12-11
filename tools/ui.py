"""Layout fixes for English in the program's screens: small routines next to the VWF code (FONT.DAT RAM,
tools/vwf.py) and the call sites that use them.

Japanese prints parts side by side (surname + given name, domain + title, date + time of day); English
needs a space between them. The space is a pen move (vwf.SPACE_ADV), not a printed ' ' (that would run
the word-wrap check).

  name     0x80029440 (full name, ~70 callers through 0x8002948c): surname, [space], given name; the
           space only if the surname moved the pen (some persons have none)
  domain   0x80041fac (domain + title: map status panel, "rank is now" message): [domain, space,] title
  panel    map status panel 0x800436xx-0x80043dxx: the bottom line has 86 px (x+4 .. the ideology bar at
           x+0x5a): the title is left out when domain + title do not fit; the 思想 label is not drawn
           (the bar stays)
  list     figures list 0x80042050 (domain + title, ideology): the ideology right-aligned to end at
           window x + 138 (at x+0x72 "Sonnō" ended at the right margin: the game's wrap check moved
           the pen to a new line, every later row drifted 14 px, 5 rows ran off the canvas = crash,
           issue #1); domain + title up to 4 px before it; Info > Figures rows at a fixed y (portrait
           y + 3) instead of after the last row's pen
  sel      person-select dialog ("Whom?", 0x8006a770) line 2 uses the same line: there 68 px, the
           ideology at window x + 103 (x + 0x72 left it 24 px: "Sabak|u" wrapped to x 0)
  select   new game person select (0x80050508, 0x800508xx): domain + title 80 px, age moved right
           (x 0xcc); names stacked (surname above given name: the column is ~64 px)
  grid     new game scenario / ideology grid (0x80050f20, names = strings of table 0x8008a460, 3 x 3):
           a 54 px cell; a longer name goes 6 px up and wraps at the space (left margin = pen x)
  banner   persuade / attack banners (0x800243fc, 0x800240xx): two name columns (x 0x4c, 0xa6), 82 px
           each: a full name that does not fit is printed as the surname; domain + title 80 px
  stance   domain stance news (0x8002b588): its line break goes to the left margin, which that window
           never sets: pen set + left margin together
  newday   the new-day blink (0x8005cf48 loop) cleared x 12..96 and redrew only the date: the clear
           is left out (the date is redrawn in place; the time of day stays)
  time     panel date line: space before the time of day (Morn / Noon / Eve / Night); the place
           name right-aligned to the frame, at least a space after the time (Shimonoseki, 58 px,
           still runs past the frame with most dates)
  dhead    Info > Domain header (0x80043e38): name, space, "Domain" (was "Domain" at a fixed x+0x2a)
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asm

PEN_X, PEN_Y, LEFT, RIGHT = 0x800a8d68, 0x800a8d6c, 0x800a8d70, 0x800a8d60
STACK_UP = 6                  # stacked names: surname 6 px above the line, given name 6 px below
PRINT = 0x8002d334            # print string a0 (a1 = 1) at the pen
FULLNAME = 0x8002948c         # print person a0's full name
NAMEPART = 0x800292cc         # print person a0's surname (a1 = 0) / given name (a1 = 1)
DOMTITLE = 0x80041fac         # print domain + title of the person record at a0
DOMTITLE2 = 0x80041ef8        # the same, then a full-width space (figure lists)
PANEL_W = 86                  # status panel bottom line: pen x+4 .. ideology bar x+0x5a
BANNER_W = 82                 # persuade / attack banners: name columns at x 0x4c and 0xa6 (was 0xb2 /
                              # 0xa8; the right portrait starts at x ~250)
LIST_W = 80                   # figures list (0x80042050): pen x+0x1e .. ideology at x+0x72, a gap
SEL_W = 68                    # person-select dialog (0x8006a770, "Whom?"): text box x+31 .. x+138;
SEL_IDEO = 103                # domain + title to 68 px, the ideology at x+103 ("Sabaku" 35 px; was x+0x72)
FIGLINE = 0x80042050          # figures-list line: domain + title, ideology at window x + 0x72
STANCE = 0x8002a1b4           # person a0's stance: 0 / 1 / 2 = the strings at STANCE_STR + 8 * n
STANCE_STR = 0x800a8330       # Sonnō, Kōgi, Sabaku (8 bytes each)
FIG_IDEO_END = 138            # figure lists: the ideology right-aligned to end at window x + 138 (the
                              # Japanese 2 kanji at x+0x72 ended there; right margin 320 = x+144: the
                              # game's wrap check moves the pen to a new line when x + 6 > 320 after any
                              # character, "Sonnō" at x+0x72 ended at 320: each row drifted 14 px and
                              # 5 rows ran off the canvas = crash, issue #1)
IDEO_GAP = 4                  # at least this much between the title and the ideology
PLACE_ROOM = 34               # panel date line: place name at x+0x68 ends by x+138 (seen: pixels past
                              # it are hidden by the frame; right margin x+144 = 320): "Kagoshima" was
                              # cut to "Kagosh"
BAR, DOM_BASE = 0x80042464, 0x800a8ddc   # Info > Domain gauge (value, max: 50 px at the pen); window x / 8
BAR_X = 0x40                  # gauge column: labels from x+0xe ("Sympathy" ends x+0x3e), numbers at x+0x5c;
                              # the gauges are halved (25 px)
ORD = 0x800a7ef8              # unit ordinals "1st" / "2nd" (4 bytes each)
CANVAS_LAST = 240 - 12        # lowest pen y whose 12 px glyph stays on the 320x240 text canvas (vwf.py)
GRID_W = 54                   # new game grid names (0x80050f20): x+0x2a .. the next column's pillar


def listing(space):
    """routines (asm lines). 'hi:L' / 'lo:L' = halves of label L's address (resolved by vwf.blob)."""
    hi, lo = asm.hi, asm.lo
    return [
        # surname: remember the pen x
        'ui_nsur:',
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('lui', 't1', 'hi:ui_x'),
        ('j', NAMEPART),
        ('sw', 't0', 'lo:ui_x', 't1'),
        # given name: a space first if the surname was drawn
        'ui_ngiv:',
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('lui', 't1', 'hi:ui_x'),
        ('lw', 't1', 'lo:ui_x', 't1'),
        ('addiu', 't2', 't0', space),
        ('beq', 't0', 't1', 'ui_ngo'),
        ('nop',),
        ('sw', 't2', lo(PEN_X), 't9'),
        'ui_ngo:',
        ('j', NAMEPART),
        ('nop',),
        # space, then print a0 (time of day after the date)
        'ui_spr:',
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('nop',),
        ('addiu', 't0', 't0', space),
        ('j', PRINT),
        ('sw', 't0', lo(PEN_X), 't9'),
        # domain: print a0, then a space
        'ui_dom:',
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x10, 'sp'),
        ('jal', PRINT),
        ('nop',),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('lw', 'ra', 0x10, 'sp'),
        ('addiu', 't0', 't0', space),
        ('sw', 't0', lo(PEN_X), 't9'),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x18),
        # title: with a limit set (ui_lim != 0), left out if the pen would pass it
        'ui_ttl:',
        ('lui', 't1', 'hi:ui_lim'),
        ('lw', 't1', 'lo:ui_lim', 't1'),
        ('lui', 't9', hi(PEN_X)),
        ('beqz', 't1', 'ui_tgo'),
        ('lw', 't3', lo(PEN_X), 't9'),
        ('or', 't2', 'a0', 'zero'),
        ('lui', 't8', 'HI_W'),
        'ui_tloop:',
        ('lbu', 'v0', 0, 't2'),
        ('nop',),
        ('beqz', 'v0', 'ui_tend'),
        ('addu', 'v0', 't8', 'v0'),
        ('lbu', 'v0', 'LO_W20', 'v0'),
        ('addiu', 't2', 't2', 1),
        ('b', 'ui_tloop'),
        ('addu', 't3', 't3', 'v0'),
        'ui_tend:',
        ('sltu', 'v0', 't1', 't3'),
        ('bnez', 'v0', 'ui_tskip'),
        ('nop',),
        'ui_tgo:',
        ('j', PRINT),
        ('nop',),
        'ui_tskip:',
        ('jr', 'ra'),
        ('nop',),
        # domain + title with a limit: pen x at the call + t2 (target t3)
        'ui_panel:',
        ('lui', 't3', DOMTITLE >> 16),
        ('ori', 't3', 't3', DOMTITLE & 0xffff),
        ('b', 'ui_limcall'),
        ('addiu', 't2', 'zero', PANEL_W),
        # a line below the canvas (pen y > CANVAS_LAST) is left out: the VWF hook clips its own glyphs
        # there, but 0x80041ef8 ends with a full-width space drawn by the game's 12x12 path, which does
        # not clip; rows past y 239 are FONT.DAT RAM (0x800e2c00: the VWF hook), so a list that runs
        # off the window (figures list, 5th entry) overwrote the hook and the game hung
        'ui_list:',
        ('lui', 't9', hi(PEN_Y)),
        ('lw', 't0', lo(PEN_Y), 't9'),
        ('nop',),
        ('sltiu', 't0', 't0', CANVAS_LAST + 1),
        ('beqz', 't0', 'ui_lskip'),
        ('lui', 't3', DOMTITLE2 >> 16),
        ('lui', 't2', 'hi:ui_sel'),
        ('lw', 't2', 'lo:ui_sel', 't2'),       # in the person-select dialog: SEL_W
        ('ori', 't3', 't3', DOMTITLE2 & 0xffff),
        ('bnez', 't2', 'ui_limcall'),
        ('addiu', 't2', 'zero', SEL_W),
        ('addiu', 't2', 'zero', LIST_W),
        ('b', 'ui_limcall'),
        ('nop',),
        # figure lists (0x80042050, a0 = person record): domain + title up to the ideology, which
        # ui_ideo right-aligns to window x + FIG_IDEO_END (the person-select dialog keeps SEL_W)
        'ui_flist:',
        ('lui', 't9', hi(PEN_Y)),               # below the canvas: left out (as ui_list, PR #2)
        ('lw', 't0', lo(PEN_Y), 't9'),
        ('nop',),
        ('sltiu', 't0', 't0', CANVAS_LAST + 1),
        ('beqz', 't0', 'ui_lskip'),
        ('lui', 't2', 'hi:ui_sel'),
        ('lw', 't2', 'lo:ui_sel', 't2'),
        ('nop',),
        ('bnez', 't2', 'ui_list'),
        ('nop',),
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x10, 'sp'),
        ('sw', 'a0', 0x14, 'sp'),
        ('jal', STANCE),
        ('lbu', 'a0', 0, 'a0'),
        ('lw', 'a0', 0x14, 'sp'),
        ('lw', 'ra', 0x10, 'sp'),
        ('andi', 'v0', 'v0', 0xff),
        ('sltiu', 't0', 'v0', 3),
        ('beqz', 't0', 'ui_list'),
        ('addiu', 'sp', 'sp', 0x18),
        ('sll', 'v0', 'v0', 3),
        ('lui', 't1', STANCE_STR >> 16),
        ('ori', 't1', 't1', STANCE_STR & 0xffff),
        ('or', 't4', 'ra', 'zero'),
        ('jal', 'ui_width'),                    # t2 = width of the string at t1
        ('addu', 't1', 't1', 'v0'),
        ('or', 'ra', 't4', 'zero'),
        ('lui', 't9', hi(DOM_BASE)),
        ('lh', 't0', lo(DOM_BASE), 't9'),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't1', lo(PEN_X), 't9'),
        ('sll', 't0', 't0', 3),
        ('addiu', 't0', 't0', FIG_IDEO_END - IDEO_GAP),
        ('subu', 't0', 't0', 't2'),
        ('subu', 't2', 't0', 't1'),             # limit = ideology x - gap - pen x
        ('lui', 't3', DOMTITLE2 >> 16),
        ('b', 'ui_limcall'),
        ('ori', 't3', 't3', DOMTITLE2 & 0xffff),
        # t2 = pixels of the VWF string at t1 (clobbers t1, t3, v0, t8)
        'ui_width:',
        ('lui', 't8', 'HI_W'),
        ('or', 't2', 'zero', 'zero'),
        'ui_wloop:',
        ('lbu', 't3', 0, 't1'),
        ('nop',),
        ('beqz', 't3', 'ui_wdone'),
        ('addu', 'v0', 't8', 't3'),
        ('lbu', 'v0', 'LO_W20', 'v0'),
        ('addiu', 't1', 't1', 1),
        ('b', 'ui_wloop'),
        ('addu', 't2', 't2', 'v0'),
        'ui_wdone:',
        ('jr', 'ra'),
        ('nop',),
        'ui_limcall:',
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x10, 'sp'),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('lui', 't1', 'hi:ui_lim'),
        ('addu', 't0', 't0', 't2'),
        ('jalr', 't3'),
        ('sw', 't0', 'lo:ui_lim', 't1'),
        ('lui', 't1', 'hi:ui_lim'),
        ('sw', 'zero', 'lo:ui_lim', 't1'),
        ('lw', 'ra', 0x10, 'sp'),
        ('nop',),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x18),
        'ui_lskip:',
        ('jr', 'ra'),
        ('nop',),
        # surname above the given name (one-line rows of 32 px with little width)
        'ui_stack:',
        ('addiu', 'sp', 'sp', -0x20),
        ('sw', 'ra', 0x10, 'sp'),
        ('sw', 's0', 0x14, 'sp'),
        ('sw', 's1', 0x18, 'sp'),
        ('andi', 's0', 'a0', 0xff),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 's1', lo(PEN_X), 't9'),
        ('lw', 't0', lo(PEN_Y), 't9'),
        ('or', 'a0', 's0', 'zero'),
        ('addiu', 't0', 't0', -STACK_UP),
        ('sw', 't0', lo(PEN_Y), 't9'),
        ('jal', NAMEPART),
        ('or', 'a1', 'zero', 'zero'),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_Y), 't9'),
        ('sw', 's1', lo(PEN_X), 't9'),
        ('addiu', 't0', 't0', 12),
        ('sw', 't0', lo(PEN_Y), 't9'),
        ('or', 'a0', 's0', 'zero'),
        ('jal', NAMEPART),
        ('ori', 'a1', 'zero', 1),
        ('lw', 'ra', 0x10, 'sp'),
        ('lw', 's0', 0x14, 'sp'),
        ('lw', 's1', 0x18, 'sp'),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x20),
        # pen (a0, a1) and the left margin = a0 (windows that never set margins but print a '\n')
        'ui_penm:',
        ('lui', 't9', hi(PEN_X)),
        ('sw', 'a0', lo(PEN_X), 't9'),
        ('sw', 'a0', lo(LEFT), 't9'),
        ('jr', 'ra'),
        ('sw', 'a1', lo(PEN_Y), 't9'),
        # banner name (persuade / attack banners: two columns): the full name if it fits BANNER_W px,
        # else the surname alone. Measured by a dry run: the VWF hook does not draw below y 228.
        'ui_bname:',
        ('addiu', 'sp', 'sp', -0x20),
        ('sw', 'ra', 0x10, 'sp'),
        ('sw', 's0', 0x14, 'sp'),
        ('sw', 's1', 0x18, 'sp'),
        ('andi', 's0', 'a0', 0xff),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 's1', lo(PEN_X), 't9'),
        ('lw', 't0', lo(PEN_Y), 't9'),
        ('ori', 't1', 'zero', 240),
        ('sw', 't0', 0x1c, 'sp'),
        ('jal', FULLNAME),
        ('sw', 't1', lo(PEN_Y), 't9'),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('lw', 't1', 0x1c, 'sp'),
        ('sw', 's1', lo(PEN_X), 't9'),
        ('sw', 't1', lo(PEN_Y), 't9'),
        ('subu', 't0', 't0', 's1'),
        ('sltiu', 't0', 't0', BANNER_W + 1),
        ('or', 'a0', 's0', 'zero'),
        ('bnez', 't0', 'ui_bfull'),
        ('nop',),
        ('jal', NAMEPART),
        ('or', 'a1', 'zero', 'zero'),
        ('b', 'ui_bend'),
        ('nop',),
        'ui_bfull:',
        ('jal', FULLNAME),
        ('nop',),
        'ui_bend:',
        ('lw', 'ra', 0x10, 'sp'),
        ('lw', 's0', 0x14, 'sp'),
        ('lw', 's1', 0x18, 'sp'),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x20),
        # a name string a0 in a 54 px cell: as it is if it fits, else 6 px up and wrapped at its last
        # space (left margin = pen x, right = pen x + width - 8: the first word always fits, the last
        # never). Measured off screen (y 240) with the right margin opened; both lines of the cell are
        # blanked first (glyphs clear only their own cells: a switched scenario left old names).
        'ui_gname:',
        ('addiu', 'sp', 'sp', -0x30),
        ('sw', 'ra', 0x10, 'sp'),
        ('sw', 's0', 0x14, 'sp'),
        ('sw', 's1', 0x18, 'sp'),
        ('sw', 's2', 0x1c, 'sp'),
        ('or', 's0', 'a0', 'zero'),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 's1', lo(PEN_X), 't9'),
        ('lw', 's2', lo(PEN_Y), 't9'),
        ('lw', 't0', lo(LEFT), 't9'),
        ('lw', 't1', lo(RIGHT), 't9'),
        ('sw', 't0', 0x20, 'sp'),
        ('sw', 't1', 0x24, 'sp'),
        ('ori', 't0', 'zero', 0x7fff),
        ('sw', 't0', lo(RIGHT), 't9'),
        ('ori', 't0', 'zero', 240),
        ('sw', 't0', lo(PEN_Y), 't9'),
        ('jal', PRINT),
        ('ori', 'a1', 'zero', 1),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('addiu', 't1', 's2', -STACK_UP),
        ('subu', 't0', 't0', 's1'),
        ('sw', 't0', 0x28, 'sp'),
        ('sw', 's1', lo(PEN_X), 't9'),
        ('sw', 't1', lo(PEN_Y), 't9'),
        ('lui', 'a0', 'hi:ui_blank'),
        ('addiu', 'a0', 'a0', 'lo:ui_blank'),
        ('jal', PRINT),
        ('ori', 'a1', 'zero', 1),
        ('lui', 't9', hi(PEN_X)),
        ('addiu', 't1', 's2', STACK_UP),
        ('sw', 's1', lo(PEN_X), 't9'),
        ('sw', 't1', lo(PEN_Y), 't9'),
        ('lui', 'a0', 'hi:ui_blank'),
        ('addiu', 'a0', 'a0', 'lo:ui_blank'),
        ('jal', PRINT),
        ('ori', 'a1', 'zero', 1),
        ('lui', 't9', hi(PEN_X)),
        ('sw', 's1', lo(PEN_X), 't9'),
        ('sw', 's2', lo(PEN_Y), 't9'),
        ('lw', 't0', 0x28, 'sp'),
        ('nop',),
        ('sltiu', 't1', 't0', GRID_W + 1),
        ('bnez', 't1', 'ui_gprint'),
        ('addu', 't1', 's1', 't0'),
        ('addiu', 't1', 't1', -8),
        ('addiu', 't0', 's2', -STACK_UP),
        ('sw', 't0', lo(PEN_Y), 't9'),
        ('sw', 's1', lo(LEFT), 't9'),
        ('sw', 't1', lo(RIGHT), 't9'),
        'ui_gprint:',
        ('or', 'a0', 's0', 'zero'),
        ('jal', PRINT),
        ('ori', 'a1', 'zero', 1),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', 0x20, 'sp'),
        ('lw', 't1', 0x24, 'sp'),
        ('sw', 't0', lo(LEFT), 't9'),
        ('sw', 't1', lo(RIGHT), 't9'),
        ('lw', 'ra', 0x10, 'sp'),
        ('lw', 's0', 0x14, 'sp'),
        ('lw', 's1', 0x18, 'sp'),
        ('lw', 's2', 0x1c, 'sp'),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x30),
        # person-select dialog line 2 (0x8006a9f4): the figures-list line (0x80042050) with the
        # flag ui_sel set: domain + title to SEL_W, the ideology at window x + SEL_IDEO
        'ui_sel2:',
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x10, 'sp'),
        ('lui', 't9', 'hi:ui_sel'),
        ('ori', 't0', 'zero', 1),
        ('jal', FIGLINE),
        ('sw', 't0', 'lo:ui_sel', 't9'),
        ('lui', 't9', 'hi:ui_sel'),
        ('sw', 'zero', 'lo:ui_sel', 't9'),
        ('lw', 'ra', 0x10, 'sp'),
        ('nop',),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x18),
        # the figures-list line's ideology print (pen x = window x + 0x72 set just before): at window
        # x + SEL_IDEO in the person-select dialog, else right-aligned to end at window x + FIG_IDEO_END
        'ui_ideo:',
        ('lui', 't1', 'hi:ui_sel'),
        ('lw', 't1', 'lo:ui_sel', 't1'),
        ('lui', 't9', hi(PEN_X)),
        ('beqz', 't1', 'ui_iright'),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('nop',),
        ('addiu', 't0', 't0', SEL_IDEO - 0x72),
        ('j', PRINT),
        ('sw', 't0', lo(PEN_X), 't9'),
        'ui_iright:',
        ('or', 't4', 'ra', 'zero'),
        ('jal', 'ui_width'),
        ('or', 't1', 'a0', 'zero'),
        ('or', 'ra', 't4', 'zero'),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('nop',),
        ('addiu', 't0', 't0', FIG_IDEO_END - 0x72),
        ('subu', 't0', 't0', 't2'),
        ('j', PRINT),
        ('sw', 't0', lo(PEN_X), 't9'),
        # panel date line: the time of day (space + print), then remember where it ended
        'ui_tod:',
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x10, 'sp'),
        ('jal', 'ui_spr'),
        ('nop',),
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('lui', 't1', 'hi:ui_dend'),
        ('lw', 'ra', 0x10, 'sp'),
        ('sw', 't0', 'lo:ui_dend', 't1'),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x18),
        # Info > Domain / domain government gauges (0x80042464 draws at the pen): from a fixed column
        # x+BAR_X, not after the label ("Sympathy" pushed its bar into the number)
        'ui_bar:',
        ('lui', 't9', hi(DOM_BASE)),
        ('lh', 't0', lo(DOM_BASE), 't9'),
        ('lui', 't9', hi(PEN_X)),
        ('sll', 't0', 't0', 3),
        ('addiu', 't0', 't0', BAR_X),
        ('j', BAR),
        ('sw', 't0', lo(PEN_X), 't9'),
        # panel place name a0 (pen at x+0x68): right-aligned to x+0x68+PLACE_ROOM, but not closer
        # than a space after the time of day
        'ui_place:',
        ('lui', 't8', 'HI_W'),
        ('or', 't1', 'a0', 'zero'),
        ('or', 't2', 'zero', 'zero'),
        'ui_ploop:',
        ('lbu', 't3', 0, 't1'),
        ('nop',),
        ('beqz', 't3', 'ui_pdone'),
        ('addu', 'v0', 't8', 't3'),
        ('lbu', 'v0', 'LO_W20', 'v0'),
        ('addiu', 't1', 't1', 1),
        ('b', 'ui_ploop'),
        ('addu', 't2', 't2', 'v0'),
        'ui_pdone:',
        ('lui', 't9', hi(PEN_X)),
        ('lw', 't0', lo(PEN_X), 't9'),
        ('lui', 't1', 'hi:ui_dend'),
        ('lw', 't1', 'lo:ui_dend', 't1'),
        ('addiu', 't0', 't0', PLACE_ROOM),
        ('subu', 't0', 't0', 't2'),
        ('addiu', 't1', 't1', space),
        ('slt', 'v0', 't0', 't1'),
        ('beqz', 'v0', 'ui_pset'),
        ('nop',),
        ('or', 't0', 't1', 'zero'),
        'ui_pset:',
        ('j', PRINT),
        ('sw', 't0', lo(PEN_X), 't9'),
        # unit a0's name without "Unit" (domain, space, 1st / 2nd): the units-attack target list
        # ("Which unit?", 0x8006b77c) has 132 px for name + "%4d men" (at x+0x5e)
        'ui_uname:',
        ('addiu', 'sp', 'sp', -0x18),
        ('sw', 'ra', 0x10, 'sp'),
        ('sw', 'a0', 0x14, 'sp'),
        ('jal', NAMEPART),
        ('or', 'a1', 'zero', 'zero'),
        ('lw', 'v0', 0x14, 'sp'),
        ('lui', 'a0', ORD >> 16),
        ('addiu', 'v0', 'v0', 0x37),             # as 0x800293d0: (id + 0x37) & 1 = 0 -> "1st"
        ('andi', 'v0', 'v0', 1),
        ('sll', 'v0', 'v0', 2),
        ('addiu', 'a0', 'a0', ORD & 0xffff),
        ('addu', 'a0', 'a0', 'v0'),
        ('jal', 'ui_spr'),
        ('addiu', 'a1', 'zero', 1),
        ('lw', 'ra', 0x10, 'sp'),
        ('nop',),
        ('jr', 'ra'),
        ('addiu', 'sp', 'sp', 0x18),
        'ui_blank:',                            # 18 spaces (3 px each = GRID_W) + NUL
        ('.word', 0x20202020), ('.word', 0x20202020), ('.word', 0x20202020), ('.word', 0x20202020),
        ('.word', 0x00002020),
        # data words
        'ui_x:',
        ('nop',),
        'ui_lim:',
        ('nop',),
        'ui_sel:',
        ('nop',),
        'ui_dend:',
        ('nop',),
    ]


# call site: (original word, routine label or None = nop)
SITES = {
    0x8006b828: (0x0c00a523, 'ui_uname'),    # jal 0x8002948c (units-attack list: "Kumamoto 1st")
    0x80029464: (0x0c00a4b3, 'ui_nsur'),     # jal 0x800292cc (surname)
    0x80029470: (0x0c00a4b3, 'ui_ngiv'),     # jal 0x800292cc (given name)
    0x8004383c: (0x0c00b4cd, 'ui_tod'),      # jal 0x8002d334 (time of day; its end kept)
    0x800438a8: (0x0c00b4cd, 'ui_place'),    # jal 0x8002d334 (panel place name, right-aligned)
    0x80042010: (0x0c00b4cd, 'ui_dom'),      # jal 0x8002d334 (domain)
    0x80042030: (0x0c00b4cd, 'ui_ttl'),      # jal 0x8002d334 (title)
    0x80043af4: (0x0c0107eb, 'ui_panel'),    # jal 0x80041fac (panel bottom line)
    0x80043d50: (0x0c00b4cd, None),          # jal 0x8002d334 (panel 思想 label)
    0x80041f5c: (0x0c00b4cd, 'ui_dom'),      # 0x80041ef8: domain
    0x80041f7c: (0x0c00b4cd, 'ui_ttl'),      # 0x80041ef8: title
    0x80042060: (0x0c0107be, 'ui_flist'),    # jal 0x80041ef8 (figures list line: up to the ideology)
    0x80046a10: (0x0c0107be, 'ui_list'),     # appointments (domain government): candidate rows, x 0xa8,
    0x80046bb8: (0x0c0107be, 'ui_list'),     # ideology at 0xfc ("Satsuma CouncilloSabaku")
    0x80050568: (0x0c0107be, 'ui_list'),     # new game person select: domain + title (x 0x78)
    0x80050914: (0x0c00a523, 'ui_stack'),    # new game person select: name list
    0x80051ab4: (0x0c00a523, 'ui_stack'),    # new game confirm ("Is this all right?"): the name
    0x80050f20: (0x0c00b4cd, 'ui_gname'),    # new game scenario / ideology grid: name strings
    0x80024168: (0x0c00a523, 'ui_bname'),    # attack banner: left name (x 0x4c)
    0x800241b4: (0x0c00a523, 'ui_bname'),    # attack banner: right name
    0x8002419c: (0x0c0107be, 'ui_list'),     # attack banner: left domain + title (80 px)
    0x800241e0: (0x0c0107be, 'ui_list'),     # attack banner: right domain + title
    0x8002448c: (0x0c00a523, 'ui_bname'),    # persuade banner: left name
    0x800244d8: (0x0c00a523, 'ui_bname'),    # persuade banner: right name
    0x800244c0: (0x0c0107be, 'ui_list'),     # persuade banner: left domain + title
    0x80024504: (0x0c0107be, 'ui_list'),     # persuade banner: right domain + title
    0x80036d60: (0x0c00b4cd, None),          # debate: the vertical stance name strip (2 bytes per
                                             # row at x 0x3a: "So" / "nn"); the box below keeps
                                             # ideology + rank
    0x8005cf80: (0x0c00b4cd, None),          # new-day date blink: no clearing with 7 full-width
                                             # spaces (x 12..96 took the time of day after the
                                             # shorter English date; "Morn" left as "ı")
    0x8006a9f4: (0x0c010814, 'ui_sel2'),     # person select ("Whom?"): line 2 (domain + title, ideology)
    0x800420f8: (0x0c00b4cd, 'ui_ideo'),     # figures-list line: the ideology print
    0x80043e64: (0x0c00b4cd, 'ui_spr'),      # Info > Domain header: a space, then "Domain" after the
                                             # name (was at x+0x2a: "SatsumDomain"; Kumamoto ends ~3 px
                                             # before the widest stance plaque)
    0x80043ef4: (0x0c010919, 'ui_bar'),      # Info > Domain / domain government: Money gauge
    0x80043f80: (0x0c010919, 'ui_bar'),      # Koku
    0x80044008: (0x0c010919, 'ui_bar'),      # Sympathy
    0x80044090: (0x0c010919, 'ui_bar'),      # Arms
    0x8002b574: (0x0c00b44c, 'ui_penm'),     # stance news: pen (0x50, 0x6d) + left margin 0x50 (its
                                             # '\n' went to the last window's margin, x 0 once)
}
# other words: (original, new)
WORDS = {
    # figure lists: each row's text at its portrait's y + 3 (the pen moved on from where the last row
    # ended: a wrap pushed all later rows down, 5 rows ran past the canvas = crash, issue #1)
    0x80042318: (0x8c638d6c, 0x2663ffef),    # Info > Figures: y = s3 (next portrait y) + 3 - 0x14
                                             # (the 2-row list at 0x800430b4 does the same; not seen
                                             # in game, left as it is: ui_ideo no longer wraps)
    0x80050574: (0x340200b4, 0x340200cc),    # person select: age at x 0xcc (was 0xb4)
    0x80024134: (0x341000a8, 0x341000a6),    # attack banner: right column x 0xa6 (was 0xa8 / 0xb2)
    0x80024154: (0x341000b2, 0x341000a6),
    0x80024474: (0x341000a8, 0x341000a6),    # persuade banner: the same
    0x80024478: (0x341000b2, 0x341000a6),
    0x80036840: (0x3404007c, 0x34040084),    # debate Result: winner's mood at x 0x84 (was 0x7c:
    0x800368a4: (0x3404007c, 0x34040084),    # "WinnerNormal"; "Winner" ends at 127); loser's the same
    0x80036864: (0x340400b2, 0x340400ac),    # debate Result: bonus (Same view / Same goal) at x 0xac
    0x800368c8: (0x340400b2, 0x340400ac),    # (was 0xb2; ends <= 223, the window ends ~226)
    0x8002b5b0: (0x3405007b, 0x34050085),    # stance message: "to %s." one line lower (y 0x85 was 0x7b;
                                             # the first string takes two lines)
    0x80043e60: (0xac228d68, 0x00000000),    # Info > Domain header: no pen move before "Domain"
    0x80043760: (0x34050012, 0x34050027),    # panel date: "%c%2d/%2d/%2d" with '\'' for the century
                                             # ("'58/6/20": 1858 left Kagoshima no room)
    0x8005cfc0: (0x34050012, 0x34050027),    # the new-day date blink: the same "'58" (it printed
                                             # "1858/6/20" over the panel's time: "1858/6/20orn")
    0x800614bc: (0x27c4005c, 0x27c40052),    # Troop Orders: status (Wait / Deploy) at x+0x52 (was 0x5c:
                                             # "%s 2nd Unit" ran into it; rows are now "%s 2nd", Kumamoto
                                             # ends x+79, Deploy x+115, the highlight frame x+118)
    0x800651c0: (0x340400ae, 0x3404006a),    # debate panel: "Aim %s" at x 0x6a (was 0xae; ideology
                                             # before it is just "%s", Vis%4d stays at 0xf8)
    0x800424ac: (0x00108040, 0x00000000),    # Info > Domain gauges: 25 px (value * 25 / max; was 50)
    0x8004249c: (0x24860032, 0x24860019),    # and the clear after them
    0x80042534: (0x24c60032, 0x24c60019),
    0x800468ac: (0x340200a8, 0x340200ab),    # appointments: the option (Demote to ...) in its box at x 0xab
                                             # (was 0xa8: against the box's left edge; box inner ~108 px)
    0x800429f4: (0x24848350, 0x248483a8),    # Info > Troops card header: "%4d" (800a83a8) for "%4d men"
                                             # (" men" wrapped to x 0 past "Kumamoto 2nd Unit")
    0x80042a08: (0x24420064, 0x24420066),    # and at x+0x66 (the unit name ends <= x+98)
    0x80042ae0: (0x24420037, 0x24420046),    # Info > Troops card: Training / Arms / Sympathy values at
    0x80042b50: (0x24420037, 0x24420046),    # x+0x46 (were 0x37: "Training129"; labels from x+0x12,
    0x80042bc0: (0x24420037, 0x24420046),    # "Sympathy" ends x+0x42)
    # unit battle panels (0x8003bf88, both sides; counts redrawn at 0x8003bcac / 0x8003bd08): header
    # "%4d" for "%4d men" at x+0x66 (" men" wrapped to x 0); bars from x+0x3c (were x+0x28: "Trainin",
    # "Sympa"; "Sympathy" ends x+0x38), halved (value * 36 / 100) to end before the numbers at x+0x74
    0x8003bcbc: (0x248481ec, 0x248483a8),
    0x8003bd18: (0x248481ec, 0x248483a8),
    0x8003c024: (0x248481ec, 0x248483a8),
    0x8003bcb0: (0x24840064, 0x24840066),
    0x8003bd0c: (0x24840064, 0x24840066),
    0x8003c01c: (0x26040064, 0x26040066),
    0x8003c05c: (0x26b00028, 0x26b0003c),    # bar x (s0; s3 = the same for Arms / Sympathy)
    0x8003c0ac: (0x000210c0, 0x00021080),    # Training: * 72 -> * 36
    0x8003c178: (0x000210c0, 0x00021080),    # Arms
    0x8003c24c: (0x000210c0, 0x00021080),    # Sympathy
    0x8003c1cc: (0x26660048, 0x26660034),    # value 0: clear to x+0x70 (was x+0x84 from the old start)
    0x8003c2a0: (0x26660048, 0x26660034),
    0x80047714: (0x34120050, 0x34120056),    # domain government units: "Tr%3d" at x 0x56 (was 0x50:
                                             # "%4d men" from x 0x24 ends at 83: "6460 merTr121";
                                             # Tr ends <= 115, the message window starts ~118)
}

# data bytes: (original, new). Date templates the code fills with full-width digits by halfword stores
# (year +4 +6, month +0xa +0xc, day +0x10 +0x12; banners at x 0x5f y 0x21): 年 月 -> ／, 日 dropped.
_DATE_JP = '１８　　年　　月　　日'.encode('sjis')
_DATE_EN = '１８　　／　　／　　'.encode('sjis') + b'\0\0'
DATA = {0x80088a0c: (_DATE_JP, _DATE_EN), 0x80089384: (_DATE_JP, _DATE_EN)}
# memory card file title (0x80054ac8 copies it to 0x800aeafc; the code stores full-width digits at
# +0x10 +0x14.. and the time of day / a kana name (table 8008a728) after it; the BIOS shows SJIS):
# kept Japanese but for the date: 年 月 -> ／, 日 -> space
_TITLE = '維新の嵐　データ　　　　年　　月　　日'
DATA[0x8001c7fc] = (_TITLE.encode('sjis'), _TITLE.replace('年', '／').replace('月', '／').replace('日', '　').encode('sjis'))


# debate status panels (0x80036e80, mode 1: Sta / Spi gauges + ideology): the ideology was two kanji
# stacked at x+0x58 (one 12 px column); English needs a line. The gauges (stat >> 2, up to 63 px from
# x+0x17) are halved (stat >> 3: up to x+0x36) and the vertical print block (0x80037068..0x8003713c)
# becomes: pen (x+0x3c, y+0x19), print the English ideology (8-byte table kept in the block), return.
WORDS[0x80037004] = (0x00073882, 0x000738c2)     # Sta gauge: srl a3, a3, 3
WORDS[0x80037064] = (0x00073882, 0x000738c2)     # Spi gauge
IDEO_BLOCK, IDEO_END = 0x80037068, 0x80037140    # first word / end; the block ended j 0x8003726c
IDEO_X, IDEO_Y = 0x3c, 0x19


def ideo_block(names):
    """The debate panel ideology code + data (names = 3 encoded strings, 7 bytes max)."""
    data = IDEO_BLOCK + 4 * 13
    code = [
        ('addiu', 'a0', 's7', IDEO_X),
        ('jal', 0x8002d130),                     # pen x, y
        ('addiu', 'a1', 'fp', IDEO_Y),
        ('lui', 'at', 0x800b),
        ('addu', 'at', 'at', 's3'),
        ('lbu', 'v1', 0x72a8, 'at'),             # ideology 0..2
        ('lui', 'a0', asm.hi(data)),
        ('sll', 'v1', 'v1', 3),
        ('addiu', 'a0', 'a0', asm.lo(data)),
        ('jal', PRINT),
        ('addu', 'a0', 'a0', 'v1'),
        ('j', 0x8003726c),
        ('ori', 'v0', 'zero', 1),
    ]
    out = bytearray(asm.assemble(IDEO_BLOCK, code))
    assert len(out) == data - IDEO_BLOCK
    for b in names:
        assert len(b) <= 7, b
        out += b + bytes(8 - len(b))
    return bytes(out + bytes(IDEO_END - IDEO_BLOCK - len(out)))


def patch(exe, labels):
    for at, (orig, name) in SITES.items():
        o = at - 0x80010000 + 0x800
        assert struct.unpack_from('<I', exe, o)[0] == orig, 'ui site %08x differs' % at
        exe[o:o + 4] = asm.assemble(at, [('jal', labels[name]) if name else ('nop',)])
    for at, (orig, new) in WORDS.items():
        o = at - 0x80010000 + 0x800
        assert struct.unpack_from('<I', exe, o)[0] == orig, 'ui word %08x differs' % at
        exe[o:o + 4] = struct.pack('<I', new)
    import progstr, records
    tl = records.load_tl()
    o = IDEO_BLOCK - 0x80010000 + 0x800
    assert struct.unpack_from('<II', exe, o) == (0x02002021, 0x0c00b44c), 'ui ideology block differs'
    assert struct.unpack_from('<I', exe, IDEO_END - 4 - 0x80010000 + 0x800)[0] == 0x34020001
    names = [progstr.encode(tl['ideology:%03d' % i]) for i in range(3)]
    exe[o:o + IDEO_END - IDEO_BLOCK] = ideo_block(names)
    for at, (orig, new) in DATA.items():
        o = at - 0x80010000 + 0x800
        assert exe[o:o + len(orig)] == orig and len(new) == len(orig), 'ui data %08x differs' % at
        exe[o:o + len(new)] = new
