# Поддержка OKF 0.3 — план реализации

> **Для исполнителя:** навык superpowers:executing-plans или
> superpowers:subagent-driven-development; шаги отмечаются `- [ ]`.

**Цель:** набор llm-wiki 0.3.0 поддерживает корпус в режиме OKF 0.3: проверку
формата, чтение метаданных, полноту профиля, миграцию 0.2.0 → 0.3.0 и новую
wiki сразу в режиме OKF.

**Архитектура:** режим определяется полем `okf_version` во frontmatter
корневого `index.md` корпуса. Команды без PyYAML (`lint`, `affected`,
`find-orphans`, `status`) находят признак и `superseded_by` построчным разбором
frontmatter. Команды OKF (`okf-lint`, `okf-scan`, `meta-lint`, `migrate`)
используют PyYAML. Скрипты апстрима запускаются отдельным процессом без правок,
обёртки фильтруют их находки.

**Стек:** Python 3.9+ stdlib, PyYAML 6.0.3 (необязательная зависимость),
unittest.

**Проект:** [docs/superpowers/specs/2026-11-22-okf-support-design.md](../specs/2026-11-22-okf-support-design.md).
Ссылки «8.7», «§13» ниже ведут в проект; «SPEC §6» — в спецификацию OKF.

## Общие ограничения

- Без `okf_version` все команды и навыки ведут себя как в 0.2.0. Исключения:
  строка о миграции в `status` и предложение миграции в `update` (8.9).
  Ожидания существующих тестов не меняются.
- В корпус пишут только `migrate --write` и `update` после согласия человека
  в терминале. `update --yes`, `update --force` и запуск без терминала миграцию
  не выполняют.
- Код и навыки не заполняют `verified` и `stale_after` без указания человека.
  `migrate` не пишет `generated`, `verified`, `stale_after`.
- `lint`, `affected`, `find-orphans`, `status` работают без PyYAML.
- Коды выхода 0, 1, 2; флаги `--project`, `--json`. При `--json` ошибка запуска
  команд проверки печатается в stdout как `{"error": …}`.
- Файлы апстрима и `utr-source/` не правятся. Апстрим закреплён коммитом
  `527e81aff55992be21507e97004286789126f88c`.
- В defaults не добавляются конфигурационные файлы, PDLC и OpenSpec.
  Навык `llm-wiki-maintainer` не входит в комплект.
- Новые файлы `bin/wiki/` добавляются в `required_resources()` в `_kit.py`.
  Исполняемые обёртки получают права 0755.
- Тест пишется до кода. Перед коммитом: полный прогон
  `python3 -m unittest discover -s tests -t .`, `git diff --check`,
  проверка новых untracked файлов на whitespace, `git diff --cached --check`.

## Что решаю сам и что прошу подтвердить

Пункты А–В закрывают пробелы, которые проект не описывает. Без них шаблон
и миграция не пройдут проверки. Утверждённые решения они не меняют, но
поведение команд меняется, поэтому прошу подтвердить.

- **А. Сноски в `lint`.** Сейчас `lint` читает определение сноски
  `[^s1]: Текст` как reference-определение и выдаёт `E_LINK_MISSING: Текст`.
  Проверено на текущем коде. Проект требует сносок (8.2). Предлагаю: в режиме
  OKF метки, начинающиеся с `^`, не считаются reference-ссылками. Обычные
  ссылки в строке определения сноски проверяются. Без режима поведение
  0.2.0 сохраняется.
- **Б. Ложная `E005` в обёртке не скрывается.** `okf-lint` показывает находки
  `validate.py` без исправлений: корпус должен проходить и чужой валидатор
  (цель 1). Обход дефекта — в `migrate`: пример формата удаляется, а строка
  `## ` внутри блока кода в журнале попадает в план как неисправимое место.
- **В. `migrate --raw` заменяет `source` на `sources`.** `source: X`
  превращается в `sources:` с одним элементом `- resource: X`; добавляется
  `type: Source`, `retrieved` сохраняется. Текст значения переносится без
  повторной сериализации. Многострочное значение `source` попадает в план
  как неисправимое место. Других ключей `--raw` не меняет.

Решения в пределах раздела 11 проекта (сообщаю, подтверждать не обязательно):

- Каталог апстрима — `bin/wiki/okf-source/`. Структура путей апстрима
  сохраняется. `LICENSE.md` хранится как `LICENSE` через `local_paths`, как
  в `utr-source`. Так в `bin/wiki/` не появляется `.md`, который стал бы шумом
  для валидатора. `SPEC.md` используется только для сверки и в комплект
  не входит.
- Сообщения валидатора и сканера не переводятся. Рамка отчёта — русская,
  в формате `lint`.
- Backup миграции — `<корпус>/.wiki-kit-backups/migrate-<UTC-время>-<hex8>/`.
  Внутри `files/<путь>` с исходными файлами и `migration.json` со списками
  `modified` и `created`. Каталог с точкой валидатор не читает, `lint` его
  не сканирует. Восстановление ручное и описано в руководстве; флага
  `--restore` нет, как и у updater.
- `okf-scan` без `okf_version` работает, как `meta-lint`: замечание в stderr,
  `okf_version: null`. Код 2 с указанием на `migrate` — только у `okf-lint`
  (решение 10).
- `raw-lint` принимает форму `sources` только в режиме OKF. Без режима
  поведение 0.2.0 не меняется.
- В журнале название записи переносится строкой `**Название**` под
  заголовком даты. Записи с одной датой не объединяются: валидатор это
  допускает, а изменений меньше. Порядок дат — по убыванию, сортировка
  устойчивая.
- В шаблоне `GLOSSARY.md` получает `type: Glossary`, `SCHEMA.md` —
  `type: Schema`, `raw/README.md` — `type: Page`. Мигратор ставит нейтральный
  `Page` (решение 1).
- `install.py --init-wiki` теперь создаёт и корневой `index.md`. Если в проекте
  уже есть другой `index.md`, установка остановится с конфликтом, как для
  остальных файлов шаблона.
- Updater: строка о миграции печатается до обращения к сети, при `--json` —
  в stderr. Диалог миграции показывается в конце успешного обычного запуска
  в терминале: после обновления комплекта или сообщения «актуальная версия».
  `_migrate` импортируется при старте, чтобы после записи новых файлов
  не смешивать версии кода.

**Прошу утвердить состав руководства (8.11, единственное «Предложено»).**
Беру предложенный состав: кому нужна миграция; что изменится, с примерами
«до/после» для страницы, журнала и единицы raw; подготовка (PyYAML, коммит
или копия); просмотр плана и запись; проверка через `lint`, `okf-lint`,
`meta-lint`; откат из backup; что остаётся агенту и чего нельзя придумывать.

## На что смотреть при ревью

1. **Корпус в корне проекта.** `docs/index.md` с frontmatter (сайты MkDocs и
   Jekyll), `README.md`, `CHANGELOG.md` и `node_modules/**/*.md` не должны
   влиять на итог `okf-lint` и `okf-scan`. Тест в задаче 1.
2. **Не-UTF-8 `.md` под корнем.** `validate.py` и `scan.py` падают с traceback
   на любом таком файле, даже вне `raw/` и `knowledge/`. Ожидается код 2 и
   понятное сообщение без traceback. Тест в задаче 1; дефект уходит
   в апстрим.
3. **Вложения в `raw/` с зарезервированными именами.** Сохранённый чужой
   `log.md` или `index.md` с frontmatter даёт ошибки валидатора. `migrate`
   называет такие места даже без `--raw` и отказывается писать.
   Тест в задаче 3.
4. **CRLF, BOM и права файлов при миграции.** Переводы строк, BOM и права
   сохраняются, повторный запуск ничего не меняет. Тест в задаче 3.
5. **Повреждённый frontmatter корневого `index.md`.** `lint` (без YAML)
   видит строку `okf_version` и включает режим, а `okf-lint` сообщает `E002`.
   Обе команды не падают. Тест в задаче 4.

---

### Задача 1. Общий разбор frontmatter, скрипты апстрима, `okf-lint`, `okf-scan`

**Файлы:**
- Создать: `bin/wiki/_frontmatter.py`, `bin/wiki/_okf.py`,
  `bin/wiki/okf-lint`, `bin/wiki/okf-scan` (0755),
  `bin/wiki/okf-source/{skills/okf-generate/scripts/validate.py,skills/okf-consume/scripts/scan.py,LICENSE,manifest.json}`.
- Изменить: `bin/wiki/_raw.py` (загрузчик из общего модуля),
  `bin/wiki/_kit.py` (`required_resources`), `bin/wiki/requirements.txt`
  (комментарий: PyYAML нужен `raw-lint`, `okf-lint`, `okf-scan`, `meta-lint`,
  `migrate`).
- Тесты: `tests/okf/__init__.py`, `tests/okf/support.py`,
  `tests/okf/test_frontmatter.py`, `tests/okf/test_okf_wrappers.py`.

**Интерфейсы (используют следующие задачи):**
- `_frontmatter.scan_okf_version(root: Path) -> str | None` — только stdlib.
  Берёт первую строку `---` корневого `index.md` (BOM и `\r` отбрасываются),
  блок до следующей строки `---`, верхнеуровневую строку `okf_version: …` без
  отступа. Снимает кавычки и комментарий `#`. Пустое значение, `null` и `~`
  дают `None`.
- `_frontmatter.scan_scalar(text: str, key: str) -> str | None` — тот же
  построчный разбор для произвольного ключа верхнего уровня
  (нужен для `superseded_by`).
- `_frontmatter.Frontmatter` (dataclass): `present: bool`, `data: dict`,
  `start: int`, `end: int` (индексы строк `---`), `body_line: int`
  (номер первой строки тела, с 1), `newline: str`, `bom: bool`.
- `_frontmatter.FrontmatterError(ValueError)`: `line: int | None`,
  `duplicate: bool`.
- `_frontmatter.split_frontmatter(text: str, *, text_timestamps=True, string_keys=False) -> Frontmatter`.
  Правила как у `validate.py`: первая строка ровно `---`, конец — следующая
  `---`. Запрет повторных ключей на всех уровнях. Ошибка разбора, незакрытый
  блок, не-mapping → `FrontmatterError`. PyYAML импортируется внутри функции.
- `_frontmatter.yaml_loader(*, text_timestamps: bool, string_keys: bool)` —
  перенос `UniqueSafeLoader` из `_raw.py`. `raw-lint` вызывает
  `text_timestamps=False, string_keys=True`, и его поведение остаётся
  прежним.
- `_okf.in_scope(relative: str) -> bool`: истина для `.`, `index.md`,
  `log.md` и путей с префиксом `raw/` или `knowledge/`.
- `_okf.run_upstream(name: str, root: Path, args: list[str]) -> dict`.
  Запуск: `[sys.executable, '-B', script, str(root), '--json', *args]`.
  Без `-I`: иначе пропадёт PyYAML, установленный через `pip --user`.
  Код не 0/1 или не-JSON в stdout → `WikiError` с последней строкой stderr.

- [ ] **Шаг 1. Тесты.** `test_frontmatter.py`:
  `test_scan_okf_version_variants` — `"0.3"`, `'0.3'`, `0.3 # c` дают `"0.3"`;
  отступ, пустое значение, `null`, отсутствие файла и незакрытый блок дают
  `None`. `test_split_rejects_duplicate_nested_key` — `FrontmatterError.duplicate`.
  `test_split_keeps_timestamps_as_text` — `{'at': '2026-11-22T09:00:00Z'}`.
  `test_raw_lint_unchanged` — существующие тесты `raw-lint` проходят без правок.
  `test_okf_wrappers.py`:
  `test_upstream_hashes_match_manifest` — SHA-256 файлов совпадает
  с `manifest.json`, `commit == '527e81a…'`.
  `test_okf_lint_requires_okf_version` — без признака код 2, в выводе
  `bin/wiki/migrate`.
  `test_okf_lint_filters_out_of_scope` — корпус в корне проекта с
  `docs/index.md` (frontmatter → E004), `README.md`,
  `node_modules/x/log.md` (E005). Ожидается код 0, все `path` проходят
  `in_scope`, `filtered >= 2`.
  `test_okf_lint_reports_in_scope_error` — `knowledge/log.md` с `## Без даты`
  даёт код 1 и `E005`.
  `test_okf_lint_non_utf8_noise_is_controlled` — `docs/bad.md` с байтом
  `\xff`: код 2, в stderr нет `Traceback`.
  `test_okf_scan_filters_and_selects_paths` — `okf-scan knowledge/a.md`
  возвращает одну страницу; `docs/x.md` с `type` в отчёт не попадает.
  `test_okf_scan_trust_timezones` — `generated.at: 2026-11-22T12:00:00+03:00`
  и `verified.at: 2026-11-22T09:00:00Z` (`human:x`) дают `human-reviewed`.
  `test_okf_scan_stale_and_superseded` — с `--now 2026-12-01T00:00:00Z`
  и `stale_after: 2026-11-30` страница `stale`. Для deprecated-страницы
  `superseded_by: /knowledge/b.md` → `replacement: knowledge/b.md`.
  `test_okf_scan_rewritten_after_review_is_unverified` — `verified` раньше
  `generated` даёт `unverified` и `verified_before_change: true` (§13, пункт
  «Навыки»).
  `test_okf_tools_do_not_modify_files` — снимок `(bytes, mode, mtime_ns)`
  корпуса не меняется после `okf-lint` и `okf-scan`.
  `test_okf_tools_without_yaml_exit_2` — запуск с `sys.modules['yaml'] = None`
  (через `support.run_without_yaml`) даёт код 2.
  Тесты, которым нужен PyYAML, помечены `skipUnless`, как в `test_minimal`.
- [ ] **Шаг 2.** Убедиться, что тесты падают.
- [ ] **Шаг 3.** Положить файлы апстрима побайтно (из коммита апстрима) и
  `manifest.json`: `repository`, `commit`, `files` (путь апстрима → SHA-256),
  `local_paths: {"LICENSE.md": "LICENSE"}`. Реализовать `_frontmatter.py` и
  перевести `_raw.py` на общий загрузчик.
- [ ] **Шаг 4.** Реализовать `_okf.py`.
  `okf-lint [--project] [--now] [--json]`:
  - строки `ОШИБКА|ПРЕДУПРЕЖДЕНИЕ|СВЕДЕНИЕ КОД путь:строка: сообщение`;
  - итог последним: `Итог: N блокирующих ошибок, M предупреждений, K сведений.`;
  - строка об отброшенных находках, если они есть;
  - JSON: `okf_version`, `findings[{severity, code, path, line, message}]`,
    `errors`, `warnings`, `info`, `files_checked` (только файлы в области),
    `filtered`, `limitations`;
  - код 1 только при ошибках.

  `okf-scan [ПУТЬ ...] [--project] [--now] [--json]`:
  - пути отсчитываются от cwd; путь вне области или несуществующий → код 2;
  - строка на страницу: `путь [type] trust, status, свежесть[, заменена путь]`
    и заметки сканера;
  - итог последним, по выбранным страницам;
  - JSON: `okf_version`, `now`, `pages`, `not_concepts`, `summary`,
    `limitations`; в `pages` добавлено поле `replacement` —
    `replacement_id + '.md'`.

  Обёртки сначала импортируют `yaml`; без него — код 2 с указанием на
  `requirements.txt`.
- [ ] **Шаг 5.** Добавить ресурсы в `required_resources()`, выполнить
  проверки, закоммитить:
  `feat(okf): общий разбор frontmatter, скрипты апстрима, okf-lint и okf-scan`.

### Задача 2. `meta-lint`

**Файлы:** создать `bin/wiki/_meta.py`, `bin/wiki/meta-lint` (0755);
изменить `bin/wiki/_core.py` (выделить разбор текста), `_kit.py`;
тест `tests/okf/test_meta_lint.py`.

**Интерфейсы:**
- `_core.link_destinations_in_text(text: str, *, okf: bool = False) -> list[tuple[int, str]]`.
  `iter_link_destinations(path, okf=False)` вызывает её. При `okf=True` метки
  `^…` не регистрируются как определения и не разрешаются (пункт А).
- `_core.resolve_link(root, source, line, destination, *, okf: bool = False) -> LinkReference`.
  При `okf=True` значение с ведущим `/` разрешается от `root`. Windows-пути и
  `file:` остаются `E_LINK_ABSOLUTE`.
- `_meta.KINDS = {'type': 'W_META_TYPE', 'description': 'W_META_DESCRIPTION', 'sources': 'W_META_SOURCES', 'footnote': 'W_META_FOOTNOTE', 'evidence': 'W_META_EVIDENCE'}`,
  `DEFAULT_KINDS = ('type', 'description', 'sources')`.
- `_meta.meta_report(root: Path, paths: list[Path] | None = None, kinds: Iterable[str] | None = None, limit: int | None = None) -> dict`.
  Возвращает `{okf_version, checked, findings, summary{checked, errors, warnings, pages_with_findings, pages_shown, by_code}, limitations}`.
  Не зависит от текущего времени.
- `_meta.raw_unit(root: Path, target: Path) -> str | None`. Путь внутри
  `raw/ДАТА-slug/` даёт `/raw/ДАТА-slug/README.md`; `raw/README.md` и пути
  вне единиц дают `None`.

Правила (8.7): страницы — `knowledge/**/*.md` без `index.md` и `log.md`
на любом уровне, без путей с точкой, в устойчивом порядке. К
`knowledge/GLOSSARY.md` и `knowledge/SCHEMA.md` применяются только `type` и
`description`. Ссылки на raw берутся только из тела: строки frontmatter
заменяются пустыми, номера строк сохраняются.

`sources[].resource` разрешается по SPEC §6 и сравнивается на уровне единицы.
`/raw/x/a.pdf` покрывает единицу `x`. `--kind` повторяется
(`--kind type --kind footnote`) и заменяет набор по умолчанию.
`E_META_FRONTMATTER` выдаётся всегда, прочие находки по этой странице
подавляются.

- [ ] **Шаг 1. Тесты.**
  `test_each_default_check_and_its_absence` — по паре «есть/нет» для
  `W_META_TYPE`, `W_META_DESCRIPTION`, `W_META_SOURCES`.
  `test_sources_candidates_form` — `candidates == ['/raw/2026-11-01-a/README.md']`.
  `test_optional_kinds_only_on_request` — `W_META_FOOTNOTE` и
  `W_META_EVIDENCE` появляются только с `--kind`.
  `test_frontmatter_error_suppresses_others` — повтор ключа даёт ровно одну
  находку, `E_META_FRONTMATTER`, код 1.
  `test_limit_keeps_summary` — `--limit 1` даёт `pages_shown == 1`; `by_code`
  и `pages_with_findings` такие же, как без лимита; в тексте есть строка
  об усечении.
  `test_trust_fields_never_reported` — ни одно сообщение и код не содержат
  `verified`, `stale_after`, `generated`.
  `test_glossary_schema_only_type_description`.
  `test_index_and_log_skipped_at_any_level`.
  `test_raw_path_exit_2_points_to_raw_lint`.
  `test_without_okf_version_warns_on_stderr` — `okf_version is None`,
  в stderr `bin/wiki/migrate`.
  `test_text_output_order` — последняя строка начинается с `Итог:`, перед ней
  напоминание о непроверяемых полях и команда для агента.
  `test_help_starts_with_examples`.
  `test_without_yaml_exit_2`.
  `test_does_not_modify_files`.
- [ ] **Шаг 2.** Убедиться, что тесты падают.
- [ ] **Шаг 3.** Реализовать `_core`-функции с `okf=False` по умолчанию,
  затем `_meta.py` и `meta-lint`. Справка: `RawDescriptionHelpFormatter`,
  в начале `description` — примеры.
- [ ] **Шаг 4.** Полный прогон: существующие тесты `lint` проходят без правок.
- [ ] **Шаг 5.** Коммит: `feat(okf): meta-lint — полнота метаданных страниц`.

### Задача 3. `migrate`

**Файлы:** создать `bin/wiki/_migrate.py`, `bin/wiki/migrate` (0755);
изменить `_kit.py`; тест `tests/okf/test_migrate.py`; фикстура 0.2.0 —
`tests/okf/support.py:legacy_corpus(root)`. Фикстура побайтно повторяет
шаблон 0.2.0: текущие `templates/wiki/` до задачи 6, плюс страница, журнал
с записями и единица raw.

**Интерфейсы:**
- `_migrate.Step` (dataclass): `path: str`, `action: 'create'|'modify'`,
  `changes: list[str]` — человекочитаемые шаги.
- `_migrate.Blocker` (dataclass): `path: str`, `line: int | None`,
  `code: str`, `message: str`. Коды: `M_FRONTMATTER` (разбор, повтор ключа),
  `M_RESERVED_FRONTMATTER` (вложенный `index.md`, любой `log.md`),
  `M_LOG_HEADING` (`## ` без даты, в том числе внутри блока кода —
  пункт Б), `M_RAW_SOURCE` (многострочный `source` при `--raw`).
- `_migrate.Plan` (dataclass): `steps: list[Step]`, `blockers: list[Blocker]`,
  `notes: list[str]`, `contents: dict[str, tuple[bytes, int]]`
  (новое содержимое и права).
- `_migrate.plan_migration(root: Path, *, include_raw: bool = False) -> Plan`.
- `_migrate.apply_migration(root: Path, plan: Plan) -> Path` — возвращает
  каталог backup. При блокерах — `ValueError` до любой записи.
- `_migrate.migration_hint(root: Path) -> str | None` — строка с командой и
  ссылкой на руководство, если есть `knowledge/` и нет `okf_version`
  (stdlib).
- `GUIDE_URL = 'https://github.com/mesilov/llm-wiki-skill/blob/main/docs/migration-0.3.0.md'`.

CLI: `bin/wiki/migrate [--project КОРЕНЬ] [--raw] [--write] [--json]`.
- Без `--write` — только план. Код 0 без блокеров (в том числе
  «изменений нет»), 1 с блокерами, 2 при ошибке запуска или без PyYAML.
- `--write` с блокерами — код 1, ничего не пишется.
- После записи печатаются путь backup, команды проверки и число страниц для
  фазы 2 из `meta_report`.

Фаза 1 (8.8), только текстовые правки без повторной сериализации:
- Корневой `index.md`. Если файла нет, он создаётся с `okf_version: "0.3"` и
  ссылками только на существующие `knowledge/index.md` и `raw/README.md`.
  Если frontmatter нет, блок добавляется в начало. Если frontmatter без ключа,
  строка добавляется перед закрывающей `---`.
- `log.md` на любом уровне. `## ДАТА — название` (разделители ` — `, ` – `,
  ` - `, `: `) превращается в `## ДАТА` и строку `**название**`. Даты
  сортируются по убыванию. Удаляется блок кода с `## ` во вводной части и
  предшествующая строка, оканчивающаяся на `:`. Вводная часть, совпавшая
  с текстом 0.2.0, заменяется текстом шаблона 0.3.0. Иначе в `notes`
  пишется просьба проверить вводный текст.
- Страницы `knowledge/` (кроме `index.md` и `log.md`). Отсутствующие `title`
  (первый ATX H1 вне кода, в кавычках через `json.dumps(ensure_ascii=False)`)
  и `type: Page` дописываются. Без H1 `title` не пишется. Существующий ключ
  с пустым значением не меняется, место попадает в `notes`
  (`meta-lint` → `W_META_TYPE`).
- `--raw`: только `raw/ДАТА-slug/README.md` (пункт В).
- Блокеры собираются по всей области (`raw/`, `knowledge/`, корневые
  `index.md` и `log.md`) независимо от `--raw`. Это ровно ошибки валидатора
  `E002`, `E004`, `E005`, `E006`, `E007`.
- Перевод строк (`\r\n`), BOM и права файла сохраняются. Запись атомарная
  (`_update.atomic_write`). Перед записью снимок сверяется с планом. При сбое
  выполненные шаги откатываются, как в `apply_update`.

- [ ] **Шаг 1. Тесты.**
  `test_plan_without_write_changes_nothing` — снимок с `mtime_ns`.
  `test_write_then_okf_lint_has_no_errors` — `okf-lint`: код 0,
  `errors == 0`.
  `test_second_run_has_no_steps` — `steps == []` и снимок после повторного
  `--write` не меняется.
  `test_backup_restores_original_state` — восстановление по процедуре
  руководства (копия `files/`, удаление `created`) возвращает снимок
  до миграции.
  `test_trust_fields_never_written` — в результате нет строк `generated:`,
  `verified:`, `stale_after:`.
  `test_existing_keys_preserved_text_unchanged` — исходные строки
  frontmatter побайтно на месте.
  `test_blockers_refuse_write` — по одному случаю на каждый код блокера:
  `--write` даёт код 1, снимок не меняется, в плане есть путь и строка.
  `test_raw_attachment_log_is_blocker_without_raw_flag`.
  `test_legacy_template_log_becomes_new_template_log` — журнал шаблона 0.2.0
  после миграции равен `templates/wiki/knowledge/log.md`. Тест включается
  в задаче 6, до неё пропускается с причиной.
  `test_log_titles_moved_and_dates_descending`.
  `test_raw_flag_converts_source` — `sources[0].resource`, `type: Source`,
  `retrieved` на месте, тело единицы побайтно прежнее; `raw-lint` в режиме
  OKF даёт код 0.
  `test_crlf_bom_and_mode_preserved`.
  `test_json_plan_shape` — `steps`, `blockers`, `notes`, `written`, `backup`.
  `test_without_yaml_exit_2`.
- [ ] **Шаг 2.** Убедиться, что тесты падают.
- [ ] **Шаг 3.** Реализовать `_migrate.py`, затем CLI.
- [ ] **Шаг 4.** Полный прогон; коммит:
  `feat(okf): migrate — план и запись фазы 1 с backup`.

### Задача 4. Изменения `lint`, `affected`, `find-orphans`, `raw-lint`, `status`

**Файлы:** изменить `bin/wiki/_core.py`, `bin/wiki/_raw.py`;
тест `tests/okf/test_okf_lint_mode.py`.

**Интерфейсы:**
- `_core.candidate_markdown_files(root, *, okf=False)` — при `okf=True`
  добавляются корневые `index.md` и `log.md`, если они есть.
- `_core.path_field_references(root: Path, files: list[Path]) -> list[LinkReference]`
  — значения `superseded_by` (через `scan_scalar`), разрешённые как ссылки
  в режиме OKF.
- `orphan_pages(root, *, okf=False)`, `affected_documents(root, query, *, okf=False)`,
  `lint_findings(root, *, okf=False)`, `link_findings(root, *, okf=False)`.
  В режиме OKF `superseded_by` — входящая связь. В `affected` такая связь
  получает новый вид `замена`.
- `main()` один раз вычисляет `okf = scan_okf_version(root) is not None`.
- `status`. Без признака добавляется строка
  `okf: выключен; миграция доступна: bin/wiki/migrate (без флагов — только план)`,
  в JSON — `okf_version: null` и `okf_migration: "bin/wiki/migrate"`.
  С признаком — строка `okf_version: 0.3`.
- `raw-lint` в режиме OKF принимает `sources` (непустой список, хотя бы один
  `resource` — непустая строка) вместо `source`. Отсутствие `type` даёт
  `W_RAW_TYPE` (warning). Сообщение `E_RAW_SOURCE` называет обе формы.

- [ ] **Шаг 1. Тесты.**
  `test_absolute_link_resolves_in_okf_mode`.
  `test_absolute_link_still_error_without_mode` — `E_LINK_ABSOLUTE`.
  `test_missing_absolute_target_in_okf_mode` — `E_LINK_MISSING`.
  `test_footnotes_ignored_only_in_okf_mode` — без режима поведение 0.2.0.
  `test_superseded_target_not_orphan` — `find-orphans` и `W_ORPHAN` в `lint`.
  `test_affected_reports_superseded_by` — вид `замена`.
  `test_root_index_links_checked_in_okf_mode`.
  `test_lint_without_yaml_in_okf_mode` — `run_without_yaml`: код 0.
  `test_broken_root_frontmatter_does_not_crash` (ревью, пункт 5).
  `test_status_migration_line` — строка есть без признака и отсутствует
  с ним; JSON-ключи.
  `test_raw_lint_sources_form_and_type_warning` — в режиме OKF; без режима
  форма `sources` даёт `E_RAW_SOURCE`, как в 0.2.0.
  `test_mode_off_matches_base` — корпус фикстуры 0.2.0. JSON `lint`,
  `find-orphans`, `affected`, `raw-lint`, `status` (без новых ключей)
  совпадает с выводом этих команд из базового коммита ветки `784b489`
  (`git show 784b489:bin/wiki/…`, разложенных во временный каталог). Берётся
  база, а не тег 0.2.0: в `dev` после выпуска уже добавлены проверки глоссария.
- [ ] **Шаг 2.** Убедиться, что тесты падают.
- [ ] **Шаг 3.** Реализовать изменения.
- [ ] **Шаг 4.** Полный прогон без правок старых ожиданий; коммит:
  `feat(okf): режим OKF в lint, affected, find-orphans, raw-lint и status`.

### Задача 5. `update`: предложение миграции

**Файлы:** изменить `bin/wiki/_update.py`; тест
`tests/package/test_update_okf.py`. Он использует фикстуру `UpdateTest`
из `test_update.py` через наследование, существующий файл не меняется.

**Интерфейсы:** `_update.main` использует `_migrate.migration_hint`,
`plan_migration`, `apply_migration`. В JSON `--check` добавляется ключ
`okf_migration: {"available": bool, "command": "bin/wiki/migrate", "guide": GUIDE_URL}`.

Поведение (8.9): строка печатается до `remote_revision` при любом режиме,
если есть `knowledge/` и нет признака; при `--json` — в stderr. Диалог: только
обычный запуск в терминале без `--yes`, `--force`, `--check`, в конце
успешного прохода. Без PyYAML — только строка. При блокерах — план без
вопроса. Отказ оставляет wiki без изменений. Код выхода определяет часть
обновления комплекта. Ошибка миграции даёт код 2.

- [ ] **Шаг 1. Тесты.**
  `test_terminal_offer_shows_plan_and_migrates_on_yes` — после ответа `y`
  `scan_okf_version` даёт `"0.3"`, есть backup.
  `test_terminal_offer_declined_keeps_wiki`.
  `test_yes_and_force_do_not_migrate` — строка есть, снимок корпуса прежний.
  `test_non_tty_prints_command_only`.
  `test_offer_without_update_available` — `commit == NEW` установлен.
  `test_offer_printed_before_network_failure` — HTTP бросает `URLError`:
  код 2, строка в stdout.
  `test_silent_without_knowledge`.
  `test_silent_for_okf_wiki`.
  `test_check_exit_code_unchanged_and_json_field`.
  `test_without_yaml_prints_command_without_plan` — `_migrate` с подменой
  импорта `yaml`.
- [ ] **Шаг 2.** Убедиться, что тесты падают.
- [ ] **Шаг 3.** Реализовать изменения.
- [ ] **Шаг 4.** Полный прогон; коммит: `feat(update): предложение миграции wiki на OKF 0.3`.

### Задача 6. Шаблон в режиме OKF и `install.py --init-wiki`

**Файлы:** создать `templates/wiki/index.md`; изменить
`templates/wiki/knowledge/{GLOSSARY,SCHEMA,log}.md`,
`templates/wiki/raw/README.md`, `scripts/install.py` (список `required`);
тест `tests/package/test_install_okf.py`.

Содержимое:
- Корневой `index.md`: `okf_version: "0.3"` и список со ссылками на
  `knowledge/index.md` и `raw/README.md`.
- `GLOSSARY.md`, `SCHEMA.md`, `raw/README.md`: `type`, `title`,
  `description`.
- `SCHEMA.md` упоминает режим OKF и профиль одной фразой со ссылкой
  на правила набора.
- `log.md`: без примера формата. Вводная часть: новые даты сверху, правила
  записи — в правилах набора. Этот текст — константа `NEW_LOG_PREAMBLE`
  в `_migrate.py`.
- `raw/README.md`: форма `type: Source`, `sources[].resource`, `retrieved`.

- [ ] **Шаг 1. Тесты.**
  `test_init_wiki_passes_all_checks` — `lint`, `raw-lint`, `okf-lint`,
  `meta-lint` дают код 0 и ноль ошибок. У `lint`, `okf-lint`, `meta-lint`
  ноль находок.
  `test_init_wiki_is_okf_mode`.
  `test_new_files_installed_maintainer_skill_absent` — `bin/wiki/okf-source/…`,
  `okf-lint`, `okf-scan`, `meta-lint`, `migrate` есть, права совпадают
  с manifest. `.agents/skills/llm-wiki-maintainer` и
  `.claude/skills/llm-wiki-maintainer` отсутствуют.
  Включить `test_legacy_template_log_becomes_new_template_log`.
- [ ] **Шаг 2.** Убедиться, что тесты падают.
- [ ] **Шаг 3.** Изменить шаблон и installer.
- [ ] **Шаг 4.** Полный прогон (`test_installed_cli_works_outside_source`
  проходит без правок); коммит: `feat(template): новая wiki сразу в режиме OKF`.

### Задача 7. Навыки и общий контракт

**Файлы:** изменить `skills/wiki-query/references/{contract,raw,glossary}.md`,
`skills/wiki-{query,ingest,update,lint}/SKILL.md`;
тест `tests/okf/test_skill_rules.py`.

Содержание:
- `contract.md`, раздел «Режим OKF»: признак; профиль 8.2 (таблица полей и
  авторов); `generated` с `by: agent:<навык>` и временем
  `date -u +%Y-%m-%dT%H:%M:%SZ` при содержательной правке, но не при
  форматировании и починке ссылок; `verified` — только по прямому сообщению
  человека: `human:<user.name, пробелы → ->`, при пустом `user.name` спросить.
  `stale_after` — только от человека или по сроку из источника. Сноски
  `[^id]` из `sources`. Пути к raw — `/raw/ДАТА-slug/README.md`. Команды
  после записи: `lint`, `okf-lint`, `meta-lint <страницы>`. `migrate` —
  первая пишущая команда; навыки её не запускают и не предлагают, агент
  запускает только по прямому поручению.
- `raw.md`: форма envelope в режиме OKF; форма 0.2.0 без режима.
- `glossary.md`: журнал в режиме OKF — `## ГГГГ-ММ-ДД`, новые сверху,
  название строкой `**…**`, пример формата здесь, не в `log.md`. Без режима
  правила прежние.
- `wiki-ingest`, `wiki-update`: `generated` при новой странице и
  содержательной правке; страница-переход — `status: deprecated` +
  `superseded_by`.
- `wiki-query`: по 8.10. `okf-scan` для страниц-оснований; deprecated
  с заменой → ответ по замене с её названием; `stale` → пометка о
  перепроверке; уровень доверия называется, когда влияет на вывод;
  отсутствие полей → «не проверена»; сбой `okf-scan` → оговорка.
- `wiki-lint`: `okf-lint` и `meta-lint` в режиме OKF; находки `meta-lint` —
  список работы, а не повод заполнять `verified` и `stale_after`.

- [ ] **Шаг 1. Тесты** (наличие обязательных правил в тексте, по одной
  проверке на правило): `test_contract_forbids_inventing_trust_fields`,
  `test_generated_on_content_edit_only`, `test_verified_actor_rule`,
  `test_skills_never_run_migrate`, `test_query_uses_okf_scan_rules`,
  `test_log_example_lives_in_rules`. Сценарий «человек проверил, агент
  переписал» проверяется командой в задаче 1
  (`test_okf_scan_rewritten_after_review_is_unverified`).
- [ ] **Шаг 2.** Убедиться, что тесты падают.
- [ ] **Шаг 3.** Изменить тексты по правилам письма набора.
- [ ] **Шаг 4.** Проверить навыки `quick_validate.py` из skill-creator, если он
  доступен. Практический сценарий: независимый агент во временном проекте
  выполняет ingest и update в режиме OKF и вопрос query. Проверка:
  `generated` есть, `verified` нет, `okf-lint` без ошибок.
- [ ] **Шаг 5.** Полный прогон; коммит:
  `feat(skills): профиль метаданных OKF в навыках и контракте`.

### Задача 8. Документация

**Файлы:** создать `docs/migration-0.3.0.md`; изменить `README.md`,
`docs/provenance.md`, `docs/validation.md`, `CHANGELOG.md`.

- Руководство по утверждённому составу (см. выше). Процедура отката должна
  совпадать с `test_backup_restores_original_state`.
- `README.md`: новые команды, `migrate` — первая пишущая команда, ссылка на
  руководство.
- `provenance.md`: апстрим OKF, коммит, лицензия; пересмотр решения
  о минимальном envelope (8.3).
- `validation.md`: новый раздел о проверках 0.3.0 с фактическими числами
  прогона.
- `CHANGELOG.md`, `Unreleased`: изменения и действия по обновлению. Строка
  о миграции появится только со следующего запуска `update` после установки
  0.3.0. Миграция необязательна.

- [ ] **Шаг 1.** Тест `tests/okf/test_docs.py::test_local_links_resolve` —
  `lint`-разбор ссылок новых документов; ссылки на `utr-source/` и
  `okf-source/` исключены.
- [ ] **Шаг 2.** Написать документы.
- [ ] **Шаг 3.** Полный прогон; коммит: `docs: руководство по миграции на 0.3.0 и changelog`.

### Итоговая проверка

- [ ] Сквозной сценарий во временном проекте: wiki из шаблона 0.2.0
  (`git show 4d45905:templates/wiki/…`) → установка комплекта из worktree →
  `migrate` (план), `migrate --write` → `okf-lint` без ошибок → `meta-lint`
  перечисляет страницы → повторный `migrate` без шагов → восстановление из
  backup возвращает снимок. Вывод каждой команды — в отчёт.
- [ ] Отчёт: коммиты, состояние §13 по пунктам, дефекты апстрима,
  отступления от проекта.
