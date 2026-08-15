'''Find duplicate files by size and content hash.'''

from __future__ import annotations

import hashlib
import os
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
