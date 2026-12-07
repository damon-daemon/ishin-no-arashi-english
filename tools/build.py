"""Build the patched disc image from the clean one and tl/.

Output: build/ishin_en.bin + .cue and build/ishin_en.xdelta. With nothing in tl/ the image is
identical to the clean one (same SHA-1): the identity build.
Grown files move into the space of DMY/DUMMY.BIN (iso.DONOR), so the image keeps its size.

usage: python3 tools/build.py [clean.bin] [out.bin]
"""
import os, subprocess, sys

sys.path.insert(0, os.path.dirname(__file__))
import font, gfx, help, iso, progstr, records, setup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'build', 'ishin_en.bin')
PATCH = 'ishin_en.xdelta'
FIXED = (iso.EXE_NAME, 'SYSTEM.CNF')       # must keep their place


def build_files(disc, recs):
    """{iso path: new bytes} of the files that change. With any English, FONT.DAT is rebuilt
    (tools/font.py: VWF hook + font, the glyphs still used, free tail for moved strings): the kept
    kanji depend on the built text, so the build repeats until the set is stable."""
    files = {}
    clean = disc.file(iso.EXE_NAME, recs)
    hc = disc.file(help.FILE, recs)
    fc = disc.file(font.FILE, recs)
    h = help.build(hc)
    g = gfx.apply(lambda p: disc.file(p, recs))
    english = bool(progstr.load_tl()) or bool(records.load_tl()) or h != hc or bool(g)
    if not english:
        return files
    # the loop: a smaller kept set gives a bigger pool. The scan also reads code bytes, which change
    # with the pool addresses, so after the first shrink the set only grows (union) for one pass.
    used = font.sjis_codes(clean, hc)
    for it in range(8):
        base, at, kept = font.layout(fc, used)
        tail = bytearray(font.LIMIT - at['pool'])
        prog = bytearray(clean)
        n, moved, pool = progstr.apply(prog, extra=(at['pool'], tail))
        r = records.apply(prog, strict=True, pool=pool, extra=(at["pool"], tail))
        now = font.sjis_codes(prog, h, bytes(tail))
        # text codes are stable after pass 1; later "new" codes are pointer / code bytes that move
        # with the pool addresses (not drawn as text): stop at pass 2
        if it and now <= used or it >= 2:
            break
        used = now if it == 0 else used | now
    else:
        sys.exit('font: the kept glyph set does not settle')
    font.patch(prog, at, kept)
    print('progstr: %d strings (%d moved, %d bytes free); records: %d fields' % (n, moved, pool.room(), r))
    print('font: %d glyphs kept of %d, pool at %08x (%d bytes)' % (kept, font.N, at['pool'], len(tail)))
    assert len(prog) == len(clean)
    files[iso.EXE_NAME] = bytes(prog)
    files[font.FILE] = font.finish(base, tail)
    files.update(g)
    if g:
        print('gfx: %s' % ', '.join(sorted(g)))
    if h != hc:
        files[help.FILE] = h
        print('help: %d -> %d bytes' % (len(hc), len(h)))
    return files


def write(clean, out, files):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    moved = iso.write_image(clean, out, files)
    print('rebuilt %s%s' % (out, ' (moved: %s)' % ', '.join(moved) if moved else ''))
    if set(moved) & set(FIXED):
        sys.exit('%s moved on the disc' % ', '.join(set(moved) & set(FIXED)))
    iso.verify(out, files)
    iso.write_cue(out[:-4] + '.cue', out, [])
    patch = os.path.join(os.path.dirname(out), PATCH)
    try:
        subprocess.run(['xdelta3', '-e', '-f', '-9', '-S', 'djw', '-B', str(1 << 28), '-s', clean, out, patch], check=True)
        print('patch %s (%d bytes)' % (patch, os.path.getsize(patch)))
    except FileNotFoundError:
        print('xdelta3 not installed; skipped patch')


def main():
    args = sys.argv[1:]
    clean = args[0] if args else setup.CLEAN
    out = args[1] if len(args) > 1 else OUT
    disc = iso.Disc(clean)
    files = build_files(disc, disc.records())
    write(clean, out, files)
    if not files:
        same = setup.sha1(out) == setup.CLEAN_SHA1
        print('identity build: SHA-1 %s the clean image' % ('matches' if same else 'DIFFERS from'))


if __name__ == '__main__':
    main()
