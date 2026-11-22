from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import json
import os
import sys
import types
import unittest
from copy import deepcopy
from types import SimpleNamespace


ROOT = str(REPO_ROOT)


SRC = os.path.join(ROOT, "src")


COMMANDS_PATH = os.path.join(ROOT, "resources", "collections", "SOMDB.Commands.json")




def _stub_package(name: str):
    if name in sys.modules:
        return sys.modules[name]
    module = types.ModuleType(name)
    module.__path__ = [os.path.join(SRC, name)]
    sys.modules[name] = module
    return module


def _stub_module(name: str, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


def _load_module(name: str, relative_path: str):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, os.path.join(SRC, relative_path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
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


def _stub_module_if_missing(name: str, **attrs):
    if name not in sys.modules:
        _stub_module(name, **attrs)


class _Logger:
    def info(self, *_args, **_kwargs):
        return None

    def error(self, *_args, **_kwargs):
        return None

    def warn(self, *_args, **_kwargs):
        return None

    def debug(self, *_args, **_kwargs):
        return None


class _LoggerFactory:
    @staticmethod
    def get_logger(_name):
        return _Logger()


class _CharacterMacros:
    GameParameters = SimpleNamespace(LEVEL_HERO=SimpleNamespace(value=51))

    _positions = {
        "POS_DEAD": 0,
        "POS_MORTAL": 1,
        "POS_INCAP": 2,
        "POS_STUNNED": 3,
        "POS_SLEEPING": 4,
        "POS_RESTING": 5,
        "POS_SITTING": 6,
        "POS_FIGHTING": 7,
        "POS_STANDING": 8,
        "POS_FLYING": 9,
    }

    @staticmethod
    def get_enum(_name: str):
        if _name == "gameParameters":
            return SimpleNamespace(ANGEL=53, IMPLEMENTOR=60)
        if _name == "exitFlags":
            return _enum_like(
                EX_CLOSED=SimpleNamespace(value=1),
                EX_NOPASS=SimpleNamespace(value=2),
                EX_LOCKED=SimpleNamespace(value=4),
                EX_PICKPROOF=SimpleNamespace(value=8),
                EX_ISDOOR=SimpleNamespace(value=16),
            )
        if _name == "roomFlags":
            return _enum_like(ROOM_NO_RECALL=SimpleNamespace(value=1))
        if _name == "containerState":
            return _enum_like(
                CONT_CLOSEABLE=SimpleNamespace(value=1),
                CONT_CLOSED=SimpleNamespace(value=4),
                CONT_LOCKED=SimpleNamespace(value=8),
            )
        if _name == "affectedBy":
            return _enum_like(AFF_CHARM=SimpleNamespace(value=262144))
        if _name == "sectorTypes":
            return _enum_like()
        return _enum_like()

    @staticmethod
    def skill_value_for_class(values: dict, class_name: str, default: int = 0) -> int:
        class_name = str(class_name or "").strip().lower()
        for key, value in dict(values or {}).items():
            if str(key).strip().lower() == class_name:
                return int(value)
        return default

    @staticmethod
    def can_see(_character, _target, _room) -> bool:
        return True

    @staticmethod
    def can_see_room(_character, room):
        return room is not None

    @staticmethod
    def classes_map():
        return {}

    @staticmethod
    def get_trust(character):
        return getattr(character, "level", 1)

    @staticmethod
    def is_set(flags, bit) -> bool:
        return (int(flags or 0) & int(bit or 0)) != 0

    @staticmethod
    def is_affected_by_name(character, _bits, name: str) -> bool:
        return bool(getattr(character, "effects", {}).get(name, False))

    @staticmethod
    def is_npc(character) -> bool:
        return bool(getattr(character, "is_npc", False))

    @staticmethod
    def is_immortal(character) -> bool:
        return bool(getattr(character, "is_immortal", False))

    @classmethod
    def pos_value(cls, name: str) -> int:
        return cls._positions.get(name, -1)

    @classmethod
    def position_value(cls, character) -> int:
        attrs = getattr(character, "character_attributes", None)
        raw = getattr(attrs, "position", getattr(character, "position", cls.pos_value("POS_STANDING")))
        if isinstance(raw, str):
            return cls.pos_value(raw)
        return int(raw)

    @classmethod
    def is_dead(cls, character) -> bool:
        return cls.position_value(character) == cls.pos_value("POS_DEAD")

    @classmethod
    def is_stunned(cls, character) -> bool:
        return cls.position_value(character) == cls.pos_value("POS_STUNNED")

    @classmethod
    def is_sleeping(cls, character) -> bool:
        return cls.position_value(character) == cls.pos_value("POS_SLEEPING")

    @classmethod
    def is_resting(cls, character) -> bool:
        return cls.position_value(character) == cls.pos_value("POS_RESTING")

    @classmethod
    def is_sitting(cls, character) -> bool:
        return cls.position_value(character) == cls.pos_value("POS_SITTING")

    @classmethod
    def is_fighting(cls, character) -> bool:
        return cls.position_value(character) == cls.pos_value("POS_FIGHTING")

    @classmethod
    def is_flying(cls, character) -> bool:
        return cls.position_value(character) == cls.pos_value("POS_FLYING")

    @classmethod
    def set_position(cls, character, pos_name: str):
        value = cls.pos_value(pos_name)
        attrs = getattr(character, "character_attributes", None)
        if attrs is not None:
            attrs.position = value
        character.position = value


class _MovementUtil:
    DIR_NAME = ["north", "east", "south", "west", "up", "down"]
    REV_DIR = [2, 3, 0, 1, 5, 4]

    @staticmethod
    def direction_index(direction: str) -> int:
        return {"north": 0, "east": 1, "south": 2, "west": 3, "up": 4, "down": 5}.get(direction, -1)

    @staticmethod
    def sector_cost(_sector_type) -> int:
        return 1


class _EnumLike(SimpleNamespace):
    def __getitem__(self, name):
        return self.__members__[name]


def _enum_like(**members):
    enum_obj = _EnumLike(**members)
    enum_obj.__members__ = members
    return enum_obj


class _Context(SimpleNamespace):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        character = getattr(self, "character", None)
        if character is not None and not hasattr(character, "owned_items"):
            character.owned_items = lambda: getattr(character, "loot", [])
            character.equipped_slot_of = lambda _item: None
    def finish(self):
        self.done = True


_ensure_injector()


_stub_package("server")


_stub_module("server.LoggerFactory", LoggerFactory=_LoggerFactory)


_stub_package("util")


_load_module("util.GenericUtil", "util/GenericUtil.py")


_stub_module("util.MovementUtil", MovementUtil=_MovementUtil)


_stub_module("util.MobileUtil", MobileUtil=SimpleNamespace(is_train_trainer=lambda *_args, **_kwargs: False))


_stub_module("util.CommunicationsUtil", CommunicationsUtil=SimpleNamespace(
    ensure_message_break=lambda text: text if str(text).endswith("\r\n") else f"{text}\r\n",
    split_first=lambda text: tuple(((text or "").split(maxsplit=1) + ["", ""])[:2]),
))


_stub_module("util.FightUtil", FightUtil=SimpleNamespace())


_stub_module("util.InterpUtil", InterpUtil=SimpleNamespace(argument_text=lambda view: str(getattr(view.context, "result", "") or "")))


_stub_module("util.ItemUtil", ItemUtil=SimpleNamespace())


_stub_module("util.WizUtil", WizUtil=SimpleNamespace())


_stub_package("game")


_stub_module("game.GameData", GameData=object)


_stub_module("game.RegistryService", RegistryService=object)


_load_module("game.GamePayload", "game/GamePayload.py")


_stub_package("area")


_stub_module("area.Room", Room=object)


_stub_package("combat")


_stub_module_if_missing("combat.FightHandler", FightHandler=object)


_stub_module_if_missing("combat.CombatHandler", FightHandler=object)


_stub_package("player")


_stub_module("player.Character", Character=object)


_stub_module("player.CharacterApi", CharacterMacros=_CharacterMacros)


_stub_package("api")


_stub_module("api.CharacterApi", CharacterApi=_CharacterMacros)


_stub_module("api.CommunicationsApi", CommunicationsApi=SimpleNamespace())


_stub_module("api.ItemApi", ItemApi=SimpleNamespace(can_see_object=lambda *_args: True))


_stub_module("api.WizApi", WizApi=SimpleNamespace())


_stub_package("interp")


_load_module("interp.Context", "interp/Context.py")


_stub_package("item")


_stub_module(
    "item.Item",
    Item=SimpleNamespace(
        short=lambda item: getattr(item, "short_description", "") or getattr(item, "name", "") or "it",
        is_container=lambda item: "container" in str(getattr(item, "item_type", "") or "").lower(),
        enum_type_name=lambda item: "ITEM_" + str(item.item_type).upper().removeprefix("ITEM_"),
    ),
)


Command = _load_module("interp.Command", "interp/Command.py").Command


_load_module("interp.InterpView", "interp/InterpView.py")


_load_module("util.InterpUtil", "util/InterpUtil.py")


_load_module("interp.InterpCheck", "interp/InterpCheck.py")


_load_module("interp.InterpActionDefinition", "interp/InterpActionDefinition.py")


_load_module("interp.InterpPlan", "interp/InterpPlan.py")


InterpApi = _load_module("interp.InterpApi", "api/InterpApi.py").InterpApi


if "api.MovementApi" not in sys.modules:
    _load_module("api.MovementApi", "api/MovementApi.py")


MovementApi = sys.modules["api.MovementApi"].MovementApi


Movement = _load_module("interp.commands.Movement", "interp/commands/Movement.py").Movement


def _load_command(name: str) -> Command:
    with open(COMMANDS_PATH, "r", encoding="utf-8") as handle:
        commands = json.load(handle)
    for entry in commands:
        if entry.get("name") == name:
            payload = deepcopy(entry)
            payload.setdefault("shortcuts", "")
            payload.setdefault("usage", "")
            return Command.from_json(payload)
    raise KeyError(name)


class _Exit(SimpleNamespace):
    def __init__(self, **kwargs):
        kwargs['exit_flags'] = kwargs.get('exit_flags', 0) | 16
        super().__init__(**kwargs)


class _Room(SimpleNamespace):
    def __init__(self, **kwargs):
        kwargs.setdefault("contents", {})
        kwargs.setdefault("characters", {})
        kwargs.setdefault("mobiles", {})
        super().__init__(**kwargs)

    room_flags = 0
    area_id = None
    def players_in_room(self):
        return list(getattr(self, "characters", {}).values())

    def get_exit(self, direction: int):
        return self.exits.get(direction)

    def find_door(self, arg: str) -> int:
        direction = _MovementUtil.direction_index(arg)
        if direction >= 0:
            return direction if self.get_exit(direction) is not None else -1
        wanted = (arg or "").strip().lower()
        for direction, ex in getattr(self, "exits", {}).items():
            keyword = str(getattr(ex, "keyword", "") or "").lower()
            if wanted == keyword or wanted in keyword.split():
                return int(direction)
        return -1

    def find_room_item(self, wanted: str):
        q = (wanted or "").strip().lower()
        if not q:
            return None
        for item in getattr(self, "contents", {}).values():
            name = str(getattr(item, "name", "") or "").lower()
            if name == q or name.startswith(q):
                return item
        return None

    def player_targets(self, _character):
        return [character for character in getattr(self, "characters", {}).values() if character != _character]

    def remove_player_from_room(self, character):
        if not hasattr(self, "characters"):
            self.characters = {}
        self.characters.pop(character.id, None)
        self.removed = character.id

    def add_player_to_room(self, character):
        if not hasattr(self, "characters"):
            self.characters = {}
        self.characters[character.id] = character
        self.added = character.id

    def remove_mobile_from_room(self, mobile):
        if not hasattr(self, "mobiles"):
            self.mobiles = {}
        self.mobiles.pop(mobile.id, None)
        self.removed = mobile.id

    def add_mobile_to_room(self, mobile):
        if not hasattr(self, "mobiles"):
            self.mobiles = {}
        self.mobiles[mobile.id] = mobile
        self.added = mobile.id

    def people(self):
        return list(getattr(self, "characters", {}).values()) + list(getattr(self, "mobiles", {}).values())

    def is_private(self, _room_flags):
        return bool(getattr(self, "private_room", False))

    def is_air_room(self, _sector_types):
        return bool(getattr(self, "air_room", False))

    def requires_boat(self, _sector_types):
        return bool(getattr(self, "boat_required", False))


class MovementDynamicCommandsFixture(Fixture):

    def _commands(self, *, group_registry=None, skill_registry=None, spell_registry=None):
        registry_service = SimpleNamespace(room_registry=SimpleNamespace(get_or_none=lambda **_kwargs: None), group_registry=group_registry or SimpleNamespace(all_groups=lambda: [], get_or_none=lambda **_: None), skill_registry=skill_registry or SimpleNamespace(all_skills=lambda: [], get_or_none=lambda **_: None), spell_registry=spell_registry or SimpleNamespace(all_spells=lambda: [], get_or_none=lambda **_: None))
        commands = Movement(registry_service=registry_service, game_data=SimpleNamespace(), fight_handler=SimpleNamespace(aggressive_entry_rounds=lambda *_args, **_kwargs: []), enum_provider=SimpleNamespace(get=lambda _name: SimpleNamespace()), interp_api=InterpApi(), skill_api=SimpleNamespace(), effect_handler=SimpleNamespace())
        commands.exit_flags = _CharacterMacros.get_enum('exitFlags')
        commands.room_flags = _CharacterMacros.get_enum('roomFlags')
        commands.affected_bits = SimpleNamespace()
        commands.item_types = SimpleNamespace(ITEM_PORTAL=SimpleNamespace(value=29))
        commands.gate_flags = SimpleNamespace(GATE_NORMAL_EXIT=SimpleNamespace(value=1), GATE_NOCURSE=SimpleNamespace(value=2), GATE_GOWITH=SimpleNamespace(value=4), GATE_BUGGY=SimpleNamespace(value=8), GATE_RANDOM=SimpleNamespace(value=16))
        commands.act_bits = SimpleNamespace(ACT_GAIN=SimpleNamespace(value=1), ACT_AGGRESSIVE=SimpleNamespace(value=2))
        commands.sector_types = SimpleNamespace()
        return (commands, registry_service.room_registry)
