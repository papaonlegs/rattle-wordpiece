# Plan for rattle_wordpiece

Text into the word pieces of a BERT "uncased" vocabulary, with their numbers,
the same ones that the reference tokenizer gives. Pure, `#![total]`, no IO.

## What comes out

`Vocabulary::from_text(vocab_txt)` reads the lines of a `vocab.txt`.
`encode(text, most)` gives `[CLS]`, the pieces, `[SEP]`, never more than `most`
numbers. `pieces(text, most)` gives the pieces alone.

## The steps, in the reference's order

1. Leave out U+0000, U+FFFD and control characters (Cc, Cf, Co), except tab,
   line feed and carriage return. These three and all white space become a space.
2. A character in a CJK block is a word of its own.
3. Canonical decomposition (NFD), with marks put in canonical order. Then
   nonspacing marks (Mn) are dropped.
4. Lower case, one character to one.
5. White space ends a word. A punctuation character (P*, and the ASCII signs
   that BERT counts, like `$` and `+`) is a word of its own.
6. A word of more than 100 characters is `[UNK]`. Any other is cut into the
   longest pieces that the vocabulary has, from the left, with `##` in front of
   all but the first. If some part has no piece, the whole word is `[UNK]`.

## Decisions

- **Tables come from the Unicode Character Database 17.0.0,** made by
  `tools/tables.py` from `UnicodeData.txt` and `PropList.txt`. The script is a
  development tool; the tables are in the repository, with Unicode's notice.
- **Lower case from our own table,** not from std, so that one Unicode version
  decides everything and it is named.
- **The vocabulary is one block of bytes and a flat hash table.** A process
  loads it for one question, so loading has to be quick and small. Measured
  against a `BTreeMap` and a sorted table in the tests.
- **The search for a piece starts at the longest entry's length,** not at the
  end of the word, so a long word costs little.
- **Marks are dropped as they come.** Only the few characters that are no Mn
  and still have a combining class wait for their run to end, and are put in
  order by class, which gives what a full sort gives.

## To prove

1. Total: ends on any input, no panic, no overflow, no bad index.
2. `encode` and `pieces` never give more than `most` numbers.
3. Every number is below the vocabulary's size, if that is cheap.

## To test

Small vocabularies by hand; damaged vocabularies; the limit; accents, Hangul,
CJK, signs, control characters, long words. Against the reference (Hugging
Face `tokenizers`, on a throwaway server): every code point alone and inside a
word, and at least 20,000 made-up texts in many scripts, with the real
vocabulary and with one that has every character, so that the pieces spell out
the normalised text. Planted errors.

## What could go wrong

- The reference uses tables of other Unicode versions (its crates are older or
  newer than ours). Then some characters differ; each kind is listed.
- Large tables may be slow to compile or to prove. Then they shrink to ranges.
