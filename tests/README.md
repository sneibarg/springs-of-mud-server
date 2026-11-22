# Test layout

Run tests from the repository root with the project's Python environment:

```powershell
python tools/run_tests.py tests.tooling.collection_query.test_collection_query
python tools/run_tests.py tests.behavior.combat.test_combat_dynamic_commands
python tools/run_tests.py tests.unit.api.test_character_api_immortal tests.unit.combat.test_combat_handler_aggression --jobs 2
```

An explicitly requested full run uses:

```powershell
python tools/run_tests.py --full --output test-results.json
```

The runner uses canonical `tests.*` names, supplies the repository/source import paths, and executes each module in a fresh process. It requires explicit modules or `--full` and defaults to four workers with a 60-second timeout per module. `--jobs`, `--timeout`, and `--output` control execution and reporting. Invalid modules, import errors, zero collection, timeouts and test failures produce a nonzero exit.

| Package | Purpose |
| --- | --- |
| `unit/` | Narrow component tests, grouped by source ownership: API, area, combat, game, interpreter, item, mobile, player, server and utilities. |
| `behavior/combat/` | Damage, defenses, combat rounds, rewards, combat commands and weapon effects. |
| `behavior/commands/` | Authorization, communications, information, movement, object and wizard command behavior. |
| `behavior/effects/` | Exposure, periodic damage and effect-related gameplay. |
| `behavior/learning/` | Learning, advancement and training. |
| `behavior/notes/` | Note commands. |
| `behavior/persistence/` | Input/session persistence, reconnect, reload, autosave and lifecycle regressions. |
| `behavior/spells/` | Casting, spell payloads, targeting, healing and item activation. |
| `behavior/world/` | World updates, resets, mobile specials and existing cross-domain gameplay regression modules. |
| `contracts/` | Bootstrap/factory wiring, collection/API boundaries, runtime ownership and model contracts. |
| `tooling/` | Collection query and modify CLI tests, including direct script invocation. Implementations live with their skills under `.codex/skills/<skill>/scripts/`. |
| `support/paths.py` | Repository, source and collection roots independent of a test's directory depth. |
| `support/collections.py` | Selected snapshot fixtures for gameplay tests, independent of CLI implementations. |
| `support/skill_tools.py` | Stable file-based imports of collection skill scripts for tooling tests. |
| `support/builders/` | Pure character/item documents and lazy item/mobile factories. Importing these modules does not initialize gameplay or install package stubs. |
| `support/runtime/` | Shared runtime, movement, combat, spell, item and mobile fixture providers, without executable test classes or imports from test modules. |
| `support/isolation.py` | Fixture composition with early cleanup, scoped import replacements and mutable runtime-state restoration. |

`unit/notes/`, `unit/skill/` and `selection/` reserve package locations for later work.

The initial move preserved all 138 modules and 1,795 test definitions. The collection tooling tests were renamed from `test_devtools_collection_query.py` and `test_devtools_collection_modify.py` to `test_collection_query.py` and `test_collection_modify.py` under their respective tooling packages. Other test filenames were preserved.

Fixture extraction is complete: shared setup from 35 provider modules now lives in support, and executable tests no longer import other test modules for setup. Some legacy domain harnesses still install import-time stubs; those are contained by the runner's per-module child processes. Arbitrary combined in-process discovery is not the supported execution mode. Un-stubbed bootstrap contracts run independently from those harnesses.

Mixed regression modules still need behavior-level splits, and automatic affected-test selection is not implemented. Follow the [reorganization report](../docs/reports/test-reorganization-and-affected-selection-2026-11-21.md) for the remaining work.
