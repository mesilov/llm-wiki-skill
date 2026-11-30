"""Migration offer in the updater; reuses the UpdateTest fixture without changing it."""
import json
import shutil
import sys
import unittest
from unittest.mock import patch
from urllib.error import URLError

from tests.okf.support import HAS_YAML, OKF_INDEX, snapshot
from tests.package import test_update as base

requires_yaml = unittest.skipUnless(HAS_YAML, 'нужен PyYAML из bin/wiki/requirements.txt')
COMMAND = 'bin/wiki/migrate'


def corpus(root):
    return {path: value for path, value in snapshot(root).items()
            if path == 'index.md' or path.startswith(('knowledge/', 'raw/'))}


class UpdateOkfTest(base.UpdateTest):
    def setUp(self):
        super().setUp()
        (self.root / 'index.md').unlink(missing_ok=True)  # a 0.2.0 wiki has no root index.md

    def okf_version(self):
        return self.updater.scan_okf_version(self.root)

    @requires_yaml
    def test_terminal_offer_shows_plan_and_migrates_on_yes(self):
        code, output, error = self.run_update(answer='да\nда\n')
        self.assertEqual(code, 0, error)
        self.assertIn(COMMAND, output.split('Текущая версия')[0])
        self.assertIn('План миграции', output)
        self.assertEqual(self.okf_version(), '0.3')
        self.assertTrue(any((self.root / '.wiki-kit-backups').glob('migrate-*')))
        self.assertEqual(json.loads(self.manifest.read_text())['commit'], base.NEW)

    @requires_yaml
    def test_terminal_offer_declined_keeps_wiki(self):
        before = corpus(self.root)
        code, output, error = self.run_update(answer='да\nнет\n')
        self.assertEqual(code, 0, error)
        self.assertIn('Миграция не выполнена', output)
        self.assertEqual(corpus(self.root), before)
        self.assertEqual(json.loads(self.manifest.read_text())['commit'], base.NEW)

    @requires_yaml
    def test_eof_at_migration_prompt_keeps_update_success(self):
        before = corpus(self.root)
        code, output, error = self.run_update(answer='да\n')
        self.assertEqual(code, 0, error)
        self.assertIn('Миграция не выполнена', output)
        self.assertEqual(corpus(self.root), before)

    @requires_yaml
    def test_declined_update_still_offers_migration(self):
        before = corpus(self.root)
        code, output, error = self.run_update(answer='нет\nнет\n')
        self.assertEqual(code, 1, error)
        self.assertIn('Обновление отменено', output)
        self.assertIn('План миграции', output)
        self.assertIn('Миграция не выполнена', output)
        self.assertEqual(corpus(self.root), before)
        self.assertEqual(json.loads(self.manifest.read_text())['commit'], base.OLD)

    @requires_yaml
    def test_migration_error_is_not_reported_as_update_error(self):
        with patch.object(self.updater, 'apply_migration', side_effect=OSError('нет доступа')):
            code, output, error = self.run_update(answer='да\nда\n')
        self.assertEqual(code, 2)
        self.assertIn('Комплект обновлён', output)
        self.assertIn('Ошибка миграции: нет доступа', error)
        self.assertNotIn('Ошибка обновления', error)
        self.assertEqual(json.loads(self.manifest.read_text())['commit'], base.NEW)

    def test_yes_and_force_do_not_migrate(self):
        for flag in ('--yes', '--force'):
            with self.subTest(flag=flag):
                before = corpus(self.root)
                code, output, error = self.run_update(flag)
                self.assertEqual(code, 0, error)
                self.assertIn(COMMAND, output)
                self.assertNotIn('План миграции', output)
                self.assertEqual(corpus(self.root), before)
                self.assertIsNone(self.okf_version())

    def test_non_tty_prints_command_only(self):
        before = corpus(self.root)
        code, output, _ = self.run_update()
        self.assertEqual(code, 1)
        self.assertIn(COMMAND, output)
        self.assertIn(self.updater.GUIDE_URL, output)
        self.assertNotIn('План миграции', output)
        self.assertEqual(corpus(self.root), before)

    @requires_yaml
    def test_offer_without_update_available(self):
        self.commit = base.OLD
        code, output, error = self.run_update(answer='нет\n')
        self.assertEqual(code, 0, error)
        self.assertIn('Установлена актуальная версия', output)
        self.assertIn('План миграции', output)
        self.assertIsNone(self.okf_version())

    def test_offer_printed_before_network_failure(self):
        def offline(request, timeout):
            raise URLError('offline')
        code, output, error = self.run_update('--check', http=offline)
        self.assertEqual(code, 2)
        self.assertIn(COMMAND, output)
        self.assertIn('Ошибка обновления', error)

    def test_silent_without_knowledge(self):
        shutil.rmtree(self.root / 'knowledge')
        code, output, error = self.run_update('--check')
        self.assertEqual(code, 1, error)
        self.assertNotIn(COMMAND, output + error)

    def test_silent_for_okf_wiki(self):
        (self.root / 'index.md').write_text(OKF_INDEX, encoding='utf-8')
        code, output, error = self.run_update('--check')
        self.assertEqual(code, 1, error)
        self.assertNotIn(COMMAND, output + error)
        code, output, _ = self.run_update('--check', '--json')
        self.assertFalse(json.loads(output)['okf_migration']['available'])

    def test_check_exit_code_unchanged_and_json_field(self):
        code, output, error = self.run_update('--check', '--json')
        self.assertEqual(code, 1)
        data = json.loads(output)
        self.assertEqual(data['okf_migration'], {'available': True, 'command': COMMAND,
                                                 'guide': self.updater.GUIDE_URL})
        self.assertIn(COMMAND, error)
        self.commit = base.OLD
        code, output, _ = self.run_update('--check')
        self.assertEqual(code, 0)
        self.assertIn(COMMAND, output)

    def test_without_yaml_prints_command_without_plan(self):
        with patch.dict(sys.modules, {'yaml': None}):
            code, output, error = self.run_update(answer='да\nда\n')
        self.assertEqual(code, 0, error)
        self.assertIn(COMMAND, output)
        self.assertNotIn('План миграции', output)
        self.assertNotIn('Выполнить миграцию', output)
        self.assertIsNone(self.okf_version())


def load_tests(loader, tests, pattern):
    """Run only the tests defined here, not the inherited UpdateTest ones."""
    names = sorted(name for name in UpdateOkfTest.__dict__ if name.startswith('test_'))
    return unittest.TestSuite(UpdateOkfTest(name) for name in names)


if __name__ == '__main__':
    unittest.main()
