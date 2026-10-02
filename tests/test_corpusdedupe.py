"""Tests for shingle signatures and the corpusdedupe cli."""

import json
import tempfile
import unittest
from pathlib import Path

from corpusdedupe import cli
from corpusdedupe.shingles import (
    estimate_similarity,
    exact_similarity,
    normalize,
    shingles,
    signature,
)

SAMPLE = (
    'Nameservers answer queries for a zone and cache the answers for the ttl '
    'window declared in the record set. Resolvers walk the delegation chain '
    'from the root until an authoritative server replies with the record.'
)

TWEAKED = SAMPLE.replace('cache the answers', 'hold the answers')

OTHER = (
    'Zone transfers replicate the record set to secondary servers, which then '
    'answer from their own copy when the primary is unreachable for a while.'
)


class ShingleTest(unittest.TestCase):
    def test_normalize_keeps_words_and_digits(self):
        self.assertEqual(normalize('TTL 300, Retry!'), ['ttl', '300', 'retry'])

    def test_shingle_width_builds_windows(self):
        self.assertEqual(shingles(['a', 'b', 'c', 'd'], 3), ['a b c', 'b c d'])

    def test_short_paragraph_collapses_to_one_shingle(self):
        self.assertEqual(shingles(['a', 'b'], 5), ['a b'])

    def test_bad_width_is_rejected(self):
        with self.assertRaises(ValueError):
            shingles(['a'], 0)

    def test_identical_text_scores_one(self):
        left = signature(SAMPLE, 5)
        right = signature(SAMPLE, 5)
        self.assertEqual(estimate_similarity(left, right), 1.0)

    def test_near_duplicate_beats_unrelated_text(self):
        base = signature(SAMPLE, 5)
        near = estimate_similarity(base, signature(TWEAKED, 5))
        far = estimate_similarity(base, signature(OTHER, 5))
        self.assertGreater(near, far)
        self.assertGreater(near, 0.5)

    def test_exact_similarity_matches_identical_sets(self):
        self.assertEqual(exact_similarity(SAMPLE, SAMPLE, 5), 1.0)
        self.assertLess(exact_similarity(SAMPLE, OTHER, 5), 0.2)

    def test_signature_length_is_stable(self):
        self.assertEqual(len(signature(SAMPLE, 5).values), 64)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.corpus = self.root / 'corpus'
        self.corpus.mkdir()
        self.report = self.root / 'report.json'
        self.db = self.root / 'sigs.sqlite3'

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *extra):
        argv = [
            str(self.corpus),
            '--db', str(self.db),
            '--report', str(self.report),
            '--quiet',
        ]
        return cli.main(argv + list(extra))

    def read_report(self):
        return json.loads(self.report.read_text(encoding='utf-8'))

    def test_duplicate_paragraphs_are_reported(self):
        (self.corpus / 'a.md').write_text(SAMPLE + '\n\n' + OTHER, encoding='utf-8')
        (self.corpus / 'b.md').write_text(SAMPLE + '\n', encoding='utf-8')
        self.assertEqual(self.run_cli(), 0)
        report = self.read_report()
        self.assertEqual(report['files'], 2)
        self.assertEqual(len(report['duplicates']), 1)
        self.assertEqual(report['duplicates'][0]['similarity'], 1.0)

    def test_distinct_paragraphs_stay_kept(self):
        (self.corpus / 'a.md').write_text(SAMPLE, encoding='utf-8')
        (self.corpus / 'b.md').write_text(OTHER, encoding='utf-8')
        self.assertEqual(self.run_cli('--threshold', '0.95'), 0)
        self.assertEqual(self.read_report()['duplicates'], [])

    def test_short_paragraphs_are_skipped(self):
        (self.corpus / 'a.md').write_text('tiny note\n', encoding='utf-8')
        self.assertEqual(self.run_cli(), 0)
        self.assertEqual(self.read_report()['paragraphs'], 0)

    def test_fail_on_dup_returns_one(self):
        (self.corpus / 'a.md').write_text(SAMPLE + '\n\n' + SAMPLE, encoding='utf-8')
        self.assertEqual(self.run_cli('--fail-on-dup'), 1)

    def test_missing_corpus_returns_two(self):
        missing = self.root / 'nope'
        self.assertEqual(cli.main([str(missing), '--quiet']), 2)
