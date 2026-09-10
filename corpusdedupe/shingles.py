"""Shingle hashing and MinHash signatures for paragraph-level dedupe."""

from __future__ import annotations

import hashlib
import re

SIGNATURE_SIZE = 64
PERMUTATION_SALT = b"corpusdedupe-v1"
WORD_RE = re.compile(r"[a-z0-9']+")


def normalize(text):
    """Lowercase the text and keep word characters only."""
    return WORD_RE.findall(text.lower())


def shingles(tokens, size):
    """Return overlapping token windows of ``size`` words."""
    if size <= 0:
        raise ValueError('shingle size must be positive')
    if not tokens:
        return []
    if len(tokens) < size:
        return [' '.join(tokens)]
    return [' '.join(tokens[i:i + size]) for i in range(len(tokens) - size + 1)]


def digest(value, salt):
    """Hash one shingle with a 16 byte blake2b salt."""
    hasher = hashlib.blake2b(digest_size=8, salt=salt)
    hasher.update(value.encode('utf-8'))
    return int.from_bytes(hasher.digest(), 'big')


def _salts(count):
    return [
        hashlib.blake2b(PERMUTATION_SALT + index.to_bytes(4, 'big'), digest_size=16).digest()
        for index in range(count)
    ]


SALTS = tuple(_salts(SIGNATURE_SIZE))


class Signature:
    """MinHash signature for a single paragraph."""

    __slots__ = ('values', 'shingle_count', 'token_count')

    def __init__(self, values, shingle_count, token_count):
        self.values = tuple(values)
        self.shingle_count = shingle_count
        self.token_count = token_count

    def as_list(self):
        return list(self.values)

    def __repr__(self):
        return f'Signature(shingles={self.shingle_count}, tokens={self.token_count})'


def signature(text, size, signature_size=SIGNATURE_SIZE):
    """Compute a MinHash signature over the shingles of ``text``."""
    tokens = normalize(text)
    grams = shingles(tokens, size)
    if not grams:
        return Signature((), 0, len(tokens))
    salts = SALTS[:signature_size]
    values = [min(digest(gram, salt) for gram in grams) for salt in salts]
    return Signature(values, len(grams), len(tokens))


def estimate_similarity(left, right):
    """Estimate Jaccard similarity from two MinHash signatures."""
    if not left.values or not right.values:
        return 0.0
    if len(left.values) != len(right.values):
        raise ValueError('signatures must share a length')
    matches = sum(1 for a, b in zip(left.values, right.values) if a == b)
    return matches / len(left.values)


def exact_similarity(left_text, right_text, size):
    """Exact Jaccard similarity of two shingle sets, used by the tests."""
    left = {digest(gram, SALTS[0]) for gram in shingles(normalize(left_text), size)}
    right = {digest(gram, SALTS[0]) for gram in shingles(normalize(right_text), size)}
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)
