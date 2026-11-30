import sys
import unittest

from tests.okf.support import BIN, ROOT

sys.path.insert(0, str(BIN))
from _core import link_destinations_in_text, resolve_link  # noqa: E402

DOCS = ('README.md', 'CHANGELOG.md', 'docs/migration-0.3.0.md', 'docs/provenance.md', 'docs/validation.md')
GUIDE = ROOT / 'docs/migration-0.3.0.md'


class DocsTest(unittest.TestCase):
    def test_local_links_resolve(self):
        for name in DOCS:
            path = ROOT / name
            for line, destination in link_destinations_in_text(path.read_text(encoding='utf-8')):
                reference = resolve_link(ROOT, path, line, destination)
                with self.subTest(file=name, line=line, destination=destination):
                    self.assertIsNone(reference.finding)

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

    def test_changelog_unreleased_mentions_upgrade(self):
        text = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        unreleased = text.split('## Unreleased', 1)[1].split('\n## ', 1)[0]
        for part in ('OKF 0.3', 'bin/wiki/migrate', 'migration-0.3.0.md', 'следующего запуска'):
            self.assertIn(part, unreleased)


if __name__ == '__main__':
    unittest.main()
