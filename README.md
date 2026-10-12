# corpus-near-deduper

Paragraph-level near-duplicate removal for text corpora. Shingles are hashed
into MinHash signatures, signatures live in sqlite, and anything above the
similarity threshold is reported instead of being indexed.

## What it does

- Splits each `.txt`/`.md`/`.rst` file on blank lines into paragraphs.
- Lowercases text, drops punctuation, then builds overlapping word shingles.
- Keeps a 64 slot MinHash signature per paragraph for cheap comparison.
- Stores kept signatures in sqlite so repeat runs skip known text.
- Writes a JSON report with source file, paragraph ordinal and score.

## Edge cases

- Paragraphs under `--min-words` (default 12) are skipped before hashing.
- A paragraph shorter than the shingle width collapses to one shingle.
- The threshold compares estimated Jaccard, not exact set overlap.
- Exit 2 means a bad path or invalid flag; `--fail-on-dup` turns 1 on hits.

## Usage

```
python -m corpusdedupe corpus/ --shingle 5 --threshold 0.9 --report dupes.json
```

One report entry:

```
{"source": "post-b.md", "ordinal": 3, "matched_source": "post-a.md",
 "matched_ordinal": 1, "similarity": 1.0}
```

## Caveats

- MinHash estimation is approximate; widen `--shingle` for stricter matching.
- The sqlite file is a cache, not an archive. Delete it to rescan from zero.
- Unsupported suffixes are ignored without a warning.

## Tests

```
python -m unittest discover -s tests
```
