#!/usr/bin/env python3
"""Writes src/tables.rt from the Unicode Character Database. A development tool: nothing runs it at build time.

    python3 -I tools/tables.py FOLDER_WITH_UCD_FILES > src/tables.rt

It needs UnicodeData.txt and PropList.txt of one Unicode version, from https://www.unicode.org/Public/<version>/ucd/.
"""
import hashlib
import os
import re
import sys

HANGUL = range(0xAC00, 0xD7A4)


def read(folder):
    kinds, classes, apart, lower = {}, {}, {}, {}
    first = None
    with open(os.path.join(folder, "UnicodeData.txt"), encoding="ascii") as lines:
        for line in lines:
            f = line.rstrip("\n").split(";")
            code = int(f[0], 16)
            if f[1].endswith(", First>"):
                first = code
                continue
            codes = range(first, code + 1) if f[1].endswith(", Last>") else (code,)
            first = None
            for c in codes:
                kinds[c] = f[2]
                if f[3] != "0":
                    classes[c] = int(f[3])
            if f[5] and not f[5].startswith("<"):
                apart[code] = [int(x, 16) for x in f[5].split()]
            if f[13]:
                lower[code] = int(f[13], 16)
    spaces = []
    version = None
    with open(os.path.join(folder, "PropList.txt"), encoding="utf-8") as lines:
        for line in lines:
            if version is None:
                version = re.match(r"# PropList-(\d+\.\d+\.\d+)\.txt", line).group(1)
            m = re.match(r"([0-9A-F]+)(?:\.\.([0-9A-F]+))?\s*; White_Space\b", line)
            if m:
                spaces.append((int(m.group(1), 16), int(m.group(2) or m.group(1), 16)))
    return version, kinds, classes, apart, lower, spaces


def whole(code, apart):
    """The full canonical decomposition of one character."""
    if code not in apart:
        return [code]
    out = []
    for part in apart[code]:
        out.extend(whole(part, apart))
    return out


def ranges(codes, tag=lambda c: ()):
    """Sorted code points as (first, last, *tag) rows, a new row where the tag changes."""
    out = []
    for c in sorted(codes):
        if out and out[-1][1] == c - 1 and out[-1][2:] == tag(c):
            out[-1] = (out[-1][0], c) + tag(c)
        else:
            out.append((c, c) + tag(c))
    return out


def table(name, kind, rows, note, each=4):
    print("/// %s" % note)
    print("pub static %s: [%s; %d] = [" % (name, kind, len(rows)))
    for at in range(0, len(rows), each):
        print("    " + " ".join(show(row) + "," for row in rows[at:at + each]))
    print("];\n")


def show(row):
    if isinstance(row, bool):
        return "true" if row else "false"
    if isinstance(row, int):
        return "0x%X" % row if row > 9 else "%d" % row
    opening, closing = ("[", "]") if isinstance(row, list) else ("(", ")")
    return opening + ", ".join(show(x) for x in row) + closing


def main():
    folder = sys.argv[1]
    version, kinds, classes, apart, lower, spaces = read(folder)
    sums = []
    for name in ("UnicodeData.txt", "PropList.txt"):
        with open(os.path.join(folder, name), "rb") as data:
            sums.append((name, hashlib.sha256(data.read()).hexdigest()))

    marks = ranges((c for c, k in kinds.items() if k == "Mn"), lambda c: (0 if c in classes else 1,))
    others = ranges((c for c in classes if kinds[c] != "Mn"), lambda c: (classes[c],))
    order = sorted({row[2] for row in others})
    signs = ranges((c for c, k in kinds.items() if k.startswith("P") and c >= 0x80), lambda c: (0,))
    left_out = ranges((c for c, k in kinds.items() if k in ("Cc", "Cf", "Co") and c >= 0x80), lambda c: (0,))
    longest = max(len(whole(c, apart)) for c in apart)
    assert longest <= 4 and not any(c in HANGUL for c in apart)
    pieces = [[c] + whole(c, apart) + [0] * (4 - len(whole(c, apart))) for c in sorted(apart)]
    lowered = [(c, to) for c, to in sorted(lower.items()) if c >= 0x80]
    assert all(c >= 0x80 for c in apart) and min(c for c, _, _ in marks) >= 0x300
    assert all(first >= 0x300 for first, _, _ in others)
    # The code counts on this: such a character always goes on with a word.
    assert not any(kinds[lower.get(c, c)].startswith("P") or any(a <= lower.get(c, c) <= b for a, b in spaces)
                   for c in classes if kinds[c] != "Mn")
    wide = [row + (0,) for row in spaces if row[0] >= 0x80]

    print("//! Tables of Unicode %s. Written by tools/tables.py: change that, not this file." % version)
    print("//!")
    print("//! Made from the Unicode Character Database:")
    for name, digest in sums:
        print("//!   %s, sha256 %s" % (name, digest))
    print("//!")
    print("//! Copyright © 1991-2026 Unicode, Inc. All rights reserved. Used under the Unicode")
    print("//! License V3, https://www.unicode.org/license.txt, which is in the file UNICODE-LICENSE.")
    print("//!")
    print("//! Rows are sorted by their first number. A range gives its first and last character and")
    print("//! a number that is said at each table, or 0.")
    print("//! ASCII is in none of them: the code decides it without a table.\n")
    print("/// The version of Unicode that these tables are from.")
    print('pub const UNICODE: &str = "%s";\n' % version)
    table("MARKS", "(u32, u32, u8)", marks,
          "Nonspacing marks (Mn). 1 where their combining class is 0, so that they end a run of marks.", 3)
    table("OTHERS", "(u32, u32, u8)", others,
          "Characters that are no Mn and have a combining class other than 0, with the class.", 3)
    table("ORDER", "u8", order, "The classes of `OTHERS`, lowest first.", 12)
    table("SIGNS", "(u32, u32, u8)", signs, "Punctuation (Pc, Pd, Pe, Pf, Pi, Po, Ps).", 3)
    table("LEFT_OUT", "(u32, u32, u8)", left_out, "Control, format and private-use characters (Cc, Cf, Co).", 3)
    table("SPACES", "(u32, u32, u8)", wide, "White space (the property White_Space).", 3)
    table("APART", "[u32; 5]", pieces,
          "A character and its full canonical decomposition, filled up with 0. Hangul is computed.", 3)
    table("LOWER", "(u32, u32)", lowered, "A character and its lower case, where that is another one.")


main()
