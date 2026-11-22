import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.okf.support import BIN, LEGACY_TEMPLATE, ROOT, requires_yaml

sys.path.insert(0, str(BIN))
import _frontmatter  # noqa: E402


class LegacyFixtureTest(unittest.TestCase):
    def test_fixture_matches_released_template(self):
        for relative, content in LEGACY_TEMPLATE.items():
            released = subprocess.run(['git', '-C', str(ROOT), 'show', f'4d45905:templates/wiki/{relative}'],
                                      capture_output=True, check=True).stdout
            self.assertEqual(content.encode('utf-8'), released, relative)


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def version(self, text):
        (self.root / 'index.md').write_bytes(text.encode('utf-8'))
        return _frontmatter.scan_okf_version(self.root)

    def test_scan_okf_version_variants(self):
        for value in ('"0.3"', "'0.3'", '0.3 # comment', '"0.3"  '):
            with self.subTest(value=value):
                self.assertEqual(self.version(f'---\nokf_version: {value}\n---\n'), '0.3')
        self.assertEqual(self.version('﻿---\r\nokf_version: "0.3"\r\n---\r\n'), '0.3')
        for text in ('---\n  okf_version: "0.3"\n---\n', '---\nokf_version:\n---\n',
                     '---\nokf_version: null\n---\n', '---\nokf_version: ~\n---\n',
                     '---\nokf_version: ""\n---\n', '---\nokf_version: "0.3"\n',
                     '# Wiki\nokf_version: "0.3"\n', '---\ntitle: x\n---\nokf_version: "0.3"\n'):
            with self.subTest(text=text):
                self.assertIsNone(self.version(text))

    def test_scan_okf_version_without_index(self):
        self.assertIsNone(_frontmatter.scan_okf_version(self.root))

    def test_scan_scalar(self):
        text = '---\ntype: Page\nsuperseded_by: "/knowledge/b.md"\nnested:\n  superseded_by: x\n---\n'
        self.assertEqual(_frontmatter.scan_scalar(text, 'superseded_by'), '/knowledge/b.md')
        self.assertIsNone(_frontmatter.scan_scalar('---\nnested:\n  superseded_by: x\n---\n', 'superseded_by'))
        self.assertIsNone(_frontmatter.scan_scalar('superseded_by: x\n', 'superseded_by'))


@requires_yaml
class SplitTest(unittest.TestCase):
    def test_split_returns_block_positions(self):
        result = _frontmatter.split_frontmatter('---\ntype: Page\n---\n# A\n')
        self.assertTrue(result.present)
        self.assertEqual(result.data, {'type': 'Page'})
        self.assertEqual((result.start, result.end, result.body_line), (0, 2, 4))
        self.assertEqual(result.newline, '\n')
        self.assertFalse(result.bom)

    def test_split_absent(self):
        result = _frontmatter.split_frontmatter('# A\n')
        self.assertFalse(result.present)
        self.assertEqual(result.data, {})
        self.assertEqual(result.body_line, 1)

    def test_split_crlf_and_bom(self):
        result = _frontmatter.split_frontmatter('﻿---\r\ntype: Page\r\n---\r\n# A\r\n')
        self.assertEqual(result.data, {'type': 'Page'})
        self.assertEqual(result.newline, '\r\n')
        self.assertTrue(result.bom)

    def test_split_rejects_duplicate_nested_key(self):
        with self.assertRaises(_frontmatter.FrontmatterError) as caught:
            _frontmatter.split_frontmatter('---\ngenerated:\n  by: a/b\n  by: c/d\n---\n')
        self.assertTrue(caught.exception.duplicate)
        self.assertEqual(caught.exception.line, 4)

    def test_split_rejects_invalid_and_unclosed(self):
        for text in ('---\ntype: [\n---\n', '---\n- a\n---\n', '---\ntype: Page\n'):
            with self.subTest(text=text), self.assertRaises(_frontmatter.FrontmatterError) as caught:
                _frontmatter.split_frontmatter(text)
            self.assertFalse(caught.exception.duplicate)

    def test_split_keeps_timestamps_as_text(self):
        result = _frontmatter.split_frontmatter('---\nverified:\n  at: 2026-11-22T09:00:00Z\nd: 2026-11-22\n---\n')
        self.assertEqual(result.data, {'verified': {'at': '2026-11-22T09:00:00Z'}, 'd': '2026-11-22'})

    def test_string_keys_option(self):
        _frontmatter.split_frontmatter('---\n1: a\n---\n')
        with self.assertRaises(_frontmatter.FrontmatterError):
            _frontmatter.split_frontmatter('---\n1: a\n---\n', string_keys=True)

    def test_empty_block_is_empty_mapping(self):
        self.assertEqual(_frontmatter.split_frontmatter('---\n---\n# A\n').data, {})


if __name__ == '__main__':
    unittest.main()
