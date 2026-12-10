import json
import tempfile
import unittest
from pathlib import Path

import dedupe


class EmptyReportTest(unittest.TestCase):
    def test_empty_json_has_zero_total(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'one.txt').write_text('unique\n', encoding='utf-8')
            groups = dedupe.find_duplicates(root, min_bytes=1)
        payload = json.loads(dedupe.format_json(groups))
        self.assertEqual(payload['groups'], [])
        self.assertEqual(payload['total_reclaimable'], 0)


if __name__ == '__main__':
    unittest.main()
