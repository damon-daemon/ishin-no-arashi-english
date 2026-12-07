"""English text: character set (shared with the Bakumatsu Shishiden patch).

English (tl/): UTF-8 with the macron vowels ō ū Ō Ū; '\\n' forces a line break. Typographic quotes,
dashes and ellipses are folded to ASCII. The macron vowels take the codes of ^ ~ | ` (the VWF font
will draw them there), so those four characters cannot be written.
"""
import re

MACRONS = {'ō': '^', 'ū': '~', 'Ō': '|', 'Ū': '`'}
FOLD = {'‘': "'", '’': "'", '“': '"', '”': '"', '—': '--', '–': '-', '…': '...', ' ': ' '}
FOLD.update(MACRONS)


def fold(en):
    return ''.join(FOLD.get(c, c) for c in en)


def check(en):
    """-> list of problems with an English string."""
    errs = []
    if re.search(r'[\^~|`]', en):
        errs.append('reserved character (^ ~ | ` are the macron letters)')
    bad = sorted(set(c for c in fold(en) if not (' ' <= c <= '~')))
    if bad:
        errs.append('characters not in the font: %r' % ''.join(bad))
    if re.search(r'\\(?!n)', en.replace('\\-', '')):
        errs.append('backslash other than \\n')
    return errs
