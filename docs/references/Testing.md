# Testing

Use `unittest` through the isolated module runner; there is no project packaging file at present. Tests are organized under `tests/unit`, `tests/behavior`, `tests/contracts`, and `tests/tooling`. Shared repository paths live in `tests/support/paths.py`.

Run focused tests for the area you changed:

```powershell
python tools/run_tests.py tests.tooling.collection_query.test_collection_query
python tools/run_tests.py tests.behavior.combat.test_combat_dynamic_commands
python tools/run_tests.py tests.unit.api.test_character_api_immortal tests.unit.combat.test_combat_handler_aggression

# Full suite, when requested.
python tools/run_tests.py --full
```

Run these commands from the repository root. The runner configures `PYTHONPATH` with the repository and `src`, uses one child process per module, defaults to four workers and a 60-second per-module timeout, and fails on import errors, zero collected tests, timeouts or test failures. Use `--jobs`, `--timeout` and `--output results.json` to adjust execution and record results. It requires explicit module names or `--full`; it does not yet select affected tests automatically.

Some domain harnesses intentionally stub modules during import. Their supported isolation boundary is a child process; avoid combining them in one unrestricted `unittest discover` process. For tests known to be compatible in one process, standard `unittest` remains available with `src` configured on `PYTHONPATH`; use `-t .` when discovering so names stay canonical `tests.*`. See [Test layout](../../tests/README.md).

Collection CLI implementations live under `.codex/skills/collection-query/scripts/` and `.codex/skills/collection-modify/scripts/`. Tooling tests load them through `tests/support/skill_tools.py`; gameplay fixtures read selected snapshots through `tests/support/collections.py`. Query-helper changes affect both query and modify tooling tests. Run `tests.contracts.collections.test_collection_snapshots` when changing the snapshot reader.

Reusable setup lives in `tests/support/runtime/`; it must not import executable tests or define `test_*` methods. Pure character/item documents and lazy item/mobile factories live in `tests/support/builders/`. Use `prepare_fixture(owner, fixture_type)` to compose fixtures with cleanup registered before setup, including partial failures. `module_replacements` restores scoped stub imports and package bindings; `runtime_state` restores facade configuration, enum aliases, registry/learning bindings and random state. Async test cases retain their own loop/task cleanup, and worker process timeouts expose leaked threads instead of allowing a green hung run.

When changing dynamic command, skill, spell, or collection behavior, add or update tests that load representative documents from `resources/collections` or construct equivalent minimal fixtures. Prefer narrow regression tests around payloads, guards, registry lookups, and runtime side effects.
