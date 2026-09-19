# dupe-hunter

A small command-line tool for finding duplicate files in a directory tree. It groups candidates by size first, then confirms matches with a SHA-256 hash so equal-size files are not reported by mistake.

I built this while cleaning up a folder of old sqlite backups, where the same snapshot had been copied under several names. The tool only reports duplicates; it never deletes anything.

## What it does

- Walks a directory or accepts a single file, skipping symlinks.
- Ignores files smaller than `--min-bytes` to keep scans quick.
- Uses a SQLite cache keyed by absolute path, size, and modification time.
- Reuses cached hashes when file metadata has not changed.
- Prints duplicate groups and the total number of reclaimable bytes.
- Supports `--json` for scripts and a human-readable default output.

## Usage

```sh
python dedupe.py ~/Downloads --min-bytes 4096
```

Example output:

```text
9f2c1a7d4b3e  12.0 KiB each  reclaim 12.0 KiB
  /home/me/Downloads/backup.sqlite
  /home/me/Downloads/backup copy.sqlite
Total reclaimable: 12.0 KiB
```

Cache:

```sh
python dedupe.py ~/Downloads --db ~/.cache/dedupe.sqlite3
```

## Edge cases and limits

- Hard links appear as separate paths; the tool does not detect inode identity.
- Permission errors while reading a file are skipped rather than aborting the scan.
- The cache can grow; delete the sqlite file if it becomes stale.
- Hash comparison is exact byte comparison through SHA-256, not a similarity check.
- The scan does not follow symlinks.

## Tests

```sh
python -m unittest discover -s tests -v
```
