#!/usr/bin/env python3
"""Plants one error at a time, builds and tests, and says what caught it. The author's own helper, not part
of the library.

    python3 -I tools/plants.py [PART_OF_A_NAME]        (from the repository's folder, with a clean working tree)

It changes a file in src/, runs build.sh, and puts the file back. build.sh needs Bazel and a Rattle toolchain, as
the README says under "Building". To build on another machine, set RUN_WITH to a command that takes this folder
there and runs a shell command given as its last argument; without it the build runs here.
"""
import os
import shlex
import subprocess
import sys

PLANTS = [
    ("a word's next piece starts where the last one did", "src/lib.rt",
     "start = end.max(start.saturating_add(1));", "start = start.min(end);"),
    ("encode doesn't cut to the limit", "src/lib.rt",
     "        out.truncate(room);\n", ""),
    ("a tab is a control character", "src/text.rt",
     "(code < 0x20 && code != 0x09 && code != 0x0A && code != 0x0D)", "(code < 0x20 && code != 0x0A && code != 0x0D)"),
    ("a mark of class 0 doesn't end a run", "src/lib.rt",
     "Place::MarkThatEnds => self.settle(run, word, out),", "Place::MarkThatEnds => {}"),
    ("marks that stay keep the order of the text", "src/lib.rt",
     "                if *its == *class {", "                if *its == *its && *class == 6 {"),
    ("a word of 100 characters is already too long", "src/lib.rt",
     "if chars > MAX_WORD {", "if chars >= MAX_WORD {"),
    ("no lower case outside ASCII", "src/text.rt",
     "                    return *to;", "                    return code;"),
    ("a piece that goes on is looked up without its ##", "src/lib.rt",
     "    if !continuing {\n        return entry == part;\n    }", "    if !continuing || continuing {\n        return entry == part;\n    }"),
    ("the last part of a Hangul syllable is one too high", "src/text.rt",
     "0x11A7u32.wrapping_add(tail)", "0x11A8u32.wrapping_add(tail)"),
    ("a piece on two lines is taken", "src/lib.rt",
     "            if self.entry((held as usize).wrapping_sub(1)) == self.entry(line) {\n                return Err(Damage::Twice);\n            }", ""),
    ("the search of a table moves up to the middle row, not past it (still a right search: the loop is bounded, and the row is looked at again)", "src/text.rt",
     "                } else if code > *last {\n                    low = middle.wrapping_add(1);", "                } else if code > *last {\n                    low = middle;"),
    ("the search of a table steps over a row on its way down", "src/text.rt",
     "                if code < *first {\n                    high = middle;\n                } else if code > *last {", "                if code < *first {\n                    high = middle.saturating_sub(1);\n                } else if code > *last {"),
    ("the last check lets every list of numbers through", "src/lib.rt",
     "    if all_below(numbers.as_slice(), n) {", "    if all_below(numbers.as_slice(), n) || n > 0 {"),
    ("the last check compares with one more than the vocabulary has", "src/lib.rt",
     "    let n = n as u64;\n", "    let n = n as u64 + 1;\n"),
    ("a CJK character is no word of its own", "src/lib.rt",
     "let alone = text::is_cjk(code);", "let alone = text::is_cjk(code) && code == 0;"),
    ("a word that is too long is still kept whole", "src/lib.rt",
     "        if self.chars > MAX_WORD {\n            return;\n        }\n", ""),
    ("a run of marks is kept whole", "src/lib.rt",
     "if word.chars.saturating_add(run.len()) <= MAX_WORD {", "if word.chars <= MAX_WORD {"),
    ("a run of marks is cut one mark too early", "src/lib.rt",
     "if word.chars.saturating_add(run.len()) <= MAX_WORD {", "if word.chars.saturating_add(run.len()) < MAX_WORD {"),
    ("the text is read on when there are enough pieces", "src/lib.rt",
     "            if out.len() >= most {\n                break;\n            }\n", ""),
    ("any number of lines may fall on one place of the hash table", "src/lib.rt",
     "const MAX_STEPS: usize = 256;", "const MAX_STEPS: usize = 1 << 30;"),
    ("a blank at the end of a line stays", "src/lib.rt",
     "Some(line) => line.trim_end().as_bytes(),", "Some(line) => line.trim_end_matches('\\r').as_bytes(),"),
]


BUILD = """mkdir -p out; RUN='' SHOW=0 ./build.sh > out/plant.txt 2>&1; echo '<<<'
grep -a -E '^error|^    goal ' build.log | awk '!seen[$0]++' | cut -c1-150 | head -3
grep -a -E '^FAIL|passed, |build exit' out/plant.txt | cut -c1-150 | head -9; echo '>>>'"""


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    run_with = shlex.split(os.environ.get("RUN_WITH", "bash -c"))
    for name, path, old, new in PLANTS:
        if only not in name:
            continue
        with open(path, encoding="utf-8") as file:
            before = file.read()
        if before.count(old) != 1:
            print("NOT PLANTED (found %d times): %s" % (before.count(old), name))
            continue
        with open(path, "w", encoding="utf-8") as file:
            file.write(before.replace(old, new))
        try:
            done = subprocess.run(run_with + [BUILD], capture_output=True, text=True)
        finally:
            with open(path, "w", encoding="utf-8") as file:
                file.write(before)
        # Only what the build said, not what the command around it did.
        lines = done.stdout.partition("<<<\n")[2].partition(">>>")[0].splitlines()
        proof = any(line.startswith("build exit 1") for line in lines)
        test = any(line.startswith("FAIL") for line in lines)
        passed = any(line.endswith(" 0 failed") for line in lines)
        print("%s: %s" % ("PROOF" if proof else "TEST" if test else "NOT CAUGHT" if passed else "NO RESULT", name))
        for line in lines:
            print("      " + line)
        sys.stdout.flush()


main()
