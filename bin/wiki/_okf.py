"""Read-only wrappers around the unmodified OKF 0.3 upstream scripts.

The scripts read every `.md` under the root they are given and fail on one that
is not UTF-8. When the corpus lives in a project root that root also holds
README files, docs and dependencies. So the scripts run on a temporary view of
the corpus: its pages are copied in, everything else is a symlink, which the
scripts skip as outside the bundle while links to it still resolve.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from _core import WikiError, discover_repository, real_parent, relative_path
from _frontmatter import scan_okf_version

SOURCE = Path(__file__).resolve().parent / 'okf-source'
SCRIPTS = {
    'validate.py': SOURCE / 'skills/okf-generate/scripts/validate.py',
    'scan.py': SOURCE / 'skills/okf-consume/scripts/scan.py',
}
MIGRATE_HINT = 'режим OKF выключен: в корневом index.md нет okf_version; план перевода — bin/wiki/migrate'
MODE_OFF_CODES = {'W125', 'E004', 'E006'}  # Не зависят от объявленной версии.
LABELS = {'error': 'ОШИБКА', 'warning': 'ПРЕДУПРЕЖДЕНИЕ', 'info': 'СВЕДЕНИЕ'}
TRUST = {'human-reviewed': 'проверена человеком', 'machine-confirmed': 'подтверждена процессом',
         'unverified': 'не проверена'}


def in_scope(relative: str) -> bool:
    return (relative in ('.', 'index.md', 'log.md') or relative.startswith('raw/')
            or relative.startswith('knowledge/'))


def require_yaml(command: str) -> None:
    try:
        import yaml  # noqa: F401
    except ImportError as error:
        raise WikiError(f'{command} требует PyYAML; установите bin/wiki/requirements.txt') from error


def bundle_files(root: Path) -> list[Path]:
    """Corpus files that form the OKF bundle, symlinks included.

    The root index.md and log.md, every page in knowledge/, raw/README.md and
    the README.md of each raw unit. Other files in raw/ are attachments: source
    material, not concepts, and possibly a foreign bundle (design §4)."""
    files = [root / name for name in ('index.md', 'log.md')
             if (root / name).is_file() or (root / name).is_symlink()]
    knowledge = root / 'knowledge'
    if knowledge.is_dir():
        files.extend(path for path in knowledge.rglob('*.md')
                     if (path.is_file() or path.is_symlink())
                     and not any(part.startswith('.') for part in path.relative_to(root).parts))
    raw = root / 'raw'
    if raw.is_dir():
        candidates = [raw / 'README.md'] + [folder / 'README.md' for folder in raw.iterdir()
                                            if folder.is_dir() and not folder.is_symlink()
                                            and not folder.name.startswith('.')]
        files.extend(path for path in candidates if path.is_file() or path.is_symlink())
    return sorted(set(files), key=lambda path: path.relative_to(root).as_posix())


def page_files(root: Path) -> list[Path]:
    """Bundle files the upstream scripts read: regular files, not symlinks."""
    return [path for path in bundle_files(root) if not path.is_symlink()]


def _mirror(source: Path, target: Path, root: Path, pages: set[Path], top: bool) -> None:
    for entry in sorted(os.scandir(source), key=lambda item: item.name):
        path, copy = Path(entry.path), target / entry.name
        if path.relative_to(root) in pages:
            shutil.copyfile(path, copy)
        elif (entry.is_dir(follow_symlinks=False) and not entry.name.startswith('.')
              and (not top or entry.name in ('raw', 'knowledge'))):
            copy.mkdir()
            _mirror(path, copy, root, pages, top=False)
        else:
            copy.symlink_to(path, target_is_directory=entry.is_dir())


@contextmanager
def bundle_view(root: Path):
    """Temporary bundle root with copies of the corpus pages and symlinks to everything else."""
    pages = {path.relative_to(root) for path in page_files(root)}
    with tempfile.TemporaryDirectory(prefix='wiki-okf-') as folder:
        view = Path(folder).resolve() / 'bundle'
        view.mkdir()
        _mirror(root, view, root, pages, top=True)
        yield view


def undecodable_markdown(root: Path) -> str | None:
    """First corpus page the upstream scripts read that is not UTF-8."""
    for path in page_files(root):
        try:
            path.read_bytes().decode('utf-8')
        except UnicodeError:
            return path.relative_to(root).as_posix()
        except OSError:
            continue
    return None


def run_upstream(name: str, root: Path, args: list[str]) -> dict:
    """Run an upstream script on a view of the corpus in its own process; return its JSON report."""
    with bundle_view(root) as view:
        # No -I: it would hide PyYAML installed with `pip install --user`.
        result = subprocess.run([sys.executable, '-B', str(SCRIPTS[name]), str(view), '--json', *args],
                                cwd=view, capture_output=True, text=True, check=False)
    lines = [line for line in result.stderr.splitlines() if line.strip()]
    detail = lines[-1] if lines else f'код {result.returncode}'
    if result.returncode not in (0, 1):
        raise WikiError(f'{name} завершился с ошибкой: {detail}')
    try:
        report = json.loads(result.stdout)
    except ValueError as error:
        bad = undecodable_markdown(root) if 'UnicodeDecodeError' in result.stderr else None
        if bad:
            raise WikiError(f'{name} падает на странице wiki не в UTF-8: {bad}; перекодируйте её в UTF-8') \
                from error
        raise WikiError(f'{name} не вернул JSON: {detail}') from error
    if not isinstance(report, dict):
        raise WikiError(f'{name} вернул неожиданный ответ')
    return report


def emit(args, report: dict, lines: list[str], code: int) -> int:
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else '\n'.join(lines))
    return code


def fail(args, error: Exception) -> int:
    if args.json:
        print(json.dumps({'error': str(error)}, ensure_ascii=False))
    else:
        print(f'Ошибка wiki-инструмента: {error}', file=sys.stderr)
    return 2


def lint_main() -> int:
    parser = argparse.ArgumentParser(
        description='Проверка формата OKF 0.3 через validate.py апстрима; только чтение.')
    parser.add_argument('--project', type=Path, help='корень корпуса с raw/ и knowledge/')
    parser.add_argument('--now', help='текущее время RFC 3339 для проверки stale_after')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        require_yaml('okf-lint')
        root = discover_repository(args.project)
        mode_off = scan_okf_version(root) is None
        if mode_off:
            print(f'Замечание: {MIGRATE_HINT}', file=sys.stderr)
        upstream = run_upstream('validate.py', root, ['--now', args.now] if args.now else [])
        findings, filtered = [], 0
        for item in upstream.get('findings', []):
            if not in_scope(item.get('path', '')):
                filtered += 1
                continue
            if mode_off and item['code'] not in MODE_OFF_CODES:
                continue  # До миграции страницы не обязаны соответствовать OKF.
            findings.append({'severity': item['level'], 'code': item['code'], 'path': item['path'],
                             'line': item.get('line'), 'message': item['message']})
        if mode_off and not any(f['code'] == 'W125' for f in findings):
            # validate.py молчит о версии, когда frontmatter корневого index.md не разбирается.
            findings.insert(0, {'severity': 'warning', 'code': 'W125', 'path': 'index.md', 'line': 1,
                                'message': 'add okf_version: "0.3" to the root index.md (section 8.1)'})
        counts = {level: sum(f['severity'] == level for f in findings) for level in LABELS}
        limitations = ['Проверены форма frontmatter, зарезервированные файлы и разрешение путей; '
                       'смысл, достоверность и обоснованность дат не проверены.',
                       'Сообщения validate.py приведены без перевода.']
        if mode_off:
            limitations[0] = ('Режим OKF выключен: проверено только отсутствие frontmatter в зарезервированных '
                              'файлах (E004, E006); формат страниц не проверен.')
        report = {'okf_version': None if mode_off else upstream.get('okf_version'), 'findings': findings,
                  'errors': counts['error'], 'warnings': counts['warning'], 'info': counts['info'],
                  'files_checked': len(page_files(root)), 'filtered': filtered,
                  'limitations': limitations}
        lines = []
        for f in findings:
            location = f"{f['path']}:{f['line']}" if f['line'] else f['path']
            lines.append(f"{LABELS[f['severity']]} {f['code']} {location}: {f['message']}")
        if filtered:
            lines.append(f'Отброшено находок вне raw/ и knowledge/: {filtered}.')
        lines.append(f"Итог: {counts['error']} блокирующих ошибок, {counts['warning']} предупреждений, "
                     f"{counts['info']} сведений.")
        return emit(args, report, lines, 1 if counts['error'] else 0)
    except (OSError, UnicodeError, ValueError, RuntimeError) as error:
        return fail(args, error)


def freshness(page: dict) -> str:
    if page['stale']:
        if page['stale_after'] and any('malformed' in note for note in page['notes']):
            return f"устарела (stale_after не разбирается: {page['stale_after']})"
        return f"устарела с {page['stale_after']}"
    if page['stale_after']:
        return f"свежая до {page['stale_after']}"
    return 'без stale_after'


def requested_paths(root: Path, paths: list[Path]) -> set[str]:
    selected = set()
    for path in paths:
        absolute = real_parent(path)
        if not absolute.is_file():
            raise WikiError(f'Нет файла: {path}')
        relative = relative_path(absolute, root)
        pages = {page.relative_to(root).as_posix() for page in page_files(root)} - {'index.md', 'log.md'}
        if relative not in pages:
            raise WikiError(f'Не страница wiki (knowledge/ или README.md единицы raw): {path}')
        selected.add(relative)
    return selected


def scan_main() -> int:
    parser = argparse.ArgumentParser(
        description='Доверие, статус и свежесть страниц через scan.py апстрима; только чтение.')
    parser.add_argument('paths', nargs='*', type=Path, help='страницы относительно cwd; по умолчанию все')
    parser.add_argument('--project', type=Path, help='корень корпуса с raw/ и knowledge/')
    parser.add_argument('--now', help='текущее время RFC 3339 для проверки stale_after')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        require_yaml('okf-scan')
        root = discover_repository(args.project)
        version = scan_okf_version(root)
        if version is None:
            print(f'Замечание: {MIGRATE_HINT}', file=sys.stderr)
        selected = requested_paths(root, args.paths) if args.paths else None
        upstream = run_upstream('scan.py', root, ['--now', args.now] if args.now else [])

        def wanted(path: str) -> bool:
            return in_scope(path) and (selected is None or path in selected)

        pages = [dict(page, replacement=page['replacement_id'] + '.md' if page.get('replacement_id') else None)
                 for page in upstream.get('concepts', []) if wanted(page['path'])]
        not_concepts = [item for item in upstream.get('not_concepts', []) if wanted(item['path'])]
        summary = {'selected': len(pages), 'not_concepts': len(not_concepts),
                   'trust': {tier: sum(p['trust'] == tier for p in pages) for tier in TRUST},
                   'stale': sum(p['stale'] for p in pages),
                   'deprecated': sum(p['status'] == 'deprecated' for p in pages),
                   'not_current': sum(not p['current'] for p in pages)}
        report = {'okf_version': upstream.get('okf_version'), 'now': upstream.get('now'),
                  'pages': pages, 'not_concepts': not_concepts, 'summary': summary,
                  'limitations': ['Уровень доверия и свежесть рассчитаны по frontmatter; '
                                  'истинность текста и источников не проверена.',
                                  'Заметки scan.py приведены без перевода.']}
        lines = []
        for page in pages:
            line = (f"{page['path']} [{page['type']}] {TRUST.get(page['trust'], page['trust'])}, "
                    f"{page['status']}, {freshness(page)}")
            if page['status'] == 'deprecated' and page['superseded_by']:
                line += f", заменена {page['replacement'] or page['superseded_by']}"
            lines.append(line)
            lines.extend(f'    заметка: {note}' for note in page['notes'])
        for item in not_concepts:
            lines.append(f"{item['path']}: не концепция OKF ({item['reason']})")
        trust = summary['trust']
        lines.append(f"Итог: страниц {len(pages)}; проверены человеком {trust['human-reviewed']}, "
                     f"процессом {trust['machine-confirmed']}, не проверены {trust['unverified']}; "
                     f"устарели {summary['stale']}, deprecated {summary['deprecated']}, "
                     f"не концепции {len(not_concepts)}.")
        return emit(args, report, lines, 0)
    except (OSError, UnicodeError, ValueError, RuntimeError) as error:
        return fail(args, error)
