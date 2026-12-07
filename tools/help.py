"""DAT2/HELPCOM.BIN: the help (風月庵 tutorial) text.

Format (Shift-JIS, CRLF lines), one record after the other:
  "#nnn" title, 4 NULs (an index record: no body),
  0xFF body (lines wrapped by hand at 19 full-width characters), 8 NULs (a few records: 6 or 12),
  link lines: "Lnnn" (index entry without text), "Lnnn・text" (see also), "Nnnn「text」" (next),
  empty lines; then the next '#'. The file ends with "N999".
The game's parser is not known yet (whether it needs the NUL counts or the 4-byte layout): the
rebuild keeps every byte between the texts as it is and changes only the texts.

Units (key -> text): help:nnn:t (title), help:nnn:b (body), help:nnn:k (k-th link line's text,
after the code, without its markers: a leading "・" / "「" and a closing "」" stay Japanese bytes, in
case the game's parser needs them). tl/help/*.txt: key<TAB>English (\\n = line break).

  help.py export    -> script/help.json
  help.py show [nnn] [nnn2] [--todo] [--en]   records nnn..nnn2
  help.py apply FILE BATCH   put key<TAB>English lines into tl/help/FILE (checked; warns when a
                             body wraps past the page: PAGE lines at WIDTH px)
  help.py check     (identity rebuild + tl check)
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(__file__))
import progstr

ROOT = progstr.ROOT
FILE = 'DAT2/HELPCOM.BIN'
SRC = os.path.join(ROOT, 'extract', 'DAT2', 'HELPCOM.BIN')
TL = os.path.join(ROOT, 'tl', 'help')
SCRIPT = os.path.join(ROOT, 'script', 'help.json')
UNIT = re.compile(rb'#(\d{3})([^\0]*)|\xff([^\0]*)|(?<=[\n\0 ])([LN](?:\d{3}|XXX)?)(?!\d)(?:\x81\x45|\x81\x75)?([^\r\n\0]+?)(?:\x81\x76)?(?=[\r\n\0])')


def units(d):
    """[(key, start, end)] of the texts, in file order."""
    out, rec, k = [], None, 0
    for m in UNIT.finditer(d):
        if m.group(1):
            rec, k = m.group(1).decode(), 0
            # the title runs up to the NUL: links of the previous record before it are separate
            out.append(('help:%s:t' % rec, m.start(2), m.end(2)))
        elif m.group(3) is not None:
            out.append(('help:%s:b' % rec, m.start(3), m.end(3)))
        else:
            out.append(('help:%s:%d' % (rec, k), m.start(5), m.end(5)))
            k += 1
    return out


def to_vis(b):
    return b.replace(b'\r\n', b'\n').decode('cp932').replace('\n', '\\n')


def rows(d=None):
    d = d or open(SRC, 'rb').read()
    return [{'key': k, 'jp': to_vis(d[s:e])} for k, s, e in units(d)]


def export():
    os.makedirs(os.path.dirname(SCRIPT), exist_ok=True)
    rs = rows()
    json.dump(rs, open(SCRIPT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('%d texts, %d characters -> %s' % (len(rs), sum(len(r['jp']) for r in rs), SCRIPT))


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


PAGE, WIDTH = 11, 240                   # the help page: ~11 lines, x 0x40..0x130 (vwf.MARGINS)


def fit(key, en):
    import text, vwf
    if not key.endswith(':b'):
        lines = vwf.wrap(text.fold(en), WIDTH)
        return '%d lines (a title / link is one line of %d px)' % (len(lines), WIDTH) if len(lines) > 1 else None
    lines = vwf.wrap(text.fold(en), WIDTH)
    return '%d lines at %d px (the page shows %d)' % (len(lines), WIDTH, PAGE) if len(lines) > PAGE else None


def apply_batch(fn, batch):
    rs = {r['key']: r for r in rows()}
    new = progstr.load_tl_file(batch, re.compile(r'help:\d{3}:\w+'))
    bad = [k for k in new if k not in rs]
    if bad:
        sys.exit('unknown keys: %s' % ' '.join(bad))
    for k, en in new.items():
        if en == '-':
            continue
        try:
            progstr.encode(en)
        except ValueError as e:
            sys.exit('%s: %s' % (k, e))
        f = fit(k, en)
        if f:
            print('warning %s: %s' % (k, f))
    path = os.path.join(TL, fn) if not os.path.isabs(fn) else fn
    lines = open(path, encoding='utf-8').read().splitlines() if os.path.exists(path) else []
    out = []
    for line in lines:
        k = line.split('\t', 1)[0]
        out.append('%s\t%s' % (k, new.pop(k)) if k in new else line)
    out += ['%s\t%s' % (k, en) for k, en in new.items()]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print('%s: %d lines' % (path, len(out)))


def build(d, tl=None):
    """HELPCOM.BIN with the English of tl; d = clean file."""
    tl = load_tl() if tl is None else tl
    us = units(d)
    keys = {k for k, _, _ in us}
    errors = ['help %s: no such text' % k for k in tl if k not in keys]
    out, at = [], 0
    for k, s, e in us:
        out.append(d[at:s])
        en = tl.get(k)
        if en is None or en == '-':
            out.append(d[s:e])
        else:
            try:
                out.append(progstr.encode(en).replace(b'\n', b'\r\n'))
            except ValueError as x:
                errors.append('help %s: %s' % (k, x))
        at = e
    out.append(d[at:])
    if errors:
        raise ValueError('\n'.join(errors))
    return b''.join(out)


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else 'show'
    if cmd == 'export':
        export()
    elif cmd == 'show':
        tl = load_tl()
        ns = [x for x in a[1:] if not x.startswith('--')]
        lo, hi = (ns + ['000', '999'])[0], (ns + [None, None])[1] or (ns[0] if ns else '999')
        for r in rows():
            n = r['key'].split(':')[1]
            if not lo <= n <= hi or '--todo' in a and r['key'] in tl:
                continue
            print('%s\t%s' % (r['key'], r['jp']))
            if '--en' in a and r['key'] in tl:
                print('    EN: %s' % tl[r['key']])
    elif cmd == 'apply':
        apply_batch(a[1], a[2])
    elif cmd == 'check':
        d = open(SRC, 'rb').read()
        assert build(d, {}) == d, 'identity rebuild differs'
        build(d)
        print('ok: %d texts, identity rebuild exact' % len(units(d)))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
