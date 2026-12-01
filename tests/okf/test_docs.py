import re
import sys
import unittest

from tests.okf.support import BIN, ROOT

sys.path.insert(0, str(BIN))
from _core import link_destinations_in_text, resolve_link  # noqa: E402

DOCS = ('README.md', 'README.ru.md', 'README.zh-CN.md', 'CHANGELOG.md',
        'docs/migration-0.3.0.md', 'docs/provenance.md', 'docs/validation.md')
GUIDE = ROOT / 'docs/migration-0.3.0.md'
READMES = ('README.md', 'README.ru.md', 'README.zh-CN.md')


class DocsTest(unittest.TestCase):
    def test_local_links_resolve(self):
        for name in DOCS:
            path = ROOT / name
            for line, destination in link_destinations_in_text(path.read_text(encoding='utf-8')):
                reference = resolve_link(ROOT, path, line, destination)
                with self.subTest(file=name, line=line, destination=destination):
                    self.assertIsNone(reference.finding)

    def test_readme_translations_match(self):
        # Переводы README расходятся незаметно: сверяем то, что от языка не
        # зависит, — заголовки, блоки команд и адреса ссылок.
        def shape(name):
            text = (ROOT / name).read_text(encoding='utf-8')
            # Первый абзац после заголовка — переключатель языков, он свой у каждой версии.
            title, switcher, body = text.split('\n\n', 2)
            links = sorted(destination for _, destination in link_destinations_in_text(body))
            return (len(re.findall(r'^## ', body, re.M)), re.findall(r'```.*?```', body, re.S), links), switcher

        reference, _ = shape(READMES[0])
        for name in READMES:
            current, switcher = shape(name)
            with self.subTest(file=name):
                self.assertEqual(current, reference)
                for other in READMES:
                    self.assertEqual(f']({other})' in switcher, other != name)

    def test_guide_sections(self):
        text = GUIDE.read_text(encoding='utf-8')
        for heading in ('## Кому нужна миграция', '## Что изменится', '## Подготовка',
                        '## План и запись', '## Проверка', '## Откат', '## Что остаётся агенту'):
            self.assertIn(heading, text)
        for command in ('bin/wiki/migrate', 'bin/wiki/migrate --write', 'bin/wiki/okf-lint',
                        'bin/wiki/meta-lint', 'bin/wiki/lint'):
            self.assertIn(command, text)

    def test_guide_restore_matches_backup_layout(self):
        text = GUIDE.read_text(encoding='utf-8')
        for part in ('.wiki-kit-backups/migrate-', 'migration.json', '"created"', '"modified"', 'files/'):
            self.assertIn(part, text)

    def test_changelog_mentions_upgrade_to_0_3_0(self):
        # Записи 0.3.0 живут в Unreleased до выпуска, затем в разделе версии
        # (0.3.0-rc-N, 0.3.0). После rc в Unreleased появляются новые записи,
        # поэтому ищем по всем этим разделам вместе.
        text = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        sections = {}
        for chunk in text.split('\n## ')[1:]:
            heading, _, body = chunk.partition('\n')
            sections.setdefault(heading.split(' ', 1)[0], body)
        candidates = [body for name, body in sections.items()
                      if name == 'Unreleased' or name.startswith('0.3.0')]
        section = '\n'.join(candidates)
        for part in ('OKF 0.3', 'bin/wiki/migrate', 'migration-0.3.0.md', 'следующего запуска'):
            self.assertIn(part, section)


if __name__ == '__main__':
    unittest.main()
