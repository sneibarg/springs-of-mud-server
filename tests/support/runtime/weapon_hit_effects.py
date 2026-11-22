from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import importlib.util
import json
import sys
import types
import unittest
from enum import IntEnum
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = REPO_ROOT


SRC = ROOT / "src"


class CharacterApi:
    is_npc = staticmethod(lambda entity: entity.is_npc)
    enum_bit = staticmethod(lambda enums, name: int(getattr(enums, name, 0)))
    can_see = staticmethod(lambda observer, entity, room: True)


def _load_runtime():
    # Load production models/renderer and the new engine primitive in isolation.
    replacements = {
        "injector": SimpleNamespace(inject=lambda target: target),
        "api.CharacterApi": SimpleNamespace(CharacterApi=CharacterApi),
        "api.GameApi": SimpleNamespace(GameApi=SimpleNamespace(
            flags_to_int=lambda value: int(value or 0), is_set=lambda flags, bit: bool(flags & bit))),
        "game.EnumProvider": SimpleNamespace(EnumProvider=object),
        "item.EffectHandler": SimpleNamespace(EffectHandler=object),
        "server.LoggerFactory": SimpleNamespace(LoggerFactory=SimpleNamespace(get_logger=lambda *_args: Mock())),
    }
    with patch.dict(sys.modules, replacements):
        modules = {}
        for name, path in (
            ("util.GenericUtil", "util/GenericUtil.py"),
            ("util.DisplayUtil", "util/DisplayUtil.py"),
            ("game.GameData", "game/GameData.py"),
            ("game.GamePayload", "game/GamePayload.py"),
            ("game.RandomNumberGenerator", "game/RandomNumberGenerator.py"),
            ("item.Effect", "item/Effect.py"),
            ("combat.WeaponHitHandler", "combat/WeaponHitHandler.py"),
        ):
            spec = importlib.util.spec_from_file_location(name, SRC / path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            modules[name] = module
    return modules["combat.WeaponHitHandler"].WeaponHitHandler, modules["game.GameData"].GameData


WeaponHitHandler, GameData = _load_runtime()


class WeaponHitEffectsFixture(Fixture):

    @classmethod
    def setUpClass(cls):
        cls.data = GameData.from_json(json.loads((ROOT / 'resources/collections/SOMDB.GameData.json').read_text())[0])

    def setUp(self):
        visibility = patch.dict(sys.modules, {'api.CharacterApi': SimpleNamespace(CharacterApi=CharacterApi), 'util.LookupUtil': SimpleNamespace(LookupUtil=SimpleNamespace(object_visible=lambda *args: True))})
        visibility.start()
        self.addCleanup(visibility.stop)
        self.enums = {name: IntEnum(name, self.data.enums[name]) for name in ('weaponType', 'itemFlags', 'affectedBy', 'gameParameters')}
        self.effects = Mock()
        self.effects.ensure_effects.side_effect = lambda entity: entity.effects
        self.handler = WeaponHitHandler(self.effects, SimpleNamespace(get=self.enums.get), self.data)
        self.handler.rng = Mock(number_range=Mock(side_effect=lambda low, high: high), number_percent=Mock(return_value=100))
        self.attacker = self._entity('attacker')
        self.victim = self._entity('victim')
        self.attacker.fighting = self.victim
        self.weapon = self._item('blade', 'weapon')
        self.weapon.level = 24
        self.room = SimpleNamespace(characters={}, mobiles={}, add_item_to_room=Mock(), remove_item_from_room=Mock())
        self.damage = Mock(return_value={'killed': False, 'xp_gain': 0})
        self.immunity = Mock(return_value='IS_NORMAL')

    @staticmethod
    def _entity(name):
        entity = SimpleNamespace(name=name, level=10, hit=100, is_npc=False, fighting=None, status_flags=SimpleNamespace(affected_by=0, pulse_daze=0), effects=[], saving_throw=0, equipped=SimpleNamespace(), inventory=[], alignment=0)
        entity.get_alignment = lambda: entity.alignment
        entity.set_alignment = lambda value: setattr(entity, 'alignment', value)
        entity.owned_items = lambda: list(entity.inventory) + [x for x in vars(entity.equipped).values() if x]
        entity.gain_condition = Mock(return_value='')
        entity.remove_item = lambda item: entity.inventory.remove(item) if item in entity.inventory else None
        entity.unequip_item = lambda slot: setattr(entity.equipped, slot, None)
        return entity

    @staticmethod
    def _item(name, item_type):
        return SimpleNamespace(name=name, short_description=name, item_type=item_type, level=0, value4=0, extra_flags=0, effects=[], contains=[])

    def _flags(self, *names):
        self.weapon.value4 = sum((int(self.enums['weaponType']['WEAPON_' + name.upper()]) for name in names))

    def _apply(self):
        return self.handler.apply(self.attacker, self.victim, self.weapon, damage=self.damage, immunity=self.immunity, room=self.room)
