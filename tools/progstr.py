"""Strings of the program SLPS_011.58 (dialogue, help lines, menus, chronicle ...).
Adapted from the Bakumatsu Shishiden project (one image here: no overlays).

tl/progstr/*.txt: "key<TAB>English" lines, key = vaddr in hex (8 digits); \\n = newline;
English "-" = keep the Japanese (a literal minus sign alone: "\\-"); '#' starts a comment line.
Macron letters are written as they are (text.fold). Escape codes of the printer (ESC + byte) are
written {C} (ESC + printable letter) or {xf3} (ESC + other byte) and must match the Japanese.
A string without English takes the English of another string with the same Japanese
(translation memory).

Candidates: every address referenced by the program (aligned data words, lui + addiu/ori/load/store
pairs in the code, gp-relative instructions) whose bytes up to the NUL are Shift-JIS text with at
least one full-width character. Flags:
  inner    the address is inside another string (a suffix reference): stays in place
  array    followed by unreferenced strings of the same length (fixed-size records): stays in place
  noref    a gp / pair reference that cannot be repointed (lui with other users): stays in place
English that fits the string's slot (its bytes plus the compiler's zero padding to the next 4-byte
boundary) is written in place. Longer English is moved and every reference is repointed. Moved
strings go to the slack of the slots (bytes after the English's NUL, whole slots of moved strings)
and to FONT.DAT's free tail (tools/font.py, resident at 0x800e2c00..0x800f7c00).

  progstr.py export            -> script/progstr.json (every candidate, with flags)
  progstr.py show [KEY KEY] [--todo]   strings between two keys
  progstr.py apply FILE BATCH  put key<TAB>English lines into a tl file (checked)
  progstr.py stats | check
  progstr.py packs [SIZE]       -> script/packs.json: strings in the order the program uses them
                                (pointer tables entry by entry, functions by reference), cut into
                                packs of about SIZE strings (default 80) at group borders
  progstr.py pack N [--todo] [--en]   print pack N with its group headers (worker view)
"""
import collections, json, os, re, struct, sys

sys.path.insert(0, os.path.dirname(__file__))
import iso, text, vwf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TL = os.path.join(ROOT, 'tl', 'progstr')
SCRIPT = os.path.join(ROOT, 'script', 'progstr.json')
EXE = os.path.join(ROOT, 'extract', iso.EXE_NAME)
BASE, FOFF = 0x80010000, 0x800
GP = 0x800a7e0c                        # set at 0x8006c8f4
CODE = (0x8001eda0, 0x80085720)      # code (jump tables before it, data after it): no strings
BSS = (0x800a89c4, 0x800cd57c)         # cleared at 0x8006c878 (the file's tail overlaps it)
FMT = re.compile(rb'%[-+ #0]*\d*(?:\.\d+)?[hl]?[diouxXcsfeEgGp%]')
RESIDENT = []                          # [(va, bytes)] of free RAM for moved strings: none known yet
KEY = re.compile(r'[0-9a-f]{8}')
# strings whose conversions change on purpose, with their arguments (ui.py): the panel date's century
# 18 (%d) becomes an apostrophe (%c, ui.WORDS 0x80043760; the new-day blink 0x8005cfc0)
CONV_CHANGED = {'80014024': [b'%c', b'%d', b'%d', b'%d'], '8001c99c': [b'%c', b'%d', b'%d', b'%d']}


def convs(b):
    return [re.sub(rb'-?\d+([sdu])$', rb'\1', c) for c in FMT.findall(b)]


def _s16(x):
    return x - 0x10000 if x & 0x8000 else x


class Image:
    def __init__(self, data, extra=None):
        self.data = data
        self.end = BASE + len(data) - FOFF
        self.extra = extra              # (va, bytearray): a resident RAM area filled with the program

    def f(self, va):
        return va - BASE + FOFF

    def w(self, va):
        return struct.unpack_from('<I', self.data, self.f(va))[0]

    def put(self, va, b):
        if self.extra and self.extra[0] <= va < self.extra[0] + len(self.extra[1]):
            o = va - self.extra[0]
            assert o + len(b) <= len(self.extra[1])
            self.extra[1][o:o + len(b)] = b
            return
        o = self.f(va)
        assert BASE <= va and va + len(b) <= self.end
        self.data[o:o + len(b)] = b

    def __contains__(self, va):
        return BASE <= va < self.end


def _writes(w):
    op = w >> 26
    if op in (0, 0x10, 0x12):
        return (w >> 11) & 31 if op == 0 else None
    if op in (0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F) or 0x20 <= op <= 0x26:
        return (w >> 16) & 31
    if op == 0x03:
        return 31
    return None


def _is_jump(w):
    op = w >> 26
    return op in (2, 3) or (op == 0 and (w & 0x3F) in (8, 9))


class Refs:
    """Every reference into the image: code pairs, lui users, gp users, data words."""

    def __init__(self, img):
        self.img = img
        self.pairs, self.users, self.gps = collections.defaultdict(list), collections.Counter(), collections.defaultdict(list)
        self.words = collections.defaultdict(list)
        lui, end_after = {}, None
        for va in range(BASE, img.end - 3, 4):
            w = img.w(va)
            if BASE <= w < img.end and not CODE[0] <= va < CODE[1]:
                self.words[w].append(va)
            if not CODE[0] <= va < CODE[1]:
                continue
            op, rs, rt, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
            if rs == 28 and (op == 0x09 or 0x20 <= op <= 0x3F):
                self.gps[(GP + _s16(imm)) & 0xFFFFFFFF].append(va)
            if op == 0x0F:
                lui[rt] = (imm << 16, va)
            else:
                if rs in lui and (op in (0x09, 0x0D) or 0x20 <= op <= 0x3F):
                    t = (lui[rs][0] + (imm if op == 0x0D else _s16(imm))) & 0xFFFFFFFF
                    self.pairs[t].append((lui[rs][1], va))
                    self.users[lui[rs][1]] += 1
                    if 0x28 <= op <= 0x3F and rt in lui and rt != rs:
                        self.users[lui[rt][1]] += 2
                else:
                    for r in {rs, rt}:
                        if r in lui:
                            self.users[lui[r][1]] += 2
                wr = _writes(w)
                if wr in lui:
                    del lui[wr]
            if end_after is not None and va >= end_after:
                lui.clear()
                end_after = None
            if _is_jump(w):
                end_after = va + 4

    def targets(self):
        return set(self.words) | set(self.pairs) | set(self.gps)

    def of(self, va):
        """(code pairs [(lui, user)], data words [at], gp users [at], blockers [text])"""
        code = list(self.pairs.get(va, []))
        block = ['lui %x has other users' % l for l, u in code if self.users[l] != 1]
        gps = list(self.gps.get(va, []))
        return code, list(self.words.get(va, [])), gps, block


# ---------------------------------------------------------------- text

def _sjis_len(b, i):
    c = b[i]
    if (0x81 <= c <= 0x9F or 0xE0 <= c <= 0xFC) and i + 1 < len(b) and 0x40 <= b[i + 1] <= 0xFC and b[i + 1] != 0x7F:
        return 2
    return 1


def vis(b):
    """Japanese bytes -> text with \\n and the escapes as {C} / {xf3}."""
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if c == 0x1B and i + 1 < len(b):
            e = b[i + 1]
            out.append('{%s}' % chr(e) if 0x41 <= e <= 0x5A or 0x61 <= e <= 0x7A else '{x%02x}' % e)
            i += 2
        elif c == 0x0A:
            out.append('\\n')
            i += 1
        else:
            n = _sjis_len(b, i)
            out.append(b[i:i + n].decode('cp932'))
            i += n
    return ''.join(out)


def escs(b):
    return re.findall(rb'\x1b[\s\S]', b)


def is_text(b):
    """Shift-JIS text (escapes, \\n, ASCII, half-width kana) with at least one full-width character."""
    i, full = 0, 0
    while i < len(b):
        c = b[i]
        if c == 0x1B and i + 1 < len(b):
            i += 2
            continue
        n = _sjis_len(b, i)
        if n == 2:
            try:
                b[i:i + 2].decode('cp932')
            except UnicodeDecodeError:
                return False
            full += 1
        elif not (c == 0x0A or 0x20 <= c < 0x7F or 0xA1 <= c <= 0xDF):
            return False
        i += n
    return full > 0


def encode(en):
    """English (tl form) -> bytes. Raises ValueError."""
    raw = en.replace('\\-', '-')
    errs = text.check(raw.replace('\\n', ' '))
    if errs:
        raise ValueError('; '.join(errs))
    b = text.fold(raw).replace('\\n', '\n').encode('ascii')
    b = re.sub(rb'\{x([0-9a-f]{2})\}', lambda m: b'\x1b' + bytes([int(m.group(1), 16)]), b)
    return re.sub(rb'\{([A-Za-z])\}', lambda m: b'\x1b' + m.group(1), b)


def slot(img, va):
    """(Japanese bytes, room): room = bytes up to the next 4-byte boundary after its NUL, never past
    the next non-zero byte, minus one for the NUL."""
    b = img.data
    o = img.f(va)
    e = b.index(b'\0', o)
    k = e
    while k < len(b) and b[k] == 0:
        k += 1
    end = min(k, (va + (e - o) + 1 + 3) // 4 * 4 - va + o)
    return bytes(b[o:e]), end - o - 1


# ---------------------------------------------------------------- survey

def clean_image():
    return Image(bytearray(open(EXE, 'rb').read()))


def survey(img=None, refs=None):
    """[row] of every candidate string, by address."""
    img = img or clean_image()
    refs = refs or Refs(img)
    rows = {}
    for va in sorted(refs.targets()):
        if va not in img or va >= BSS[0] or CODE[0] <= va < CODE[1]:
            continue
        o = img.f(va)
        e = img.data.find(b'\0', o)
        if e < 0 or e - o > 4000 or e == o:
            continue
        b = bytes(img.data[o:e])
        if not is_text(b):
            continue
        jp, room = slot(img, va)
        rows[va] = {'key': '%08x' % va, 'jp': vis(jp), 'bytes': len(jp), 'room': room, 'flags': []}
    # not ours: the fixed-size name tables (records.py), and junk bytes before a referenced string
    import records
    for va in list(rows):
        if any(t <= va < t + stride * count for vas, stride, count, _ in records.TABLES.values() for t in vas):
            del rows[va]
            continue
        b = rows[va]['jp']
        for v2 in range(va + 1, va + rows[va]['bytes']):
            if v2 in rows and re.fullmatch(r'[ -/:-@\[-`{-~]+', b[:v2 - va]):
                del rows[va]
                break
    starts = sorted(rows)
    for va in starts:
        r = rows[va]
        code, data, gps, block = refs.of(va)
        r['refs'] = {'code': len(code), 'data': len(data), 'gp': len(gps)}
        o = img.f(va)
        if va % 4 and img.data[o - 1] != 0:
            r['flags'].append('inner')
        if block:
            r['flags'].append('noref')
        # fixed-size records: the next string starts right after the slot, has the same length and no reference
        nxt = va + r['room'] + 1
        n = 0
        while nxt not in rows and nxt < img.end:
            no = img.f(nxt)
            ne = img.data.find(b'\0', no)
            if ne - no != r['bytes'] or not is_text(bytes(img.data[no:ne])):
                break
            n += 1
            nxt += r['room'] + 1
        if n:
            r['flags'].append('array')
            r['array'] = n + 1
    # an outer string holding an inner reference cannot move or change alone
    for va in starts:
        r = rows[va]
        for v2 in starts:
            if va < v2 < va + r['bytes']:
                r['flags'].append('outer')
                break
    return [rows[va] for va in starts]


def export():
    os.makedirs(os.path.dirname(SCRIPT), exist_ok=True)
    rs = survey()
    with open(SCRIPT, 'w', encoding='utf-8') as fp:
        json.dump(rs, fp, ensure_ascii=False, indent=0)
    print('%d strings, %d characters -> %s' % (len(rs), sum(len(r['jp']) for r in rs), SCRIPT))


def rows():
    if not os.path.exists(SCRIPT):
        export()
    return json.load(open(SCRIPT, encoding='utf-8'))


# ---------------------------------------------------------------- tl files

def load_tl_file(path, key=KEY):
    out = {}
    for n, line in enumerate(open(path, encoding='utf-8'), 1):
        line = line.rstrip('\n')
        if not line or line.startswith('#'):
            continue
        k, sep, en = line.partition('\t')
        if not sep or not key.fullmatch(k):
            raise ValueError('%s:%d: not key<TAB>English' % (path, n))
        out[k] = en
    return out


def load_tl(d=TL):
    out = {}
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if fn.endswith('.txt'):
            for k, en in load_tl_file(os.path.join(d, fn)).items():
                if k in out:
                    raise ValueError('%s: key %s given twice' % (fn, k))
                out[k] = en
    return out


def resolved(tl, rs):
    """{key: English} with '-' dropped and the translation memory applied."""
    mem = {}
    by_key = {r['key']: r for r in rs}
    for k, en in tl.items():
        if en != '-' and k in by_key:
            mem.setdefault(by_key[k]['jp'], en)
    out = {}
    for r in rs:
        en = tl.get(r['key'])
        if en is None:
            en = mem.get(r['jp'])
        if en is not None and en != '-':
            out[r['key']] = pad(r['key'], en)
    return out


# Lines the game overwrites in place (the Japanese is padded with full-width spaces, which draw the
# background): the English gets trailing spaces up to that width (the VWF draws a space's background).
# [(first key, last key, pixels)]
PAD = [('8001ae18', '8001b110', 108),    # save / load screen, right-hand text (9 full-width chars)
       ('800a8920', '800a8940', 52),      # person-select window titles (誰を？ 説得 面会 誰に？ 確認,
                                          # one place: "Whom?" over "Persuade" left "Whom?ide")
       ('800a864c', '800a8654', 33),      # Troop Orders status: "Wait" over "Deploy" left "Waitoy"
       ('800110a4', '800110c4', 126),     # domain government prompts, line 1 (x 0x7c): the window
       ('80011158', '80011174', 126),
       ('800111c4', '800111c4', 126),
       ('80014088', '800140f8', 126)]     # appointments messages, the same window     # keeps "Run domain government?" (123 px) past shorter text


def pad(key, en):
    for lo, hi, px in PAD:
        if lo <= key <= hi and '\\n' not in en:
            w = vwf.width(text.fold(en))
            if w < px:
                en += ' ' * -(-(px - w) // vwf.SPACE_ADV)
    return en


# ---------------------------------------------------------------- apply

class Pool:
    def __init__(self, resident=()):
        self.free = [[va, n] for va, n in resident]

    def add(self, va, n):
        if n > 0:
            self.free.append([va, n])

    def merge(self):
        out = []
        for va, n in sorted(self.free):
            if out and out[-1][0] + out[-1][1] == va:
                out[-1][1] += n
            else:
                out.append([va, n])
        self.free = out

    def take(self, n, near_gp=False):
        for f in self.free:
            if f[1] >= n and (not near_gp or (GP - 0x8000 <= f[0] and f[0] + n <= GP + 0x8000)):
                va = f[0]
                f[0] += n
                f[1] -= n
                return va
        return None

    def room(self):
        return sum(n for _, n in self.free)


def apply(data, tl=None, resident=RESIDENT, extra=None):
    """Write tl/progstr into data (bytearray of the program). Returns (strings, moved, pool).
    extra = (va, bytearray): resident RAM loaded from elsewhere (FONT.DAT's free tail, tools/font.py);
    it is a pool range too and receives the strings moved there."""
    if extra:
        resident = list(resident) + [(extra[0], len(extra[1]))]
    cimg = clean_image()
    refs = Refs(cimg)
    rs = survey(cimg, refs)
    by_key = {r['key']: r for r in rs}
    tl = resolved(load_tl() if tl is None else tl, rs)
    pool = Pool(resident)
    if not tl:
        return 0, 0, pool
    img = Image(data, extra)
    errors, moving = [], []
    for key, en in sorted(tl.items()):
        r = by_key.get(key)
        if r is None:
            errors.append('progstr %s: not a string of the survey' % key)
            continue
        va = int(key, 16)
        jp, room = slot(cimg, va)
        try:
            b = encode(en)
        except ValueError as e:
            errors.append('progstr %s: %s: %r' % (key, e, en))
            continue
        if convs(b) != CONV_CHANGED.get(key, convs(jp)):
            errors.append('progstr %s: conversions %s, Japanese has %s' % (key, FMT.findall(b), FMT.findall(jp)))
            continue
        if escs(b) != escs(jp):
            errors.append('progstr %s: escape codes differ from the Japanese' % key)
            continue
        fixed = [f for f in r['flags'] if f in ('inner', 'array', 'outer', 'noref')]
        if len(b) <= room:
            img.put(va, b + bytes(room + 1 - len(b)))
            if not fixed:
                pool.add(va + len(b) + 1, room - len(b))
            continue
        if fixed:
            errors.append('progstr %s: %d bytes, room %d (%s: must fit)' % (key, len(b), room, ', '.join(fixed)))
            continue
        code, words, gps, block = refs.of(va)
        img.put(va, bytes(room + 1))
        pool.add(va, room + 1)
        moving.append((key, b, code, words, gps))
    pool.merge()
    placed = {}
    for key, b, code, words, gps in sorted(moving, key=lambda m: (not m[4], -len(m[1]))):
        new = placed.get(b)
        if new is None or (gps and not GP - 0x8000 <= new < GP + 0x8000 - len(b)):
            new = pool.take(len(b) + 1, bool(gps))
            if new is None:
                errors.append('progstr %s: %d bytes, no free space left%s' % (key, len(b), ' near gp' if gps else ''))
                continue
            img.put(new, b + b'\0')
            placed[b] = new
        for at in words:
            img.put(at, struct.pack('<I', new))
        for l, u in code:
            lw, uw = cimg.w(l), cimg.w(u)
            hi = (new + 0x8000) >> 16 & 0xFFFF
            lo = (new - (hi << 16)) & 0xFFFF
            if uw >> 26 == 0x0D:
                hi, lo = new >> 16, new & 0xFFFF
            img.put(l, struct.pack('<I', (lw & 0xFFFF0000) | hi))
            img.put(u, struct.pack('<I', (uw & 0xFFFF0000) | lo))
        for u in gps:
            uw = cimg.w(u)
            img.put(u, struct.pack('<I', (uw & 0xFFFF0000) | ((new - GP) & 0xFFFF)))
    if errors:
        raise ValueError('\n'.join(errors))
    return len(tl), len(moving), pool


# ---------------------------------------------------------------- commands

def show(lo=None, hi=None, todo=False):
    tl = load_tl()
    for r in rows():
        if lo and r['key'] < lo or hi and r['key'] > hi:
            continue
        if todo and r['key'] in tl:
            continue
        fl = ' [%s]' % ','.join(r['flags']) if r['flags'] else ''
        print('%s\t%s\t(%d/%d%s)' % (r['key'], r['jp'], r['bytes'], r['room'], fl))
        if r['key'] in tl:
            print('\t%s' % tl[r['key']])


PACKS = os.path.join(ROOT, 'script', 'packs.json')


def _fstart(img, va):
    v = va
    while v > CODE[0]:
        w = img.w(v)
        if w >> 16 == 0x27BD and w & 0x8000:
            return v
        v -= 4
    return CODE[0]


def groups():
    """[(label, [key or '' (a non-text pointer: speech break)])] in the program's order."""
    img = clean_image()
    refs = Refs(img)
    keys = {int(r['key'], 16): r['key'] for r in rows()}
    by = collections.defaultdict(list)
    for va, k in keys.items():
        code, data, gps, _ = refs.of(va)
        for _l, u in code:
            by[('function', _fstart(img, u))].append((u, k))
        for g in gps:
            by[('function', _fstart(img, g))].append((g, k))
        for d in data:
            t = d
            while BASE <= img.w(t - 4) < img.end and not CODE[0] <= img.w(t - 4) < CODE[1]:
                t -= 4
            by[('table', t)].append((d, k))
    out = []
    for (kind, at), refl in sorted(by.items(), key=lambda x: x[0][1]):
        refl.sort()
        seq = []
        if kind == 'table':
            end = refl[-1][0]
            for a in range(at, end + 4, 4):
                w = img.w(a)
                if w in keys:
                    seq.append(keys[w])
                elif seq and seq[-1] != '':
                    seq.append('')
        else:
            seq = [k for _, k in refl]
        out.append(('%s %08x' % (kind, at), seq))
    return out


def make_packs(size=80):
    seen, packs, cur = set(), [], []
    for label, seq in groups():
        ks = []
        for k in seq:
            if k == '' or k not in seen:
                ks.append(k)
                seen.add(k)
        while ks and ks[0] == '':
            ks.pop(0)
        while ks and ks[-1] == '':
            ks.pop()
        if not ks:
            continue
        n = sum(1 for k in ks if k)
        if cur and sum(1 for _, g in cur for k in g if k) + n > size * 1.3:
            packs.append(cur)
            cur = []
        while n > size * 1.3:               # a big table: cut at a speech break near SIZE
            cut, c = len(ks), 0
            for i, k in enumerate(ks):
                c += k != ''
                if c >= size and (k == '' or c >= size + 30):
                    cut = i
                    break
            cur.append((label, ks[:cut]))
            packs.append(cur)
            cur = []
            ks = ks[cut:]
            while ks and ks[0] == '':
                ks.pop(0)
            n = sum(1 for k in ks if k)
        cur.append((label, ks))
        if sum(1 for _, g in cur for k in g if k) >= size:
            packs.append(cur)
            cur = []
    if cur:
        packs.append(cur)
    # text area per string: a table whose strings have several lines is one window (dialogue,
    # help): every string of it gets the table's widest line and most lines
    jp = {r['key']: r['jp'] for r in rows()}
    boxes = {}
    for pk in packs:
        for label, ks in pk:
            ks = [k for k in ks if k]
            bs = [box(jp[k]) for k in ks]
            if label.startswith('function'):    # messages: the window is usually wider than the Japanese
                bs = [(max(w, 216), n) if w >= 96 and w <= 320 else (w, n) for w, n in bs]
            multi = [b for b in bs if b[1] > 1]
            if label.startswith('table') and len(multi) >= 3:
                w = collections.Counter(w for w, _ in multi).most_common(1)[0][0]
                c = collections.Counter(n for ww, n in multi if ww == w)
                n = max(n for n in c if c[n] >= 2) if any(c[n] >= 2 for n in c) else max(c)
                bs = [(w, n) if bw <= w else (bw, bn) for bw, bn in bs]
            for k, b in zip(ks, bs):
                boxes.setdefault(k, b)
    json.dump({'packs': packs, 'boxes': boxes}, open(PACKS, 'w', encoding='utf-8'), indent=0)
    allk = {r['key'] for r in rows()}
    print('%d packs -> %s; strings %d of %d' % (len(packs), PACKS, len(seen - {''}), len(allk)))


def box(jp):
    """(width px, lines) of a Japanese string's text area: its longest line at 12 px a character."""
    ls = jp.split('\\n')
    return max(sum(6 if c < '\x80' or '\uff61' <= c <= '\uff9f' else 12 for c in l) for l in ls), len(ls)


_BOXES = None


def fit(key, jp, en):
    """None, or a warning when the English wraps to more lines than the Japanese box."""
    global _BOXES
    if _BOXES is None:
        _BOXES = json.load(open(PACKS, encoding='utf-8'))['boxes'] if os.path.exists(PACKS) else {}
    w, n = _BOXES.get(key) or box(jp)
    if w < 72 or w > 320:                   # short labels (the window is usually wider than the text),
        return None                         # long lines the printer wraps by itself (window unknown)
    lines = vwf.wrap(text.fold(en), w)
    if len(lines) > n:
        return '%d lines at %d px (Japanese: %d)' % (len(lines), w, n)
    return None


def show_pack(n, todo=False, en=False):
    tl = load_tl()
    rs = {r['key']: r for r in rows()}
    pk = json.load(open(PACKS, encoding='utf-8'))
    for label, ks in pk['packs'][n]:
        print('== %s' % label)
        for k in ks:
            if k == '':
                print('--')
                continue
            if todo and k in tl:
                continue
            r = rs[k]
            fl = ' [%s]' % ','.join(r['flags']) if r['flags'] else ''
            w, nl = pk['boxes'][k]
            sz = 'auto-wrapped' if w > 320 else '%d px x %d line%s' % (w, nl, 's' if nl > 1 else '')
            print('%s\t%s\t(%s%s)' % (k, r['jp'], sz, fl))
            if en and k in tl:
                print('    EN: %s' % tl[k])


def apply_batch(fn, batch):
    """Merge key<TAB>English lines of batch into tl file fn (new keys appended), after checks."""
    rs = {r['key']: r for r in rows()}
    new = load_tl_file(batch)
    bad = [k for k in new if k not in rs]
    if bad:
        sys.exit('unknown keys: %s' % ' '.join(bad))
    for k, en in new.items():
        if en == '-':
            continue
        try:
            b = encode(en)
        except ValueError as e:
            sys.exit('%s: %s' % (k, e))
        jp = rs[k]['jp'].encode('cp932', 'replace')
        if convs(b) != CONV_CHANGED.get(k, convs(re.sub(rb'\{[^}]*\}', b'', jp))):
            sys.exit('%s: printf conversions differ from the Japanese' % k)
    for k, en in new.items():
        f = en != '-' and fit(k, rs[k]['jp'], en)
        if f:
            print('warning %s: %s' % (k, f))
    path = os.path.join(TL, fn) if not os.path.isabs(fn) else fn
    for other in sorted(os.listdir(TL)) if os.path.isdir(TL) else []:
        op = os.path.join(TL, other)
        if other.endswith('.txt') and os.path.abspath(op) != os.path.abspath(path):
            dup = sorted(set(new) & set(load_tl_file(op)))
            if dup:
                sys.exit('keys already in %s (apply them there): %s' % (other, ' '.join(dup)))
    old = load_tl_file(path) if os.path.exists(path) else {}
    lines = open(path, encoding='utf-8').read().splitlines() if os.path.exists(path) else []
    out = []
    for line in lines:
        k = line.split('\t', 1)[0]
        out.append('%s\t%s' % (k, new.pop(k)) if k in new and k in old else line)
    out += ['%s\t%s' % (k, en) for k, en in new.items()]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print('%s: %d lines' % (path, len(out)))


def stats():
    rs = rows()
    tl = load_tl()
    fl = collections.Counter(f for r in rs for f in r['flags'])
    done = sum(1 for r in rs if r['key'] in tl)
    print('%d strings, %d characters; %d with English; flags %s' % (
        len(rs), sum(len(r['jp']) for r in rs), done, dict(fl)))


def check():
    """apply with FONT.DAT's pool as the build has it (estimated with every kanji of the clean
    program and help still kept: the real build frees more)."""
    import font
    clean = open(EXE, 'rb').read()
    fc = open(os.path.join(ROOT, 'extract', *font.FILE.split('/')), 'rb').read()
    hc = open(os.path.join(ROOT, 'extract', 'DAT2', 'HELPCOM.BIN'), 'rb').read()
    _base, at, _kept = font.layout(fc, font.sjis_codes(clean, hc))
    tail = bytearray(font.LIMIT - at['pool'])
    n, moved, pool = apply(bytearray(clean), extra=(at['pool'], tail))
    print('ok: %d strings, %d moved, %d bytes free' % (n, moved, pool.room()))


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else 'stats'
    if cmd == 'export':
        export()
    elif cmd == 'show':
        keys = [x for x in a[1:] if x != '--todo']
        show(*(keys + [None, None])[:2], todo='--todo' in a)
    elif cmd == 'apply':
        apply_batch(a[1], a[2])
    elif cmd == 'stats':
        stats()
    elif cmd == 'check':
        check()
    elif cmd == 'packs':
        make_packs(int(a[1]) if len(a) > 1 else 80)
    elif cmd == 'pack':
        show_pack(int(a[1]), todo='--todo' in a, en='--en' in a)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
