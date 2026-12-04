# AUDIT_CHECKLIST — протокол независимого аудита wf-orc «с нуля»

**Назначение:** самодостаточный чек-лист ВСЕХ проверок проекта wf-orc для запуска периодических независимых аудитов. Файл написан вручную (не генерируется), лежит в tracked-каталоге `docs/reference/`.
**Режим аудита:** diagnostic — только исследование и отчёт, БЕЗ исправлений (см. §6.4).
**Язык отчёта:** русский; технические идентификаторы, пути, флаги и команды — дословно (английский).
**Правило:** числа и имена в этом файле — ориентиры, а не доказательства. Каждый факт аудитор выводит из ТЕКУЩИХ файлов репозитория (§1).

---

## 1. ПРАВИЛО НЕЗАВИСИМОСТИ (обязательно, читать первым)

Каждый аудит запускается **С НУЛЯ**. Прошлые аудиты, отчёты и фиксы не существуют для аудитора как источник истины.

1. **Запрещено читать и использовать как evidence** любые предыдущие отчёты:
   - `.wf-orc/artifacts/*` (diagnostics, reviews, implementation, testing, performance, infrastructure, workflow);
   - `docs/audits/`, `docs/reviews/`, исторические `docs/audit-*.md`, `docs/review-*.md`;
   - любые historical reviews и release-notes как доказательство текущего состояния.
2. **Запрещено предполагать корректность прошлых фиксов.** «Это уже исправляли» — не аргумент. Класс дефекта проверяется заново по текущим файлам, даже если он помечен как закрытый.
3. **`tasks/` и ADR (`docs/architecture/adrs/`) читаются ТОЛЬКО как описание ЗАМЫСЛА** (intended design) — что должно быть, а не доказательство того, что так и есть. Реализация сверяется с замыслом, а не наоборот.
4. **Каждый вывод — из текущих файлов.** Evidence обязательно: `file:line` + дословная цитата/фрагмент. Номера строк смещаются после правок — якоря искать по имени секции, transition ID или цитируемому тексту, а не по запомненному номеру строки.
5. **Каждая находка double-verified:** перед включением в отчёт — второй точечный grep/read/run, подтверждающий именно эту формулировку. Все `file:line` проверены.
6. **Программные проверки предпочтительнее визуальных.** Таблицы истинности, парсинг, diff, сверки — скриптами (во временном каталоге, например `/tmp/wf_audit/`); «на глаз» — только то, что нельзя проверить программно.
7. **Git-состояние — только для ориентации** (HEAD, ветка, чистота дерева, синхронизация с remote). История коммитов не используется как доказательство корректности кода.
8. Единственное исключение: чтение прошлых отчётов разрешено при СОЗДАНИИ/ОБНОВЛЕНИИ самого этого чек-листа (как материала), но не при проведении аудита по нему.

---

## 2. Базовые измерения (1–4)

### 2.1. Измерение 1 — ОШИБКИ (скрипты, тесты, парсеры)

**Полное чтение кода (не grep-выборки):**
- `scripts/generate_all.py`, `scripts/install_claude.sh`, `scripts/uninstall_claude.sh`, `tests/test_smoke.py` — прочитать ЦЕЛИКОМ; понять каждую ветку ошибок.

**Loud-failure пути генератора (проверить чтением + пробами на копиях в /tmp):**
- отсутствующий INCLUDE → маркер `<!-- INCLUDE NOT FOUND -->` → `validate_generated_content` → `ValueError` → exit 1; сырые `{{INCLUDE:...}}`/`{{GENERATED:...}}` в результате тоже ловятся;
- циклические include исчерпывают `max_depth` и оставляют сырую директиву → ошибка;
- отсутствующий шаблон команды / `templates/GEMINI.md.tmpl` — фатально, устаревший output не остаётся;
- `{{args}}` проверяется после генерации каждой команды;
- отсутствующий обязательный манифест / манифест без `version` — ошибка;
- edge-кейсы: абсолютный путь и `..` в `{{INCLUDE:...}}` (path traversal), CRLF-шаблон (frontmatter должен остаться на байте 0), README без GENERATED-маркеров (чистое сообщение, не traceback). Пробы — только на копиях, ожидаемое поведение сверять с текущими guard'ами в коде.

**YAML/JSON/frontmatter-валидность (программно, все live-файлы):**
- `yaml.safe_load`: `workflow.yaml`, `.hermes-plugin/plugin.yaml`;
- `json.loads`: `gemini-extension.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `docs/reference/SKILL_SPLITTING_RESULTS.json`;
- frontmatter всех `agents/*.md`, `skills/*/SKILL.md`, `commands/wf-orc/*.md`: валидный YAML, `name` совпадает с именем файла/каталога, у команд frontmatter на байте 0 и непустой `description`.

**Shell и тесты:**
- `bash -n scripts/install_claude.sh scripts/uninstall_claude.sh`;
- `python3 tests/test_smoke.py` → все проверки PASS, exit 0, git-дерево чистое после;
- `python3 -m pytest tests/test_smoke.py --collect-only -q` → число собранных тестов == числу проверок;
- **дифференциальный тест парсера условий** smoke-теста: сгенерировать случайные выражения (AND/OR/NOT, скобки, сравнения со счётчиками, строковые литералы) и сверить результат парсера с Python `eval` — 0 расхождений; отдельно проверить приоритеты (`NOT a AND b`, `a OR b AND c`, `NOT a == b`, двойное отрицание) и что правый операнд парсится ДО свёртки;
- неизвестные идентификаторы в условиях: проверить, молча ли они дают `False` или падают громко (строгий resolver).

### 2.2. Измерение 2 — ЛОГИЧЕСКАЯ ЦЕЛОСТНОСТЬ (state machine)

Все проверки ниже — программные: распарсить `workflow.yaml` (`transitions`, `iteration_counters`, `states`, `flag_registry` при наличии), построить граф и таблицы истинности.

**Достижимость:**
- обход графа из КАЖДОГО входа: run (от project-manager), full/research (от business-analyst), express-lane, deployment_only, diagnose (командная оркестрация без переходов — сверить с `commands/wf-orc/research-diagnose.md`);
- каждый агент достижим хотя бы из одного входа; недоступность by design (например, BA из run) — подтвердить документированным обоснованием;
- тупиковых агентов без исходящих переходов нет.

**Catch-all / fallback покрытие — для ВСЕХ агентов:**
- для каждого агента проверить документированный выход при контракт-нарушающем результате: flagless-результат, `blocked:true`×2, MAX_TURNS;
- сверить перечисление BLOCKED-RESULT PROTOCOL CATCH-ALL в header `workflow.yaml` с фактическим набором агентов и их fallback-механизмами (derived-флаги, NOT-клаузы, forced-переходы, контекстные fallback);
- ни один агент не остаётся без страховки; claim «workflow never deadlocks» проверить таблицами истинности, а не чтением README.

**Полнота И взаимоисключаемость (таблицы истинности по каждому агенту/контексту):**
- булевы комбинации всех флагов условий × значения счётчиков 0..max: **ноль строк с нулём сработавших переходов** (полнота);
- контракт-конформные результаты → ровно один переход (или документированный parallel-набор);
- множественные срабатывания допустимы ТОЛЬКО при контракт-нарушении и ТОЛЬКО с документированным приоритетом (проверить наличие правила приоритета в header и per-pair заметок у обоих переходов пары);
- контекстный scoping: code-reviewer (application vs infrastructure), аудиторы (Phase 1 vs Phase 2), PM (backlog vs doc-review) — наборы оцениваемых переходов определяются ВХОДЯЩИМ переходом; таблицы строить отдельно на каждый контекст;
- parallel_start-наборы (пара test+performance; запрошенные Phase-1 аудиты) срабатывают ВМЕСТЕ, приоритет не разрывает набор.

**Счётчики и циклы:**
- все счётчики: max, владелец — валидный агент; число счётчиков сверить с claims;
- точка инкремента однозначна: ровно один инкремент за fix-цикл, перечислены конкретные increment-переходы (entry/paired-переходы не инкрементируют); сверить формулировки в `workflow.yaml`, `commands/wf-orc/run.md`, `templates/fragments/initialize_counters.md`;
- reset-правила: строгий порядок evaluate→fire→reset→launch идентичен во всех поверхностях (YAML, фрагмент, run.md, GEMINI.md, orchestrate SKILL.md); `must_not_reset` согласован; reset-триггеры покрывают express-эквиваленты, если они существуют;
- forced-pass достижимость: для КАЖДОГО цикла counter-guard обеспечивает выход при iter>=max;
- инъекция «FINAL ITERATION»: правило в `templates/fragments/forced_progress.md` (и header YAML) покрывает ВСЕХ агентов, у которых есть forced-вариант Result Format (сверить grep'ом по `agents/`), с указанием счётчика-триггера для каждого; ожидания ручных чеклистов (`tests/*.md`) подтверждены спецификацией.

**Phase detection и протоколы:**
- поля `phase` на переходах соответствуют header-протоколам P1/P2/P3 и фрагменту `templates/fragments/phase_detection.md` (детект по входящему переходу);
- P1 (relay `needs_user_input`), P2 (task_type inference), P3 (blocked) — согласованы между `workflow.yaml`, фрагментами (`templates/fragments/user_interaction.md`, `templates/fragments/forced_progress.md`), командами и всеми агентами;
- поле `state` на переходах ≡ секция `states` (incoming_transition/transitions) — программная сверка.

**Специальные маршруты end-to-end:**
- **express lane:** маршрут замкнут (PM→code-implementer→code-reviewer→test-engineer→PM); express-клаузы дизъюнктивны со стандартными по `express_lane`; forced-варианты есть → deadlock нет; утечки express в doc-loop и stale-счётчики проверены (guards/reset-примечания);
- **deployment_only:** цепочка data-agent → агрегация architecture-planner → devops → tech-docs-writer → PM → терминал замкнута; артефакты findings проброшены намеренно (сверить комментарий перехода, список artifacts, Input Data devops-агента и пример в architecture-planner — все четыре поверхности согласованы);
- **research/diagnose:** ранние остановки документированы и не требуют переходов, которых нет.

### 2.3. Измерение 3 — ИДЕМПОТЕНТНОСТЬ

- **Генератор ×2:** `python3 scripts/generate_all.py` дважды → `git status --porcelain` и `git diff` пусты (нулевой дрейф). Smoke check идемпотентности подтверждает независимо.
- **Install/uninstall циклы — ТОЛЬКО в scratch `CLAUDE_HOME`** (например `/tmp/wf_audit/claude_home`); реальные `~/.claude`, `~/.qwen` НЕ трогать:
  - install → exit 0; install→install → exit 0, ноль остатков `.bak.*`/`.staging.*`;
  - uninstall→uninstall → exit 0, «(not installed)», без ошибок; uninstall→install → exit 0;
  - искусственные осиротевшие `.staging.NNN`/`.bak.NNN` → uninstall их удаляет;
  - отказные пути: read-only каталог в источнике → exit 1, предыдущая установка сохранена, staging очищен; финальный `mv` падает → exit 1, rollback, staging очищен trap'ом;
  - uninstall полностью обращает install (ничего вне `PLUGIN_DIR` не теряется).
- **Семантика перезаписи артефактов:** фиксированные детерминированные имена (`.wf-orc/artifacts/implementation/implementation-report*.md`, `.wf-orc/artifacts/reviews/review-<TSK-ID>.md`, `.wf-orc/artifacts/testing/test-report.md`, …) → перезапись при повторном прогоне; append-only поверхности явно помечены конвенцией (`docs/reference/FILE_STRUCTURE.md` rule 7 — benchmarks и optimization-log; рабочий лог `.wf-orc/artifacts/performance/optimization-log.md`); multi-round state-файлы в `.wf-orc/artifacts/context/` (interview-state, doc-review-state — конвенция FILE_STRUCTURE.md) обеспечивают re-entrancy.
- **Task lifecycle re-entrancy (PM):** orphan-check при каждом запуске (git-grep TSK / implementation-report / git status) → перенос в `tasks/done/`; архивация старых задач; «Never delete tasks»; backlog — единый файл с append-правилом; коллизии `tasks/done` при повторном прогоне предотвращаются; нумерация TSK не ломается после архивации.
- **Диагностические отчёты:** `diagnostic-<TSK-ID-or-slug>-<date>.md`; повторный прогон той же задачи в тот же день перезаписывает отчёт by design; разные задачи не коллизируют; формулировка идентична в `agents/code-reviewer.md` и `templates/commands/research-diagnose.md.tmpl`.

### 2.4. Измерение 4 — КОНСИСТЕНТНОСТЬ ПОВЕРХНОСТЕЙ

- **Версии на ВСЕХ live-поверхностях** (программная сверка с текущей версией из `workflow.yaml`): 5 манифестов (`gemini-extension.json`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `.hermes-plugin/plugin.yaml`), заголовки обоих `tests/*-compatibility-test.md`, live-упоминания в README (вне GENERATED-маркеров), установленная копия `~/.qwen/extensions/wf-orc` (read-only: `gemini-extension.json`, `qwen-extension.json`, `workflow.yaml`). Исторические поверхности (RELEASE-*.md, артефакты, tasks/done) — исключены.
- **GEMINI.md ≡ AGENTS.md** побайтово (`cmp GEMINI.md AGENTS.md`).
- **Сгенерированные ≡ шаблоны:** нулевой дрейф генератора (§2.3); карта условий в `commands/wf-orc/run.md` ≡ YAML (посимвольная сверка условий и целей); header Condition Evaluation Map в `workflow.yaml` ≡ YAML (если карта exact-text — сверять текст условий в обе стороны, не только присутствие ID).
- **Кросс-ссылки:** резолвинг всех относительных markdown-ссылок и backtick-путей в README, `docs/reference/`, `skills/`, `agents/`, `commands/` — с ИСКЛЮЧЕНИЕМ fenced code-блоков (пути внутри блоков кода — иллюстрации, не ссылки); 0 битых.
- **README-дерево vs диск:** indentation-aware разбор дерева → каждый путь существует; отсутствие gitignored working-каталогов в дереве — намеренно.
- **Counts claims vs реальность:** число агентов, скиллов, переходов, счётчиков, процессов, фрагментов, команд, states — перечислить программно и сверить со ВСЕМИ claims (README, AGENTS/GEMINI, `docs/architecture/system-architecture.md`, smoke-проверки). Не доверять числам из прошлых отчётов.
- **Skills splitting standard** (`docs/reference/SKILL_SPLITTING_STANDARD.md`): все доменные SKILL.md ≤500 строк (`wc -l`), advanced.md/examples.md присутствуют где требуется; служебные скиллы без сплита — допускаются стандартом.
- **file_conventions (`workflow.yaml`) ≡ `docs/reference/FILE_STRUCTURE.md` ≡ File Naming Notes агентов** — разделение docs/ (final) vs .wf-orc/artifacts/ (working) идентично во всех трёх источниках; пути артефактов в ручных чеклистах совпадают с конвенцией.
- **Манифесты vs платформенные требования:** обязательные поля по `docs/reference/CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md` и `docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md`; пути `skills:` существуют.
- **maxTurns claims** в документах ≡ frontmatter агентов.

---

## 3. Расширенные измерения (5–12)

### 3.1. (5) SEMANTIC FLAG-CONTRACT COVERAGE

- **Прямая проверка:** извлечь ВСЕ идентификаторы из условий всех переходов (токенизатор smoke-теста или собственный парсер); каждый обязан быть (1) именем счётчика из `iteration_counters`, (2) присутствовать ТОЧНО в контракте агента-источника (`agents/<from>.md`: ключи fenced ```json-блоков + backtick-идентификаторы), либо (3) быть в реестре derived/workflow_state (`flag_registry` в YAML / `templates/fragments/derived_conditions.md`). Всё остальное — находка (опечатка/фантомный флаг).
- **Обратная проверка:** каждый эмитируемый routing-флаг агента (ключи JSON-блоков минус универсальный конверт `{status, artifacts, content, needs_user_input, questions, interview_round}` и документированные payload-поля агентов — PM: `tasks`/`task_ids`/`tasks_closed`; BA: `paths`/`partial_artifacts`; CR diagnose: `root_cause`/`recommendations`; актуальный набор — `PAYLOAD_FIELDS` в `tests/test_smoke.py`) обязан потребляться ≥1 условием ИЛИ быть явно помеченным informational (INFORMATIONAL FLAGS / `flag_registry.informational`). Orphan-флаги — находка.
- **State-флаги:** флаги workflow-state (например `express_lane`), используемые в условиях переходов от агентов, которые их не эмитят, — проверить, что механизм слияния state в evaluation явно документирован (header rules + derived_conditions + реестр).
- **Derived-флаги** (`no_fix_flags_present`, `all_audits_complete` и др.): правило вычисления документировано и совпадает между YAML и фрагментом.
- **Glossary и примеры:** каждый флаг в примерах (`templates/fragments/glossary.md`, документация) существует под ТОЧНЫМ именем в каком-либо контракте.

### 3.2. (6) ARCHITECTURE CONVENTION COMPLIANCE

- **Действующая конвенция:** orchestrator (main session) владеет ВСЕЙ transition-логикой; агенты никогда не запускают других агентов и не маршрутизируют. Источник замысла — `docs/architecture/system-architecture.md` + секция Execution Model каждого агента + ORCHESTRATOR INSTRUCTIONS в header `workflow.yaml` (читать как intended design, §1).
- Grep всех агентов по паттернам transition-ID: упоминания допустимы ТОЛЬКО описательные (объясняют поведение оркестратора); инструкций агенту самостоятельно оценивать переходы/выбирать маршрут быть не должно.
- `disallowedTools` содержит блокировку agent-launch инструментов у всех агентов (программно по frontmatter).
- **Counter-протокол:** агенты не наблюдают счётчики; упоминания — только в контексте инъекции оркестратора; инструкций самостоятельно инкрементировать/сбрасывать счётчики нет.
- **Псевдокод evaluation** (`templates/fragments/orchestrator_verification_protocol.md` и его копии в командах): семантика collect-all (собрать ВСЕ matching → контекстный scoping → приоритеты → запустить полный parallel-набор); first-match + `break` противоречит parallel_start/приоритетам — находка, если встречается.
- Секции Output Data / Transition Mapping агентов согласованы с фактическими условиями YAML (агент описывает свои флаги, оркестратор — маршруты).

### 3.3. (7) SECURITY

- **Секреты:** `git grep` по HEAD (маркеры AKIA…, sk-…, ghp_…, github_pat_, xoxb-/xoxp-, BEGIN … PRIVATE KEY, password=/api_key= с литералами) + `git log --all -S` по ТОЧНЫМ маркерам. Широкие подстрочные probe (например `-S 'sk-'`) дают ложные срабатывания («task-») — каждое срабатывание перепроверять точечно. Имена переменных окружения (например `UI_PM_API_KEY`) без литеральных значений — не находка.
- **Shell-инъекции:** install/uninstall и скилл-скрипты — все раскрытия переменных в кавычках; `set -euo pipefail`; нет `eval`, нет `curl|bash`; sed-замены безопасны (`$` в replacement литерален); heredoc для тел запросов.
- **rm -rf guards:** только фиксированные конкретные пути (`PLUGIN_DIR`, `.bak.$$`, `STAGING_DIR`, stale-glob с проверкой существования), не пользовательский ввод.
- **Python:** `yaml.safe_load` (не `load`/`full_load`); `eval`/`exec` отсутствуют в `scripts/`, `tests/` (grep; комментарии-упоминания не в счёт).
- **INCLUDE traversal:** резолвинг fragment-путей в генераторе запрещает абсолютные пути и `..` (или resolve + проверка принадлежности templates-каталогу); отказ — чистый loud `ValueError`.
- **.gitignore:** покрытие working-поверхностей (`.env`, `.wf-orc/artifacts/`, `tasks/`, `docs/*` кроме tracked-исключений, `.claude/`, `.qwen/`, `__pycache__/`); tracked-файлов под ignore-паттернами — 0 (программно `git ls-files` × `git check-ignore`); новые reference-файлы не попадают под ignore случайно.
- **Supply chain:** `requirements.txt` — нижняя граница зависимости закреплена (pin convention), известные CVE устаревших версий не допускаются диапазоном.
- **API-ключи в скиллах** (pm-task-tracker): ключ в заголовке, не в URL; предупреждения о `set -x`/`/proc/*/cmdline` присутствуют; экранирование пользовательских строк в шаблонах запросов.

### 3.4. (8) CROSS-PLATFORM PARITY

- **5 манифестов vs official-requirements:** обязательные поля по `docs/reference/CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md` и `docs/reference/QWEN-CODE-OFFICIAL-REQUIREMENTS.md`; для Codex/Cursor/Hermes (отдельных requirements-доков нет) — сверка с README-таблицей «Platform-Specific Manifest Fields» и уровнями поддержки (skills-only заявлен честно).
- **Claude install-flattening (исполнением в scratch):** `commands/wf-orc/*.md` → `commands/*.md`; `{{args}}` → `$ARGUMENTS` (0 остаточных `{{args}}`); frontmatter на байте 0; GEMINI.md/CLAUDE.md не копируются (соответствует замыслу скрипта); манифест скопирован. Регистрация имени: `commands/<name>.md` → `/plugin-name:command-name` (см. §4).
- **Uninstall reversibility:** полностью обращает install, включая очистку stale-остатков (§2.3).
- **Qwen:** `contextFileName` в `gemini-extension.json`; `qwen-extension.json` автогенерируется при установке и присутствует в установленной копии с той же версией; frontmatter агентов (`model`, `maxTurns`, `disallowedTools`, background default) соответствует QWEN-docs.
- **Параллельность на обеих платформах:** инструкции идентичны (`commands/wf-orc/run.md` + фрагмент `templates/fragments/parallel_execution.md`, `GEMINI.md`, `skills/orchestrate/SKILL.md`, `commands/wf-orc/full.md`): background-запуск, join только после ОБЕИХ результатов; платформенные механизмы ожидания (Qwen — инструменты статуса, Claude — completion notifications) описаны реально существующими механизмами, без выдуманных инструментов.

### 3.5. (9) TEST QUALITY & BLIND SPOTS

- **Smoke-тест:** каждая проверка действительно тестирует то, что заявляет (читать код проверок, не только заголовки); утверждения динамические (вычисляются из файлов), не захардкоженные.
- **Мутационные пробы (scratch-копия через `--root` или копия в /tmp, обязательно revert):**
  - ослабление условия любого перехода (не только PM) → smoke FAIL;
  - опечатка флага в условии (например `tests_pass`→`tests_passed`) → FAIL;
  - дрейф текста условия в YAML без обновления header-карты → FAIL;
  - снятие guard'а / инверсия полярности → FAIL;
  - неизвестный флаг в условии → loud FAIL (не молчаливый False).
  Пробы, которые НЕ ловятся, — находки покрытия (blind spots), документировать явно.
- **Известные зоны, требующие проверки покрытия:** truth tables вне PM; flag-contract линтер; frontmatter агентов/скиллов; install/uninstall автоматизация; структура манифестов (не только version); кросс-сверка путей артефактов; express/deployment_only end-to-end симуляции. Для каждой — есть ли автоматическая проверка сейчас.
- **pytest-коллекция:** `--collect-only -q` собирает все проверки; запуск через pytest эквивалентен прямому.
- **Ручные чеклисты** (`tests/qwen-compatibility-test.md`, `tests/claude-compatibility-test.md`): шаги исполнимы и соответствуют ТЕКУЩЕЙ реальности — пути артефактов, имена команд (дефисная форма!), версии, ожидания forced-результатов подтверждены спецификацией инъекции.

### 3.6. (10) DOCUMENTATION ACCURACY & TOKEN ECONOMY

- **Битые ссылки:** 0 (code-block-aware резолвинг, §2.4).
- **README-дерево vs диск:** полное соответствие (§2.4).
- **Актуальность утверждений о состоянии:** release-notes и README не противоречат фактам (deployment выполнен/отложен, синхронизация с remote, версия установленной копии); списки команд в контекст-файлах и скиллах полны (все зарегистрированные команды, включая diagnose).
- **Размеры контекстов:** GEMINI.md/AGENTS.md — компактные (предпочтение пользователя ~150–175 строк); измерить байты/строки всех команд и `workflow.yaml`; рост >10% без обоснования — находка token economy.
- **Дублирование протоколов** (verification-protocol в run/research/full + адаптированная копия в diagnose; P1/blocked/reset в GEMINI/SKILL/YAML): осознанный tradeoff self-contained команд (Claude не грузит контекст из корня плагина) — проверять, что дублирующие копии СЕМАНТИЧЕСКИ идентичны, а не просто присутствуют.
- **maxTurns vs размеры задач:** значения обоснованы документированными стратегиями (per-task launches, scope boundaries).

### 3.7. (11) GIT/RELEASE HYGIENE

- Локальный main vs remote (`git log`, `git status`): синхронизация или задокументированный ahead-статус; рабочее дерево чистое, в том числе ПОСЛЕ прогонов генератора/smoke.
- Tracked-файлов под ignore-паттернами — 0; больших бинарников нет (du по tracked); LICENSE присутствует и соответствует заявленному.
- **Version-bump конвенция (README Step 6):** список поверхностей полный (workflow.yaml + 5 манифестов + 2 test-чеклиста + live-упоминания README); smoke enforce'ит версии; исторические поверхности исключены из bump.
- Tracked-исключения `docs/` соответствуют заявленной конвенции долговечности знаний (архитектурные доки/ADR доступны в свежем клоне, если так решено проектом; сверить `.gitignore` × `git ls-files`).

### 3.8. (12) CONCURRENCY/OPERATIONAL SEMANTICS

- **Parallel join:** devops стартует только после результатов И test-engineer, И performance-analyst; инструкции идентичны во всех поверхностях и на обеих платформах (§3.4).
- **Forced progress:** «ALL agents return pass» — ни один агент не инструктирует `status:"fail"` (grep по `agents/`; описательные метки маршрутов «On FAIL» — не статусы); forced-варианты Result Format достижимы через документированную инъекцию (§2.2).
- **Retry vs blocked-retry разделены:** launch-failure retry (ограниченное число попыток, backoff) ≠ blocked-retry (один повтор с error-контекстом, БЕЗ инкремента счётчиков); blocked×2 → force forward, не бесконечный цикл.
- **Backoff:** код задержки соответствует тексту («exponential» → экспоненциальная формула, не линейная); guidance согласован между фрагментом и командами.
- **needs_user_input relay:** суб-агенты не спрашивают пользователя напрямую; протокол relay идентичен в YAML, фрагменте, командах и агентах; вопросы с вариантами возвращаются оркестратору.

---

## 4. LIVE-PLATFORM ПРОВЕРКИ (класс, не ловимый файловыми проверками)

Выполняются в живой сессии платформы; read-only для проекта. Обязательны после установки/обновления расширения и при каждом полном аудите, если платформа доступна.

1. **Фактическая регистрация имён vs документация:**
   - перечислить ФАКТИЧЕСКИ зарегистрированные команды/скиллы расширения в живой сессии (available-skills/slash-registry Qwen; `claude plugin list` / установленный layout для Claude);
   - каноническое имя diagnose-команды — **`/wf-orc:research-diagnose` (ДЕФИС)**. Форма с двоеточием между `research` и `diagnose` — дефект (класс H1): она не совпадает с регистрацией на обеих платформах (`commands/<name>.md` → `/plugin-name:command-name`, install уплощает в `commands/research-diagnose.md`);
   - grep по live-поверхностям (README, AGENTS/GEMINI, templates, commands, skills/orchestrate, agents, scripts/install_claude.sh, tests/*.md, docs/reference/*.md): колон-форма diagnose отсутствует; smoke-тест не закрепляет неверную форму;
   - исторические поверхности (артефакты, tasks, docs/audits) — исключены из grep (immutable evidence).
2. **Видимость скилла orchestrate в ЦЕЛЕВОМ проекте (класс H2):**
   - открыть сессию в целевом проекте (НЕ в репозитории расширения), НЕ касаясь никаких файлов;
   - `wf-orc:orchestrate` должен присутствовать в available-skills сразу (auto-activation по description);
   - если видимость gated `paths:` — проверить, что glob'ы реально встречаются в целевых проектах; паттерны, существующие только в репозитории расширения (`commands/wf-orc/*.md`), никогда не открывают гейт → AUTO-ACTIVATION из GEMINI.md неисполнима;
   - доменные скиллы и pm-task-tracker: гейты на `**/*.py`/`tasks/**` корректны by design — не трогать.
3. **Extension update flow (Qwen):**
   - `printf 'y\n' | qwen extensions update wf-orc` — поток подтверждает промпт `[Y/n]` (без stdin обновление зависает в ожидании);
   - после обновления: установленная копия ≡ репозиторий (`diff -rq` по agents/, skills/, docs/reference/, commands/, workflow.yaml, GEMINI/AGENTS/README); версии совпадают; `cmp` установленных GEMINI.md/AGENTS.md; этот файл (`AUDIT_CHECKLIST.md`) присутствует в установленной копии.
   - gitCommit-метаданные (`.qwen-extension-install.json`) = коммит НА МОМЕНТ `qwen extensions update`, а не текущий HEAD; docs-only коммиты после update НЕ требуют re-update. Проверка: `git merge-base --is-ancestor <gitCommit> HEAD` → true и `git diff --stat <gitCommit>..HEAD` затрагивает только docs/исторические поверхности (live-поверхности идентичны — `diff -rq` выше). Расхождение метаданных с более поздним HEAD при docs-only delta — ожидаемое состояние, не дефект.
4. **Живой прогон команд (по возможности):** каждая из 4 команд вызывает оркестрацию без «command not found»; fallback «read its file if invocation is unavailable» работает.

Если платформа недоступна в сессии аудита — зафиксировать это в отчёте как ограничение покрытия, файловые проверки (§2–3) выполнить полностью.

---

## 5. ИДЕИ БУДУЩЕЙ АВТОМАТИЗАЦИИ (backlog проверок)

Не обязательны для текущего аудита; внедрять как регрессионную защиту самых дорогих классов дефектов. При аудите проверять, что уже внедрено, и оценивать остаточные пробелы.

1. **End-to-end dry-run симулятор оркестратора:** прогон полных маршрутов (run / full / express / deployment_only / diagnose / research) с mock-результатами агентов, включая контракт-нарушения (flagless, оба флага, blocked×2, needs_user_input); утверждения: ровно-один-переход (или документированный parallel/priority-набор), бюджеты счётчиков, терминальность, reset-порядок (evaluate→fire→reset→launch). Ловит классы dead-end/незаданных приоритетов/утечек state автоматически.
2. **Flag-contract линтер в smoke:** прямая + обратная проверка (§3.1) со строгим resolver'ом (неизвестный идентификатор → loud FAIL); реестр derived/state/informational флагов — единый машинно-читаемый список в `workflow.yaml`.
3. **Artifact-path contract test:** парсить File Naming Notes агентов, file_conventions, FILE_STRUCTURE.md и ручные чеклисты; сверять конкретные пути между всеми поверхностями при каждом изменении конвенции.
4. **Property/fuzz-тест инсталлятора + shellcheck в CI:** случайные состояния scratch CLAUDE_HOME (существующие файлы/симлинки/права, осиротевшие .staging/.bak, прерванные установки) × последовательности install/uninstall; инварианты: ничего вне PLUGIN_DIR не теряется, полная обратимость, ноль остатков. Минимальный CI-gate: smoke + `bash -n` + shellcheck на push/PR.
5. **Live-тест регистрации платформ** (§4) как автоматизируемый пост-install шаг: дифф фактического registry против документированных имён + ожидание «orchestrate виден без касания файлов».
6. **Token-budget регресс-тест:** фиксировать байты контекст-файлов/команд и duplication factor протоколов; алерт при росте >10% без обоснования (защита компактности GEMINI/AGENTS ~150–175 строк).

---

## 6. КОНВЕНЦИИ

### 6.1. Severity находок

| Severity | Определение |
|---|---|
| **CRITICAL** | Ломает основной сценарий использования или теряет данные/безопасность: deadlock маршрутизации на конформных результатах, неработающая установка, секреты в репозитории, генератор портит файлы. |
| **HIGH** | Ломает заявленную функциональность на значимом пути: неверное имя команды (пользователь вызывает несуществующую), невидимый скилл auto-activation, dead-end только на контракт-нарушающих путях, тест закрепляет дефект. |
| **MEDIUM** | Системный пробел без немедленного отказа: незаданные приоритеты, неполный catch-all, самопротиворечие документа и DSL, недостижимые forced-варианты, устаревшие пути в чеклистах. |
| **LOW** | Косметика/гигиена/мина на будущее: неоднозначные формулировки, orphan-флаги, unpinned зависимости, edge-кейсы на доверенной поверхности, документационный дрейф. |

Каждая находка: ID (H#/M#/L# или CRITICAL#), заголовок, **Evidence (file:line + цитата)**, влияние, рекомендация. Без evidence находка в отчёт не включается (§1).

### 6.2. Отчёт

- **Путь:** `.wf-orc/artifacts/diagnostics/diagnostic-<slug>-<date>.md` (slug — тема аудита или TSK-ID; date — YYYY-MM-DD).
- **Язык:** русский; идентификаторы/пути/флаги/команды — дословно.
- **Evidence обязательно** для каждой находки и для каждой «чистой» проверки (таблица «что проверено и чисто» с командой/методом и результатом).
- Повторный прогон той же задачи в тот же день **перезаписывает** отчёт by design (идемпотентно); разные задачи/даты не коллизируют.
- Структура: контекст и методика независимости → базовые измерения → расширенные → live-platform → находки по severity → чистые проверки → идеи → оценка → рекомендации.
- Отчёт — единственная запись в проект при диагностическом аудите.

### 6.3. Оценка проекта (rating rubric)

4 оси, каждая /100, среднее арифметическое → буква:

| Ось | Что оценивает |
|---|---|
| Логическая целостность (state machine) | достижимость, полнота/исключаемость, catch-all, приоритеты, счётчики/reset, express/deployment_only |
| Ошибки / идемпотентность / надёжность | скрипты, loud-failure, генератор ×2, install lifecycle, парсеры, smoke |
| Консистентность поверхностей | версии, байт-идентичность, installed copy, карты, ссылки, дерево, имена команд, актуальность доков |
| Безопасность / инженерное качество | секреты, injection/guards, safe_load, .gitignore, pinning, LICENSE, тестовое покрытие |

**Шкала:** A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 60, F < 60. Обоснование балла каждой оси — со ссылками на находки/чистые проверки.

### 6.4. Запуск аудита

Каноническая команда (дефисная форма — фактическая регистрация на обеих платформах):

```
/wf-orc:research-diagnose Проведи независимый аудит wf-orc с нуля по docs/reference/AUDIT_CHECKLIST.md
```

- Команда запускает diagnostic workflow (code-reviewer в диагностическом режиме): только исследование, БЕЗ исправлений; оркестратор маршрутизацию не меняет.
- Если вызов команды недоступен — прочитать `commands/wf-orc/research-diagnose.md` и следовать ему (документированный fallback).
- **Ограничения прогона аудита:** скрипты проверок — во временном каталоге (`/tmp/wf_audit/` или аналог); проект не модифицируется, кроме отчёта; генератор/smoke запускаются только как проверка идемпотентности (ожидается нулевой дрейф); install-симуляции — исключительно в scratch `CLAUDE_HOME`; реальные `~/.claude`, `~/.qwen/extensions`, `.env` не изменяются; push не выполняется; файлы не удаляются.
- Этот чек-лист — протокол, а не evidence: соответствие проекта пунктам проверяется по текущим файлам (§1), включая сами утверждения этого файла.

---

*Связанные reference-доки: [FILE_STRUCTURE.md](FILE_STRUCTURE.md), [SKILL_SPLITTING_STANDARD.md](SKILL_SPLITTING_STANDARD.md), [CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md](CLAUDE-CODE-OFFICIAL-REQUIREMENTS.md), [QWEN-CODE-OFFICIAL-REQUIREMENTS.md](QWEN-CODE-OFFICIAL-REQUIREMENTS.md).*
