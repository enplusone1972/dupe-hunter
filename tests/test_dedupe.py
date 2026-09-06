import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import dedupe


class DedupeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'a.txt').write_text('same content\n', encoding='utf-8')
        (self.root / 'b.txt').write_text('same content\n', encoding='utf-8')
        (self.root / 'unique.txt').write_text('different\n', encoding='utf-8')
        (self.root / 'small-a').write_text('x', encoding='utf-8')
        (self.root / 'small-b').write_text('x', encoding='utf-8')

    def tearDown(self):
        self.temp.cleanup()

    def test_finds_duplicate_content(self):
        groups = dedupe.find_duplicates(self.root, min_bytes=4)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].size, 13)
        self.assertEqual(groups[0].reclaimable, 13)
        self.assertEqual(len(groups[0].paths), 2)

    def test_min_bytes_filters_small_files(self):
        groups = dedupe.find_duplicates(self.root, min_bytes=14)
        self.assertEqual(groups, [])

    def test_json_report_shape(self):
        groups = dedupe.find_duplicates(self.root, min_bytes=4)
        payload = json.loads(dedupe.format_json(groups))
        self.assertEqual(payload['total_reclaimable'], 13)
        self.assertEqual(len(payload['groups']), 1)
        self.assertIn('digest', payload['groups'][0])

    def test_human_report_mentions_total(self):
        groups = dedupe.find_duplicates(self.root, min_bytes=4)
        text = dedupe.format_human(groups)
        self.assertIn('Total reclaimable', text)
        self.assertIn('a.txt', text)

    def test_sqlite_cache_reuses_digest(self):
        cache = self.root / 'cache.sqlite3'
        first = dedupe.find_duplicates(self.root, min_bytes=4, cache_path=cache)
        second = dedupe.find_duplicates(self.root, min_bytes=4, cache_path=cache)
        self.assertEqual([g.digest for g in first], [g.digest for g in second])
        self.assertTrue(cache.exists())

    def test_cli_returns_two_for_negative_min_bytes(self):
        with redirect_stdout(io.StringIO()):
            code = dedupe.main([str(self.root), '--min-bytes', '-1'])
        self.assertEqual(code, 2)

    def test_cli_json_output(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = dedupe.main([str(self.root), '--min-bytes', '4', '--json'])
        self.assertEqual(code, 0)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload['total_reclaimable'], 13)


if __name__ == '__main__':
    unittest.main()
