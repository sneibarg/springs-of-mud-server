import ast
import json
import random
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support.isolation import Fixture, module_replacements, prepare_fixture, runtime_state
from tests.support.paths import REPO_ROOT


class FixtureIsolationTests(unittest.TestCase):
    def test_character_builder_imports_no_production_packages_and_returns_fresh_data(self):
        code = """
import sys
from tests.support.builders.characters import build_character_data
from tests.support.builders.items import build_item_data
from tests.support.builders.mobiles import mobile_entity
roots = {'api', 'area', 'combat', 'game', 'interp', 'item', 'mobile', 'player', 'server', 'skill', 'util'}
assert not any(name.split('.')[0] in roots for name in sys.modules)
first = build_character_data('first')
first['characterAttributes']['strength'] = 99
first['inventory'].append('item')
second = build_character_data('second')
assert second['id'] == 'second'
assert second['characterAttributes']['strength'] == 13
assert second['inventory'] == []
bag = build_item_data('bag')
bag['contains'].append('gem')
assert build_item_data('other')['contains'] == []
"""
        process = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT,
                                 capture_output=True, text=True, timeout=15)
        self.assertEqual(0, process.returncode, process.stderr)

    def test_support_cannot_import_executable_tests_or_define_test_methods(self):
        for path in (REPO_ROOT / "tests/support").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn(".test_", node.module or "", str(path))
                    self.assertFalse(any(a.name.startswith("test_") for a in node.names), str(path))
                if isinstance(node, ast.Import):
                    self.assertFalse(any(".test_" in a.name for a in node.names), str(path))
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.assertFalse(node.name.startswith("test_"), str(path))
                if isinstance(node, ast.ClassDef):
                    self.assertFalse(any(ast.unparse(base) in {"unittest.TestCase", "unittest.IsolatedAsyncioTestCase"}
                                         for base in node.bases), str(path))

    def test_scoped_imports_restore_transitive_modules_package_bindings_and_path_on_error(self):
        package = types.ModuleType("_fixture_contract")
        package.__path__ = []
        original = types.ModuleType("_fixture_contract.child")
        package.child = original
        with patch.dict(sys.modules, {package.__name__: package, original.__name__: original}):
            original_path = sys.path[:]
            with self.assertRaisesRegex(RuntimeError, "partial load"):
                with module_replacements({original.__name__: types.ModuleType(original.__name__)}):
                    package.child = sys.modules[original.__name__]
                    package.extra = object()
                    sys.modules["_fixture_contract.extra"] = types.ModuleType("_fixture_contract.extra")
                    sys.path.insert(0, "temporary-fixture-path")
                    raise RuntimeError("partial load")
            self.assertIs(original, sys.modules[original.__name__])
            self.assertIs(original, package.child)
            self.assertFalse(hasattr(package, "extra"))
            self.assertNotIn("_fixture_contract.extra", sys.modules)
            self.assertEqual(original_path, sys.path)

    def test_fixture_cleanup_is_registered_before_partial_setup_failure(self):
        events = []

        class PartialFixture(Fixture):
            def setUp(self):
                self.addCleanup(events.append, "released")
                raise RuntimeError("partial setup")

        owner = unittest.TestCase()
        with self.assertRaisesRegex(RuntimeError, "partial setup"):
            prepare_fixture(owner, PartialFixture)
        owner.doCleanups()
        self.assertEqual(["released"], events)

    def test_facade_enums_registry_learning_and_random_state_are_restored(self):
        from api.CharacterApi import CharacterApi
        from api.GameApi import GameApi
        from api.RuntimeDependencies import RuntimeDependencies
        from skill.Ability import Ability

        previous_runtime = CharacterApi._runtime
        previous_learning = Ability._learning
        previous_alias = CharacterApi.GameParameters
        previous_state = random.getstate()
        with runtime_state():
            CharacterApi.configure_runtime(RuntimeDependencies(registry_service=object()))
            CharacterApi.GameParameters = object()
            GameApi._enums["fixture_contract"] = object()
            Ability.configure_learning(object())
            random.seed(123)
        self.assertIs(previous_runtime, CharacterApi._runtime)
        self.assertIs(previous_learning, Ability._learning)
        self.assertIs(previous_alias, CharacterApi.GameParameters)
        self.assertNotIn("fixture_contract", GameApi._enums)
        self.assertEqual(previous_state, random.getstate())


class IsolatedRunnerTests(unittest.TestCase):
    def test_worker_rejects_zero_collected_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "result.json"
            process = subprocess.run(
                [sys.executable, "-m", "tests.support.run_module", "tests.support.builders.characters", str(report)],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=15,
            )
            self.assertNotEqual(0, process.returncode)
            result = json.loads(report.read_text(encoding="utf-8"))
            self.assertFalse(result["passed"])
            self.assertEqual(0, result["tests"])
            self.assertEqual("collection_error", result["reason"])

    def test_runner_requires_explicit_selection(self):
        for arguments in ([], ["tests.missing_test_module"]):
            process = subprocess.run([sys.executable, str(REPO_ROOT / "tools/run_tests.py"), *arguments],
                                     cwd=REPO_ROOT, capture_output=True, text=True, timeout=15)
            self.assertEqual(2, process.returncode)

    def test_modules_with_conflicting_stubs_pass_in_either_order(self):
        modules = ["tests.unit.game.test_random_number_generator", "tests.contracts.bootstrap.test_server_bootstrap"]
        with tempfile.TemporaryDirectory() as directory:
            reports = []
            for order in (modules, list(reversed(modules))):
                destination = Path(directory) / "result.json"
                process = subprocess.run(
                    [sys.executable, str(REPO_ROOT / "tools/run_tests.py"), *order, "--jobs", "1", "--output", str(destination)],
                    cwd=REPO_ROOT, capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(0, process.returncode, process.stdout + process.stderr)
                reports.append({r["module"]: r["tests"] for r in json.loads(destination.read_text(encoding="utf-8"))})
            self.assertEqual(reports[0], reports[1])
