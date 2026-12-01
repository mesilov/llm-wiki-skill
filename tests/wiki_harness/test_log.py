import json

from tests.wiki_harness.test_cli import WikiCliTestCase

LOG = "knowledge/log.md"


class LogLintTest(WikiCliTestCase):
    def log_findings(self, text: str) -> list[tuple[str, int]]:
        self.write(LOG, text)
        result = self.run_cli("lint", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        found = [f for f in json.loads(result.stdout)["findings"] if f["code"].startswith("W_LOG_")]
        for finding in found:
            self.assertEqual((finding["path"], finding["severity"]), (LOG, "warning"))
        return [(f["code"], f["line"]) for f in found]

    def test_newest_first_without_repeats_is_clean(self):
        self.assertEqual(self.log_findings(
            "# Журнал\n\nВводный текст.\n\n## 2026-11-05\n\n**Б**\n\n## 2026-11-01\n\n**А**\n"), [])

    def test_log_without_entries_is_clean(self):
        self.assertEqual(self.log_findings("# Журнал\n\n[Индекс](index.md)\n"), [])

    def test_repeated_date_section(self):
        self.assertEqual(self.log_findings(
            "# Журнал\n\n## 2026-11-05\n\nБ.\n\n## 2026-11-05\n\nВ.\n\n## 2026-11-01\n\nА.\n\n"
            "## 2026-11-05 ##\n\nГ.\n"),
            [("W_LOG_DUPLICATE", 7), ("W_LOG_DUPLICATE", 15), ("W_LOG_ORDER", 15)])

    def test_order_is_reported_once_with_count(self):
        self.write(LOG, "# Журнал\n\n## 2026-11-01\n\n## 2026-11-02\n\n## 2026-11-03\n")
        result = self.run_cli("lint")
        lines = [line for line in result.stdout.splitlines() if "W_LOG_ORDER" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("knowledge/log.md:5:", lines[0])
        self.assertIn("2026-11-02 стоит ниже 2026-11-01", lines[0])
        self.assertIn("таких мест в журнале: 2", lines[0])

    def test_heading_must_be_a_date_only(self):
        self.assertEqual(self.log_findings(
            "# Журнал\n\n## 2026-11-05 — Название\n\n## Без даты\n\n## 2026-13-40\n\n## 2026-11-01\n"),
            [("W_LOG_HEADING", 3), ("W_LOG_HEADING", 5), ("W_LOG_HEADING", 7)])

    def test_titled_headings_take_part_in_order_but_not_in_repeats(self):
        self.assertEqual(self.log_findings(
            "# Журнал\n\n## 2026-11-01 — А\n\n## 2026-11-01 — Б\n\n## 2026-11-05 — В\n"),
            [("W_LOG_HEADING", 3), ("W_LOG_HEADING", 5), ("W_LOG_HEADING", 7), ("W_LOG_ORDER", 7)])

    def test_code_blocks_and_other_levels_are_not_headings(self):
        self.assertEqual(self.log_findings(
            "# Журнал\n\n```markdown\n## YYYY-MM-DD\n```\n\n## 2026-11-05\n\n### Подзаголовок\n\n"
            "    ## 2026-11-09\n"), [])

    def test_only_knowledge_log_is_checked(self):
        self.write("knowledge/topic/log.md", "# Журнал темы\n\n## Версия 1\n")
        self.write("raw/2026-11-01-a/log.md", "# Чужой журнал\n\n## Version 1.0\n")
        self.assertEqual(self.log_findings("# Журнал\n"), [])
