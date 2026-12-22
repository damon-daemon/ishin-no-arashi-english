"""Graphics redrawn in English at build time.

The DAT1 / STKA / FGTA graphics files have no header: 512 bytes of palette (256 PS1 colours) + one
8bpp picture (widths in WIDTH; history Session 10). Lettering comes from the stroke glyphs of
tools/latinfont.py (from the Genghis Khan IV project, macrons added), rasterised with antialiasing
and mapped to the nearest colour of the file's own palette (palette and size never change).
Ported from that project's gfx.py: text_masks / fit / draw / plate_style / erase.

tl/gfx.txt: "id<TAB>English" ('|' = line break); the ids are listed in ITEMS (FILE, kind, place).

  COMMAND.DAT buttons (40 x 16, grid at x 336 + 40 col, y 176 + 16 row): every button has the same
  wood, so the clean button is the per-pixel majority of all of them; the English is drawn on it in
  the original's light grey with a dark drop shadow.

usage: python3 tools/gfx.py [preview.png [FILE x0 y0 x1 y1 [scale]]]   (needs pillow)
"""
import collections, os, random, sys
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
import latinfont, pixfont, tinyfont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TL = os.path.join(ROOT, 'tl', 'gfx.txt')
EXTRACT = os.path.join(ROOT, 'extract')
SS = 4
WIDTH = {'DAT1/COMMAND.DAT': 776, 'DAT1/MAINETC.DAT': 744, 'STKA/STKCARD.DAT': 416,
         'STKA/STKPARTS.DAT': 760, 'FGTA/FGTPARTS.DAT': 652, 'DAT1/START.DAT': 648,
         'DAT1/SAVE.DAT': 152, 'DAT1/CARD.DAT': 192}
HEAD = {'DAT1/START.DAT': 1024, 'FGTA/FGTPARTS.DAT': 1024,     # two palettes (the picture is aligned only after both)
        'DAT1/CARD.DAT': 1536}     # three palettes


def luma(c):
    return (c[0] * 299 + c[1] * 587 + c[2] * 114) // 1000


class Canvas:
    """A headerless graphics file: palette of 256 + 8bpp pixels, w wide."""
    def __init__(self, data, w, head=512):
        self.w = w
        self.head = bytes(data[:head])
        self.px = bytearray(data[head:])
        self.h = len(self.px) // w
        self.pal = []
        for i in range(256):
            c = data[2 * i] | data[2 * i + 1] << 8
            self.pal.append(((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31,
                             0 if c == 0 else 0x80))
        self.cache = {}

    def idx(self, x, y):
        return self.px[y * self.w + x]

    def get(self, x, y):
        return self.pal[self.px[y * self.w + x]]

    def put(self, x, y, i):
        self.px[y * self.w + x] = i

    def index(self, rgb):
        """Nearest opaque palette entry to an RGB colour."""
        key = tuple(int(round(v)) for v in rgb[:3])
        if key not in self.cache:
            self.cache[key] = min((i for i in range(256) if self.pal[i][3]),
                                  key=lambda i: sum((a - b) ** 2 for a, b in zip(self.pal[i][:3], key)))
        return self.cache[key]

    def data(self):
        return self.head + bytes(self.px)

    def image(self, box=None):
        im = Image.frombytes('P', (self.w, self.h), bytes(self.px[:self.w * self.h]))
        im.putpalette([v for c in self.pal for v in c[:3]])
        im = im.convert('RGB')
        return im.crop(box) if box else im

# ---------------------------------------------------------------- lettering (Genghis Khan IV)

def text_masks(text, cap, widths, condense=1.0, spacing=None, descender=None):
    """Coverage images (PIL 'L', SS times the final size) of text drawn with each stroke width in
    widths (px, final scale). Returns (images, (w, h), (left, top) of the cap box) at final scale."""
    stroke = widths[0]
    s = (cap - stroke) / latinfont.C
    spacing = stroke * 0.45 if spacing is None else spacing
    pad = max(widths) / 2 + 1
    xs, x = [], pad
    for c in text:
        w, _ = latinfont.GLYPHS[c]
        xs.append(x)
        x += (w * s * condense + stroke + spacing) if c != ' ' else cap * 0.32
    width = x - spacing + pad
    if descender is None:
        descender = any(c in 'gjpqy,;' for c in text)
    height = cap + stroke + 2 * pad + (3 * s if descender else 0)
    base = pad + cap - stroke / 2
    out = []
    for sw in widths:
        im = Image.new('L', (int(width * SS) + 1, int(height * SS) + 1), 0)
        dr = ImageDraw.Draw(im)
        r = sw * SS / 2
        for c, x0 in zip(text, xs):
            for st in latinfont.GLYPHS[c][1]:
                pts = [((x0 + stroke / 2 + px * s * condense) * SS, (base - py * s) * SS) for px, py in st]
                for a, b in zip(pts, pts[1:]):
                    dr.line([a, b], fill=255, width=max(1, round(sw * SS)))
                for px, py in pts:
                    dr.ellipse((px - r, py - r, px + r, py + r), fill=255)
        out.append(im)
    return out, (width, height), (pad, pad)


def fit(lines, cap, box_w, box_h, widths_of, min_cap=5.0, min_condense=0.7, spacing=None):
    """Shrink (condense first, then cap) until every line fits box_w and all lines box_h.
    -> (cap, condense, [(masks, (w, h), (px, py))])"""
    condense = 1.0
    while True:
        r = [text_masks(l, cap, widths_of(cap), condense, spacing, descender=False) for l in lines]
        lh = cap + widths_of(cap)[-1]
        tw = max(m[1][0] for m in r) - 2 * (max(widths_of(cap)) / 2 + 1)
        if (tw <= box_w and lh * len(lines) + (len(lines) - 1) <= box_h + 1) or cap <= min_cap:
            if tw > box_w + 0.5 or lh * len(lines) > box_h + 3:
                raise ValueError('%r does not fit %dx%d' % ('|'.join(lines), box_w, box_h))
            return cap, condense, r
        if condense > min_condense and lh * len(lines) + (len(lines) - 1) <= box_h + 1:
            condense *= 0.96
        else:
            cap *= 0.95


def draw(cv, box, text, fill, outline, cap=None, align='center', bold=0.14, lw=1.0, vshift=0,
         hshift=0, shadow=None, min_cap=5.0, sharp=0.0, min_condense=0.7):
    """English (lines split on '|') in box (x0, y0, x1, y1 inclusive), fill + outline colours.
    shadow=(dx, dy): the outline colour is a drop shadow instead of a ring. sharp (0-1) pushes
    antialiased edges towards ink or background."""
    x0, y0, x1, y1 = box
    lines = text.split('|')
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    ring = outline is not None and not shadow
    widths_of = lambda c: [max(1.0, c * bold)] + ([max(1.0, c * bold) + 2 * lw] if ring else [])
    cap = cap or min(bh / len(lines) * 0.62, 22)
    cap = min(cap, bh / len(lines) * 0.75)
    sx, sy = shadow or (0, 0)
    cap, condense, rs = fit(lines, cap, bw - 2 - sx, bh - sy, widths_of, min_cap, min_condense)
    lh = cap + widths_of(cap)[-1] + (1 if len(lines) > 1 else 0)
    total = lh * len(lines) - (1 if len(lines) > 1 else 0)
    top = y0 + (bh - sy - total) / 2 + vshift

    def cover(v):
        if sharp:
            v = min(1.0, max(0.0, (v - 0.5) * (1 + 3 * sharp) + 0.5))
        return v
    for k, (masks, (tw, th), (px, py)) in enumerate(rs):
        size = (int(tw) + 1, int(th) + 1)
        layers = [m.resize(size, Image.BOX) for m in masks]
        inkw = tw - 2 * px
        ox = {'center': x0 + (bw - sx - inkw) / 2, 'left': x0 + 1, 'right': x1 - sx - inkw}[align] - px + hshift
        oy = top + k * lh - py + (widths_of(cap)[-1] - widths_of(cap)[0]) / 2
        ox, oy = int(round(ox)), int(round(oy))
        get = lambda l, x, y: cover(l.getpixel((x, y)) / 255) if 0 <= x < size[0] and 0 <= y < size[1] else 0
        for y in range(-1, size[1] + sy + 1):
            for x in range(-1, size[0] + sx + 1):
                tx, ty = ox + x, oy + y
                if not (x0 <= tx <= x1 and y0 <= ty <= y1):
                    continue
                c = get(layers[0], x, y)
                if shadow:
                    e = get(layers[0], x - sx, y - sy) if outline else 0
                else:
                    e = get(layers[1], x, y) if ring else 0
                if c <= 0.04 and e <= 0.08:
                    continue
                col = cv.get(tx, ty)[:3]
                if e > 0:
                    col = tuple(p + (q - p) * min(1, e * 1.3) for p, q in zip(col, outline))
                if c > 0:
                    col = tuple(p + (q - p) * min(1, c * 1.15) for p, q in zip(col, fill))
                cv.put(tx, ty, cv.index(col))

def erase(cv, box, mask, seed=0):
    """Inpaint masked pixels from the outside in (onion peel): each pass fills the pixels with the
    most known neighbours by copying a random known pixel within 2 px, so the background's grain
    continues under the text."""
    x0, y0, x1, y1 = box
    rnd = random.Random(seed)
    todo = {p for p in mask if x0 <= p[0] <= x1 and y0 <= p[1] <= y1}
    near = [(dx, dy) for dx in range(-2, 3) for dy in range(-2, 3) if dx or dy]

    def known(x, y):
        return [(x + dx, y + dy) for dx, dy in near
                if x0 <= x + dx <= x1 and y0 <= y + dy <= y1 and (x + dx, y + dy) not in todo]
    while todo:
        cand = {p: known(*p) for p in sorted(todo)}
        best = max(len(v) for v in cand.values())
        if best == 0:
            break
        need = max(1, min(best, 8))
        layer = [p for p, v in cand.items() if len(v) >= need]
        for p in layer:
            cv.put(p[0], p[1], cv.idx(*rnd.choice(cand[p])))
        todo -= set(layer)

def pix_width(text):
    g = pixfont.glyphs()
    return sum(g[pixfont.MACRONS.get(c, c)][1] for c in text) - pixfont.SPACING


def pix_text(cv, x, y, text, ink):
    """text in the game's proportional pixel font (pixfont: 12 rows from y), palette index ink."""
    g = pixfont.glyphs()
    for c in text:
        rows, adv = g[pixfont.MACRONS.get(c, c)]
        for dy, r in enumerate(rows):
            for dx in range(8):
                if r & 0x80 >> dx:
                    cv.put(x + dx, y + dy, ink)
        x += adv

# ---------------------------------------------------------------- COMMAND.DAT buttons

BTN_W, BTN_H, BTN_X, BTN_Y = 40, 16, 336, 176
# id: (col, row) of the button in the grid (column 0 has rows 1-4 only)
BUTTONS = {
    'cmd.move': (0, 1), 'cmd.attack': (0, 2), 'cmd.special': (0, 3), 'cmd.info': (0, 4),     # 移動 攻撃 特別 情報
    'cmd.ideology': (1, 0), 'cmd.trust': (1, 1), 'cmd.figures': (1, 2), 'cmd.map': (1, 3),   # 思想 信頼 要人 マップ
    'cmd.domain': (1, 4),                                                                    # 藩
    'cmd.system': (2, 0), 'cmd.help': (2, 1), 'cmd.normal': (2, 2), 'cmd.bombard': (2, 3),   # 機能 ヘルプ 通常 砲撃
    'cmd.charge': (2, 4),                                                                    # 突撃
    'cmd.powers': (3, 0), 'cmd.persuade': (3, 1), 'cmd.meet': (3, 2), 'cmd.ooku': (3, 3),    # 勢力 説得 面会 大奥
    'cmd.doctor': (3, 4),                                                                    # 医者
    'cmd.surrender': (4, 0), 'cmd.save': (4, 1), 'cmd.load': (4, 2), 'cmd.config': (4, 3),   # 勧告 セーブ ロード 設定
    'cmd.troops': (4, 4),                                                                    # 藩兵
    'cmd.study': (5, 0), 'cmd.kendo': (5, 1), 'cmd.orders': (5, 2), 'cmd.trade': (5, 3),     # 学問 剣道 指示 商い
    'cmd.inn': (5, 4),                                                                       # 宿屋
}
BTN_STYLE = dict(shadow=(1, 1), cap=8.0, bold=0.12, sharp=0.6, min_condense=0.8, min_cap=6.5)
BTN_FILL, BTN_SHADOW = (214, 214, 214), (16, 8, 0)


def btn_origin(col, row):
    return BTN_X + BTN_W * col, BTN_Y + BTN_H * row


# buttons outside the grid: id -> (x, y, same wood as the grid); 同志 終了 (終了 has its own darker wood)
EXTRA = {'cmd.comrades': (264, 224, True), 'cmd.quit': (264, 240, False)}


def buttons(cv, tl):
    """Every button back to the clean wood (per-pixel majority), English drawn on the ones in tl."""
    inner = {(x, y) for y in range(0, 15) for x in range(2, 38)}
    wood = lambda i: cv.pal[i][0] - cv.pal[i][2] >= 45 and luma(cv.pal[i]) <= 90     # brown, not grey ink
    places = {k: btn_origin(*cr) for k, cr in BUTTONS.items()}
    places.update({k: (x, y) for k, (x, y, same) in EXTRA.items() if same})
    origins = list(places.values())
    blank = {}
    for (x, y) in inner:
        # votes from the buttons with no lettering at or next to this pixel (kanji share spots)
        clean = [cv.idx(ox + x, oy + y) for ox, oy in origins
                 if all(wood(cv.idx(ox + x + dx, oy + y + dy)) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                        if (x + dx, y + dy) in inner)]
        if clean:
            blank[x, y] = collections.Counter(clean).most_common(1)[0][0]
    for key, (ox, oy) in places.items():
        if key not in tl:
            continue
        for (x, y), i in blank.items():
            cv.put(ox + x, oy + y, i)
        erase(cv, (ox + 2, oy, ox + 37, oy + 14), {(ox + x, oy + y) for (x, y) in inner - set(blank)})
        draw(cv, (ox + 2, oy + 1, ox + 37, oy + 14), tl[key], BTN_FILL, BTN_SHADOW, **BTN_STYLE)
    for key, (ox, oy, same) in EXTRA.items():
        if key in tl and not same:          # own wood: inpaint the ink (anything not brown) and a ring
            ink = {(x, y) for y in range(oy, oy + 15) for x in range(ox + 2, ox + 38) if not wood(cv.idx(x, y))}
            mask = {(x + dx, y + dy) for (x, y) in ink for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
            erase(cv, (ox + 2, oy, ox + 37, oy + 14), mask)
            draw(cv, (ox + 2, oy + 1, ox + 37, oy + 14), tl[key], BTN_FILL, BTN_SHADOW, **BTN_STYLE)

# ---------------------------------------------------------------- COMMAND.DAT panel stat labels

# id: (x, y) of one kanji (12 x 13, white on the panel's dark wood); the numbers are text printed right
# after it. English: 3x5 capitals (tinyfont.SMALL; the only size where 3 letters fit), left-aligned
# from x - 2 (the column border is at x - 4).
STATS = {'stat.vision': (452, 107), 'stat.learning': (452, 121), 'stat.martial': (452, 134),     # 先 学 武
         'stat.rank': (452, 147), 'stat.stamina': (486, 107), 'stat.spirit': (486, 121),         # 身 体 心
         'stat.goods': (486, 134), 'stat.money': (486, 147)}                                     # 物 金


def stat_labels(cv, tl, th=110):
    """Pixels brighter than th (luma) and a 2 px ring round them are inpainted from the wood, then
    the English is drawn in the kanji's brightest colour, crisp."""
    for key, (x0, y0) in STATS.items():
        if key not in tl:
            continue
        box = (x0 - 1, y0 - 1, x0 + 12, y0 + 13)
        px = [(x, y) for y in range(box[1], box[3] + 1) for x in range(box[0], box[2] + 1)]
        ink = {p for p in px if luma(cv.get(*p)) > th}
        white = max((cv.idx(*p) for p in ink), key=lambda i: luma(cv.pal[i]))
        mask = {(x + dx, y + dy) for (x, y) in ink for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2)}
        erase(cv, (box[0] - 1, box[1], box[2] + 1, box[3]), mask)
        w, h, pts = tinyfont.render(tl[key], tinyfont.SMALL)
        if w > 14:
            raise ValueError('%s: %r is %d px wide (14 max)' % (key, tl[key], w))
        for (x, y) in pts:
            cv.put(x0 - 2 + x, y0 + 4 + y, white)


# 防御 / 迎撃 tabs (two states each: the second is 1 px to the right): id -> list of plate boxes
TABS = {'tab.defend': [(738, 1, 771, 13), (739, 17, 772, 30)],
        'tab.intercept': [(738, 33, 771, 45), (739, 49, 772, 62)]}
TAB_STYLE = dict(cap=8.0, bold=0.11, sharp=0.5, min_condense=0.75, min_cap=6.5)


def dark_labels(cv, tl, table, style, th=30):
    """Dark lettering on a light plate: pixels more than th darker (luma) than the plate's commonest
    colour (of the brighter half) and a 1 px ring are inpainted from the plate, then the English is drawn in the darkest
    ink colour."""
    for key, boxes in table.items():
        if key not in tl:
            continue
        for box in boxes:
            x0, y0, x1, y1 = box
            pts = [cv.idx(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
            mid = sorted(luma(cv.pal[i]) for i in pts)[len(pts) // 2]     # dense kanji: not the ink
            plate = collections.Counter(i for i in pts if luma(cv.pal[i]) >= mid)
            lim = luma(cv.pal[plate.most_common(1)[0][0]]) - th
            ink = {(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if luma(cv.get(x, y)) < lim}
            dark = min((cv.idx(*p) for p in ink), key=lambda i: luma(cv.pal[i]))
            mask = {(x + dx, y + dy) for (x, y) in ink for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
            erase(cv, box, mask)
            draw(cv, (x0 + 1, y0, x1 - 1, y1), tl[key], cv.pal[dark][:3], None, **style)


# Vertical title plaques (16 wide; frame at x0 / x0 + 15): 将軍 藩主 老中 家老 32 tall at y 224, 奉行 重臣
# 64 tall at y 192. Dark vertical gradient (dithered) with light grey kanji: ink = luma > 60, refilled
# (with a 1 px ring) from random background pixels of the same row; English rotated (top to bottom).
TITLES = {'title.shogun': (200, 224, 32), 'title.daimyo': (216, 224, 32), 'title.roju': (232, 224, 32),
          'title.karo': (248, 224, 32), 'title.bugyo': (304, 192, 64), 'title.jushin': (320, 192, 64)}


def titles(cv, tl):
    for key, (x0, y0, h) in TITLES.items():
        if key not in tl:
            continue
        xa, xb, ya, yb = x0 + 1, x0 + 14, y0 + 2, y0 + h - 3
        ink = {(x, y) for y in range(ya, yb + 1) for x in range(xa, xb + 1) if luma(cv.get(x, y)) > 60}
        ring = {(x + dx, y + dy) for (x, y) in ink for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if xa <= x + dx <= xb and ya <= y + dy <= yb}
        rnd = random.Random(x0)
        bg = {y: [cv.idx(x, y) for x in range(xa, xb + 1) if (x, y) not in ring] for y in range(ya, yb + 1)}
        for y in range(ya, yb + 1):
            near = min((r for r in bg if bg[r]), key=lambda r: abs(r - y))     # a full stroke row: the nearest
            for x in range(xa, xb + 1):
                if (x, y) in ring:
                    cv.put(x, y, rnd.choice(bg[near]))
        if '|' in tl[key]:               # upright 3x5 capitals, one line per part, centred
            lines = [tinyfont.render(l, PLAQUE_FONT) for l in tl[key].split('|')]
            lh = max(h for _, h, _ in lines) + 2
            ty = ya + (yb - ya + 1 - lh * len(lines) + 2) // 2
            for w, _, pts in lines:
                if w > 14:
                    raise ValueError('%s: %r is %d px wide' % (key, tl[key], w))
                tx = xa + (14 - w) // 2
                for (x, y) in pts:
                    if (x, y + 1) not in pts:
                        cv.put(tx + x, ty + y + 1, 255)
                for (x, y) in pts:
                    cv.put(tx + x, ty + y, 162)
                ty += lh
        else:                            # rotated, reads top to bottom
            draw(Rotated(cv, xa, ya + 1, 14), (0, 0, yb - ya - 2, 13), tl[key], (238, 238, 230), (0, 0, 0),
                 shadow=(1, 1), cap=8.0, bold=0.13, sharp=0.6, min_condense=0.7, min_cap=6.0)


def command(cv, tl):
    buttons(cv, tl)
    stat_labels(cv, tl)
    dark_labels(cv, tl, TABS, TAB_STYLE)
    titles(cv, tl)

# ---------------------------------------------------------------- STKCARD.DAT debate cards

# 32 x 48 cards in a 13 x 5 grid; id -> list of (col, row) (問い 答え 主張 反論 come in three colours).
# In the hand the cards overlap (21 px apart): only x 0..20 of an unselected card shows, so the hand
# cards' English is left-aligned (only a hyphen or a last column hides). Black ink, as the kanji.
CARD_W, CARD_H = 32, 48
CARDS = {
    'card.sonno': [(1, 0)], 'card.kinno': [(1, 1)], 'card.tobaku': [(1, 2)], 'card.kogi': [(1, 3)],     # 尊王 勤王 倒幕 公議
    'card.yuhan': [(1, 4)], 'card.taisei': [(2, 0)], 'card.sabaku': [(2, 1)], 'card.bakken': [(2, 2)],  # 雄藩連合 大政奉還 佐幕 幕権強化
    'card.kobu': [(2, 3)], 'card.gakumon': [(2, 4)], 'card.wagaku': [(3, 0)], 'card.yogaku': [(3, 1)],  # 公武合体 学問 和学 洋学
    'card.bugei': [(3, 2)], 'card.kenjutsu': [(3, 3)], 'card.ryuha': [(3, 4)], 'card.joho': [(4, 0)],   # 武芸 剣術 流派 情報
    'card.kokunai': [(4, 1)], 'card.sekai': [(4, 2)], 'card.zokuji': [(4, 3)],                          # 国内情勢 世界情勢 俗事
    'card.question': [(5, 0), (5, 1), (5, 2)], 'card.answer': [(6, 0), (5, 3), (5, 4)],                 # 問い 答え
    'card.claim': [(6, 1), (6, 2), (6, 3)], 'card.rebuttal': [(8, 0), (8, 1), (6, 4)],                   # 主張 反論
}
HAND = ('card.question', 'card.answer', 'card.claim', 'card.rebuttal')     # the cards held in the hand
CARD_STYLE = dict(cap=11.0, bold=0.14, sharp=0.5, min_condense=0.6, min_cap=6.0)


def card_clean(cv, ox, oy):
    """-> (face box, inner box, {(x, y): clean index}) of a card: the face colour with its frame line
    (rows / columns mostly of one non-black colour inside the face, with their mirror images; of a
    double frame only the outer line is kept, for room); the kanji go."""
    cnt = collections.Counter(cv.idx(ox + x, oy + y) for y in range(CARD_H) for x in range(CARD_W))
    face = cnt.most_common(1)[0][0]
    xs = [x for x in range(CARD_W) if sum(cv.idx(ox + x, oy + y) == face for y in range(CARD_H)) > 4]
    ys = [y for y in range(CARD_H) if sum(cv.idx(ox + x, oy + y) == face for x in range(CARD_W)) > 4]
    fx0, fx1, fy0, fy1 = xs[0], xs[-1], ys[0], ys[-1]
    dark = lambda i: luma(cv.pal[i]) < 40

    def pairs(n0, n1, pts_of, need):
        """Frame lines are symmetric: line i and its mirror n0 + n1 - i, counted together."""
        out = []
        for i in range(n0 + 1, (n0 + n1) // 2):
            c = collections.Counter(p for p in pts_of(i) + pts_of(n0 + n1 - i) if p != face and not dark(p))
            c = c.most_common(1)
            if c and c[0][1] >= need:
                out.append((i, n0 + n1 - i, c[0][0]))
        return out
    rows = pairs(fy0, fy1, lambda y: [cv.idx(ox + x, oy + y) for x in range(fx0, fx1 + 1)], 24)
    cols = pairs(fx0, fx1, lambda x: [cv.idx(ox + x, oy + y) for y in range(fy0, fy1 + 1)], 40)
    out = {(x, y): face for y in range(fy0, fy1 + 1) for x in range(fx0, fx1 + 1)}
    inner = (fx0, fy0, fx1, fy1)
    for (t, b, rc), (l, r, cc) in list(zip(rows, cols))[:1]:     # double frames -> the outer one (room)
        for x in range(l, r + 1):
            out[x, t] = out[x, b] = rc
        for y in range(t, b + 1):
            out[l, y] = out[r, y] = cc
        inner = (l, t, r, b)
    return (fx0, fy0, fx1, fy1), inner, out


def cards(cv, tl):
    for key, places in CARDS.items():
        if key not in tl:
            continue
        for col, row in places:
            ox, oy = CARD_W * col, CARD_H * row
            face, inner, clean = card_clean(cv, ox, oy)
            ink = min((cv.idx(ox + x, oy + y) for (x, y) in clean), key=lambda i: luma(cv.pal[i]))
            for (x, y), i in clean.items():
                cv.put(ox + x, oy + y, i)
            l, t, r, b = inner
            x0, x1 = ox + l + 1, ox + r - 1                 # draw() keeps 1 px more inside
            draw(cv, (x0, oy + t + 2, x1, oy + b - 2), tl[key], (0, 0, 0), None,
                 align='left' if key in HAND else 'center', **CARD_STYLE)


def stkcard(cv, tl):
    cards(cv, tl)

# ---------------------------------------------------------------- STKPARTS.DAT (760 wide)

# はい / いいえ plates (40 x 16, two looks each, stacked: はい はい いいえ いいえ in STKPARTS, はい いいえ side
# by side in MAINETC). The STKPARTS ones run past the right edge: the pixels past x 759 are simply the
# next row's first ones (y * w + x), so their boxes go to x 761. Box = inside the plate's highlight.
YN_STYLE = dict(cap=9.0, bold=0.13, sharp=0.5, min_condense=0.75, min_cap=6.5)


def yesno(x, y, dx, dy):
    """Boxes of the plates whose first one has its top-left corner at (x, y); (dx, dy) = from the
    はい plates to the いいえ ones; the second look is 16 px below each."""
    return {'yn.yes': [(x + 3, y + 2, x + 37, y + 13), (x + 3, y + 17, x + 37, y + 29)],
            'yn.no': [(x + dx + 3, y + dy + 2, x + dx + 37, y + dy + 13),
                      (x + dx + 3, y + dy + 17, x + dx + 37, y + dy + 29)]}


def stkparts(cv, tl):
    dark_labels(cv, tl, yesno(724, 168, 0, 32), YN_STYLE)

# ---------------------------------------------------------------- MAINETC.DAT (744 wide)


# Inn meal signboards 上 十両 / 並 五両 (41 x 64, wood + a dark look 64 px below; bolts in the corners):
# light ink (luma 60 above the board's commonest colour) + a 1 px ring are inpainted, then the word
# (cap 10) and the price (cap 7) in the lightest ink colour.
BOARDS = {('meal.fine', 'meal.fine_price'): (570, 12), ('meal.plain', 'meal.plain_price'): (612, 12)}
BOARD_W, BOARD_H, BOARD_DY = 35, 49, 64


def boards(cv, tl, th=60):
    for (kw, kp), (x0, y0) in BOARDS.items():
        if kw not in tl:
            continue
        for y in (y0, y0 + BOARD_DY):
            box = (x0, y, x0 + BOARD_W - 1, y + BOARD_H - 1)
            pts = [(x, yy) for yy in range(box[1], box[3] + 1) for x in range(box[0], box[2] + 1)]
            plate = collections.Counter(cv.idx(*p) for p in pts).most_common(1)[0][0]
            lim = luma(cv.pal[plate]) + th
            ink = {p for p in pts if luma(cv.get(*p)) > lim}
            light = max((cv.idx(*p) for p in ink), key=lambda i: luma(cv.pal[i]))
            erase(cv, box, {(x + dx, yy + dy) for (x, yy) in ink for dx in (-1, 0, 1) for dy in (-1, 0, 1)})
            col = cv.pal[light][:3]
            draw(cv, (box[0], y + 2, box[2], y + 26), tl[kw], col, None, cap=10.0, bold=0.14, sharp=0.5,
                 min_condense=0.75, min_cap=7.0)
            draw(cv, (box[0], y + 31, box[2], y + 47), tl[kp], col, None, cap=7.0, bold=0.14, sharp=0.5,
                 min_condense=0.75, min_cap=6.0)


# Dice game (丁半) plates, dark ink on wood inside corner ornaments: はる (張る, 42 x 32, two looks side
# by side, 40 apart) and 丁 / 半 (40 x 16, the second look 16 px below).
DICE = {'dice.bet': [(573, 143, 602, 154), (613, 143, 642, 154)],      # between the bracket rows
        'dice.even': [(578, 167, 597, 179), (578, 183, 597, 195)],     # inside the dotted brackets
        'dice.odd': [(618, 167, 637, 179), (618, 183, 637, 195)]}
DICE_STYLE = dict(cap=8.0, bold=0.13, sharp=0.5, min_condense=0.75, min_cap=6.5)


# 決定 (confirm): a vertical light slip, 14 x 43 (English across it).
SLIPS = {'btn.ok': [(650, 208, 661, 248)]}


# 設定 = the Settings window's confirm button (white on a black box x 38..63, y 198..209, magenta
# around it is left alone). 背景 (paired with SE in the label strip) is not shown there: left as is.
def settings_btn(cv, tl):
    if 'set.done' not in tl:
        return
    black = cv.idx(40, 200)
    white = max(range(256), key=lambda i: luma(cv.pal[i]) if cv.pal[i][3] else -1)
    for y in range(198, 210):
        for x in range(38, 64):
            cv.put(x, y, black)
    pix_text(cv, 38 + (26 - pix_width(tl['set.done'])) // 2, 198, tl['set.done'], white)   # game font


# Stance plaques of Info > Powers (and the domain screens): sprites 48 x 12 at u = file x (cells below,
# from the live sprite packets; 倒幕 not seen: its cell is 38 or 39), y 242, drawn with a CLUT that is
# not the file's palette (built at run time, VRAM row 495: blue / green / brown families in one
# palette; index 0 = transparent). The Powers screen puts the plaque 37 px after the domain name's
# start, and names run to 50 px (Kumamoto, Yonezawa): each plaque is redrawn only as wide as its
# word needs, right-aligned to cell + 46 (col 47 and the left part transparent), the word in
# tinyfont.SMALL capitals (8 px of text room) in gold (index 0x78) with a dark shade row (0xf7).
# Frame: the 大政奉還 plaque's edge columns; inside: random pixels of the plaque's own margins
# (columns 2, 3, 44, 45: no kanji there).
PLAQUES = {'stance.tobaku': 39, 'stance.kinno': 88, 'stance.yuhan': 184, 'stance.taisei': 232,
           'stance.bakken': 280, 'stance.kobu': 328}
PLAQUE_Y, PLAQUE_FRAME = 242, 232
PLAQUE_INK, PLAQUE_SHADE = 0x78, 0xf7
PLAQUE_FONT = {_c: ['.' * len(_r[0])] * 2 + _r for _c, _r in tinyfont.SMALL.items()}  # 2 rows for macrons
for _c, _b in (('Ō', 'O'), ('Ū', 'U')):
    PLAQUE_FONT[_c] = ['###', '...'] + tinyfont.SMALL[_b]


def plaques(cv, tl):
    left = [[cv.idx(PLAQUE_FRAME + i, PLAQUE_Y + y) for y in range(12)] for i in range(2)]
    right = [[cv.idx(PLAQUE_FRAME + 46 + i, PLAQUE_Y + y) for y in range(12)] for i in range(2)]
    edge = [cv.idx(PLAQUE_FRAME + 2, PLAQUE_Y + y) for y in range(12)]
    rnd = random.Random(495)
    for key, c in PLAQUES.items():
        if key not in tl:
            continue
        w, h, pts = tinyfont.render(tl[key], PLAQUE_FONT)
        pool = [cv.idx(c + x, PLAQUE_Y + y) for x in (2, 3, 44, 45) for y in range(2, 10)]
        pw = w + 2 + 4                    # 1 px pad each side, 2 px frame each side
        x0 = c + 47 - pw                  # last column = c + 46
        if x0 < c - 1 or w > 30:
            raise ValueError('%s: %r is %d px wide' % (key, tl[key], w))
        for x in range(c - 1, c + 48):    # whole cell (both guesses for 倒幕) transparent first
            for y in range(12):
                cv.put(x, PLAQUE_Y + y, 0)
        for y in range(12):
            cv.put(x0, PLAQUE_Y + y, left[0][y])
            cv.put(x0 + 1, PLAQUE_Y + y, left[1][y])
            cv.put(x0 + pw - 2, PLAQUE_Y + y, right[0][y])
            cv.put(x0 + pw - 1, PLAQUE_Y + y, right[1][y])
            for x in range(x0 + 2, x0 + pw - 2):
                if y in (0, 1, 10, 11):
                    v = edge[y]                     # frame rows
                else:
                    v = rnd.choice(pool)
                cv.put(x, PLAQUE_Y + y, v)
        tx, ty = x0 + 3, PLAQUE_Y + 2     # macrons on row 2, caps on rows 4..8
        for (x, y) in pts:
            if (x, y + 1) not in pts:
                cv.put(tx + x, ty + y + 1, PLAQUE_SHADE)
        for (x, y) in pts:
            cv.put(tx + x, ty + y, PLAQUE_INK)


def mainetc(cv, tl):
    settings_btn(cv, tl)
    plaques(cv, tl)
    dark_labels(cv, tl, yesno(568, 197, 40, 0), YN_STYLE)
    boards(cv, tl)
    dark_labels(cv, tl, DICE, DICE_STYLE)
    dark_labels(cv, tl, SLIPS, DICE_STYLE)

# ---------------------------------------------------------------- START.DAT (648 wide, 1024 B head)

# New-game header plates: flat blue, text in the game's 12 px font -> the text area is filled with the
# plate colour and the English drawn in pixfont. Questions: white from x 14 (as the original); the
# scenario lines: light blue with a darker blue shadow, centred.
QUESTIONS = {'start.q_ideology': 2, 'start.q_scenario': 18, 'start.q_person': 34}    # top row
SCENARIOS = {'start.scenario1': 49, 'start.scenario2': 65}


# Ideology pillars 佐幕 尊王 公議 (12 x 92 inside, noisy textures of 10-19 colours): the kanji are the
# pixels of colours the texture rows above / below them do not use (+ a 1 px ring), refilled with
# random texture pixels of the same column; then
# the English runs down the pillar (letters' tops to the right, like a book spine), gold on a dark ring.
PILLARS = {'start.sabaku': 306, 'start.sonno': 322, 'start.kogi': 338}
PILLAR_Y, PILLAR_W, PILLAR_H = 2, 12, 92


class Rotated:
    """A view of a box of cv turned a quarter: (u, v) = (along the box downwards, across it from the
    right), so text drawn into it reads top to bottom."""
    def __init__(self, cv, x0, y0, w):
        self.cv, self.x0, self.y0, self.w = cv, x0, y0, w
        self.pal, self.index = cv.pal, cv.index

    def _xy(self, u, v):
        return self.x0 + self.w - 1 - v, self.y0 + u

    def get(self, u, v):
        return self.cv.get(*self._xy(u, v))

    def put(self, u, v, i):
        self.cv.put(*self._xy(u, v), i)


def pillars(cv, tl):
    for key, x0 in PILLARS.items():
        if key not in tl:
            continue
        box = (x0, PILLAR_Y, x0 + PILLAR_W - 1, PILLAR_Y + PILLAR_H - 1)
        tex = {cv.idx(x, y) for x in range(x0, x0 + PILLAR_W) for y in list(range(2, 20)) + list(range(76, 94))}
        ink = {(x, y) for x in range(x0, x0 + PILLAR_W) for y in range(20, 76) if cv.idx(x, y) not in tex}
        rnd = random.Random(x0)
        rows = list(range(4, 20)) + list(range(76, 92))       # noise: refill from the same column
        for x, y in {(x + dx, y + dy) for (x, y) in ink for dx in (-1, 0, 1) for dy in (-1, 0, 1)}:
            if x0 <= x < x0 + PILLAR_W:
                cv.put(x, y, cv.idx(x, rnd.choice(rows)))
        for y in range(PILLAR_Y + 6, PILLAR_Y + PILLAR_H - 6):      # a dimmed band behind the text
            k = 0.4 + 0.6 * max(0, 1 - min(y - PILLAR_Y - 6, PILLAR_Y + PILLAR_H - 7 - y) / 12)
            for x in range(x0, x0 + PILLAR_W):
                cv.put(x, y, cv.index(tuple(v * k for v in cv.get(x, y)[:3])))
        draw(Rotated(cv, x0, PILLAR_Y, PILLAR_W), (2, 0, PILLAR_H - 3, PILLAR_W - 1), tl[key],
             (240, 180, 32), (24, 8, 0), shadow=(1, 1), cap=8.0, bold=0.13, sharp=0.6, min_condense=0.85, min_cap=6.5)


def start(cv, tl):
    pillars(cv, tl)
    for key, y in QUESTIONS.items():
        if key in tl:
            for yy in range(y, y + 12):
                for x in range(3, 301):
                    cv.put(x, yy, 220)
            pix_text(cv, 14, y, tl[key], 248)
    for key, y in SCENARIOS.items():
        if key in tl:
            for yy in range(y, y + 13):
                for x in range(2, 286):
                    cv.put(x, yy, 186)
            x = 2 + (284 - pix_width(tl[key])) // 2
            pix_text(cv, x + 1, y + 1, tl[key], 179)
            pix_text(cv, x, y, tl[key], 211)

# ---------------------------------------------------------------- CARD.DAT study / dōjō cards

# 192 wide after three palettes (1536 B): three 32-row strips of sea pictures, then 32 x 48 cards:
# y 96 study cards 零 壱 弐 参 (palette 1), y 144 the study venues' card backs 藩校 国学 儒学 航海術 大奥
# 蘭学 (palette 1), y 192 dōjō cards 零 壱 弐 参 (palette 2) + two sword backs. The kanji (dark grey
# ink; gold on 大奥 / 蘭学) inside each box + a 2 px ring are inpainted; numerals -> a digit in the same
# ink, backs -> the English turned a quarter (reads top to bottom, as the kanji column did).
# id: (card column, card y, palette, box inside the card)
CARD_KANJI = {
    'cards.s0': (0, 96, 1, (2, 3, 24, 21)), 'cards.s1': (1, 96, 1, (2, 3, 19, 17)),
    'cards.s2': (2, 96, 1, (2, 2, 18, 19)), 'cards.s3': (3, 96, 1, (17, 1, 30, 17)),
    'cards.d0': (0, 192, 2, (12, 2, 29, 19)), 'cards.d1': (1, 192, 2, (13, 2, 29, 19)),
    'cards.d2': (2, 192, 2, (2, 2, 17, 19)), 'cards.d3': (3, 192, 2, (15, 2, 30, 18)),
    'cards.hanko': (0, 144, 1, (2, 3, 19, 41)), 'cards.kokugaku': (1, 144, 1, (2, 3, 19, 41)),
    'cards.jugaku': (2, 144, 1, (2, 3, 19, 41)), 'cards.kokai': (3, 144, 1, (1, 2, 18, 46)),
    'cards.ooku': (4, 144, 1, (2, 3, 19, 41)), 'cards.rangaku': (5, 144, 1, (2, 3, 19, 41)),
}
GOLD_INK = ('cards.ooku', 'cards.rangaku')


def card_ink(key, c):
    if key in GOLD_INK:
        return c[0] > 90 and c[1] > 70 and c[0] - c[2] > 35
    return luma(c) < 75 and max(c[:3]) - min(c[:3]) < 56          # grey, not the blue sky / hair


def card_dat(cv, tl):
    views = []
    for k in range(3):                       # one canvas per palette, all on the same pixels
        v = Canvas(cv.head[512 * k:512 * k + 512] + bytes(cv.px), cv.w)
        v.px = cv.px
        views.append(v)
    card_letters(views, tl, CARD_KANJI)


def card_letters(views, tl, cards, x0=0, ys=None):
    """The kanji of `cards` (CARD_KANJI entries) redrawn; the block starts at x0, ys maps card y."""
    for key, (col, y0, pal, (a, b, c, d)) in cards.items():
        if key not in tl:
            continue
        v, ox = views[pal], x0 + CARD_W * col
        y0 = (ys or {}).get(y0, y0)
        box = (ox + a, y0 + b, ox + c, y0 + d)
        ink = {(x, y) for y in range(box[1], box[3] + 1) for x in range(box[0], box[2] + 1)
               if card_ink(key, v.get(x, y))}
        pick = (max if key in GOLD_INK else min)(ink, key=lambda p: luma(v.get(*p)))
        colour = v.get(*pick)[:3]
        erase(v, box,                        # refilled from the box only (not the border or a figure)
              {(x + dx, y + dy) for (x, y) in ink for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2)
               if box[0] <= x + dx <= box[2] and box[1] <= y + dy <= box[3]})
        if key[6] in 'sd':                   # a numeral card
            draw(v, box, tl[key], colour, None, cap=13.0, bold=0.17, sharp=0.5)
        else:
            w = box[2] - box[0] + 1
            draw(Rotated(v, box[0], box[1], w), (0, 0, box[3] - box[1], w - 1), tl[key], colour, None,
                 cap=9.0, bold=0.14, sharp=0.5, min_condense=0.7, min_cap=5.5)

# MAINETC.DAT holds the same 16 cards, pixel for pixel, at x 376 (y 101 study, 149 backs, 197 dōjō),
# shown with MAINETC's own palette (teal / red backs: the cards laid out after a lesson, issue #4).
# The backs are redrawn there with MAINETC's palette (copied, the CARD.DAT redraw's inpainted background
# would turn dark under it; in game this screen uses yet another, teal CLUT: seen); the numeral cards are copied from the redrawn CARD.DAT (indices the redraw brings in
# that the original rows never use -> the nearest used colour, in CARD.DAT's palette for the row).
CARD_COPY_X = 376
CARD_COPY_Y = {96: 101, 144: 149, 192: 197}


def mainetc_cards(me, tl, card_old, card_new):
    card_letters([me, me, me], tl, {k: v for k, v in CARD_KANJI.items() if v[1] == 144},
                 CARD_COPY_X, CARD_COPY_Y)
    for y0, pal in ((96, 1), (192, 2)):
        rows = range(y0, y0 + CARD_H)
        used = {card_old.idx(x, y) for y in rows for x in range(6 * CARD_W)}
        pals = Canvas(card_new.head[512 * pal:512 * pal + 512] + bytes(512), card_new.w).pal
        near = {}
        for y in rows:
            for x in range(6 * CARD_W):
                i = card_new.idx(x, y)
                if i not in used:
                    if i not in near:
                        near[i] = min(used, key=lambda j: sum((a - b) ** 2 for a, b in
                                                              zip(pals[j][:3], pals[i][:3])))
                    i = near[i]
                me.put(CARD_COPY_X + x, CARD_COPY_Y[y0] + y - y0, i)

# ---------------------------------------------------------------- FGTPARTS.DAT (652 wide, 1024 B head)

# Kendō bout parts. Two palettes: palette 2 (bytes 512..1023) colours the control legend on the right of
# the screen (button icon + a 16 x 16 kanji cell: 上 中 下 = high / middle / low cut, 逃 = flee); the
# kanji are 2 px strokes, white (146) top/left, grey (3) bottom/right, black outline (198). Palette 1
# colours the plates: <<逃げ (black, chevrons at the left, white 203 + grey 8 ink) and 連打 (= mash the
# buttons; dark red 242 inside a border). English in tinyfont MID: white ink, a 1 px shade below, outline.
FGT_LEGEND = {'fgt.high': (196, 0), 'fgt.run': (164, 16), 'fgt.mid': (196, 16), 'fgt.low': (228, 16)}
FGT_PLATES = {'fgt.flee': ((159, 2, 178, 13), 255, 203, 8), 'fgt.mash': ((214, 2, 241, 13), 242, 203, 255)}
NARROW_R = ['###.', '#..#', '#..#', '###.', '#.#.', '#..#', '#..#']   # 4 px R: "Run" fits a cell
FGT_FONT = dict(tinyfont.MID, R=NARROW_R)
FGT_FONT['!'] = ['#', '#', '#', '#', '#', '.', '#']


def tiny_text(cv, x, y, text, ink, shade, outline=None):
    """text in tinyfont.MID at cap top (x, y): ink, shade one row below, an 8-way outline."""
    font = FGT_FONT
    _, _, pts = tinyfont.render(text, font)
    pts = {(x + px, y + py) for px, py in pts}
    sh = {(px, py + 1) for px, py in pts} - pts
    if outline is not None:
        body = pts | sh
        for px, py in {(px + dx, py + dy) for px, py in body for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - body:
            cv.put(px, py, outline)
    for px, py in sh:
        cv.put(px, py, shade)
    for px, py in pts:
        cv.put(px, py, ink)


def fgtparts(cv, tl):
    for key, (x0, y0) in FGT_LEGEND.items():
        if key in tl:
            for y in range(y0, y0 + 16):
                for x in range(x0, x0 + 16):
                    cv.put(x, y, 0)
            w = tinyfont.render(tl[key], FGT_FONT)[0]
            assert w + 2 <= 16, (key, w)
            tiny_text(cv, x0 + 1, y0 + 4, tl[key], 146, 3, 198)
    for key, ((x0, y0, x1, y1), bg, ink, shade) in FGT_PLATES.items():
        if key in tl:
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    cv.put(x, y, bg)
            w = tinyfont.render(tl[key], FGT_FONT)[0]
            assert w <= x1 - x0 + 1, (key, w)
            tiny_text(cv, x0 + (x1 - x0 + 1 - w) // 2, y0 + 2, tl[key], ink, shade)

# ---------------------------------------------------------------- driver

ITEMS = {'DAT1/COMMAND.DAT': command, 'STKA/STKCARD.DAT': stkcard, 'STKA/STKPARTS.DAT': stkparts,
         'DAT1/MAINETC.DAT': mainetc, 'DAT1/START.DAT': start, 'DAT1/CARD.DAT': card_dat,
         'FGTA/FGTPARTS.DAT': fgtparts}


def load_tl():
    out = {}
    if os.path.exists(TL):
        for ln in open(TL, encoding='utf-8'):
            ln = ln.rstrip('\n')
            if not ln.strip() or ln.startswith('#'):
                continue
            k, en = ln.split('\t', 1)
            out[k] = en
    return out


def apply(file_fn):
    """{iso path: new bytes} of the graphics files with English; file_fn(path) -> clean bytes."""
    tl = load_tl()
    files, cvs = {}, {}
    for path, fn in ITEMS.items():
        cvs[path] = cv = Canvas(file_fn(path), WIDTH[path], HEAD.get(path, 512))
        fn(cv, tl)
    card = 'DAT1/CARD.DAT'
    mainetc_cards(cvs['DAT1/MAINETC.DAT'], tl, Canvas(file_fn(card), WIDTH[card], HEAD[card]), cvs[card])
    for path, cv in cvs.items():
        if cv.data() != file_fn(path):
            files[path] = cv.data()
    return files


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'build', 'gfx.png')
    path = sys.argv[2] if len(sys.argv) > 2 else 'DAT1/COMMAND.DAT'
    box = tuple(int(v) for v in sys.argv[3:7]) if len(sys.argv) > 6 else (296, 172, 576, 256)
    scale = int(sys.argv[7]) if len(sys.argv) > 7 else 3
    raw = lambda p: open(os.path.join(EXTRACT, p), 'rb').read()
    new = apply(raw)
    head = HEAD.get(path, 512)
    before = Canvas(raw(path), WIDTH[path], head).image(box)
    after = Canvas(new.get(path, raw(path)), WIDTH[path], head).image(box)
    im = Image.new('RGB', (before.width, before.height * 2 + 4))
    im.paste(before, (0, 0))
    im.paste(after, (0, before.height + 4))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.resize((im.width * scale, im.height * scale), Image.NEAREST).save(out)
    print('%s: %s' % (out, ', '.join(sorted(new)) or 'no changes'))


if __name__ == '__main__':
    main()
