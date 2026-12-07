"""Fixed-size name fields of the program's data tables (not referenced one by one: the code indexes
the table), e.g. surnames, given names, domains, titles.

tl/records/*.txt: "table:index<TAB>English" lines (same rules as tl/progstr). English must fit the
field (room = field size - 1; a table with copies that differ takes "first / second") until the names engine (later milestone) gives them more space.

  records.py export          -> script/records.json
  records.py show [TABLE]
  records.py check
"""
import json, os, struct, sys

sys.path.insert(0, os.path.dirname(__file__))
import progstr

ROOT = progstr.ROOT
TL = os.path.join(ROOT, 'tl', 'records')
SCRIPT = os.path.join(ROOT, 'script', 'records.json')
# name: (vaddrs of the copies, stride, count, field bytes incl. NUL)
TABLES = {
    'region': ((0x8008ab8c,), 7, 16, 7),          # regions and cities (東北 .. 鹿児島), 　-padded
    'surname': ((0x8008b1b4,), 7, 202, 7),        # surnames (坂本 島津 ...)
    'title': ((0x8008b740,), 7, 19, 7),           # ranks / statuses (天皇 大臣 ... ｿﾉ他)
    'ideology': ((0x8008b800,), 5, 3, 5),         # 尊王 公議 佐幕
    'domain': ((0x8008b810,), 7, 23, 7),          # domains / provinces (盛岡 .. 肥前)
    'stance': ((0x8008b7c8,), 9, 6, 9),           # domain stances / goals (勤王 倒幕 雄藩連合 大政奉還 幕権強化 公武合体)
    # persons: given name[12], u32 (reading code?), u32 (value); two copies (scenarios?)
    'given': ((0x8008da90, 0x80091464), 20, 231, 12),
}


# Names engine: these tables move to FONT.DAT's pool with a wider stride (room = stride - 1). Every
# user computes table + index * 7 as sll A, X, 3 / subu R, A, X / lui+addiu T / addu D, R, T (index * 5:
# sll A, X, 2 / addu R, A, X): the combine becomes addu R, A, A (index * 16 / * 8), the pair the new
# address. 24 sites, found by sites() from the table's lui / addiu pairs. index * 9 (stance: sll A, X, 3 /
# addu R, A, X) the same way, with the sll's shift raised too (index * 32: two sites).
WIDE = {'region': 16, 'surname': 16, 'title': 16, 'domain': 16, 'ideology': 8, 'stance': 32}
# more (sll, combine) pairs of a table whose base register is used again (not found by sites())
EXTRA = {'stance': [(0x8002b5bc, 0x8002b5c0)]}      # stance message: the new stance (s1 * 9 + s0)


def _dec(w):
    return w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, (w >> 6) & 31, w & 63


def sites(img, refs, va, stride):
    """[(lui, addiu, sll, combine, addu)] of the users of a stride-7 / 5 / 9 table."""
    k, comb = {7: (3, 0x23), 5: (2, 0x21), 9: (3, 0x21)}[stride]
    out = []
    for l, u in refs.of(va)[0]:
        t = _dec(img.w(u))[2]
        a = u + 4
        while not (_dec(img.w(a))[0] == 0 and _dec(img.w(a))[5] == 0x21 and t in _dec(img.w(a))[1:3]):
            a += 4
            assert a < u + 40, 'records: no addu after %08x' % u
        _, rs, rt, _, _, _ = _dec(img.w(a))
        r = rs if rt == t else rt
        c = a - 4
        while not (_dec(img.w(c))[0] == 0 and _dec(img.w(c))[5] == comb and _dec(img.w(c))[3] == r):
            c -= 4
            assert c > l - 48, 'records: no combine before %08x' % a
        _, ra, x, _, _, _ = _dec(img.w(c))
        sl = c - 4
        while not (_dec(img.w(sl))[0] == 0 and _dec(img.w(sl))[5] == 0 and _dec(img.w(sl))[3] == ra
                   and _dec(img.w(sl))[2] == x and _dec(img.w(sl))[4] == k):
            sl -= 4
            assert sl > c - 64, 'records: no sll before %08x' % c
        out.append((l, u, sl, c, a))
    return out


def engine(data, tl, pool, extra):
    """Move the WIDE tables into the pool (progstr.Pool of FONT.DAT's tail, extra = (va, bytearray))
    with their English (or the Japanese) and patch their users. Returns bytes used."""
    import asm
    cimg = progstr.clean_image()
    refs = progstr.Refs(cimg)
    img = progstr.Image(data, extra)
    used, errors = 0, []
    for t, stride in WIDE.items():
        (va,), old, count, field = TABLES[t]
        new = pool.take(stride * count + 3)
        if new is None:
            raise ValueError('records: no pool space for the %s table' % t)
        new = (new + 3) & ~3
        used += stride * count + 3
        for i in range(count):
            en = tl.get('%s:%03d' % (t, i))
            o = cimg.f(va + old * i)
            b = bytes(cimg.data[o:o + field]).split(b'\0')[0] if en is None or en == '-' else progstr.encode(en)
            if len(b) > stride - 1:
                errors.append('records %s:%03d: %d bytes, room %d' % (t, i, len(b), stride - 1))
                continue
            img.put(new + stride * i, b + bytes(stride - len(b)))
        hi = (new + 0x8000) >> 16 & 0xFFFF
        lo = (new - (hi << 16)) & 0xFFFF
        for l, u, sl, c, a in sites(cimg, refs, va, old) + [(None, None, sl, c, None) for sl, c in EXTRA.get(t, ())]:
            if l is not None:
                img.put(l, struct.pack('<I', (cimg.w(l) & 0xFFFF0000) | hi))
                img.put(u, struct.pack('<I', (cimg.w(u) & 0xFFFF0000) | lo))
            _, ra, _, rd, _, _ = _dec(cimg.w(c))
            img.put(c, struct.pack('<I', ra << 21 | ra << 16 | rd << 11 | 0x21))    # addu rd, ra, ra
            shift = stride.bit_length() - 2                                         # stride = 2 << shift
            assert 2 << shift == stride
            img.put(sl, struct.pack('<I', (cimg.w(sl) & ~(31 << 6)) | shift << 6))
    if errors:
        raise ValueError('\n'.join(errors))
    return used


def rows(data=None):
    data = data or open(progstr.EXE, 'rb').read()
    img = progstr.Image(data)
    out = []
    for t, (vas, stride, count, field) in TABLES.items():
        for i in range(count):
            jp = []
            for va in vas:                  # copies in table order (English "first / second" alike)
                o = img.f(va + stride * i)
                b = bytes(data[o:o + field]).split(b'\0')[0]
                if b not in jp:
                    jp.append(b)
            out.append({'key': '%s:%03d' % (t, i), 'jp': ' / '.join(progstr.vis(j) for j in jp), 'room': field - 1})
    return out


def export():
    os.makedirs(os.path.dirname(SCRIPT), exist_ok=True)
    rs = rows()
    json.dump(rs, open(SCRIPT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('%d fields -> %s' % (len(rs), SCRIPT))


def load_tl():
    out = {}
    for fn in sorted(os.listdir(TL)) if os.path.isdir(TL) else []:
        if fn.endswith('.txt'):
            for n, line in enumerate(open(os.path.join(TL, fn), encoding='utf-8'), 1):
                line = line.rstrip('\n')
                if not line or line.startswith('#'):
                    continue
                k, sep, en = line.partition('\t')
                if not sep:
                    raise ValueError('%s:%d: not key<TAB>English' % (fn, n))
                out[k] = en
    return out


LONG = []                                   # keys of the last apply that did not fit (kept Japanese)


def apply(data, tl=None, strict=False, pool=None, extra=None):
    """Write tl/records into data (bytearray). Returns the number of fields. With pool / extra (the
    build: FONT.DAT's tail), the WIDE tables move there (engine). English longer than its field is
    an error if strict, else the field keeps its Japanese (listed in LONG)."""
    tl = load_tl() if tl is None else tl
    if pool is not None:
        engine(data, tl, pool, extra)
        tl = {k: v for k, v in tl.items() if k.partition(':')[0] not in WIDE}
    img = progstr.Image(data)
    errors, long = [], LONG
    long.clear()
    for k, en in tl.items():
        t, _, i = k.partition(':')
        if t not in TABLES or not i.isdigit() or int(i) >= TABLES[t][2]:
            errors.append('records %s: no such field' % k)
            continue
        if en == '-':
            continue
        vas, stride, count, field = TABLES[t]
        try:
            b = progstr.encode(en)
        except ValueError as e:
            errors.append('records %s: %s' % (k, e))
            continue
        parts = en.split(' / ') if len(vas) > 1 else [en]     # copies that differ: "first / second"
        for n, va in enumerate(vas):
            b = progstr.encode(parts[min(n, len(parts) - 1)])
            if len(b) > field - 1:
                if strict:
                    errors.append('records %s: %d bytes, room %d' % (k, len(b), field - 1))
                else:                       # until the names engine: keep the Japanese
                    long.append(k)
                break
            img.put(va + stride * int(i), b + bytes(field - len(b)))
    if errors:
        raise ValueError('\n'.join(errors))
    return len(tl)


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else 'show'
    if cmd == 'export':
        export()
    elif cmd == 'show':
        tl = load_tl()
        for r in rows():
            if len(a) < 2 or r['key'].startswith(a[1] + ':'):
                print('%s\t%s\t(%d)%s' % (r['key'], r['jp'], r['room'], '\t' + tl[r['key']] if r['key'] in tl else ''))
    elif cmd == 'check':
        ext = (0x800f0000, bytearray(0x7000))     # a stand-in for FONT.DAT's pool
        n = apply(bytearray(open(progstr.EXE, 'rb').read()), strict=True,
                  pool=progstr.Pool([(ext[0], len(ext[1]))]), extra=ext)
        print('ok: %d fields (wide tables %s moved to the pool)' % (n, ' '.join(WIDE)))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
