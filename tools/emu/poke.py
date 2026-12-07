"""poke.py : write the English build's exe code (0x80010000..0x80085720) and FONT.DAT (0x800e2c00)
into our running emulator's RAM: the bytes that differ, through the GDB server (the CPU is halted
meanwhile and GDB writes drop stale JIT blocks; a write into /dev/shm was undone by the state load).
Run after a state has loaded (restart.sh with POKE=1 does it), so a state from an older build runs
the current exe / strings without a cold boot. In the data section (0x80085720..0x800a89c4, also game
state) only the bytes the build changed from the clean exe are written (pool pointers, names). The exe's data past 0x80085720 is game state: not written. Graphics in VRAM
are not updated (cold boot or vram.py put)."""
import os, sys, mmap

D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D)
sys.path.insert(0, os.path.join(D, '..'))
import xkeys, iso, ram, gdbmem

ROOT = os.path.abspath(os.path.join(D, '..', '..'))
CODE_END = 0x80085720
DATA_END = 0x800a89c4


def main():
    disc = iso.Disc(os.path.join(ROOT, 'build', 'ishin_en.bin'))
    recs = disc.records()
    exe = disc.file(iso.EXE_NAME, recs)
    fnt = disc.file('DAT1/FONT.DAT', recs)
    m = ram.ram()
    code = exe[0x800:0x800 + CODE_END - 0x80010000]
    runs = []
    for base, new in ((0x80010000, code), (0x800e2c00, fnt)):
        o = base & 0x1fffff
        for k in range(len(new)):
            if new[k] != m[o + k]:
                if runs and base + k - runs[-1][1] <= 16:
                    runs[-1][1] = base + k + 1
                else:
                    runs.append([base + k, base + k + 1, new, base])
    clean = open(os.path.join(ROOT, 'extract', iso.EXE_NAME), 'rb').read()
    for k in range(CODE_END - 0x80010000 + 0x800, DATA_END - 0x80010000 + 0x800):
        a = 0x80010000 + k - 0x800
        if exe[k] != clean[k] and m[a & 0x1fffff] != exe[k]:
            if runs and runs[-1][2] is exe and a == runs[-1][1]:   # no gaps: game state
                runs[-1][1] = a + 1
            else:
                runs.append([a, a + 1, exe, 0x80010000 - 0x800])
    # the font pointers the game stores at boot (0x80058f44: glyphs, replacement, table at
    # gp + 0xd1c / 0xd24 / 0xd28) from this build's lui / ori pairs
    import struct
    for lui, var in ((0x80058f58, 0x800a8b28), (0x80058f60, 0x800a8b30), (0x80058f68, 0x800a8b34)):
        o = lui - 0x80010000 + 0x800
        hi, lo = struct.unpack_from('<HxxHxx', exe, o)
        v = struct.pack('<I', hi << 16 | lo)
        if m[var & 0x1fffff:(var & 0x1fffff) + 4] != v:
            runs.append([var, var + 4, v, var])
    g = gdbmem.G()
    n = 0
    for a, b, new, base in runs:
        while a < b:
            k = min(b - a, 0x200)
            r = g.cmd('M%x,%x:%s' % (a, k, new[a - base:a - base + k].hex()))
            assert r == 'OK', r
            a += k; n += k
    g.resume()
    print('poked %d B in %d runs' % (n, len(runs)))


if __name__ == '__main__':
    main()
