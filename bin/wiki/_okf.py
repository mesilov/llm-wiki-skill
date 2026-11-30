"""Read-only wrappers around the unmodified OKF 0.3 upstream scripts.

The scripts walk every `.md` under the corpus root. When the corpus lives in a
project root they also read README files, docs and dependencies. The wrappers
keep only findings and pages inside raw/, knowledge/ and the reserved root
files.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from _core import WikiError, discover_repository, real_parent, relative_path
from _frontmatter import scan_okf_version

SOURCE = Path(__file__).resolve().parent / 'okf-source'
SCRIPTS = {
    'validate.py': SOURCE / 'skills/okf-generate/scripts/validate.py',
    'scan.py': SOURCE / 'skills/okf-consume/scripts/scan.py',
}
MIGRATE_HINT = 'режим OKF выключен: в корневом index.md нет okf_version; план перевода — bin/wiki/migrate'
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


def undecodable_markdown(root: Path) -> str | None:
    """First `.md` the upstream scripts would read that is not UTF-8."""
    resolved = root.resolve()
    for path in sorted(root.rglob('*.md')):
        relative = path.relative_to(root)
        if any(part.startswith('.') for part in relative.parts) or not path.is_file():
            continue
        if not path.resolve().is_relative_to(resolved):
            continue
        try:
            path.read_bytes().decode('utf-8')
        except UnicodeError:
            return relative.as_posix()
        except OSError:
            continue
    return None


def run_upstream(name: str, root: Path, args: list[str]) -> dict:
    """Run an upstream script in its own process and return its JSON report."""
    # No -I: it would hide PyYAML installed with `pip install --user`.
    result = subprocess.run([sys.executable, '-B', str(SCRIPTS[name]), str(root), '--json', *args],
                            cwd=root, capture_output=True, text=True, check=False)
    lines = [line for line in result.stderr.splitlines() if line.strip()]
    detail = lines[-1] if lines else f'код {result.returncode}'
    if result.returncode not in (0, 1):
        raise WikiError(f'{name} завершился с ошибкой: {detail}')
    try:
        report = json.loads(result.stdout)
    except ValueError as error:
        bad = undecodable_markdown(root) if 'UnicodeDecodeError' in result.stderr else None
        if bad:
            where = 'внутри wiki' if in_scope(bad) else 'вне raw/ и knowledge/'
            raise WikiError(f'{name} падает на файле не в UTF-8: {bad} ({where}). Скрипт апстрима читает '
                            'все .md под корнем; перекодируйте файл в UTF-8, переименуйте его '
                            'или перенесите в каталог, имя которого начинается с точки') from error
        raise WikiError(f'{name} не вернул JSON: {detail}') from error
    if not isinstance(report, dict):
        raise WikiError(f'{name} вернул неожиданный ответ')
    return report


def scope_files(root: Path) -> int:
    files = [root / name for name in ('index.md', 'log.md') if (root / name).is_file()]
    for name in ('raw', 'knowledge'):
        files.extend(p for p in (root / name).rglob('*.md') if p.is_file()
                     and not any(part.startswith('.') for part in p.relative_to(root).parts))
    return sum(path.resolve().is_relative_to(root.resolve()) for path in files)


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
        if scan_okf_version(root) is None:
            raise WikiError(MIGRATE_HINT)
        upstream = run_upstream('validate.py', root, ['--now', args.now] if args.now else [])
        findings, filtered = [], 0
        for item in upstream.get('findings', []):
            if not in_scope(item.get('path', '')):
                filtered += 1
                continue
            findings.append({'severity': item['level'], 'code': item['code'], 'path': item['path'],
                             'line': item.get('line'), 'message': item['message']})
        counts = {level: sum(f['severity'] == level for f in findings) for level in LABELS}
        report = {'okf_version': upstream.get('okf_version'), 'findings': findings,
                  'errors': counts['error'], 'warnings': counts['warning'], 'info': counts['info'],
                  'files_checked': scope_files(root), 'filtered': filtered,
                  'limitations': ['Проверены форма frontmatter, зарезервированные файлы и разрешение путей; '
                                  'смысл, достоверность и обоснованность дат не проверены.',
                                  'Сообщения validate.py приведены без перевода.']}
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
        if not in_scope(relative) or relative in ('index.md', 'log.md') or absolute.suffix != '.md':
            raise WikiError(f'Путь вне страниц raw/ и knowledge/: {path}')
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
