from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import importlib.util
import json
import sys
import unittest
from enum import IntEnum
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = REPO_ROOT


DATA = json.loads((ROOT / 'resources/collections/SOMDB.GameData.json').read_text())[0]


ENUMS = {name: IntEnum(name, DATA['enums'][name])
         for name in ('itemFlags', 'applyTypes', 'whereAffect', 'affectedBy', 'weaponType')}


class GameApi:
    flags_to_int = staticmethod(lambda value: int(value or 0))
    is_set = staticmethod(lambda flags, bit: bool(flags & bit))
    set_bit = staticmethod(lambda flags, bit: flags | bit)
    unset_bit = staticmethod(lambda flags, bit: flags & ~bit)


def enum_value(enums, value, default=0):
    try:
        return int(value)
    except (ValueError, TypeError):
        return int(enums[value]) if value in enums.__members__ else default


def load_runtime():
    replacements = {
        'injector': SimpleNamespace(inject=lambda cls: cls),
        'api.GameApi': SimpleNamespace(GameApi=GameApi),
        'game.EnumProvider': SimpleNamespace(EnumProvider=object),
        'server.LoggerFactory': SimpleNamespace(LoggerFactory=SimpleNamespace(get_logger=lambda *_: Mock())),
        'util.EffectUtil': SimpleNamespace(EffectUtil=SimpleNamespace(enum_value=enum_value)),
    }
    with patch.dict(sys.modules, replacements):
        loaded = {}
        for name, path in [('util.GenericUtil', 'util/GenericUtil.py'),
                           ('item.Effect', 'item/Effect.py'),
                           ('item.EffectHandler', 'item/EffectHandler.py'),
                           ('util.AcidExposure', 'util/AcidExposure.py')]:
            spec = importlib.util.spec_from_file_location(name, ROOT / 'src' / path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            loaded[name] = module
        return loaded


with patch.dict(sys.modules):
    MODULES = load_runtime()


Effect = MODULES['item.Effect'].Effect


EffectHandler = MODULES['item.EffectHandler'].EffectHandler


AcidExposure = MODULES['util.AcidExposure'].AcidExposure


class AcidExposureFixture(Fixture):

    def setUp(self):
        self.effects = EffectHandler(SimpleNamespace(get=ENUMS.get))
        self.rng = Mock(number_range=Mock(return_value=1), number_percent=Mock(return_value=1))
        self.exposure = AcidExposure(self.effects, ENUMS['itemFlags'], ENUMS['applyTypes'], DATA['itemTable'], self.rng)
        self.room = SimpleNamespace(contents={})
        self.room.add_item_to_room = lambda obj: self.room.contents.update({obj.id: obj})
        self.room.remove_item_from_room = lambda obj: self.room.contents.pop(obj.id, None)
        self.victim = SimpleNamespace(inventory=[], equipped=SimpleNamespace(wielded=None), effects=[], character_attributes=SimpleNamespace(), armor_class=SimpleNamespace(piercing=0, bashing=0, slashing=0, magic=0))
        self.victim.owned_items = lambda: list(self.victim.inventory) + [v for v in vars(self.victim.equipped).values() if v]
        self.victim.equipped_slot_of = lambda obj: next((k for k, v in vars(self.victim.equipped).items() if v is obj), None)
        self.victim.remove_item = lambda obj: self.victim.inventory.remove(obj) if obj in self.victim.inventory else None

        def unequip(slot):
            self.victim.inventory.append(getattr(self.victim.equipped, slot))
            setattr(self.victim.equipped, slot, None)
        self.victim.unequip_item = unequip
        self.notify = Mock()

    @staticmethod
    def item(kind, **changes):
        return SimpleNamespace(**dict(dict(id=kind, item_type=kind, level=0, extra_flags=0, effects=[], contains=[], enchanted=False), **changes))

    def expose(self, obj, level=80, damage=200):
        self.victim.inventory = [obj]
        self.exposure.character(self.victim, level, damage, self.room, self.notify)


class AcidSpellIntegrationFixture(Fixture):
    pass
