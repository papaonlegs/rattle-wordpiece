#!/usr/bin/env python3
"""Which code points differ from the reference, by category and by the Unicode version they came with, and how
far a piece is from its first place in the hash table. tools/compare.sh runs it after tools/compare.py.

    python -I tools/ages.py PATH_TO_CASES FOLDER_THAT_COMPARE_PY_FILLED
"""
import collections
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.request

from tokenizers import Tokenizer

AGES = "https://www.unicode.org/Public/17.0.0/ucd/DerivedAge.txt"


def differing(cases, folder):
    """The code points that give other numbers than the reference's, between "a" and "b"."""
    with open(os.path.join(folder, "model", "tokenizer.json"), encoding="utf-8") as file:
        setup = json.load(file)
    setup["padding"] = setup["truncation"] = None
    reference = Tokenizer.from_str(json.dumps(setup))
    reference = reference.compile() if hasattr(reference, "compile") else reference
    codes = [c for c in range(0x110000) if not 0xD800 <= c <= 0xDFFF]
    texts = ["a" + chr(c) + "b" for c in codes]
    given, got = os.path.join(folder, "ages.hex"), os.path.join(folder, "ages.txt")
    with open(given, "w", encoding="ascii") as out:
        out.writelines(text.encode("utf-8").hex() + "\n" for text in texts)
    subprocess.run([cases, "pieces", os.path.join(folder, "vocab.txt"), given, got, "1000"], check=True, capture_output=True)
    with open(got, encoding="ascii") as lines:
        ours = [[int(x) for x in line.split()] for line in lines]
    theirs = []
    for at in range(0, len(texts), 50000):
        theirs.extend(list(e.ids) for e in reference.encode_batch(texts[at:at + 50000]))
    assert len(ours) == len(theirs) == len(codes)
    return [c for c, a, b in zip(codes, ours, theirs) if a != b]


def ages():
    out = {}
    with urllib.request.urlopen(urllib.request.Request(AGES, headers={"User-Agent": "curl/8"})) as page:
        for line in page.read().decode("utf-8").splitlines():
            m = re.match(r"([0-9A-F]+)(?:\.\.([0-9A-F]+))?\s*;\s*(\d+)\.(\d+)", line)
            if m:
                for c in range(int(m[1], 16), int(m[2] or m[1], 16) + 1):
                    out[c] = (int(m[3]), int(m[4]))
    return out


def furthest(path):
    """The most places of the hash table that src/lib.rt looks at for one line of a vocabulary."""
    with open(path, encoding="utf-8", newline="\n") as file:
        lines = [line.rstrip("\n").encode("utf-8") for line in file]
    size = max(16, 1 << (2 * len(lines) - 1).bit_length())
    taken, most = bytearray(size), 0
    for line in lines:
        state = 0xCBF29CE484222325
        for byte in line:
            state = ((state ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
        state ^= state >> 29
        step = 0
        while taken[(state + step) & (size - 1)]:
            step += 1
        taken[(state + step) & (size - 1)] = 1
        most = max(most, step + 1)
    return len(lines), size, most


def main():
    cases, folder = sys.argv[1], sys.argv[2]
    since, groups = ages(), collections.defaultdict(list)
    for code in differing(cases, folder):
        groups[(unicodedata.category(chr(code)), since.get(code, (0, 0)))].append(code)
    print("== the code points that differ between a and b, published vocabulary, by category and first Unicode version")
    for (kind, version), codes in sorted(groups.items()):
        print("  %s, Unicode %d.%d: %d, %s%s" % (kind, version[0], version[1], len(codes), " ".join("U+%04X" % c for c in codes[:6]),
                                               " and others" if len(codes) > 6 else ""))
    print("== the hash table: the most places looked at for one line (src/lib.rt allows 256)")
    for name in ("vocab.txt", "every.txt"):
        print("  %s: %d lines, a table of %d, at most %d places" % ((name,) + furthest(os.path.join(folder, name))))


main()
