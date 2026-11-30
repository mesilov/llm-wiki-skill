import json
import unittest
from pathlib import Path

from tests.okf.support import CorpusTestCase, okf_corpus, requires_yaml, run_without_yaml, snapshot

UNIT = 'raw/2026-11-01-a/README.md'
RAW_ENVELOPE = '---\ntype: Source\nsources:\n  - resource: "https://example.org"\nretrieved: "2026-11-01"\n---\n# A\n'


@requires_yaml
class MetaLintTest(CorpusTestCase):
    def setUp(self):
        super().setUp()
        okf_corpus(self.root)
        self.write(UNIT, RAW_ENVELOPE)

    def report(self, *args, code=0):
        result = self.cli('meta-lint', '--json', *args)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def codes(self, *args, page=None):
        findings = self.report(*args)['findings']
        return {f['code'] for f in findings if page is None or f['path'] == page}

    def test_clean_corpus(self):
        data = self.report()
        self.assertEqual(data['findings'], [])
        self.assertEqual(data['okf_version'], '0.3')
        self.assertEqual(data['checked'], ['knowledge/a.md'])
        self.assertIn('limitations', data)

    def test_each_default_check_and_its_absence(self):
        self.write('knowledge/none.md', '# Без frontmatter\n')
        self.write('knowledge/empty.md', '---\ntype: ""\ndescription: 5\n---\n')
        self.write('knowledge/blank.md', '---\ntype: Page\ndescription: "  "\n---\n')
        self.write('knowledge/raw.md', f'---\ntype: Page\ndescription: x\n---\n[A](../{UNIT})\n')
        self.write('knowledge/covered.md', '---\ntype: Page\ndescription: x\nsources:\n'
                                          '  - resource: /raw/2026-11-01-a/README.md\n---\n'
                                          f'[A](/{UNIT})\n')
        self.write('knowledge/relative.md', '---\ntype: Page\ndescription: x\nsources:\n'
                                           '  - resource: ../raw/2026-11-01-a/attachment.pdf\n---\n'
                                           f'[A](../{UNIT})\n')
        self.assertEqual(self.codes(page='knowledge/none.md'), {'W_META_TYPE', 'W_META_DESCRIPTION'})
        self.assertEqual(self.codes(page='knowledge/empty.md'), {'W_META_TYPE', 'W_META_DESCRIPTION'})
        self.assertEqual(self.codes(page='knowledge/blank.md'), {'W_META_DESCRIPTION'})
        self.assertEqual(self.codes(page='knowledge/raw.md'), {'W_META_SOURCES'})
        self.assertEqual(self.codes(page='knowledge/covered.md'), set())
        self.assertEqual(self.codes(page='knowledge/relative.md'), set())

    def test_sources_candidates_form(self):
        self.write('knowledge/raw.md', f'---\ntype: Page\ndescription: x\n---\n[A](../{UNIT})\n'
                                       f'[Вложение](../raw/2026-11-01-a/file.pdf)\n[Raw](../raw/README.md)\n')
        self.write('raw/2026-11-01-a/file.pdf', b'%PDF')
        self.write('raw/README.md', '# Raw\n')
        finding = self.report()['findings'][0]
        self.assertEqual(finding['code'], 'W_META_SOURCES')
        self.assertEqual(finding['candidates'], ['/raw/2026-11-01-a/README.md'])

    def test_frontmatter_links_are_not_body_links(self):
        self.write('knowledge/fm.md', f'---\ntype: Page\ndescription: "[A](../{UNIT})"\n---\n# FM\n')
        self.assertEqual(self.codes(page='knowledge/fm.md'), set())

    def test_optional_kinds_only_on_request(self):
        self.write('knowledge/fn.md', '---\ntype: Page\ndescription: x\nsources:\n'
                                      '  - {id: s1, resource: "https://example.org"}\n---\nТекст.\n')
        self.write('knowledge/bare.md', '---\ntype: Page\ndescription: x\n---\nТекст.\n')
        self.assertEqual(self.codes(), set())
        self.assertEqual(self.codes('--kind', 'footnote'), {'W_META_FOOTNOTE'})
        self.assertEqual(self.codes('--kind', 'evidence', page='knowledge/bare.md'), {'W_META_EVIDENCE'})
        self.assertEqual(self.codes('--kind', 'evidence', page='knowledge/fn.md'), set())
        self.write('knowledge/fn.md', '---\ntype: Page\ndescription: x\nsources:\n'
                                      '  - {id: s1, resource: "https://example.org"}\n---\n'
                                      'Текст.[^s1]\n\n[^s1]: Пример\n')
        self.assertEqual(self.codes('--kind', 'footnote'), set())
        self.assertEqual(self.codes('--kind', 'type', page='knowledge/bare.md'), set())

    def test_footnote_inside_code_does_not_count(self):
        self.write('knowledge/fn.md', '---\ntype: Page\ndescription: x\nsources:\n'
                                      '  - {id: s1, resource: "https://example.org"}\n---\n'
                                      '```\nТекст.[^s1]\n```\n')
        self.assertEqual(self.codes('--kind', 'footnote'), {'W_META_FOOTNOTE'})

    def test_frontmatter_error_suppresses_others(self):
        self.write('knowledge/dup.md', '---\ntype: Page\ntype: Other\n---\n[A](../raw/2026-11-01-a/README.md)\n')
        data = self.report(code=1)
        findings = [f for f in data['findings'] if f['path'] == 'knowledge/dup.md']
        self.assertEqual([(f['code'], f['severity'], f['line']) for f in findings],
                         [('E_META_FRONTMATTER', 'error', 3)])
        self.assertEqual(data['summary']['errors'], 1)

    def test_limit_keeps_summary(self):
        for name in ('b', 'c', 'd'):
            self.write(f'knowledge/{name}.md', f'# {name}\n')
        full = self.report()
        limited = self.report('--limit', '1')
        self.assertEqual(full['summary']['pages_shown'], 3)
        self.assertEqual(limited['summary']['pages_shown'], 1)
        for key in ('pages_with_findings', 'by_code', 'warnings', 'errors', 'checked'):
            self.assertEqual(limited['summary'][key], full['summary'][key], key)
        self.assertEqual({f['path'] for f in limited['findings']}, {'knowledge/b.md'})
        text = self.cli('meta-lint', '--limit', '1').stdout
        self.assertIn('Показаны 1 из 3 страниц с находками', text)

    def test_trust_fields_never_reported(self):
        self.write('knowledge/t.md', '# Тема\n\nТекст.\n')
        self.write('knowledge/u.md', '---\ntype: Page\ndescription: x\nverified: [{by: "human:x"}]\n---\n')
        for kind in ('type', 'description', 'sources', 'footnote', 'evidence'):
            result = self.cli('meta-lint', '--kind', kind)
            output = result.stdout.split('Не проверяются')[0]
            for word in ('verified', 'stale_after', 'generated'):
                self.assertNotIn(word, output)
        data = self.report('--kind', 'type', '--kind', 'description', '--kind', 'sources',
                           '--kind', 'footnote', '--kind', 'evidence')
        for finding in data['findings']:
            for word in ('verified', 'stale_after', 'generated'):
                self.assertNotIn(word, json.dumps(finding, ensure_ascii=False))

    def test_glossary_schema_only_type_description(self):
        self.write('knowledge/GLOSSARY.md', f'# Глоссарий\n\n[A](../{UNIT})\n')
        self.assertEqual(self.codes('--kind', 'sources', '--kind', 'evidence', '--kind', 'type',
                                    page='knowledge/GLOSSARY.md'), {'W_META_TYPE'})
        self.write('knowledge/topic/GLOSSARY.md', f'# Вложенный\n\n[A](../../{UNIT})\n')
        self.assertIn('W_META_SOURCES', self.codes(page='knowledge/topic/GLOSSARY.md'))

    def test_index_and_log_skipped_at_any_level(self):
        for path in ('knowledge/log.md', 'knowledge/topic/index.md', 'knowledge/topic/log.md'):
            self.write(path, '# Служебная\n')
        self.write('knowledge/.hidden/x.md', '# Скрытая\n')
        self.assertEqual(self.report()['checked'], ['knowledge/a.md'])

    def test_explicit_paths(self):
        self.write('knowledge/topic/b.md', '# B\n')
        self.write('knowledge/c.md', '# C\n')
        data = self.report('knowledge/topic')
        self.assertEqual(data['checked'], ['knowledge/topic/b.md'])
        data = self.report('knowledge/c.md')
        self.assertEqual(data['checked'], ['knowledge/c.md'])

    def test_paths_through_symlinked_project(self):
        link = Path(self.temp.name) / 'link'
        link.symlink_to(self.root, target_is_directory=True)
        result = self.cli('meta-lint', '--json', '--project', str(link), str(link / 'knowledge/a.md'))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)['checked'], ['knowledge/a.md'])
        result = self.cli('meta-lint', '--project', str(link), str(link / UNIT))
        self.assertEqual(result.returncode, 2)
        self.assertIn('raw-lint', result.stderr)

    def test_non_markdown_path_exit_2(self):
        self.write('knowledge/notes.txt', 'текст\n')
        result = self.cli('meta-lint', 'knowledge/notes.txt')
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn('knowledge/notes.txt', result.stderr)

    def test_raw_path_exit_2_points_to_raw_lint(self):
        result = self.cli('meta-lint', UNIT)
        self.assertEqual(result.returncode, 2)
        self.assertIn('raw-lint', result.stderr)
        for path in ('README.md', 'knowledge/missing.md'):
            self.write('README.md', '# P\n')
            self.assertEqual(self.cli('meta-lint', path).returncode, 2, path)

    def test_without_okf_version_warns_on_stderr(self):
        (self.root / 'index.md').unlink()
        result = self.cli('meta-lint', '--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(json.loads(result.stdout)['okf_version'])
        self.assertIn('bin/wiki/migrate', result.stderr)

    def test_text_output_order(self):
        self.write('knowledge/b.md', '# B\n')
        lines = self.cli('meta-lint').stdout.rstrip().splitlines()
        self.assertTrue(lines[0].startswith('ПРЕДУПРЕЖДЕНИЕ W_META_TYPE knowledge/b.md'))
        self.assertTrue(lines[-1].startswith('Итог:'))
        tail = '\n'.join(lines[-4:])
        self.assertIn('Не проверяются', tail)
        self.assertIn('verified', tail)
        self.assertIn('Агенту:', tail)

    def test_help_starts_with_examples(self):
        result = self.cli('meta-lint', '--help')
        self.assertEqual(result.returncode, 0)
        body = result.stdout.split('\n\n', 1)[1]
        self.assertTrue(body.startswith('Примеры:'), body[:80])

    def test_does_not_modify_files(self):
        self.write('knowledge/b.md', '# B\n')
        before = snapshot(self.root)
        self.cli('meta-lint')
        self.cli('meta-lint', '--json', '--kind', 'evidence')
        self.assertEqual(snapshot(self.root), before)

    def test_result_independent_of_time(self):
        self.write('knowledge/s.md', '---\ntype: Page\ndescription: x\nstale_after: "2000-01-01"\n---\n')
        self.assertEqual(self.codes(page='knowledge/s.md'), set())


class MetaLintWithoutYamlTest(CorpusTestCase):
    def test_without_yaml_exit_2(self):
        okf_corpus(self.root)
        result = run_without_yaml('meta-lint', cwd=self.root)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('requirements.txt', result.stderr)


if __name__ == '__main__':
    unittest.main()
