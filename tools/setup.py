"""Check your own disc image and create the working folder extract/.

extract/ holds the files of the disc, so it is generated on each machine and never distributed.
Run this once after cloning.

usage: python3 tools/setup.py [ishin.bin]
"""
import hashlib, os, sys

sys.path.insert(0, os.path.dirname(__file__))
import iso

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRACT = os.path.join(ROOT, 'extract')
CLEAN = os.path.join(ROOT, 'ishin.bin')
CLEAN_SHA1 = '531683472a825223a2159138f19d1b936803f858'   # SLPS-01158, single MODE2/2352 track


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 24):
            h.update(chunk)
    return h.hexdigest()


def check_clean(path, want=CLEAN_SHA1):
    digest = sha1(path)
    if digest != want:
        sys.exit('%s: SHA-1 %s does not match the clean dump (%s)' % (path, digest, want))


def extract(disc):
    n = 0
    for name, lba, size in disc.walk():
        if name.endswith('.STR') or name == 'DMY/DUMMY.BIN':
            continue                     # movies, padding
        p = os.path.join(EXTRACT, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(disc.read(lba, size))
        n += 1
    return n


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else CLEAN
    check_clean(path)
    print('extract/: %d files' % extract(iso.Disc(path)))


if __name__ == '__main__':
    main()
