"""SQLite storage for paragraph signatures and duplicate decisions."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from corpusdedupe.shingles import Signature

SCHEMA = """
CREATE TABLE IF NOT EXISTS paragraphs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    signature TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    verdict TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS paragraphs_source_ordinal
    ON paragraphs (source, ordinal);
CREATE TABLE IF NOT EXISTS duplicates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    matched_source TEXT NOT NULL,
    matched_ordinal INTEGER NOT NULL,
    similarity REAL NOT NULL
);
"""


class KeptParagraph:
    """A paragraph that survived deduplication."""

    __slots__ = ('source', 'ordinal', 'signature')

    def __init__(self, source, ordinal, signature):
        self.source = source
        self.ordinal = ordinal
        self.signature = signature

    def __repr__(self):
        return f'KeptParagraph({self.source!r}, {self.ordinal})'


def connect(path):
    """Open the signature database, creating parent directories as needed."""
    path = Path(path)
    if path.parent != Path('') and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def save_signature(conn, source, ordinal, sig, verdict):
    """Insert or replace the signature row for one paragraph."""
    conn.execute(
        'INSERT OR REPLACE INTO paragraphs'
        ' (source, ordinal, signature, token_count, verdict) VALUES (?, ?, ?, ?, ?)',
        (source, ordinal, json.dumps(sig.as_list()), sig.token_count, verdict),
    )
    conn.commit()


def record_duplicate(conn, source, ordinal, match_source, match_ordinal, similarity):
    """Persist one duplicate decision with its estimated score."""
    conn.execute(
        'INSERT INTO duplicates'
        ' (source, ordinal, matched_source, matched_ordinal, similarity)'
        ' VALUES (?, ?, ?, ?, ?)',
        (source, ordinal, match_source, match_ordinal, similarity),
    )
    conn.commit()


def iter_kept(conn):
    """Yield every stored paragraph whose verdict was kept."""
    query = (
        'SELECT source, ordinal, signature, token_count FROM paragraphs'
        ' WHERE verdict = ? ORDER BY id'
    )
    for row in conn.execute(query, ('kept',)):
        values = json.loads(row['signature'])
        yield KeptParagraph(
            row['source'],
            row['ordinal'],
            Signature(values, 0, row['token_count']),
        )
