from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import importlib.util
import asyncio
import sys
import types
import unittest
from enum import IntEnum
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock


ROOT = REPO_ROOT


SRC = ROOT / "src"




from tests.support.runtime.character_api_immortal import CharacterApi as RealCharacterApi


def _stub_package(name: str):
    if name in sys.modules:
        return sys.modules[name]
    module = types.ModuleType(name)
    module.__path__ = [str(SRC / name)]
    sys.modules[name] = module
    return module


def _stub_module(name: str, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


def _load_module(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, SRC / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _ensure_injector():
    current = sys.modules.get("injector")
    if current is not None and hasattr(current, "Injector"):
        return
    sys.modules.pop("injector", None)
    try:
        import injector  # noqa: F401
    except ImportError:
        _stub_module("injector", inject=lambda target: target, Injector=object, singleton=lambda target: target)


class _Logger:
    def info(self, *_args, **_kwargs):
        return None

    def debug(self, *_args, **_kwargs):
        return None

    def error(self, *_args, **_kwargs):
        return None


class _LoggerFactory:
    @staticmethod
    def get_logger(_name):
        return _Logger()


class _ActBits(IntEnum):
    ACT_AGGRESSIVE = 1
    ACT_WIMPY = 2


class _RoomFlags(IntEnum):
    ROOM_SAFE = 1


class _PlayerActBits(IntEnum):
    PLR_KILLER = 1
    PLR_THIEF = 2


class _AffectBits(IntEnum):
    AFF_CALM = 1
    AFF_CHARM = 2


class _Positions(IntEnum):
    POS_DEAD = 0
    POS_MORTAL = 1
    POS_INCAP = 2
    POS_STUNNED = 3
    POS_STANDING = 8
    POS_RESTING = 6
    POS_FIGHTING = 7


class _CharacterApi:
    @staticmethod
    def pos_value(name):
        return _Positions[name].value

    @staticmethod
    def position_value(character):
        return character.character_attributes.position

    @staticmethod
    def current_stat(entity, name):
        return max(3, min(25, getattr(entity.character_attributes, name, 10)))

    # Use the real membership helper with this module's isolated API stubs.
    is_clan = staticmethod(RealCharacterApi.is_clan)
    GameParameters = RealCharacterApi.GameParameters

    @staticmethod
    def set_act_flags(entity, bit):
        entity.status_flags.act |= int(bit)

    @staticmethod
    def is_npc(entity):
        return bool(getattr(entity, "is_npc", False))

    @staticmethod
    def is_immortal(entity):
        return bool(getattr(entity, "is_immortal", False))

    @staticmethod
    def is_set(flags, bit):
        return (int(flags) & int(bit)) != 0 if bit else False

    @staticmethod
    def enum_bit(enum_obj, name):
        member = getattr(enum_obj, str(name), None)
        return int(getattr(member, "value", member or 0))

    @staticmethod
    def is_affected(entity, bit):
        return (int(getattr(getattr(entity, "status_flags", None), "affected_by", 0) or 0) & int(bit or 0)) != 0

    @staticmethod
    def is_awake(_entity):
        return True

    @staticmethod
    def can_see(_aggressor, _witness, _room):
        return True

    @staticmethod
    def get_enum(name):
        if name == "actBits":
            return _ActBits
        if name == "weaponClass":
            return SimpleNamespace(WEAPON_DAGGER=SimpleNamespace(value=1))
        return SimpleNamespace()

    @staticmethod
    def get_attribute_bonus(attr_name, value):
        if attr_name == "strength" and str(value) == "14":
            return {"tohit": 0, "todam": 1}
        return {"tohit": 0, "todam": 0, "defensive": 0}

    @staticmethod
    def is_same_group(left, right):
        if left is None or right is None:
            return False
        if getattr(left, "leader", None) is not None:
            left = left.leader
        if getattr(right, "leader", None) is not None:
            right = right.leader
        return left is right

    @staticmethod
    def player_auto_assist(entity):
        return bool(getattr(entity, "auto_assist", False))


class _MobileApi:
    @staticmethod
    def mobile_is_charmed(_entity):
        return False

    @staticmethod
    def mobile_will_assist(_entity):
        return False


class _RandomNumberGenerator:
    def number_bits(self, _width):
        return 1

    def number_range(self, _start, _end):
        return 0

    def dice(self, _num_dice, _num_sides):
        return 0


class _Character:
    @staticmethod
    def learned_entry_name(entry) -> str:
        return str(entry.get("name", "") or "").strip() if isinstance(entry, dict) else str(getattr(entry, "name", "") or "").strip()

    @staticmethod
    def learned_entry_level(entry) -> int:
        return int(entry.get("level", 0)) if isinstance(entry, dict) else int(getattr(entry, "level", 0))

    @staticmethod
    def get_learned(character, learned_name, *, visible_only: bool = False, collection_name: str = "", **_kwargs):
        wanted = str(learned_name or "").strip().lower()
        collections = [getattr(character, collection_name, [])] if collection_name else [getattr(character, "skills", []), getattr(character, "spells", [])]
        for collection in collections:
            for entry in list(collection or []):
                if visible_only and _Character.learned_entry_level(entry) < 1:
                    continue
                if _Character.learned_entry_name(entry).lower() == wanted:
                    return entry
        return None


_ensure_injector()


_stub_package("api")


_stub_module("api.GameApi", GameApi=SimpleNamespace())


_stub_module("api.ItemApi", ItemApi=SimpleNamespace())


_stub_module("api.CharacterApi", CharacterApi=_CharacterApi)


_stub_module("api.MobileApi", MobileApi=_MobileApi)


_stub_package("combat")


_stub_module("combat.CombatEvent", CombatEvent=object)


_stub_package("game")


_stub_module("game", GameData=object, __path__=[str(SRC / "game")])


_stub_module("game.EnumProvider", EnumProvider=object)


_stub_module("game.RegistryService", RegistryService=object)


_stub_module("game.WizHandler", WizHandler=object)


_stub_module("game.RandomNumberGenerator", RandomNumberGenerator=_RandomNumberGenerator)


_stub_package("item")


_stub_module("item.EffectHandler", EffectHandler=object)


_stub_module("item.BodyForm", BodyForm=object)


_stub_module("item.BodyParts", BodyParts=object)


_stub_module("item.Item", Item=object)


_stub_package("mobile")


_stub_module("mobile.Mobile", Mobile=type("Mobile", (), {}))


_stub_package("player")


_stub_module("player.Character", Character=_Character)


_stub_module("player.CharacterAdvancement", CharacterAdvancement=object)


_stub_module("player.CharacterService", CharacterService=object)


_stub_package("server")


_stub_module("server.LoggerFactory", LoggerFactory=_LoggerFactory)


_stub_package("server.messaging")


_stub_module("server.messaging.MessageBus", MessageBus=object)


_stub_package("util")


_stub_module("util.InterpUtil", InterpUtil=SimpleNamespace())


_load_module("util.GenericUtil", "util/GenericUtil.py")


_load_module("util.FightUtil", "util/FightUtil.py")


_stub_module("util.InfoUtil", InfoUtil=SimpleNamespace())


_stub_module("util.ItemUtil", ItemUtil=SimpleNamespace())


class _SkillUtil:
    @staticmethod
    def practice_visible(_character, _meta_or_name) -> bool:
        return True

    @staticmethod
    def learned_level(*_args, **_kwargs):
        return 0

    @staticmethod
    def find_learned_entry(*_args, **_kwargs):
        return None

    @staticmethod
    def check_improve(*_args, **_kwargs):
        return None

    @staticmethod
    def check_improve_by_name(*_args, **_kwargs):
        return None

    @staticmethod
    def weapon_skill_name(weapon, _weapon_class_names=None):
        if weapon is None:
            return "hand to hand"
        return "dagger" if getattr(weapon, "value0", None) == 1 else ""

    @staticmethod
    def active_melee_skill_name(weapon, weapon_class_names=None):
        return _SkillUtil.weapon_skill_name(weapon, weapon_class_names) or "hand to hand"


_real_skill_util = _load_module("_combat_skill_util_runtime", "util/SkillUtil.py")


_SkillUtil.adjusted_percent = staticmethod(_real_skill_util.SkillUtil.adjusted_percent)


_stub_module("util.SkillUtil", SkillUtil=_SkillUtil)


_stub_package("skill")


_stub_module("skill.Ability", Ability=_SkillUtil)


FightHandler = _load_module("combat.FightHandler", "combat/CombatHandler.py").FightHandler


class FightHandlerAggressionFixture(Fixture):

    def _killer_pair(self):
        attacker, victim = (self._player('attacker'), self._player('victim'))
        attacker.name, victim.name = ('Attacker', 'Victim')
        return (attacker, victim, self._handler(self._safety_room(attacker, victim)))

    def _charm(self, entity, master=None):
        entity.status_flags.affected_by = int(_AffectBits.AFF_CHARM)
        entity.master = master

        def set_affected(_bits, _name, enabled):
            if not enabled:
                entity.status_flags.affected_by &= ~int(_AffectBits.AFF_CHARM)
        entity.set_affected = set_affected

    @staticmethod
    def _spell_api_class():
        replacements = {'api.InterpApi': SimpleNamespace(InterpApi=object), 'item.Effect': SimpleNamespace(Effect=object), 'util.EffectUtil': SimpleNamespace(EffectUtil=object), 'util.PlayerUtil': SimpleNamespace(PlayerUtil=object), 'skill.SpellContext': SimpleNamespace(SpellContext=object), 'skill.SpellSpeech': SimpleNamespace(SpellSpeech=object)}
        with unittest.mock.patch.dict(sys.modules, replacements):
            spec = importlib.util.spec_from_file_location('_test_area_spell_api', SRC / 'api/SpellApi.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        return module.SpellApi

    def _safety_room(self, *entities):
        return SimpleNamespace(area_id='', contents={}, room_flags=0, characters={entity.id: entity for entity in entities if not entity.is_npc}, mobiles={entity.id: entity for entity in entities if entity.is_npc})

    def _damage_handler(self, room):
        handler = self._handler(room)
        handler.check_killer = Mock(return_value={})
        handler._set_fighting = Mock()
        handler._check_immunity = Mock(return_value='IS_NORMAL')
        handler.dam_message = Mock(return_value={'to_char': 'hit', 'to_victim': 'hit', 'to_room': 'hit'})
        handler.raw_kill = Mock()
        handler.xp_compute = Mock()
        return handler

    def _handler(self, room):
        handler = FightHandler.__new__(FightHandler)
        handler.death_handler = None
        handler.escape_handler = None
        handler.npc_skill_handler = None
        handler.logger = _Logger()
        handler.message_bus = SimpleNamespace(connection_manager=SimpleNamespace(get_connection_by_character=lambda _character_id: None))
        handler.area_registry = SimpleNamespace(get_or_none=lambda **_kwargs: None)
        handler.skill_registry = SimpleNamespace(get_or_none=lambda **_kwargs: None)
        handler.combat_registry = SimpleNamespace(upsert=Mock(), get_by_combatant=Mock(return_value=[]), remove_by_id=Mock())
        handler.room_registry = SimpleNamespace(get=lambda **_kwargs: room, get_or_none=lambda **_kwargs: room)
        handler.PositionsEnum = _Positions
        handler.ActBits = _ActBits
        handler.RoomFlags = _RoomFlags
        handler.PlayerActBits = _PlayerActBits
        handler.shop_registry = SimpleNamespace(find_by_keeper_vnum=Mock(return_value=None))
        handler.character_service = SimpleNamespace(queue_save_character=Mock(return_value=True))
        handler.effect_handler = SimpleNamespace(affect_strip=Mock())
        handler.wiz_handler = SimpleNamespace(wiznet_targets=Mock(return_value=[]))
        handler.AffectBits = _AffectBits
        handler.WeaponClass = type('WeaponClass', (), {'__members__': {'WEAPON_DAGGER': 'dagger'}})
        handler.WeaponTypes = SimpleNamespace(WEAPON_SHARP=SimpleNamespace(value=1))
        handler.rng = _RandomNumberGenerator()
        handler.attacks = {'none': {'message': 'hit', 'damage_type': -1}, 'slice': {'message': 'slice', 'damage_type': 'DAM_SLASH'}, 'stab': {'message': 'stab', 'damage_type': 'DAM_PIERCE'}, 'slash': {'message': 'slash', 'damage_type': 'DAM_SLASH'}, 'punch': {'message': 'punch', 'damage_type': 'DAM_BASH'}}
        handler._find_room_for_entity = lambda _entity: room
        return handler

    @staticmethod
    def _mob(mob_id: str):
        return SimpleNamespace(name=mob_id, short_description='', equipped=None, armor_class=None, vnum=mob_id, group='', damage_dice=None, default_pos=_Positions.POS_STANDING.value, id=mob_id, is_npc=True, is_immortal=False, level=10, room_id='room-1', fighting=None, status_flags=SimpleNamespace(act=int(_ActBits.ACT_AGGRESSIVE), pulse_daze=0, drunk=0, affected_by=0, off=0, imm=0, res=0, vuln=0), character_attributes=SimpleNamespace(position=8), leader=None, master=None)

    @staticmethod
    def _player(player_id: str):
        return SimpleNamespace(name=player_id, equipped=None, armor_class=None, id=player_id, guild='rom', is_npc=False, is_immortal=False, level=5, room_id='room-1', fighting=None, status_flags=SimpleNamespace(act=0, pulse_daze=0, drunk=0, affected_by=0, comm=0, imm=0, res=0, vuln=0), character_attributes=SimpleNamespace(position=8), leader=None, master=None)
