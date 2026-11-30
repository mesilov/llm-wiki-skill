import hashlib
import json
import sys
import unittest
from pathlib import Path

from tests.okf.support import (BIN, CorpusTestCase, legacy_corpus, okf_corpus, requires_yaml,
                               run_without_yaml, snapshot)

sys.path.insert(0, str(BIN))
import _okf  # noqa: E402

SOURCE = BIN / 'okf-source'
COMMIT = '527e81aff55992be21507e97004286789126f88c'


class UpstreamTest(unittest.TestCase):
    def test_upstream_hashes_match_manifest(self):
        manifest = json.loads((SOURCE / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['commit'], COMMIT)
        self.assertEqual(set(manifest['files']), {
            'skills/okf-generate/scripts/validate.py', 'skills/okf-consume/scripts/scan.py', 'LICENSE.md'})
        for name, digest in manifest['files'].items():
            path = SOURCE / manifest.get('local_paths', {}).get(name, name)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest, name)

    def test_no_markdown_inside_cli(self):
        self.assertEqual(list(BIN.rglob('*.md')), [])

    def test_scope(self):
        for path in ('.', 'index.md', 'log.md', 'raw/x/README.md', 'knowledge/a.md'):
            self.assertTrue(_okf.in_scope(path), path)
        for path in ('README.md', 'docs/index.md', 'rawx/a.md', 'knowledge.md', 'x/knowledge/a.md'):
            self.assertFalse(_okf.in_scope(path), path)


@requires_yaml
class OkfLintTest(CorpusTestCase):
    def test_okf_lint_without_okf_version_checks_reserved_files(self):
        legacy_corpus(self.root)
        result = self.cli('okf-lint', '--json')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('bin/wiki/migrate', result.stderr)
        data = json.loads(result.stdout)
        self.assertIsNone(data['okf_version'])
        self.assertEqual([(f['code'], f['severity']) for f in data['findings']], [('W125', 'warning')])
        self.assertTrue(any('выключен' in note for note in data['limitations']))
        front = '---\ntitle: x\n---\n'
        self.write('knowledge/topic/index.md', front + '# Тема\n')
        self.write('knowledge/log.md', front + '# Журнал\n')
        result = self.cli('okf-lint', '--json')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        found = {(f['code'], f['path']) for f in json.loads(result.stdout)['findings']}
        self.assertEqual(found, {('W125', '.'), ('E004', 'knowledge/topic/index.md'),
                                 ('E006', 'knowledge/log.md')})
        text = self.cli('okf-lint')
        self.assertIn('ПРЕДУПРЕЖДЕНИЕ W125', text.stdout)
        self.assertIn('ОШИБКА E004 knowledge/topic/index.md:1', text.stdout)

    def test_okf_lint_reports_w125_for_every_way_the_mode_is_off(self):
        self.write('knowledge/index.md', '# Wiki\n')
        for name, index in (('no frontmatter', '# Wiki\n'), ('no key', '---\ntitle: x\n---\n# Wiki\n'),
                            ('not a scalar', '---\nokf_version: ["0.3"]\n---\n# Wiki\n'),
                            ('broken yaml', '---\ntitle: [\n---\n# Wiki\n')):
            with self.subTest(name=name):
                self.write('index.md', index)
                data = json.loads(self.cli('okf-lint', '--json').stdout)
                self.assertEqual([f['code'] for f in data['findings']], ['W125'], data)

    def test_okf_lint_clean_corpus(self):
        okf_corpus(self.root)
        result = self.cli('okf-lint', '--json')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['okf_version'], '0.3')
        self.assertEqual((data['errors'], data['findings']), (0, []))
        self.assertEqual(data['files_checked'], 3)
        self.assertTrue(self.cli('okf-lint').stdout.rstrip().splitlines()[-1].startswith('Итог:'))

    def test_okf_lint_filters_out_of_scope(self):
        okf_corpus(self.root)
        self.write('README.md', '# Проект\n')
        self.write('docs/index.md', '---\ntitle: Site\n---\n# Docs\n')
        self.write('node_modules/pkg/log.md', '# Log\n\n## Version 1\n')
        result = self.cli('okf-lint', '--json')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(all(_okf.in_scope(f['path']) for f in data['findings']))
        self.assertEqual(data['filtered'], 0)  # Files outside the corpus never reach validate.py.
        self.assertEqual(data['errors'], 0)

    def test_okf_lint_reports_in_scope_error(self):
        okf_corpus(self.root)
        self.write('knowledge/log.md', '# Журнал\n\n## Без даты\n')
        result = self.cli('okf-lint', '--json')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        finding = json.loads(result.stdout)['findings'][0]
        self.assertEqual((finding['severity'], finding['code'], finding['path'], finding['line']),
                         ('error', 'E005', 'knowledge/log.md', 3))
        text = self.cli('okf-lint').stdout
        self.assertIn('ОШИБКА E005 knowledge/log.md:3:', text)

    def test_non_utf8_outside_corpus_is_not_read(self):
        okf_corpus(self.root)
        self.write('docs/bad.md', b'# \xff\n')
        self.write('node_modules/pkg/CHANGES.md', b'# \xe9t\xe9\n')
        for command in ('okf-lint', 'okf-scan'):
            with self.subTest(command=command):
                result = self.cli(command)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_non_utf8_inside_corpus_is_reported(self):
        okf_corpus(self.root)
        self.write('knowledge/bad.md', b'# \xff\n')
        result = self.cli('okf-lint')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertIn('validate.py', result.stderr)
        self.assertIn('knowledge/bad.md', result.stderr)
        scan = self.cli('okf-scan')
        self.assertEqual(scan.returncode, 2)
        self.assertIn('knowledge/bad.md', scan.stderr)

    def test_raw_attachments_are_material(self):
        okf_corpus(self.root)
        self.write('raw/2026-11-01-a/README.md', '---\ntype: Source\nsources:\n  - resource: "https://example.org"\n'
                                                 'retrieved: "2026-11-01"\n---\n# A\n')
        self.write('raw/2026-11-01-a/bundle/index.md', '---\nokf_version: "0.3"\n---\n# Чужой bundle\n')
        self.write('raw/2026-11-01-a/log.md', '# Чужой журнал\n\n## Version 1.0\n')
        self.write('raw/2026-11-01-a/notes.md', b'# \xff\n')
        self.write('raw/2026-11-01-a/report.pdf', b'%PDF')
        self.write('docs/guide.md', '# Руководство\n')
        self.write('knowledge/b.md', '---\ntype: Page\ndescription: "B."\n---\n# B\n\n'
                                     '[Отчёт](/raw/2026-11-01-a/report.pdf), [заметки](../raw/2026-11-01-a/notes.md), '
                                     '[руководство](/docs/guide.md), [A](a.md).\n')
        result = self.cli('okf-lint', '--json')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual([f for f in data['findings'] if f['severity'] != 'info'], [], data['findings'])
        self.assertEqual(data['files_checked'], 5)
        scan = self.cli('okf-scan', '--json')
        self.assertEqual(scan.returncode, 0, scan.stdout + scan.stderr)
        seen = {p['path'] for p in json.loads(scan.stdout)['pages']}
        seen |= {p['path'] for p in json.loads(scan.stdout)['not_concepts']}
        self.assertEqual(seen, {'knowledge/a.md', 'knowledge/b.md', 'raw/2026-11-01-a/README.md'})

    def test_symlinked_page_outside_corpus_is_skipped(self):
        okf_corpus(self.root)
        outside = Path(self.temp.name) / 'outside.md'
        outside.write_text('# Вне\n', encoding='utf-8')
        (self.root / 'knowledge/link.md').symlink_to(outside)
        data = json.loads(self.cli('okf-lint', '--json').stdout)
        self.assertNotIn('knowledge/link.md', {f['path'] for f in data['findings']})

    def test_okf_tools_do_not_modify_files(self):
        okf_corpus(self.root)
        self.write('knowledge/log.md', '# Журнал\n\n## Без даты\n')
        before = snapshot(self.root)
        for command in ('okf-lint', 'okf-scan'):
            self.cli(command)
            self.cli(command, '--json')
        self.assertEqual(snapshot(self.root), before)


@requires_yaml
class OkfScanTest(CorpusTestCase):
    def scan(self, *args):
        result = self.cli('okf-scan', '--json', *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_okf_scan_filters_and_selects_paths(self):
        okf_corpus(self.root)
        self.write('knowledge/b.md', '---\ntype: Page\n---\n# B\n')
        self.write('docs/x.md', '---\ntype: Page\n---\n# X\n')
        data = self.scan()
        self.assertEqual([p['path'] for p in data['pages']], ['knowledge/a.md', 'knowledge/b.md'])
        data = self.scan('knowledge/a.md')
        self.assertEqual([p['path'] for p in data['pages']], ['knowledge/a.md'])
        self.assertEqual(data['summary']['selected'], 1)
        text = self.cli('okf-scan', 'knowledge/a.md').stdout.rstrip().splitlines()
        self.assertTrue(text[-1].startswith('Итог:'))
        self.assertTrue(any(line.startswith('knowledge/a.md [Page]') for line in text))

    def test_okf_scan_paths_through_symlinked_project(self):
        okf_corpus(self.root)
        link = Path(self.temp.name) / 'link'
        link.symlink_to(self.root, target_is_directory=True)
        data = self.scan('--project', str(link), str(link / 'knowledge/a.md'))
        self.assertEqual([p['path'] for p in data['pages']], ['knowledge/a.md'])

    def test_okf_scan_rejects_bad_paths(self):
        okf_corpus(self.root)
        self.write('docs/x.md', '---\ntype: Page\n---\n')
        for path in ('docs/x.md', 'knowledge/missing.md'):
            with self.subTest(path=path):
                self.assertEqual(self.cli('okf-scan', path).returncode, 2)

    def test_okf_scan_non_concept_requested(self):
        okf_corpus(self.root)
        self.write('knowledge/plain.md', '# Plain\n')
        data = self.scan('knowledge/plain.md')
        self.assertEqual(data['pages'], [])
        self.assertEqual(data['not_concepts'][0]['path'], 'knowledge/plain.md')

    def test_okf_scan_trust_timezones(self):
        okf_corpus(self.root)
        self.write('knowledge/t.md', '---\ntype: Page\ngenerated: {by: agent:wiki-update, at: "2026-11-22T12:00:00+03:00"}\n'
                                     'verified: {by: "human:x", at: "2026-11-22T09:00:00Z"}\n---\n')
        page = self.scan('knowledge/t.md')['pages'][0]
        self.assertEqual(page['trust'], 'human-reviewed')
        self.assertFalse(page['verified_before_change'])

    def test_okf_scan_stale_and_superseded(self):
        okf_corpus(self.root)
        self.write('knowledge/b.md', '---\ntype: Page\nstale_after: "2026-11-30"\n---\n')
        self.write('knowledge/old.md', '---\ntype: Page\nstatus: deprecated\nsuperseded_by: /knowledge/b.md\n---\n')
        data = self.scan('--now', '2026-12-01T00:00:00Z')
        pages = {p['path']: p for p in data['pages']}
        self.assertTrue(pages['knowledge/b.md']['stale'])
        self.assertFalse(pages['knowledge/a.md']['stale'])
        self.assertEqual(pages['knowledge/old.md']['replacement'], 'knowledge/b.md')
        self.assertFalse(pages['knowledge/old.md']['current'])
        text = self.cli('okf-scan', '--now', '2026-12-01T00:00:00Z').stdout
        self.assertIn('knowledge/b.md', text.split('заменена')[1])

    def test_okf_scan_rewritten_after_review_is_unverified(self):
        okf_corpus(self.root)
        self.write('knowledge/r.md', '---\ntype: Page\n'
                                     'verified: [{by: "human:Ivan-Petrov", at: "2026-11-20T10:00:00Z"}]\n'
                                     'generated: {by: "agent:wiki-update", at: "2026-11-21T10:00:00Z"}\n---\n')
        page = self.scan('knowledge/r.md')['pages'][0]
        self.assertEqual(page['trust'], 'unverified')
        self.assertTrue(page['verified_before_change'])

    def test_okf_scan_without_okf_version_warns(self):
        self.write('knowledge/index.md', '# Wiki\n')
        result = self.cli('okf-scan', '--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(json.loads(result.stdout)['okf_version'])
        self.assertIn('bin/wiki/migrate', result.stderr)


class WithoutYamlTest(CorpusTestCase):
    def test_okf_tools_without_yaml_exit_2(self):
        okf_corpus(self.root)
        for command in ('okf-lint', 'okf-scan'):
            with self.subTest(command=command):
                result = run_without_yaml(command, cwd=self.root)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn('requirements.txt', result.stderr)
                self.assertNotIn('Traceback', result.stderr)


if __name__ == '__main__':
    unittest.main()
