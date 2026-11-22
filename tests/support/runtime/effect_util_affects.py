from tests.support.isolation import module_replacements
from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import sys
import types
import unittest
import importlib.util
import json
from enum import IntEnum
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = REPO_ROOT


SRC = ROOT / "src"




class _AffectedBits(IntEnum):
    AFF_SANCTUARY = 1


class _ApplyTypes(IntEnum):
    APPLY_NONE = 0
    APPLY_STR = 1
    APPLY_DEX = 2
    APPLY_AC = 17


class _CharacterApi:
    @staticmethod
    def get_enum(name):
        if name == "affectedBy":
            return _AffectedBits
        if name == "applyTypes":
            return _ApplyTypes
        return SimpleNamespace(__members__={})

    @staticmethod
    def is_set(raw, bit):
        return (int(raw) & int(bit)) != 0


def _to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _load_effect_util():
    module_name = '_test_effect_util_module'
    replacements = {'api.CharacterApi': types.SimpleNamespace(CharacterApi=_CharacterApi), 'player.Character': types.SimpleNamespace(Character=object), 'util.GenericUtil': types.SimpleNamespace(GenericUtil=types.SimpleNamespace(to_int=_to_int))}
    with module_replacements(replacements):
        spec = importlib.util.spec_from_file_location(module_name, SRC / 'util' / 'EffectUtil.py')
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module.EffectUtil


EffectUtil = _load_effect_util()


def _load_effect_runtime():
    game_api = SimpleNamespace(
        set_bit=lambda raw, bit: raw | bit, unset_bit=lambda raw, bit: raw & ~bit,
        convert_flags=lambda raw: sum(1 << (ord(c) - ord("A")) for c in str(raw)),
        flags_to_letters=lambda raw: "".join(chr(ord("A") + bit) for bit in range(26) if raw & (1 << bit)),
        flags_to_int=lambda raw: int(raw or 0) if str(raw or 0).lstrip('-').isdigit()
            else sum(1 << (ord(c) - ord('A')) for c in str(raw)),
        is_set=lambda raw, bit: bool(int(raw) & int(bit)),
    )
    replacements = {
        "injector": SimpleNamespace(inject=lambda cls: cls),
        "api.GameApi": SimpleNamespace(GameApi=game_api),
        "game.EnumProvider": SimpleNamespace(EnumProvider=object),
        "server.LoggerFactory": SimpleNamespace(LoggerFactory=SimpleNamespace(get_logger=lambda _: Mock())),
        "util.EffectUtil": SimpleNamespace(EffectUtil=EffectUtil),
    }
    with patch.dict(sys.modules, replacements):
        modules = {}
        for name, path in [("util.GenericUtil", "util/GenericUtil.py"),
                           ("game.RandomNumberGenerator", "game/RandomNumberGenerator.py"),
                           ("item.Effect", "item/Effect.py"),
                           ("item.EffectHandler", "item/EffectHandler.py")]:
            spec = importlib.util.spec_from_file_location(name, SRC / path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            modules[name] = module
    return (modules["item.EffectHandler"].EffectHandler, modules["item.Effect"].Effect,
            modules["util.GenericUtil"].GenericUtil, modules["game.RandomNumberGenerator"].RandomNumberGenerator)


class SpellEffectApplicationFixture(Fixture):

    @classmethod
    def setUpClass(cls):
        cls.Handler, cls.Effect, cls.GenericUtil, cls.RNG = _load_effect_runtime()
        cls.documents = {doc['name']: doc for doc in json.loads((ROOT / 'resources/collections/SOMDB.Spells.json').read_text(encoding='utf-8'))}
        data = json.loads((ROOT / 'resources/collections/SOMDB.GameData.json').read_text(encoding='utf-8'))[0]
        cls.enums = {name: IntEnum(name, data['enums'][name]) for name in ('whereAffect', 'applyTypes', 'affectedBy', 'itemFlags', 'weaponType')}

    def setUp(self):
        self.handler = self.Handler(SimpleNamespace(get=self.enums.get))
        self.actor = SimpleNamespace(level=24)
        self.target = SimpleNamespace(level=0, effects=[], hit_roll=10, dam_roll=20, saving_throw=5, character_attributes=SimpleNamespace(strength=15), armor_class=SimpleNamespace(piercing=100, bashing=100, slashing=100, magic=100), status_flags=SimpleNamespace(affected_by=0))
        self.target.status_flags.assign_bitfield = lambda name, value: setattr(self.target.status_flags, name, value)

    def spell(self, name):
        doc = self.documents[name]
        with patch.dict(sys.modules, {'util.GenericUtil': SimpleNamespace(GenericUtil=self.GenericUtil)}):
            effects = [self.Effect.from_json(entry) for entry in doc['affectData']]
        return SimpleNamespace(name=name, handler_id=doc['handlerId'], affect_data=effects)

    def stats(self):
        return (self.target.hit_roll, self.target.dam_roll, self.target.saving_throw, self.target.armor_class.magic, self.target.character_attributes.strength)


class EffectUtilAffectsFixture(Fixture):
    pass
