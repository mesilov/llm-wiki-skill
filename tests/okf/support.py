"""Shared fixtures for OKF tests: temporary corpora and CLI runners."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / 'bin/wiki'
HAS_YAML = importlib.util.find_spec('yaml') is not None
requires_yaml = unittest.skipUnless(HAS_YAML, 'нужен PyYAML из bin/wiki/requirements.txt')

OKF_INDEX = '---\nokf_version: "0.3"\n---\n# Wiki\n\n* [Знания](knowledge/index.md)\n'

# Byte-exact copy of the 0.2.0 template corpus (templates/wiki at 4d45905).
LEGACY_TEMPLATE = {
    'knowledge/index.md': (
        '# Знания\n\n[Схема](SCHEMA.md) · [Глоссарий](GLOSSARY.md) · [Журнал](log.md)'
        ' · [Первичные материалы](../raw/README.md)\n\n'
        'Добавляйте сюда ссылки на страницы с кратким объяснением их содержания.\n'),
    'knowledge/SCHEMA.md': (
        '# Схема wiki\n\nПервичные материалы находятся в `../raw/`, связанные знания — в этом каталоге.\n'
        '[Индекс](index.md) служит смысловой навигацией. Страницы и каталоги тем создаются\n'
        'по содержанию; каждый существенный вывод связывается с основанием.\n\n'
        'Различай факты, гипотезы и решения. Противоречия и неизвестные сохраняются явно.\n'
        'Для источников указывай происхождение и дату получения. Изменение текста\n'
        'не означает повторную проверку фактов.\n\n'
        'Обязательные служебные страницы: [глоссарий](GLOSSARY.md) с определениями\n'
        'понятий и [журнал](log.md) значимых изменений знания.\n'),
    'knowledge/GLOSSARY.md': (
        '# Глоссарий\n\nОпределения поясняют понятия; применение в проекте хранится на связанных страницах.\n'
        'Записи идут по алфавиту: латиница A–Z, затем кириллица А–Я.\n\n'
        '## Каноническая страница\n\nОсновная страница, на которой поддерживается синтез знаний о конкретном\n'
        'понятии или предметной области.\n\n'
        '_Avoid_: основная страница — предпочитаем точное название «каноническая страница»;\n'
        'пересказ источника — пересказ не обязательно является синтезом знаний.\n\n'
        '**Контекст:** [Схема wiki](SCHEMA.md).\n'),
    'knowledge/log.md': (
        '# Журнал изменений знания\n\n'
        'Добавляйте датированные записи при значимом изменении понимания: что изменилось,\n'
        'почему, на основании какого evidence и какие страницы затронуты. Новые записи\n'
        'добавляются в конец; смысл прежних записей не переписывается, но их ссылки\n'
        'исправляются при переносе страниц.\n\n'
        'Формат записи:\n\n```markdown\n## YYYY-MM-DD — краткое название изменения\n\n'
        '- Что изменилось: …\n- Основание: ссылка на источник, решение или запрос пользователя.\n'
        '- Затронутые страницы: относительные ссылки; старый путь перенесённой страницы — текстом.\n'
        '```\n\n[Индекс](index.md)\n'),
    'raw/README.md': (
        '# Первичные материалы\n\nНовые источники: `YYYY-MM-DD-slug/README.md`; исходные вложения хранятся рядом.\n'
        'В YAML укажи `source` (URL или описание происхождения) и `retrieved` (дата YYYY-MM-DD).\n'
        'Новые версии сохраняются отдельно. Исходные материалы не переписываются ради стиля.\n'),
}


def write(root: Path, relative: str, content, mode=None) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_bytes(content.encode('utf-8'))  # Keeps \r\n as written; works on Python 3.9.
    if mode is not None:
        path.chmod(mode)
    return path


def legacy_corpus(root: Path, *, extra=True) -> Path:
    """A 0.2.0 wiki: the old template, a page, a log with entries and a raw unit."""
    for relative, content in LEGACY_TEMPLATE.items():
        write(root, relative, content)
    if extra:
        index = root / 'knowledge/index.md'
        index.write_text(index.read_text(encoding='utf-8') + '\n- [Тема](topic.md)\n', encoding='utf-8')
        write(root, 'knowledge/topic.md',
              '# Тема\n\nУтверждение по [источнику](../raw/2026-11-01-source/README.md).\n')
        log = root / 'knowledge/log.md'
        log.write_text(log.read_text(encoding='utf-8') +
                       '\n## 2026-11-01 — Первая запись\n\n- Что изменилось: тема.\n'
                       '\n## 2026-11-05 — Вторая запись\n\n- Что изменилось: уточнение.\n',
                       encoding='utf-8')
        write(root, 'raw/2026-11-01-source/README.md',
              '---\nsource: "https://example.org/a"\nretrieved: "2026-11-01"\n---\n# Источник\n\nТекст.\n')
    return root


def okf_corpus(root: Path) -> Path:
    write(root, 'index.md', OKF_INDEX)
    write(root, 'knowledge/index.md', '# Wiki\n\n- [A](a.md)\n')
    write(root, 'knowledge/a.md', '---\ntype: Page\ndescription: "Страница A."\n---\n# A\n\n[Wiki](index.md)\n')
    return root


def snapshot(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mode, p.stat().st_mtime_ns)
            for p in sorted(root.rglob('*')) if p.is_file()}


def run_cli(command, *args, cwd):
    return subprocess.run([sys.executable, str(BIN / command), *args], cwd=cwd,
                          capture_output=True, text=True)


def run_without_yaml(command, *args, cwd):
    """Run a CLI command in a process where `import yaml` fails."""
    code = ('import runpy, sys; sys.modules["yaml"] = None; '
            f'sys.path.insert(0, {str(BIN)!r}); sys.argv = sys.argv[1:]; '
            'runpy.run_path(sys.argv[0], run_name="__main__")')
    return subprocess.run([sys.executable, '-c', code, str(BIN / command), *args], cwd=cwd,
                          capture_output=True, text=True)


class CorpusTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'project'
        self.root.mkdir()
        (self.root / '.git').mkdir()

    def write(self, relative, content, mode=None):
        return write(self.root, relative, content, mode)

    def cli(self, command, *args, cwd=None):
        return run_cli(command, *args, cwd=cwd or self.root)
