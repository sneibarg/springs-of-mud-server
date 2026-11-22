# Test reorganization and affected-test selection

Date: 2026-11-21  
Scope: test directory migration, collection-tool relocation, fixture extraction and isolated module execution completed. Behavior-level test splitting, affected-test selection and pipeline integration remain planned. Gameplay source and pipeline settings are unchanged.

Revision: reflects the user's deletion of `tests/old-tests/`. The migration baseline is the 138 remaining test modules; the deleted tests are outside this plan.

Tooling ownership: `collection_query.py` and `collection_modify.py` now live in their respective collection skills under `.codex/skills/<skill>/scripts/`. The obsolete `src/devtools` package has been removed.

## Recommendation

Keep `unittest`, separate reusable fixtures from executable tests, organize tests by the behavior they verify, and add a version-controlled dependency manifest plus an affected-test selector. The pipeline should ask the selector for explicit test modules, then execute those modules in isolated processes. Folder names alone cannot safely determine which tests a source change affects.

Default pipeline execution should use **affected mode**. Full-suite execution should require an explicit `full` input or local command. Do not attach full runs to every merge, schedule them nightly, or silently use them as an error fallback. A change whose impact cannot be established should stop selection with an actionable error. A maintainer can correct the mapping or explicitly request a full run.

“Affected” must include transitive consumers, shared runtime behavior, and designer-authored content. It cannot mean only tests that directly import the changed file. Initial selection should be conservative at the module level; finer selection can follow once fixtures and dependencies are reliable. Some shared changes really affect most or all tests, so a tiny selection cannot be guaranteed for every change.

## Findings before the directory migration

The following findings describe the pre-migration baseline. All 138 test modules and 1,795 test definitions were preserved during relocation; cross-test imports now use their new package paths. Definition counts are not a successful test run or timing baseline.

| Observation | Evidence and implication |
| --- | --- |
| 138 top-level `test_*.py` modules, containing 1,795 `test_*` function/method definitions | Most active tests live directly under `tests/`. These definition counts are not collected test counts: inheritance, imported test classes, skips, and loader behavior can change execution totals. |
| `unittest` is the documented runner | [Testing reference](../references/Testing.md) documents focused module commands and `python -m unittest discover tests`. A runner migration is unnecessary for change selection. |
| Fixtures are exported from executable test modules | Normalizing `from tests import test_x` and `from tests.test_x import ...`, `test_movement_rules_parity` has 28 distinct importing active modules, `test_update_handler_active_players` has 20, and `test_review_application_fixes` has 15. These are static direct import counts. |
| 50 active modules reference `sys.modules`; 25 use `spec_from_file_location` | Stub installation, custom loading, and package replacement make import graphs incomplete and can make test order significant. Examples include `test_combat_dynamic_commands.py`, `test_object_get_dynamic_commands.py`, and `test_combat_handler_aggression.py`. Counts describe code references, not proof that every reference leaks state. |
| 54 active modules contain common file-relative root calculations | Examples use `dirname(__file__)` or `Path(__file__).resolve().parents[1]`. Moving such tests deeper can point them at the wrong `src` or `resources` directory. |
| Several modules mix unrelated regressions | `test_fresh_review_fixes.py` combines equipment, combat modifiers, world lookup, nested socials, notes, and retirement. `test_review_application_fixes.py` combines quit/persistence, login denial, freeze handling, group tell, and notes/room data. |
| Some test modules are very large | `test_spell_affect_payload_messages.py` has 3,299 lines; `test_object_get_dynamic_commands.py` has 1,923. Module-level selection will remain broad until these are split by behavior. Size alone is not a reason to split a coherent module. |
| Content participates in executable behavior | [Runtime patterns](../references/RuntimePatterns.md) describe command lambdas, guards, payloads, action plans, spells, and effect messages. `src/interp/CommandExecutor.py` evaluates compiled command code. Python imports cannot identify all these dependencies. |
| No tracked pipeline or dependency manifest was found | There is no checked-in `.github` workflow, GitLab pipeline, Jenkinsfile, or usual Python dependency/runner configuration. [README](../../README.md) confirms manual dependency setup. The current external pipeline, if any, must be integrated separately. |

Important examples of fixture coupling:

- `test_command_executor.py` imports `test_command_authorization` as fixture support.
- `test_movement_rules_parity.py` derives `MovementFixture` from `SharedFixture` in `test_shared_gameplay_parity.py`; that module obtains `RuntimeFixture` from `test_review_application_fixes.py`.
- `test_runtime_factories.py` imports both mobile and item test modules as fixtures.
- `test_update_handler_active_players.py` installs package stubs at module import time before importing gameplay classes; many other modules import its character-data builder.
- `test_server_bootstrap.py` reads actual commands and game-data collections. Bootstrap tests therefore have resource dependencies as well as Python dependencies.

These relationships explain why an immediate directory move followed by path filters would risk missed regressions and tests that pass only after other tests have initialized the process.

## Layout in place

The test packages below are now in place, with `__init__.py` files and updated cross-test imports. `tests/support/paths.py` centralizes repository paths, including the custom movement-fixture load used by spell tests. Package initializers contain no fixture setup. Test bodies and existing fixture relationships were preserved.

```text
tests/
  __init__.py
  README.md                        # focused and full discovery commands
  support/
    paths.py                       # single repository/src/resources root definition
    collections.py                 # selected snapshots for gameplay fixtures
    skill_tools.py                 # stable file-based imports for tooling tests
    builders/                      # pure documents and lazy item/mobile factories
    runtime/                       # 35 shared fixture provider modules
    isolation.py                   # fixture cleanup, scoped imports, runtime state
    run_module.py                  # child-process unittest entry point
  tooling/
    collection_query/
    collection_modify/
  unit/
    api/                           # facade contracts where isolated
    area/
    combat/
    game/
    interp/
    item/
    mobile/
    notes/                         # reserved
    player/
    server/
    skill/                         # reserved
    util/
  behavior/
    combat/
    commands/
      authorization/
      communications/
      information/
      movement/
      objects/
      wizard/
    effects/
    learning/
    notes/
    persistence/
    spells/
    world/
  contracts/
    bootstrap/
    collections/
    runtime_ownership/
  selection/                       # reserved for selector verification tests
.codex/skills/
  collection-query/scripts/collection_query.py
  collection-modify/scripts/collection_modify.py
tools/
  run_tests.py                     # explicit modules or --full, isolated workers
```

All 138 original modules have been moved into these packages. Two additional modules cover skill CLI entry points and snapshot fixtures, and one adds eight fixture/runner isolation contracts. The collection CLI tests live under their tooling packages, and shared setup now lives under support instead of executable tests. The isolated runner is implemented; the impact manifest and affected-test selector remain planned. No separate legacy inventory, audit mode, or restoration work is needed.

A unit test verifies a narrow component with controlled collaborators. A behavior test verifies a gameplay rule or user flow across collaborating components. A contract test verifies wiring, content/service boundaries, or ownership invariants. Classify by actual setup and assertions: a file called “parity” can belong to any of these levels. Preserve ROM24 provenance in docstrings or report links rather than using review dates as the organizing principle.

### Test group guide

The directories are in place. The entries below describe ownership and dependencies to refine during later class/fixture extraction, not dependency rules or a claim that every member is a unit test. Mixed regression modules remain intact in the closest matching behavior or contract package for this mechanical move; they still need the splits described below. [Test layout](../../tests/README.md) documents the current groups and invocations.

| Tests or classes | Group ownership | Important additional dependencies |
| --- | --- | --- |
| `test_collection_query`, `test_collection_modify` | `tooling/collection_query/`, `tooling/collection_modify/` | Skill-owned scripts and their shared helpers; temporary JSON fixtures are distinct from shipped collection snapshots. |
| `test_enum_provider`, `test_game_data`, `test_random_number_generator` | `unit/game/` | Shared normalization; real collection dependencies only where actually loaded. |
| `test_wire_codec`, `test_message_bus`, `test_site_bans` | `unit/server/` or `unit/game/` according to component | Messaging/rendering consumers and `game/SiteBans.py`; do not assume filename equals source package. |
| `test_command_authorization`, `test_command_executor`, `test_interp_util_argument_text` | `unit/interp/` and `behavior/commands/authorization/` | Normal, alias, nested, forced, and social entry paths; split isolated contracts from path-level assertions. |
| `test_movement_dynamic_commands`, `test_movement_rules_parity`, `test_entry_and_following_parity`, `test_wake_furniture_parity` | `behavior/commands/movement/` | Movement API/utilities, room and occupancy logic, followers, command documents, position/flag enums. |
| `test_object_*`, `test_container_inspection_parity`, `test_outfit_value_parity` | `behavior/commands/objects/` | Item API/model, inventory/equipment, shops, spell activation, ownership, persistence, and applicable content. Split mixed classes where needed. |
| `test_item_persistence`, `test_item_ownership`, `test_item_util_normalization` | `unit/item/`, `unit/util/`, or `behavior/persistence/` | Models, factories, serialization, effects and character persistence; ownership is cross-domain. |
| `test_combat_*`, `test_bash_parity`, `test_disarm_parity`, `test_dirt_trip_parity`, `test_kick_rescue_parity`, `test_weapon_hit_effects` | `unit/combat/` and `behavior/combat/` | Fight/character/skill APIs, damage/effect utilities, action plans, skills and spells. |
| `test_acid_exposure`, `test_poison_exposure`, `test_elemental_*`, `test_periodic_damage`, `test_effect_util_*` | `unit/util/`, `behavior/effects/`, or `behavior/combat/` | Effect ownership, item destruction, periodic updates and authored message payloads. |
| `test_spell_*`, `test_cast_learned_contract`, `test_item_activation_followup_parity` | `behavior/spells/` and focused `unit/skill/` | Ability resolution, learned levels, spell contexts, item activation, content payloads. |
| `test_learning_parity`, `test_advancement_parity`, `test_training_stats_carry_parity` | `behavior/learning/` | Player stats, skill ratings, class/race data, derived carry limits. |
| `test_communications_dynamic_commands`, `test_tell_delivery_parity`, `test_local_speech_parity`, `test_speech_text_parity`, `test_social_*` | `behavior/commands/communications/` | Messaging, visibility, sessions, nested interpreter paths, commands/socials content. |
| `test_info_*`, `test_help_topic_lookup`, `test_where_parity`, `test_room_display_consider_parity` | `behavior/commands/information/` and focused unit tests | Lookup, perception, rendering, help documents, room/mobile/player state. |
| `test_wiz_*`, `test_immortal_priority_parity`, `test_rom_immortality_threshold` | `behavior/commands/wizard/` | Authorization, trust/level handling, world lookup, nested execution, cloning and persistence. |
| `test_note_commands` and note cursor regressions | `behavior/notes/` | Notes handlers/service, command data, character serialization. |
| `test_area_*`, `test_exit_door_resets`, `test_world_population_parity`, `test_mobile_special_*`, `test_restored_mobile_specials` | `unit/area/`, `unit/mobile/`, and `behavior/world/` | Resets, prototypes, special binding, occupancy and applicable collections. |
| `test_weather_update`, `test_mobile_pulse`, `test_update_handler_active_players` | `unit/game/` and `behavior/world/` | World/entity ticks and state of affected players, mobiles and items. Extract builders first. |
| `test_input_wait_and_persistence`, `test_reload_and_live_autosave`, `test_connection_reconnect` | `behavior/persistence/` and server behavior tests | Session lifecycle, background snapshots, live world ownership and reloads. |
| `test_server_bootstrap`, `test_collection_api_boundaries`, `test_runtime_loop_ownership`, `test_object_design_contracts` | `contracts/` with behavior-specific splits | Actual DI/lazy loading, content normalization, scheduler/socket-loop boundaries; object-design tests also contain ability and model contracts. |

No `misc` or `review_fixes` bucket was created. Complete a dependency manifest inventory for all 138 active modules before turning selection on. All original test definitions are retained, including those in mixed modules awaiting class-level separation.

### Split the mixed regression modules

Start with modules whose names describe a past review rather than a runtime responsibility:

| Existing module | Concrete split |
| --- | --- |
| `test_fresh_review_fixes.py` | `EquipmentEffectTests` to item/effect persistence; `CombatModifierTests` to effects/combat; `WorldLookupTests` to world lookup; `NestedSocialTests` to nested command behavior; `NoteCursorTests` to notes; `RetirementTests` to runtime ownership and persistence. |
| `test_review_application_fixes.py` | Extract `RuntimeFixture`; move quit tests to persistence, denial tests to admission/reconnect, freeze tests to authorization, group tell to communications. Split `NoteCursorAndRoomTests` between notes and room service contracts. |
| `test_repository_parity_remediation.py` | Divide `PublicInputTests` into speech/input, information rendering, authorization and connection behavior; divide `RuntimeParityTests` into spell speech, mobile attack selection and mobile/world lifecycle. |
| `test_additional_repository_parity_fixes.py` | Separate communications aliases/pose, teleport visibility, combat output, connection playtime and persisted playtime. |
| `test_remaining_gameplay_parity.py` | Separate dispel/defense rules, skill proficiency, world lookup/spells, immortal ticking and mobile specials. |
| `test_runtime_factories.py` | Separate item factory/service tests from mobile factory/service tests; retain explicitly cross-factory contracts where warranted. |
| `test_spell_affect_payload_messages.py` | Split by spell behavior and payload contracts after extracting stubs/builders; retain tests that verify real spell documents. |

Apply the same review to `test_rom24_report_fixes.py`, `test_shared_gameplay_parity.py`, and other broad review files. Move assertions intact first; rewriting behavior and reorganizing tests in one step would obscure lost coverage.

### Collection tooling is now owned by the skills

The collection CLIs now live at `.codex/skills/collection-query/scripts/collection_query.py` and `.codex/skills/collection-modify/scripts/collection_modify.py`. Their automated tests remain in `tests/tooling/` so they can be selected independently from gameplay tests.

The completed move includes:

1. Direct script entry points replace the old module CLI. Query/modify arguments, `--collections-dir`, dry-run defaults, validation and the modify tool's `--write` requirement are preserved.
2. The default collections directory is calculated from the new canonical script location and works independently of the caller's working directory. Explicit overrides still select a different snapshot directory.
3. The modify script loads the sibling query script by path under the stable name `som_collection_query`, registering it before execution so dataclasses and later imports share one identity. Helpers are not duplicated between skills.
4. Twenty gameplay/contract test modules now import selected snapshot reading from `tests/support/collections.py`. This fixture reader preserves arrays and singleton documents without importing CLI code or duplicating query/search/modify behavior. Tooling tests use `tests/support/skill_tools.py` to load the actual scripts.
5. Both skills, `AGENTS.md`, CLI documentation and collection/architecture/testing references now use the new paths. The matching Claude and Grok instructions are synchronized and call the canonical `.codex` scripts; there are no duplicated executable copies.
6. The obsolete `src/devtools` package and dispatch entry point have been removed after migrating all repository callers.

Both skills run their documented commands, and gameplay tests no longer import their implementations. When the selector is implemented, record the modify -> query helper edge and the tooling tests' file-based imports explicitly. Query-helper changes require both tooling groups. Snapshot-reader changes require its gameplay fixture consumers.

## Fixture and isolation work completed

Completed on 2026-11-22:

1. Character documents and small enums now live in `tests/support/builders/characters.py`. Item documents and lazy item/mobile factories are separate builders. Import contracts verify that these builders do not load production packages or install stubs, and that mutable document defaults are independent.
2. `RuntimeFixture`, `SharedFixture`, and `MovementFixture` now live in `support/runtime/runtime.py`, `gameplay.py`, and `movement.py`. Shared setup from 35 provider modules is extracted, including combat, spell, mobile, item and the dynamically loaded movement harness. Support contains no executable test classes, test methods or imports from executable tests.
3. Setup formerly borrowed from `TestCase` instances is now provided by plain fixture objects. `prepare_fixture` registers cleanup before setup, including partial setup failures; 28 existing nested setup sequences use it. Executable test methods remain in their original test modules. Pure builders reduce shared runtime dependencies, including removing the gameplay fixture's dependency on the broad fresh-review test harness.
4. `tools/run_tests.py` sets repository/source import paths for each child and imports canonical `tests.*` modules. Twenty-four redundant top-level Python-path mutations were removed. `tests/support/paths.py` remains the shared source of repository paths; no parallel `src.api.*` facade identity is introduced.
5. Four custom import loaders now use `module_replacements`, which restores the full module cache, parent-package bindings and Python path, including transitive imports and failures. Runtime fixture setup and the runner's per-test cleanup restore facade state, enum aliases, registry/learning bindings and random state. Existing mock/clock cleanup remains scoped to its owning test; async test cases own their loops/tasks, and worker timeouts reject hung processes or lingering non-daemon threads.
6. Every active module is certified in a fresh process. The incomplete character-API dependency stub is repaired. Breath integration fixtures now execute the authored warning/damage pipeline and supply the room's ordered-people interface; a melee fixture supplies its command context. Gameplay assertions and production behavior are preserved. Isolation contracts cover reversed-order execution of conflicting stub/bootstrap modules.

The runner now launches one subprocess per explicitly selected module, with four workers and a 60-second timeout by default; both limits are configurable. Import/collection failures, zero tests, timeouts and test failures fail the run. No arguments is an error, and the complete suite requires `--full`. JSON summaries are optional through `--output`.

Some legacy domain harnesses still install import-time stubs. Their isolation boundary is the child process, not a claim that arbitrary modules can share one interpreter. Un-stubbed bootstrap contracts get independent processes. Broader in-process batching remains deferred until it is justified by further isolation work and measurements.

## Dependency manifest and selection model

### Inputs and ownership

The proposed `test-policy/impact.json` should record a schema version, active test inventory, source dependencies, resource dependencies, support dependencies, dynamic runtime links, and explicit non-runtime exclusions. Use repository-relative paths with forward slashes. Validate all referenced paths and module names.

For each test module, record its runner name, tested production modules, real resources used, support modules, and an isolation requirement. Behavioral ownership is many-to-many: a movement test can also verify combat escape, item ownership or connection behavior. Do not force a single source owner onto every test.

Illustrative entry, to be completed during implementation:

```json
{
  "schema_version": 1,
  "tests": {
    "tests.behavior.commands.movement.test_travel_rules": {
      "source_paths": [
        "src/api/MovementApi.py",
        "src/interp/commands/Movement.py",
        "src/area/Room.py"
      ],
      "resources": [
        "resources/collections/SOMDB.Commands.json",
        "resources/collections/SOMDB.GameData.json"
      ],
      "support": ["tests/support/runtime/movement.py"],
      "isolation": "process"
    }
  }
}
```

This example is not a complete dependency list. Start resource selection at whole-file granularity and narrow it only after document-level mapping is complete.

### Compute the affected set

The selector should operate without importing gameplay or test modules:

1. Resolve the comparison commits explicitly. For a pull request, compare the target/head merge base to the proposed head. For a push, compare the supplied before/after commits. Fetch missing history; do not assume `HEAD~1` describes the whole change.
2. Read a NUL-delimited Git name/status diff, preserving both paths for renames and copies and including deletions. Local mode should also support tracked working-tree changes and untracked test/source files, explicitly distinguishing itself from commit-based CI mode.
3. Parse production, skill-script, and support imports statically, including imports inside functions and package initializers. Normalize the repository's `src` search-path conventions. Resolve relative imports and conservatively retain uncertain edges. Supplement custom file loads, cross-skill dependencies, lazy exports, registry IDs, injection and evaluated content with reviewed manifest edges. Executable files under `.codex/skills/` and any executable mirrors are tooling inputs, not documentation exclusions.
4. Build the reverse dependency closure: changed production module -> importing/dependent production modules -> tests consuming those modules. Follow support dependencies transitively as well. Use the union of base and head graphs so deleted imports/files and renamed paths retain their previous consumers.
5. Add explicitly mapped behavior/contract tests and resource consumers. A test-file change selects that test even when no production file changed. A support-file change selects every dependent test, including indirect users.
6. Deduplicate test module IDs, validate that every selected active module exists, and emit a deterministic plan with the reason for every selection. A deleted test is removed from execution but must be accounted for in the inventory diff; a renamed test runs under its head-side name.
7. Validate mapping completeness before execution. Unknown executable paths, unresolved dynamic dependencies, invalid config, missing history, or missing expected tests are errors. A legitimate docs-only plan can contain zero runtime tests; an unmapped source change cannot silently produce a green zero-test run.

Static imports are evidence, not a complete oracle. A stubbed component should not be claimed as covered merely because its name appears in an import or mock patch. Explicitly identify the real implementations exercised by each test. Initially accept some extra tests to avoid false exclusions, and report why they were selected.

### Resource and dynamic dependency rules

| Changed input | Required selection rule |
| --- | --- |
| `SOMDB.Commands.json` | All shipped-command consumers and command loading/access/execution contracts initially. Later, map changed command IDs/names to command families and include nested/alias/forced/social routes as appropriate. |
| `SOMDB.Skills.json`, `SOMDB.Spells.json` | Consumers of skills/spells and their guards, executors, learning, targeting, effects, periodic messages and item activation. Include loading/resolution contracts. |
| `SOMDB.GameData.json` | All real game-data consumers, enum/flag normalization contracts and explicitly mapped implicit enum consumers. A shared enum change can have extensive impact. |
| `SOMDB.RomClasses.json`, `SOMDB.RomRaces.json` | Class/race deserialization and gameplay consumers: learning, level/rating requirements, stats, defenses and advancement as applicable. |
| Areas, rooms, resets, mobiles, items, shops and specials collections | Mapped world/reset/factory/shop/special consumers plus schema contracts. Do not assume only tests in the matching package use them. |
| Notes, socials, helps and characters collections | Corresponding real-resource consumers, persistence/admission behavior and content contracts. Distinguish synthetic fixtures from actual snapshot readers. |
| `src/server/Bootstrapper.py`, runtime dependency wiring, lazy-load setup | Bootstrap/contract tests plus mapped behaviors affected by changed bindings. A static import closure alone will not model injected runtime relationships. |
| `resources/server.yml`, `src/main.py`, startup/session configuration | Configuration/startup/connection contracts and applicable runtime integration tests. Verify current coverage; report uncovered paths rather than inventing tests that do not exist. |

Document-level JSON selection is a later optimization. Compare normalized base/head documents by stable ID, including additions and deletions, rather than relying on changed line numbers or array positions. A changed lambda can call a shared API indirectly; selectors must include the relevant runtime and cross-command consumers. If IDs cannot be resolved or mappings are incomplete, retain the whole affected collection cohort. Content-only changes must never be treated as documentation-only changes.

Keep generic collection tooling tests separate from shipped-content tests: `tests/tooling/collection_query/test_collection_query.py`, for example, builds temporary synthetic collections. A change to a shipped skill document does not automatically require all generic CLI tests unless their behavior depends on that document or a shared schema rule.

## Pipeline behavior

Introduce the selector before changing the CI provider's job definitions. A provider-neutral contract lets local developers and the pipeline share the same decisions.

| Mode/event | Behavior |
| --- | --- |
| Normal PR/push | Validate policy, compute changed paths and run the explicit affected plan. |
| Documentation/report-only edit | Validate classification and report zero runtime tests. Run dedicated docs checks only if configured. |
| Collection skill script/helper edit | Run its tooling tests and transitive consumers, including modify tests for shared query helpers. Skill instructions that change invocations require CLI smoke checks; do not classify an entire skill directory as docs-only. |
| Test-only edit | Run changed tests and any tests depending on changed support code. |
| Selection policy/selector/runner edit | Run selector/runner contract tests and validate all inventory/rules. Changes that alter test semantics require explicit full validation; never silently apply an invalidated policy. |
| Python version/dependency/environment change | Impact is potentially global. Require explicit full mode unless an independently validated mapping establishes a narrower impact. Add a reproducible dependency manifest as a separate enabling task. |
| Unknown impact, invalid mapping, or missing diff base | Stop with `selection_error`; explain the missing mapping/history. Do not skip tests or substitute an automatic full run. |
| Affected union equals the entire active inventory | Report global impact and require explicit full mode before execution. This preserves the requirement that the entire suite runs only when requested. |
| Explicit `full` input | Run all remaining active tests with the same isolation policy. |

Do not implement only top-level CI path filters: changing `CharacterApi`, `GenericUtil`, a support builder or a command payload can affect tests in many folders. Keep one aggregate required pipeline result that distinguishes `passed`, `no_runtime_changes`, `selection_error` and test failures, so an empty matrix or skipped provider job cannot masquerade as successful testing.

The current runner accepts explicit module names or `--full`:

```powershell
python tools/run_tests.py tests.behavior.combat.test_combat_dynamic_commands
python tools/run_tests.py --full --output test-results.json
```

The following selector/plan interface remains proposed and is not implemented yet:

```powershell
# Preview and execute affected tests; CI supplies the actual commit values.
python tools/select_tests.py --base <base-sha> --head <head-sha> --output test-plan.json
python tools/run_tests.py --plan test-plan.json

# An explicitly requested full active run.
python tools/run_tests.py --full

# A focused module after migration.
python -m unittest tests.tooling.collection_query.test_collection_query
```

The runner must use the current interpreter (`sys.executable`), inherit a deliberate `src` Python path, enforce timeouts, propagate nonzero exits, and report import/collection failures as failures. Verify that each expected module collected tests; a module collecting zero tests needs an explicit exemption or a failure. Keep logs and per-module duration/result artifacts, including skips and the exact plan. Avoid relying on one unrestricted `discover tests` invocation in affected mode.

## Migration sequence and acceptance criteria

### 1. Inventory without changing behavior

- Record every remaining active test module, its current imports, real resource use and test definitions. Establish runtime collection counts separately from AST counts, identifying duplicated imported test classes and inherited tests. Use the post-deletion suite as the baseline so the intentional folder deletion is not mistaken for test loss during reorganization.
- Record current pass/fail/skip and timing baselines when a maintainer explicitly requests a full validation run. Do not infer suite health or speed from this report.
- Identify the actual external pipeline, interpreter and installed dependencies. Put the eventual pipeline's environment under version control.

Acceptance: all 138 remaining active modules have a destination and dependency ownership; baseline gaps are documented. No remaining module is omitted because it lacks a category.

### 2. Test-to-test fixture extraction completed

- Shared setup has been extracted from 35 provider modules, including the high-fanout character, runtime and movement fixtures.
- Standalone execution uses the isolated runner, with scoped import/runtime cleanup and repaired incomplete fixtures.
- All active modules pass independently without gameplay source changes; see the fixture-isolation validation below.
- Collection scripts and gameplay snapshot fixtures have been separated in the completed tooling follow-up described above.

Acceptance achieved: migrated tests run independently, support code has no executable test classes, and its dependency direction is support -> support/production, never support -> tests. Remaining import-time stubs are contained by child processes.

### 3. Directory move completed; split mixed modules next

- The directory move is complete: all 138 modules retain their test definitions and ROM provenance, imports target the relocated packages, and repository paths are independent of directory depth.
- Split mixed classes by behavior, avoiding accidental inherited test duplication.
- Compare old/new unique test identities with a migration map. Explain intentional changes in collected counts rather than accepting unexplained count drops.

Acceptance: every unique assertion-bearing test in the post-deletion baseline has a destination or documented removal reason; no new catch-all folder; focused invocations use stable dotted names.

### 4. Implement and verify selection

- Add the versioned manifest, selector and policy validator, integrating them with the existing isolated module runner.
- Test the selector with synthetic repository graphs/diffs: direct and transitive imports; runtime dynamic edges; skill scripts and cross-skill helpers; changed support fixtures; source/test additions, deletions and renames; package initializer changes; resource-only edits; docs-only edits; missing Git history; unmapped paths; invalid manifest; and the global-impact gate.
- Test runner failures: import errors, zero collection, timeout, nonzero test result and invalid plans. These tests protect the pipeline's correctness rather than mirroring implementation details.
- Ensure newly added production files and executable skill assets require test mappings or explicit reviewed coverage gaps, and newly added tests enter the active inventory automatically or cause validation failure.

Acceptance: no silent empty selections for executable changes; every selected module has an explanation; identical inputs yield the same plan; full execution requires explicit intent.

### 5. Enable affected mode

- Preview selection on representative historical diffs before using it as the required gate.
- On explicitly requested full runs, also compute the affected plan and compare results; investigate any failure outside the selected set. Where useful, collect per-test execution coverage in those runs to audit missing edges. Coverage is supplementary evidence because it misses unexecuted branches and dynamic alternatives.
- Enable affected mode after standalone execution and mapping checks pass. Update [Testing](../references/Testing.md) with the final commands and fixture/dependency rules.

Acceptance: ordinary changes use affected mode; full mode is available on demand; selector errors are actionable failures; the pipeline publishes selected/total modules and test duration. Set performance targets after collecting timings, not from file counts.

## Example decisions to verify before rollout

| Example change | Expected decision |
| --- | --- |
| `.codex/skills/collection-modify/scripts/collection_modify.py` | Run modify tooling tests and any real transitive consumers; query tests only where dependency/contract evidence requires them. Do not select combat solely because it shares the repository. |
| `.codex/skills/collection-query/scripts/collection_query.py` | Run query tooling tests and modify tests that consume its helpers. Gameplay snapshot fixtures are now decoupled, so a CLI-only change need not select gameplay tests. |
| `src/api/MovementApi.py` | Select movement/travel tests plus mapped flee, entry, following, wizard movement or spell relocation consumers, including transitive source consumers. |
| `src/server/BackgroundIO.py` | Select snapshot/persistence, quit, reload/autosave and ownership consumers as mapped; cross package boundaries are expected. |
| `src/api/CharacterApi.py` | Expect a broad gameplay impact set from both source and dynamic mappings. If the union is global, stop for explicit full mode. |
| `resources/collections/SOMDB.Commands.json` | Select all real-command consumers initially, including bootstrap contracts. Later prove safe narrowing by command document ID. |
| A character builder in `tests/support/` | Select all direct/indirect fixture consumers; do not select unrelated tests solely because they are also under `tests/`. |
| New `src/skill/NewResolver.py` with no mapping | Fail policy validation and require coverage ownership or an explicit documented gap. |
| A Markdown report in `docs/reports/` | Zero gameplay tests with an explained docs-only result. |

## Limits of this report

The remaining selection proposal is grounded in repository structure, static Python inspection, representative fixture/source reads, and the repository's testing/runtime documentation. It does not measure representative pipeline durations, verify every individual test's runtime dependencies, or inspect an external pipeline. The eventual manifest must be completed and validated before it can safely exclude tests.

## Directory migration validation

The 2026-11-21 move was checked against snapshots of all original modules before editing:

- All 138 test modules and all 1,795 `test_*` definitions are present under the new packages. No top-level `tests/test_*.py` files remain. Test assertions were preserved; changes cover imports, repository paths and the custom fixture-file path.
- All relocated Python files parse, test-package imports resolve to existing files/packages, and updated documentation links resolve. A linter was not installed in the project environment, so these structural checks used Python's AST parser.
- Each original module and its relocated counterpart were executed in separate clean Python processes with the same environment. All 138 pairs had identical test counts, skip counts and error signatures. There were no skips or assertion failures.
- 114 modules passed, totaling 1,405 successful tests, both before and after relocation. The other 24 modules each failed during import in both versions. The 1,795 static definition count is larger than the executed count because those import failures prevent their tests from being collected.
- The documented tooling discovery command passed all 18 tests. A focused invocation combining the relocated combat-command, enum-provider and random-number modules passed all 22 tests.
- At this stage, standalone import errors concerned missing `game`, `util`, `mobile`, `item`, or `player.CharacterAttributes` modules after fixture/package setup. They were outside the directory move and were subsequently addressed during the fixture-isolation work below. Arbitrary whole-process discovery can still encounter module-cache conflicts; the certified execution mode now uses separate module workers.
- Test execution required running the checks outside the filesystem/network sandbox because the sandbox blocked temporary fixture writes and the local socket pair used when creating an asyncio event loop. Runtime source was not changed to work around those restrictions.

The new paths and focused/full discovery commands are documented in [Testing](../references/Testing.md) and [Test layout](../../tests/README.md). The collection-tool move was completed afterward as described below; implementing the selector remains follow-up work.

## Collection tooling relocation validation

All 22 tooling tests passed, including direct script invocation from outside the repository, repository-relative defaults, explicit snapshot directories, dry runs, explicit writes, failed preconditions and shared module identity. Both new snapshot-reader contract tests passed. The 20 gameplay/contract modules whose imports changed passed independently, totaling 325 tests. In total, 349 affected tests passed; the full suite was not run for this tooling change.

All six collection skill instruction copies passed the skill validator. No active Python imports or current skill/reference commands use the removed package. Repository collection snapshots were not edited: write checks used temporary fixtures.

## Fixture isolation validation — 2026-11-22

Before extraction, the isolated runner with a deliberate source path passed 121 of 140 modules; 19 failed because of incomplete dependency or integration fixtures. After extraction and fixture repairs, all **141 modules and 1,809 tests pass**, with no skips or failures. This includes every one of the 1,801 pre-existing test methods and eight new isolation/runner contracts. Static checks verify that no original test identity disappeared and that support defines no test methods or imports from executable tests.

Eight representative modules covering conflicting random-number stubs, un-stubbed bootstrap, combat, spells, objects, movement, persistence and shared gameplay were also run sequentially in forward and reverse order. Both orders passed all 364 selected tests with identical per-module counts. This verifies the supported child-process isolation boundary, not arbitrary shared-interpreter batching.

The contracts additionally verify side-effect-free builder imports, independent mutable data, cleanup after failed setup/imports, restoration of module/package/path state and facade/learning/random state, explicit runner selection, and rejection of zero collected tests. Existing async, persistence and runtime-loop ownership tests all pass through the isolated runner. Syntax checks use Python's AST parser because no linter is installed in the project environment. No gameplay source, collection snapshots or pipeline settings were changed for this work.

Run focused modules with `python tools/run_tests.py <tests.module>`. Run the complete suite explicitly with `python tools/run_tests.py --full`; use `--output <path>` for JSON results. Automatic affected-test selection and behavior-level splitting of mixed regression modules remain follow-up work.
