"""Composable fixture cleanup and scoped imports for test harnesses."""

import random
import sys
import unittest
from contextlib import contextmanager
from unittest.mock import patch


class Fixture:
    """A standalone setup helper; never a discoverable unittest TestCase."""

    @classmethod
    def setUpClass(cls):
        pass

    @classmethod
    def tearDownClass(cls):
        pass

    def setUp(self):
        pass

    def tearDown(self):
        pass

    def __getattr__(self, name):
        # Existing harness helpers use unittest cleanup/assertion conveniences.
        # Real TestCase subclasses resolve those methods through their own MRO.
        if name.startswith("assert") or name in {"addCleanup", "doCleanups", "enterContext", "subTest"}:
            owner = self.__dict__.get("_cleanup_owner")
            if owner is None:
                owner = self.__dict__["_cleanup_owner"] = unittest.TestCase()
            return getattr(owner, name)
        raise AttributeError(name)


@contextmanager
def module_replacements(replacements):
    """Restore the complete module cache, including transitive stub imports."""
    packages = {module: vars(module).copy() for module in tuple(sys.modules.values())
                if module is not None and hasattr(module, "__path__")}
    original_path = sys.path[:]
    try:
        with patch.dict(sys.modules, replacements):
            yield
    finally:
        sys.path[:] = original_path
        for module, attributes in packages.items():
            for name in set(vars(module)) - attributes.keys():
                delattr(module, name)
            vars(module).update(attributes)


def prepare_fixture(owner, fixture_type):
    """Register cleanup before setup, including setup that raises partway through."""
    fixture = fixture_type()
    owner.addCleanup(fixture.doCleanups)
    fixture.setUp()
    return fixture


@contextmanager
def runtime_state():
    """Restore configured facade state, learning bindings and random state."""
    module = sys.modules.get("api.GameApi")
    game_api = getattr(module, "GameApi", None)
    classes = []
    if isinstance(game_api, type):
        pending = [game_api]
        while pending:
            cls = pending.pop()
            if cls not in classes:
                classes.append(cls)
                pending.extend(cls.__subclasses__())
    ability = getattr(sys.modules.get("skill.Ability"), "Ability", None)
    if isinstance(ability, type):
        classes.append(ability)
    snapshots = {}
    for cls in classes:
        snapshots[cls] = {name: value.copy() if isinstance(value, (dict, list, set)) else value
                          for name, value in vars(cls).items() if not name.startswith("__")}
    random_state = random.getstate()
    try:
        yield
    finally:
        random.setstate(random_state)
        for cls, snapshot in snapshots.items():
            for name in set(vars(cls)) - snapshot.keys():
                if not name.startswith("__"):
                    delattr(cls, name)
            for name, value in snapshot.items():
                setattr(cls, name, value)
