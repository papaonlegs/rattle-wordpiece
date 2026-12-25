#!/usr/bin/env python3
"""Compares rattle_wordpiece with the reference tokenizer (Hugging Face `tokenizers`, set up by the model's own
tokenizer.json). For a throwaway box only.

    python -I tools/compare.py PATH_TO_CASES WORK_FOLDER

Texts: every code point alone and between two letters, and 30,000 made-up texts in many scripts. Each with two
vocabularies: the published one, and one that has every character as a piece, so the pieces spell out what the
text was turned into. Nothing here is a real note; the vocabulary is fetched and never kept.
"""
import collections
import hashlib
import json
import os
import random
import subprocess
import sys
import unicodedata

import copy
import traceback

import tokenizers
from huggingface_hub import hf_hub_download, model_info
from tokenizers import Tokenizer

REPO = "TaylorAI/bge-micro-v2"
REVISION = "3edf6d7de0faa426b09780416fe61009f26ae589"
OTHERS = ("sentence-transformers/all-MiniLM-L6-v2", "BAAI/bge-small-en-v1.5")


def with_vocabulary(setup, entries, most=None):
    """The model's own tokenizer.json with another vocabulary (or its own, if `entries` is None), as a tokenizer.

    Cutting and padding are off unless `most` is given. The numbers of [CLS] and the others follow the vocabulary.
    """
    made = copy.deepcopy(setup)
    made["padding"] = None
    made["truncation"] = None
    if most is not None:
        made["truncation"] = dict(setup.get("truncation") or {"strategy": "LongestFirst", "stride": 0}, max_length=most)
    if entries is not None:
        ids = {entry: number for number, entry in enumerate(entries)}
        made["model"]["vocab"] = ids
        made["added_tokens"] = [dict(t, id=ids[t["content"]]) for t in made.get("added_tokens", []) if t["content"] in ids]
        after = made.get("post_processor") or {}
        if after.get("type") == "TemplateProcessing":
            for special in after["special_tokens"].values():
                special["ids"] = [ids[t] for t in special["tokens"]]
        elif after.get("type") == "BertProcessing":
            after["sep"][1], after["cls"][1] = ids["[SEP]"], ids["[CLS]"]
    return Tokenizer.from_str(json.dumps(made))


def sha256(path):
    with open(path, "rb") as data:
        return hashlib.sha256(data.read()).hexdigest()


def texts_of_code_points():
    out = []
    for code in range(0x110000):
        if 0xD800 <= code <= 0xDFFF:
            continue
        out.append(chr(code))
        out.append("a" + chr(code) + "b")
    return out


def made_up(count, words):
    dice = random.Random(20261225)
    marks = [chr(c) for c in range(0x300, 0x370)] + ["\u0483", "\u0591", "\u064B", "\u0E31", "\u20DD", "\u302E",
                                                      "\u3099", "\U0001D165", "\U0001D16D", "\U00016FF0", "\u034F",
                                                      "\u0F39", "\u1AB0", "\uFE20", "\u093C", "\u094D", "\u0BCD"]
    spaces = [" ", " ", " ", "\t", "\n", "\r\n", "\u00A0", "\u2003", "\u3000", "\u2028", "\u200A", "\u0085", "\u000B"]
    odd = ["\u0000", "\u0007", "\u001F", "\u007F", "\u200B", "\u200D", "\u00AD", "\uFEFF", "\uFFFD", "\u202E", "\uE000",
           "\U000F0000", "\u2060", "\u061C", "\U000E0041"]
    signs = list("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~") + ["\u2014", "\u2019", "\u201C", "\u00BF", "\u3002", "\uFF0C",
                                                           "\u2026", "\u00B7", "\u037E", "\u1FEF", "\u20AC", "\u00A9",
                                                           "\u2E3A", "\u300C", "\uFE50", "\U0001F676", "\u05BE", "\u066A"]
    emoji = ["\U0001F600", "\U0001F468\u200D\U0001F469\u200D\U0001F467", "\U0001F44D\U0001F3FD", "\u2764\uFE0F",
             "\U0001F1EB\U0001F1F7", "1\uFE0F\u20E3", "\U0001F3F4\U000E0067\U000E0062\U000E007F", "\u263A", "\U0001FAE0"]
    vietnamese = ["Tiếng", "Việt", "đường", "phở", "người", "nước", "ĐƯỢC", "nghĩa", "trường", "Nguyễn"]
    greek = ["Ελληνικά", "γλώσσα", "ΆΝΘΡΩΠΟΣ", "ὀδυσσεύς", "ᾅδης", "ΰ", "Ωμέγα", "ς", "ΌΣΟΣ"]
    arabic = ["العربية", "مُحَمَّد", "كتاب", "ســلام", "ﷺ", "لا", "٣٤٥", "ﻻ"]
    hebrew = ["עִבְרִית", "שלום", "שָׁלוֹם", "ﬡ"]
    thai = ["ภาษาไทย", "สวัสดี", "น้ำ", "กำ", "ที่"]
    indic = ["हिन्दी", "क़िला", "বাংলা", "தமிழ்", "కొ", "ക്ഷ", "ਖ਼"]
    cyrillic = ["Русский", "ЁЖИК", "й", "ѝ", "Київ", "ї"]
    kana = ["がぎぐ", "パピプ", "ｶﾞ", "ヴ", "ひらがな", "カタカナ", "ゞ"]
    latin = ["Ångström", "ﬁnal", "Ǆ", "ǅ", "İstanbul", "ıssız", "ẞ", "Œuvre", "Ⅷ", "ℝ", "K", "Ω", "ǰ", "ṩ", "naïve",
             "café", "Zürich", "Łódź", "smörgåsbord", "ǆ", "ĳ", "ſ"]

    def word():
        kind = dice.randrange(22)
        if kind < 5:
            entry = dice.choice(words)
            return dice.choice([entry, entry.upper(), entry.title(), entry + dice.choice(words)])
        if kind == 5:
            return "".join(c + dice.choice(marks) * dice.randrange(3) for c in dice.choice(words))
        if kind == 6:
            return unicodedata.normalize("NFC", "".join(c + dice.choice(marks[:112]) for c in dice.choice(words)))
        if kind == 7:
            return dice.choice(vietnamese + greek + cyrillic + latin)
        if kind == 8:
            return dice.choice(arabic + hebrew + thai + indic + kana)
        if kind == 9:
            return "".join(chr(dice.randrange(0xAC00, 0xD7A4)) for _ in range(dice.randrange(1, 5)))
        if kind == 10:
            return "".join(chr(dice.choice([dice.randrange(0x1100, 0x1200), dice.randrange(0x3130, 0x3190),
                                            dice.randrange(0xA960, 0xA980), dice.randrange(0xD7B0, 0xD800)]))
                           for _ in range(dice.randrange(1, 5)))
        if kind == 11:
            return "".join(chr(dice.choice([dice.randrange(0x4E00, 0xA000), dice.randrange(0x3400, 0x4DC0),
                                            dice.randrange(0x20000, 0x2A6E0), dice.randrange(0xF900, 0xFB00),
                                            dice.randrange(0x2B740, 0x2CEB0), dice.randrange(0x2F800, 0x2FA20),
                                            dice.randrange(0x30000, 0x31350), dice.randrange(0x3040, 0x3100)]))
                           for _ in range(dice.randrange(1, 4))) + dice.choice(["", "abc", "\u3099"])
        if kind == 12:
            return dice.choice(emoji) + dice.choice(["", dice.choice(words), dice.choice(emoji)])
        if kind == 13:
            return dice.choice(words)[:3] + "".join(dice.choice(marks) for _ in range(dice.randrange(1, 40)))
        if kind == 14:
            entry = dice.choice(words)
            at = dice.randrange(len(entry) + 1)
            return entry[:at] + dice.choice(odd) + entry[at:]
        if kind == 15:
            return dice.choice(signs).join(dice.choice(words) for _ in range(dice.randrange(1, 4))) + dice.choice(signs)
        if kind == 16:
            length = dice.choice([dice.randrange(40, 300), 99, 100, 101, 100, 101])
            letters = dice.choice(["a", "ab", "é", "e\u0301", "한", "ß", "x\U0001D165", "й"])
            return (letters * length)[:length] if dice.randrange(2) else "".join(dice.choice(words) for _ in range(length // 4))
        if kind == 17:
            out = ""
            for _ in range(dice.randrange(1, 8)):
                code = dice.randrange(0x110000)
                out += chr(code) if not 0xD800 <= code <= 0xDFFF else "x"
            return out
        if kind == 18:
            return dice.choice(["src/lib.rt:42", "v0.3.1", "--no-verify", "a_b.c@d.org", "3.14e-07", "0xDEADBEEF", "x=y+1;",
                                "C:\\temp\\x", "#include<stdio.h>", "50%", "$1,000.00", "it's", "don't", "U.S.A."])
        if kind == 19:
            return "".join(chr(dice.randrange(0x80, 0x3000)) for _ in range(dice.randrange(1, 6)))
        if kind == 20:
            return "".join(dice.choice(marks) for _ in range(dice.randrange(1, 4))) + dice.choice(words)
        return "".join(dice.choice([dice.choice(words)[:2], dice.choice(marks), dice.choice(odd), dice.choice(signs),
                                    dice.choice(spaces), chr(dice.randrange(0x2000, 0x2100)),
                                    chr(dice.randrange(0x1D100, 0x1D200)), chr(dice.randrange(0x16FE0, 0x17000))])
                       for _ in range(dice.randrange(2, 12)))

    out = []
    for _ in range(count):
        text = ""
        for _ in range(dice.randrange(0, 13)):
            text += word() + dice.choice(spaces + [""])
        out.append(text)
    return out


def ours(cases, vocab, texts, work, most):
    given, got = os.path.join(work, "texts.hex"), os.path.join(work, "numbers.txt")
    with open(given, "w", encoding="ascii") as out:
        for text in texts:
            out.write(text.encode("utf-8").hex() + "\n")
    done = subprocess.run([cases, "pieces", vocab, given, got, str(most)], capture_output=True, text=True)
    print("  ours:", done.stdout.strip() or done.stderr.strip())
    with open(got, encoding="ascii") as lines:
        return [[int(x) for x in line.split()] for line in lines]


def theirs(reference, texts):
    """The reference's numbers. tokenizers 1.x encodes with a compiled tokenizer, 0.x with the tokenizer itself."""
    made = reference.compile() if hasattr(reference, "compile") else reference
    out = []
    for at in range(0, len(texts), 50000):
        out.extend(list(e.ids) for e in made.encode_batch(texts[at:at + 50000]))
    return out


def normalised(reference, text):
    """What the reference makes of a text before it splits it; a near guess if this version can't say."""
    try:
        return reference.normalizer.normalize_str(text)
    except Exception:
        return unicodedata.normalize("NFD", text).lower() + unicodedata.normalize("NFD", text.lower())


def kind_of(code):
    return unicodedata.category(chr(code))


def main():
    cases, work = sys.argv[1], sys.argv[2]
    info = model_info(REPO, revision=REVISION)
    folder = os.path.join(work, "model")
    head = hf_hub_download(REPO, "tokenizer.json", revision=REVISION, local_dir=folder)
    print("the model: huggingface.co/%s revision %s licence %s" % (REPO, REVISION, getattr(info.card_data, "license", None) if info.card_data else None))
    print("  tokenizer.json: %d bytes, sha256 %s" % (os.path.getsize(head), sha256(head)))
    with open(head, encoding="utf-8") as file:
        setup = json.load(file)
    # The vocabulary as a vocab.txt, written from the tokenizer.json: a line for each number, in order.
    lines = sorted(setup["model"]["vocab"].items(), key=lambda entry: entry[1])
    assert [number for _, number in lines] == list(range(len(lines)))
    vocab = os.path.join(work, "vocab.txt")
    with open(vocab, "w", encoding="utf-8", newline="\n") as out:
        for entry, _ in lines:
            out.write(entry + "\n")
    print("  its vocabulary as a vocab.txt: %d lines, %d bytes, sha256 %s" % (len(lines), os.path.getsize(vocab), sha256(vocab)))
    for other in OTHERS:
        try:
            theirs_vocab = hf_hub_download(other, "vocab.txt", revision=model_info(other).sha, local_dir=os.path.join(work, other.replace("/", "-")))
            print("  vocab.txt of %s: sha256 %s (%s)" % (other, sha256(theirs_vocab), "the same" if sha256(theirs_vocab) == sha256(vocab) else "ANOTHER"))
        except Exception as why:
            print("  vocab.txt of %s was not fetched: %r" % (other, why))
    print("reference: tokenizers %s, set up by the model's own tokenizer.json; this Python knows Unicode %s" % (
        tokenizers.__version__, unicodedata.unidata_version))
    print("  a Tokenizer can: %s" % " ".join(n for n in dir(Tokenizer) if not n.startswith("_")))
    with open(head, encoding="utf-8") as file:
        setup = json.load(file)
    print("  tokenizer.json: normalizer %s; pre_tokenizer %s; post_processor %s; model %s; added_tokens %s" % (
        json.dumps(setup["normalizer"]), json.dumps(setup["pre_tokenizer"]), json.dumps(setup.get("post_processor"))[:400],
        json.dumps({k: v for k, v in setup["model"].items() if k != "vocab"}),
        json.dumps([(t["content"], t["id"]) for t in setup.get("added_tokens", [])])))
    print("  it cuts at %s and pads %s; both are turned off for the comparison" % (
        json.dumps(setup.get("truncation")), "yes" if setup.get("padding") else "no"))

    print("== reading the published vocabulary, three ways")
    for way in ("flat", "tree", "sorted"):
        print(subprocess.run([cases, "load", vocab, way], capture_output=True, text=True).stdout.rstrip())
    reference = with_vocabulary(setup, None)

    with open(vocab, encoding="utf-8") as lines:
        words = [line.rstrip("\n") for line in lines]
    words_by_number = list(words)
    words = [w for w in words if not w.startswith("##") and not w.startswith("[") and len(w) > 1]
    single = texts_of_code_points()
    random_texts = made_up(30000, words)
    print("texts: %d of one code point (alone, and between a and b), %d made up, %d characters in those" % (
        len(single), len(random_texts), sum(len(t) for t in random_texts)))

    # The vocabulary with every character that the reference leaves in a text.
    seen = set()
    for text in single[::2] + random_texts:
        seen.update(normalised(reference, text))
    seen = sorted(c for c in seen if not c.isspace() and c not in "\x1c\x1d\x1e\x1f\x85")
    every = os.path.join(work, "every.txt")
    with open(every, "w", encoding="utf-8", newline="\n") as out:
        out.write("[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\n")
        for c in seen:
            out.write(c + "\n")
        for c in seen:
            out.write("##" + c + "\n")
    with open(every, encoding="utf-8") as lines:
        entries = [line.rstrip("\n") for line in lines]
    spelled = with_vocabulary(setup, entries)
    print("the vocabulary of every character has %d lines" % len(entries))

    bad = 0
    for name, path, tokenizer in (("published", vocab, reference), ("every character", every, spelled)):
        print("== vocabulary: %s" % name)
        for what, texts in (("one code point", single), ("made up", random_texts)):
            want = theirs(tokenizer, texts)
            got = ours(cases, path, texts, work, 100000000)
            differ = [n for n in range(len(texts)) if n >= len(got) or got[n] != want[n]]
            bad += len(differ)
            print("  %s: %d texts, %d differ; the reference gave %d numbers" % (what, len(texts), len(differ), sum(len(w) for w in want)))
            if what == "one code point":
                groups = collections.OrderedDict()
                odd = set()
                for n in differ:
                    code = ord(texts[n][0]) if n % 2 == 0 else ord(texts[n][1])
                    odd.add(code)
                    groups.setdefault((kind_of(code), "alone" if n % 2 == 0 else "inside"), []).append((code, n))
                for (kind, where), found in groups.items():
                    code, n = found[0]
                    show = (lambda ids: " ".join(entries[i] for i in ids)) if name != "published" else (lambda ids: str(ids))
                    print("    category %s, %s: %d code points, U+%04X to U+%04X; U+%04X gives %s, the reference %s" % (
                        kind, where, len(found), found[0][0], found[-1][0], code,
                        show(got[n]).encode("unicode_escape").decode(), show(want[n]).encode("unicode_escape").decode()))
            else:
                # A made-up text that differs is explained if it holds one of the code points that differ by themselves.
                unexplained = [n for n in differ if not any(ord(c) in odd for c in texts[n])]
                print("    %d of them hold a code point that differs by itself; %d don't" % (len(differ) - len(unexplained), len(unexplained)))
                name_of = (lambda i: entries[i]) if name != "published" else (lambda i: words_by_number[i])
                for n in (unexplained + differ)[:8]:
                    k = 0
                    while k < min(len(got[n]), len(want[n])) and got[n][k] == want[n][k]:
                        k += 1
                    print("    %s %s\n      ours      ... %s\n      reference ... %s" % (
                        "NOT EXPLAINED" if n in unexplained else "explained",
                        texts[n].encode("unicode_escape").decode()[:400],
                        " ".join(name_of(i) for i in got[n][max(0, k - 3):k + 5]).encode("unicode_escape").decode(),
                        " ".join(name_of(i) for i in want[n][max(0, k - 3):k + 5]).encode("unicode_escape").decode()))
        if name == "published":
            for most in (16, 64, 128):
                want = theirs(with_vocabulary(setup, None, most), random_texts)
                got = ours(cases, path, random_texts, work, most)
                differ = [n for n in range(len(random_texts)) if got[n] != want[n]]
                bad += len(differ)
                print("  made up, at most %d numbers: %d differ, %d of them with no code point that differs by itself; the longest of ours has %d, %d texts are cut" % (
                    most, len(differ), sum(1 for n in differ if not any(ord(c) in odd for c in random_texts[n])),
                    max(len(g) for g in got), sum(1 for g in got if len(g) == most)))
            marks = ["[CLS] a [SEP] b", "x[UNK]y", "[MASK]", "[PAD] [pad]", "[sep]"]
            want, got = theirs(tokenizer, marks), ours(cases, path, marks, work, 100000000)
            for n, text in enumerate(marks):
                print("  the text %r: ours %s, the reference %s%s" % (text, got[n], want[n], "" if got[n] == want[n] else "  DIFFERENT, as meant: see the README"))
    print("%d texts differ in all" % bad)



try:
    main()
except Exception:
    traceback.print_exc()
    print("THE COMPARISON STOPPED EARLY")
    sys.exit(1)
