"""Command line front end for corpus near-duplicate detection."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from corpusdedupe import store
from corpusdedupe.shingles import estimate_similarity, signature

TEXT_SUFFIXES = {'.txt', '.md', '.rst'}


def split_paragraphs(text):
    """Split raw text on blank lines and collapse inner whitespace."""
    blocks = []
    for raw in text.split('\n\n'):
        cleaned = ' '.join(raw.split())
        if cleaned:
            blocks.append(cleaned)
    return blocks


def collect_files(root):
    """Return every supported text file below ``root``."""
    root = Path(root)
    if root.is_file():
        return [root]
    return sorted(
        path for path in root.rglob('*')
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES
    )


def iter_paragraphs(path, min_words):
    """Yield ``(ordinal, paragraph)`` pairs above the word floor."""
    text = path.read_text(encoding='utf-8', errors='replace')
    for ordinal, block in enumerate(split_paragraphs(text)):
        if len(block.split()) >= min_words:
            yield ordinal, block


def build_parser():
    parser = argparse.ArgumentParser(
        prog='corpusdedupe',
        description='Drop near-duplicate paragraphs from a text corpus.',
    )
    parser.add_argument('corpus', type=Path, help='file or directory to scan')
    parser.add_argument('--shingle', type=int, default=5, help='shingle width in words (default: 5)')
    parser.add_argument('--threshold', type=float, default=0.9, help='similarity cut-off in (0, 1] (default: 0.9)')
    parser.add_argument('--min-words', type=int, default=12, help='skip paragraphs shorter than this')
    parser.add_argument('--db', type=Path, default=Path('.corpusdedupe.sqlite3'), help='signature database path')
    parser.add_argument('--report', type=Path, default=None, help='write a JSON report here')
    parser.add_argument('--fail-on-dup', action='store_true', help='exit 1 when duplicates are found')
    parser.add_argument('--quiet', action='store_true', help='suppress the summary line')
    return parser


def dedupe(args):
    """Scan the corpus and return the file list, count and duplicate rows."""
    conn = store.connect(args.db)
    kept = list(store.iter_kept(conn))
    files = collect_files(args.corpus)
    duplicates = []
    scanned = 0
    for path in files:
        if args.corpus.is_file():
            label = path.name
        else:
            label = str(path.relative_to(args.corpus))
        for ordinal, block in iter_paragraphs(path, args.min_words):
            scanned += 1
            sig = signature(block, args.shingle)
            match = None
            for candidate in kept:
                score = estimate_similarity(sig, candidate.signature)
                if score >= args.threshold:
                    match = (candidate, score)
                    break
            if match is None:
                store.save_signature(conn, label, ordinal, sig, 'kept')
                kept.append(store.KeptParagraph(label, ordinal, sig))
                continue
            candidate, score = match
            store.save_signature(conn, label, ordinal, sig, 'duplicate')
            store.record_duplicate(conn, label, ordinal, candidate.source, candidate.ordinal, score)
            duplicates.append({
                'source': label,
                'ordinal': ordinal,
                'matched_source': candidate.source,
                'matched_ordinal': candidate.ordinal,
                'similarity': round(score, 4),
            })
    conn.close()
    return files, scanned, duplicates


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not args.corpus.exists():
        print(f'corpus not found: {args.corpus}', file=sys.stderr)
        return 2
    if args.shingle <= 0 or not 0.0 < args.threshold <= 1.0:
        print('shingle must be positive and threshold must be in (0, 1]', file=sys.stderr)
        return 2
    files, scanned, duplicates = dedupe(args)
    report = {
        'files': len(files),
        'paragraphs': scanned,
        'kept': scanned - len(duplicates),
        'duplicates': duplicates,
        'shingle': args.shingle,
        'threshold': args.threshold,
    }
    if args.report is not None:
        parent = args.report.parent
        if str(parent):
            parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    if not args.quiet:
        print(f'scanned {scanned} paragraphs in {len(files)} files, {len(duplicates)} near-duplicates')
    if duplicates and args.fail_on_dup:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
