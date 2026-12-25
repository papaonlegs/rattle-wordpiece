# rattle-wordpiece

Text into the word pieces of a BERT "uncased" vocabulary, for
[Rattle](https://github.com/anthropics/rattle): the numbers that a small
sentence encoder such as all-MiniLM-L6-v2 or bge-small-en-v1.5 is fed. It gives
what the reference tokenizer gives, for text in any script. Pure and total; it
does no IO.

> **Status: experimental.** Proved total and panic-free, that the limit on the
> count holds, and that every number is a line of the vocabulary. Which pieces
> come out is tested against the reference, not proved. No outside review yet.

## Use

```starlark
bazel_dep(name = "rattle_wordpiece", version = "0.1.0")
```

```rattle
use rattle_wordpiece::Vocabulary;

let vocabulary = Vocabulary::from_text(vocab_txt)?;   // the text of vocab.txt
let numbers = vocabulary.encode("Zoë's café re-opened!", 256);
// [CLS] zoe ' s cafe re - opened ! [SEP], as their line numbers
```

## API

| Call | What it does |
|---|---|
| `Vocabulary::from_text(text)` | Reads the lines of a `vocab.txt`; a `Damage` if it is no vocabulary |
| `encode(text, most)` | `[CLS]`, the pieces, `[SEP]`: at most `most` numbers |
| `pieces(text, most)` | The pieces alone |
| `number(piece)`, `piece(number)` | A piece's line number, and back |
| `len()`, `marks()` | How many pieces; the numbers of `[UNK]`, `[CLS]`, `[SEP]` |
| `UNICODE`, `MAX_WORD` | The version of the tables; the 100 characters after which a word is `[UNK]` |

What a small `most` and an empty text give:

| | `encode` | `pieces` |
|---|---|---|
| `most` 0 | nothing | nothing |
| `most` 1 | `[CLS]` | the first piece |
| `most` 2 | `[CLS]`, `[SEP]` | the first two pieces |
| `most` 3 or more | `[CLS]`, up to `most - 2` pieces, `[SEP]` | up to `most` pieces |
| an empty text, or white space alone | `[CLS]`, `[SEP]`, if `most` is 2 or more | nothing |

With `most` 2 or more `[SEP]` is always there and always last, however much of
the text is cut off.

## The vocabulary is trusted input

`from_text` checks that the lines can be numbered and that the three marks are
there. It can't tell whether they are the right lines: **a file that was cut
off still loads if `[UNK]`, `[CLS]` and `[SEP]` come before the cut**, and the
words after it become `[UNK]` or other pieces. So the caller checks the file:
its checksum, or at least that `len()` is the number of rows the model has
(30,522 for the models above).

The hash has no secret key, so lines can be chosen that all fall on one place
of the table. That can't make reading slow without end: a piece is looked for
in at most 256 places, and a file that would need more is refused
(`Damage::TooLarge`). The published vocabulary needs 21, and one of 2,195,507
lines 15 (`results/against-the-reference.txt`).

White space at the end of a line is dropped, so "the " is the piece "the"; at
the start of a line it stays. That is what the last reader of `vocab.txt` in
`tokenizers` does (`WordPiece.read_file` of 0.23.3, tried with every character
up to U+33FF; 1.0.1 reads only `tokenizer.json`), and what `BertTokenizer` of
transformers 5.27.1 does with a folder that holds a `vocab.txt`. The older
Python code, `load_vocab`, drops the line feed alone and keeps the blank.

## What happens to a text

The steps and their order are the reference's (`BertNormalizer`,
`BertPreTokenizer`, `WordPiece` of Hugging Face `tokenizers`):

1. U+0000, U+FFFD and control, format and private-use characters are left out,
   except tab, line feed and carriage return. These and all white space
   become a space.
2. A character in one of BERT's CJK blocks is a word of its own. The sixth
   block starts at U+2B920, as in the reference, where BERT's first code had
   U+2B820.
3. Canonical decomposition, with marks in canonical order; then nonspacing
   marks (Mn) are dropped. "é" becomes "e", a Hangul syllable its two or three parts.
4. Lower case, one character to one.
5. White space ends a word. A punctuation character is a word of its own:
   Unicode's P categories, and all ASCII signs such as `$`, `+` and `~`.
6. A word of more than 100 characters is `[UNK]`. Any other is cut into the
   longest pieces from the left, `##` in front of all but the first; if some
   part has no piece, the whole word is `[UNK]`.

`encode` cuts the pieces to `most - 2` and then adds the two marks, as the
reference does when it truncates. The cut may fall inside a word. The text is
not read any further once there are enough pieces.

Whatever the text, the memory used besides the result is bounded: at most 101
characters of a word are kept, and at most 101 marks that wait for their order.

## Decisions worth knowing about

- **Tables of Unicode 17.0.0,** made by `tools/tables.py` from the Unicode
  Character Database (`UnicodeData.txt`, `PropList.txt`). The script is a
  development tool; the tables are in `src/tables.rt`, under Unicode's licence
  (`UNICODE-LICENSE`). Lower case is our own table too, so one version decides
  everything.
- **A vocabulary is one block of bytes and a flat hash table.** A process
  loads it to answer one question, so reading it has to be quick and small:
  see the figures.
- **A piece is searched from the longest entry's length down,** not from the
  end of the word, so a word of 100 characters costs little.
- **A damaged vocabulary is refused:** no line, an empty line, a piece on two
  lines, no `[UNK]`, `[CLS]` or `[SEP]`, more than 2^24 lines, more than 256
  places to look for one piece. Every line number after an empty or doubled
  line would mean another piece.
- **No offsets.** The pieces don't say where in the text they came from.

## What is proven, and what is only tested

**Proven**, for every input:

- Every function ends, and none panics, overflows or reads out of bounds
  (`#[total]` on each).
- `encode` and `pieces` never give more than `most` numbers. It is their contract.
- Every number they give is below `len()`, so it is a line of the vocabulary
  and a row of a model's table. This too is their contract (`AllBelow` in
  `specs/Lib.antt`).

The second is proved from a check and not from the splitter: both functions
end by looking at their own result, one pass over at most `most` numbers, and
give nothing if a number were too large. The splitter never makes such a
number, so the check takes nothing away; a proof about the hash table itself
would have cost three lemmas and a list invariant in every loop.

**Tested:** everything about which pieces come out. `tests/cases` runs 61
checks on small vocabularies (`results/checks-xeon-8581c-4cpu.txt`). `tools/compare.py` compares with the reference on
every code point and on 30,000 made-up texts (below). Twenty-one planted
errors were tried: see "Planted errors".

## Against the reference

The reference is Hugging Face `tokenizers` 1.0.1, set up by the
`tokenizer.json` of TaylorAI/bge-micro-v2 (revision 3edf6d7d, MIT). Its
vocabulary is, byte for byte, the `vocab.txt` of all-MiniLM-L6-v2 and of
bge-small-en-v1.5 (sha256 07eced37...38a3). `tools/compare.py` ran both on a
cloud server (`results/against-the-reference.txt`), with two vocabularies: the
published one, and one of 2,195,507 lines that has every character as a piece,
so that the pieces spell out what a text was turned into and `[UNK]` hides
nothing.

| Texts | Published vocabulary | Every character a piece |
|---|---|---|
| Each of the 1,112,064 code points alone, and between "a" and "b" | 1,033 of 2,224,128 differ | 1,075 differ |
| 30,000 made-up texts: Latin with accents, Vietnamese, Greek, Cyrillic, Arabic, Hebrew, Thai, Indic scripts, kana, Hangul syllables and single jamo, CJK of every block, emoji with joiners and flags, stacks of up to 40 marks, control and format characters, every kind of white space, code and paths, words of 99, 100, 101 and up to 300 characters, random code points | 100 differ | 386 differ |
| The same, cut at 16, at 64 and at 128 numbers | 85, 98 and 100 differ | |

Every made-up text that differs holds one of the code points that differ by
themselves; none differs for another reason. The kinds of difference:

1. **Marks and format characters that the reference's tables don't have:**
   420 nonspacing marks and 20 format characters. 435 of them came with
   Unicode 9 to 15 (U+1E94A with 9, U+0AFA with 10, U+07FD with 11). Five are
   older characters that count as nonspacing marks today and not in the
   reference's tables: U+1885 and U+1886 (Unicode 3.0), U+A9BD (5.2), U+111C9
   and U+1171E (8.0). We leave them all out, as Unicode 17 says. The reference
   takes each for an unknown letter, so the word around it becomes `[UNK]`.
2. **Characters newer than Unicode 15:** 75 marks of versions 16 and 17,
   which we leave out, and 22 new capitals and composed letters, which we
   lower or take apart. The reference doesn't know them.
3. **U+1734,** a Hanunoo sign that was a nonspacing mark until Unicode 13 and
   is a spacing one since. We keep it; the reference drops it.
4. **The names of the marks typed into a text,** such as `[SEP]` or `[MASK]`
   in capitals. The reference turns them into the marks themselves. We split
   them like any other text (`[`, `sep`, `]`), on purpose: the text of a note
   can't end a note or mask a word. A caller who wants a mark adds its number.

The first three change nothing for English and little elsewhere: the published
vocabulary has no piece for any of these characters. They would go away by
making the tables from the reference's older Unicode data, which we don't want.

One difference was found by the comparison and removed: BERT's first code
starts a CJK block at U+2B820 and the reference at U+2B920. We follow the
reference, because the models are measured with it.

The reference's own tokenizer set-up cuts at 512 and pads; `encode` cuts at
the `most` it is given and never pads.

## Reading a vocabulary

A process reads the vocabulary to answer one question, so three ways of holding
it were measured on the published 30,522 lines (`cases load`, the best of 5 in
each of four runs, on a cloud server with 4 CPUs, Intel Xeon Platinum 8581C;
`results/against-the-reference.txt`):

| | Read | Every piece looked up once | Most memory of the process |
|---|---|---|---|
| One block of bytes and a flat hash table (what the library does) | 1.3 to 1.4 ms | 0.9 ms | 1.8 MB |
| The lines, sorted, with binary search | 4.0 ms | 6.7 to 6.9 ms | 2.5 MB |
| `BTreeMap<String, u32>` | 7.3 to 7.4 ms | 5.8 to 6.0 ms | 3.1 MB |

"Read" is the time from the text in memory to a vocabulary that can be asked.
The file itself is 0.23 MB, and reading it from the disk isn't in the figures.

Splitting is not the slow part of anything. With the published vocabulary the
2,224,128 short texts of the comparison took 0.64 s and the 30,000 made-up ones
0.20 s, for 374,000 pieces and 60,000 `[CLS]` and `[SEP]`. That is the time to
turn each text from hex digits into characters, split it, and write its numbers
as decimal digits into memory. Reading and writing the files isn't in it.

## Planted errors

Twenty-one, one at a time (`tools/plants.py`, `results/planted-errors.txt`).

- **Four did not build,** because a proof failed: a word's next piece starting
  where the last one did (the loop's measure); `encode` not cutting to the
  limit; the last check letting every list through; the last check comparing
  with one more than the vocabulary has.
- **Sixteen failed a test:** a tab taken for a control character; a mark of class
  0 not ending a run of marks; marks kept in the order of the text; a word of
  100 characters already too long; no lower case outside ASCII; a piece that
  goes on looked up without its `##`; the last part of a Hangul syllable one
  too high; a piece on two lines accepted; a CJK character no word of its own;
  the table search stepping over a row; a word that is too long kept whole; a
  run of marks kept whole; a run cut one mark too early; the text read on when
  there are enough pieces; no limit on the places looked at for a piece; a
  blank kept at the end of a line.
- **One was not caught, and was no error:** the table search moving up to the
  middle row instead of past it. The search is bounded and looks at the row
  again, so the answer is the same.

## Limits

- Builds for x86-64 Linux only, as its `targets` line says.
- BERT "uncased" only: no cased models, no other normalisation, no
  SentencePiece or byte-pair vocabularies.
- An English vocabulary has few pieces of other scripts, so such text becomes
  `[UNK]` word by word. That is the model's limit, and the reference's too.
- One text at a time; no pairs of texts, no padding.

## Building

The module depends on `rattle` alone. Point it at a bootstrapped Rattle checkout,
for example with `--override_module=rattle=/path/to/rattle/rattle` or a
`local_path_override` in your root module, and include the registry:

```
common --registry=https://rattle-registry-261221.web.app
common --registry=https://bcr.bazel.build
```

To make the tables again for a new Unicode version:
`python3 -I tools/tables.py FOLDER_WITH_UCD_FILES > src/tables.rt`.

## Licence

MIT. The tables in `src/tables.rt` are derived from the Unicode Character
Database and are under the Unicode License V3, in `UNICODE-LICENSE`.
