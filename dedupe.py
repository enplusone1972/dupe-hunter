'''Find duplicate files by size and SHA-256 content hash.'''

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class FileEntry:
    path: Path
    size: int
    mtime_ns: int


@dataclass(frozen=True)
class DuplicateGroup:
    digest: str
    size: int
    paths: tuple[Path, ...]

    @property
    def reclaimable(self) -> int:
        return self.size * (len(self.paths) - 1)


def iter_files(root: Path, min_bytes: int) -> Iterator[FileEntry]:
    root = root.expanduser()
    if not root.exists():
        raise FileNotFoundError(f'path does not exist: {root}')
    if root.is_file():
        candidates = [root]
    else:
        candidates = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d != '.git')
            for name in sorted(filenames):
                candidates.append(Path(dirpath) / name)
    for path in candidates:
        try:
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
        except OSError:
            continue
        if stat.st_size < min_bytes:
            continue
        yield FileEntry(path=path, size=stat.st_size, mtime_ns=stat.st_mtime_ns)


def group_by_size(entries: Iterable[FileEntry]) -> dict[int, list[FileEntry]]:
    buckets: dict[int, list[FileEntry]] = {}
    for entry in entries:
        buckets.setdefault(entry.size, []).append(entry)
    return {size: items for size, items in buckets.items() if len(items) > 1}


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b''):
            digest.update(chunk)
    return digest.hexdigest()


class DigestCache:
    def __init__(self, path: Path | str | None):
        self.path = None if path is None else Path(path)
        if self.path is not None and str(self.path) != ':memory:':
            self.path.parent.mkdir(parents=True, exist_ok=True)
        target = ':memory:' if self.path is None else str(self.path)
        self.connection = sqlite3.connect(target)
        self.connection.execute(
            'CREATE TABLE IF NOT EXISTS files ('
            'path TEXT PRIMARY KEY, size INTEGER NOT NULL, '
            'mtime_ns INTEGER NOT NULL, digest TEXT NOT NULL)'
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> 'DigestCache':
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def digest_for(self, entry: FileEntry) -> str:
        key = str(entry.path.resolve())
        row = self.connection.execute(
            'SELECT size, mtime_ns, digest FROM files WHERE path = ?', (key,)
        ).fetchone()
        if row and row[0] == entry.size and row[1] == entry.mtime_ns:
            return row[2]
        digest = hash_file(entry.path)
        self.connection.execute(
            'INSERT INTO files(path, size, mtime_ns, digest) VALUES (?, ?, ?, ?) '
            'ON CONFLICT(path) DO UPDATE SET size=excluded.size, '
            'mtime_ns=excluded.mtime_ns, digest=excluded.digest',
            (key, entry.size, entry.mtime_ns, digest),
        )
        self.connection.commit()
        return digest


def find_duplicates(root: Path, min_bytes: int = 1, cache_path: Path | str | None = None) -> list[DuplicateGroup]:
    entries = list(iter_files(root, min_bytes))
    by_size = group_by_size(entries)
    groups: list[DuplicateGroup] = []
    with DigestCache(cache_path) as cache:
        for size, bucket in sorted(by_size.items()):
            by_digest: dict[str, list[Path]] = {}
            for entry in bucket:
                by_digest.setdefault(cache.digest_for(entry), []).append(entry.path)
            for digest, paths in by_digest.items():
                if len(paths) > 1:
                    groups.append(DuplicateGroup(digest=digest, size=size, paths=tuple(sorted(paths))))
    groups.sort(key=lambda group: (-group.reclaimable, group.digest))
    return groups


def human_bytes(value: int) -> str:
    units = ('B', 'KiB', 'MiB', 'GiB', 'TiB')
    amount = float(value)
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            if unit == 'B':
                return f'{int(amount)} {unit}'
            return f'{amount:.1f} {unit}'
        amount /= 1024
    return f'{value} B'


def format_human(groups: list[DuplicateGroup]) -> str:
    if not groups:
        return 'No duplicate files found.'
    lines = []
    total = 0
    for group in groups:
        total += group.reclaimable
        lines.append(f'{group.digest[:12]}  {human_bytes(group.size)} each  reclaim {human_bytes(group.reclaimable)}')
        for path in group.paths:
            lines.append(f'  {path}')
    lines.append(f'Total reclaimable: {human_bytes(total)}')
    return chr(10).join(lines)


def format_json(groups: list[DuplicateGroup]) -> str:
    payload = {
        'groups': [
            {
                'digest': group.digest,
                'size': group.size,
                'reclaimable': group.reclaimable,
                'paths': [str(path) for path in group.paths],
            }
            for group in groups
        ],
        'total_reclaimable': sum(group.reclaimable for group in groups),
    }
    return json.dumps(payload, indent=2)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='Find duplicate files and estimate reclaimable space.')
    parser.add_argument('root', type=Path, help='directory or file to scan')
    parser.add_argument('--min-bytes', type=int, default=1, help='ignore files smaller than this size')
    parser.add_argument('--db', type=Path, default=None, help='sqlite cache path (default: in-memory)')
    parser.add_argument('--json', action='store_true', help='print machine-readable JSON')
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.min_bytes < 0:
        print('error: --min-bytes must be zero or greater', file=sys.stderr)
        return 2
    try:
        groups = find_duplicates(args.root, min_bytes=args.min_bytes, cache_path=args.db)
    except OSError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1
    print(format_json(groups) if args.json else format_human(groups))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
