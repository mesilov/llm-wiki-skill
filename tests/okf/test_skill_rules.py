"""The OKF rules that skills must state; wording is checked only where it fixes a rule."""
import unittest

from tests.okf.support import ROOT

SKILLS = ROOT / 'skills'
REFS = SKILLS / 'wiki-query/references'


def read(path):
    return path.read_text(encoding='utf-8')


class SkillRulesTest(unittest.TestCase):
    def setUp(self):
        self.contract = read(REFS / 'contract.md')
        self.skills = {name: read(SKILLS / name / 'SKILL.md')
                       for name in ('wiki-query', 'wiki-ingest', 'wiki-update', 'wiki-lint',
                                    'wiki-research')}

    def test_contract_defines_okf_mode_and_profile(self):
        for text in ('## Режим OKF', 'okf_version', '`type`', '`description`', '`sources`',
                     '`status: deprecated`', '`superseded_by`', '[^id]', '/raw/YYYY-MM-DD-slug/README.md'):
            self.assertIn(text, self.contract)

    def test_contract_forbids_inventing_trust_fields(self):
        self.assertIn('Не ставь `verified` своему тексту', self.contract)
        self.assertIn('не придумывай `stale_after`', self.contract)
        self.assertIn('по сроку из источника', self.contract)

    def test_generated_on_content_edit_only(self):
        self.assertIn('agent:<навык>', self.contract)
        self.assertIn('date -u +%Y-%m-%dT%H:%M:%SZ', self.contract)
        self.assertIn('Форматирование и починка ссылок `generated.at` не меняют', self.contract)
        for name in ('wiki-ingest', 'wiki-update', 'wiki-research'):
            self.assertIn('`generated`', self.skills[name], name)

    def test_verified_actor_rule(self):
        for text in ('human:<id>', 'git config user.name', 'пробелы заменяются на `-`',
                     'спроси человека'):
            self.assertIn(text, self.contract)

    def test_skills_never_run_migrate(self):
        self.assertIn('Навыки `wiki-*` мигратор не запускают и не предлагают', self.contract)
        for name, text in self.skills.items():
            self.assertNotIn('migrate --write', text, name)

    def test_checks_after_write_in_okf_mode(self):
        for text in ('bin/wiki/okf-lint', 'bin/wiki/meta-lint'):
            self.assertIn(text, self.contract)
            self.assertIn(text, self.skills['wiki-lint'])

    def test_query_uses_okf_scan_rules(self):
        query = self.skills['wiki-query']
        for text in ('bin/wiki/okf-scan', 'status: deprecated', 'superseded_by', 'stale_after',
                     'не проверена', 'метаданные не проверены', 'Устаревшее не значит ложное',
                     'дословно', '🔍 okf-scan: ❌ проверка не выполнена: <причина>'):
            self.assertIn(text, query)

    def test_research_checks_okf_after_write(self):
        research = self.skills['wiki-research']
        for text in ('`sources`', '[^id]', '`verified`', '`stale_after`', 'okf-lint', 'meta-lint'):
            self.assertIn(text, research)

    def test_update_uses_deprecation_for_redirects(self):
        self.assertIn('status: deprecated', self.skills['wiki-update'])
        self.assertIn('superseded_by', self.skills['wiki-update'])

    def test_contract_shows_source_id_for_footnotes(self):
        self.assertIn('  - id: ', self.contract)
        self.assertIn('    resource: /raw/YYYY-MM-DD-slug/README.md', self.contract)

    def test_stale_after_of_replaced_claim(self):
        self.assertIn('новый срок не придумывай', self.contract)

    def test_extension_keys_rule(self):
        self.assertIn('`x-llmwiki-<имя>` (SPEC OKF §4.1)', self.contract)

    def test_log_entry_placement(self):
        self.assertIn('под вводным текстом', read(REFS / 'glossary.md'))

    def test_raw_envelope_okf_form(self):
        raw = read(REFS / 'raw.md')
        for text in ('type: Source', 'sources:', '- resource:', 'x-llmwiki-retrieved:', 'W_RAW_TYPE', 'W_RAW_X_PREFIX', 'x-llmwiki-<имя>'):
            self.assertIn(text, raw)

    def test_log_example_lives_in_rules(self):
        glossary = read(REFS / 'glossary.md')
        self.assertIn('```markdown\n## YYYY-MM-DD\n', glossary)
        self.assertIn('новые даты сверху', glossary)
        self.assertNotIn('```', read(ROOT / 'templates/wiki/knowledge/log.md'))


if __name__ == '__main__':
    unittest.main()
