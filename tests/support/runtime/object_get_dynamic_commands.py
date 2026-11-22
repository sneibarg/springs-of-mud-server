from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import importlib.util
import json
import os
import re
import sys
import types
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = str(REPO_ROOT)


SRC = os.path.join(ROOT, "src")


COMMANDS_PATH = os.path.join(ROOT, "resources", "collections", "SOMDB.Commands.json")




def _stub_package(name: str):
    if name in sys.modules:
        return sys.modules[name]
    module = types.ModuleType(name)
    module.__path__ = [os.path.join(SRC, *name.split("."))]
    sys.modules[name] = module
    return module


def _stub_module(name: str, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


def _load_module(name: str, relative_path: str):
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


class _Logger:
    def info(self, *_args, **_kwargs):
        return None

    def debug(self, *_args, **_kwargs):
        return None

    def warning(self, *_args, **_kwargs):
        return None

    def warn(self, *_args, **_kwargs):
        return None

    def error(self, *_args, **_kwargs):
        return None


class _LoggerFactory:
    @staticmethod
    def get_logger(_name):
        return _Logger()


class _EnumLike(SimpleNamespace):
    def __getitem__(self, name):
        return self.__members__[name]


def _enum_like(**members):
    enum_obj = _EnumLike(**members)
    enum_obj.__members__ = members
    return enum_obj


class _CharacterApi:
    GameParameters = SimpleNamespace(LEVEL_IMMORTAL=52)

    @staticmethod
    def current_stat(entity, name):
        return max(3, min(25, getattr(entity.character_attributes, name, 10)))

    @staticmethod
    def is_good(character):
        return int(getattr(getattr(character, 'character_attributes', None), 'alignment', 0)) >= 350

    @staticmethod
    def is_evil(character):
        return int(getattr(getattr(character, 'character_attributes', None), 'alignment', 0)) <= -350

    @staticmethod
    def is_neutral(character):
        return not _CharacterApi.is_good(character) and not _CharacterApi.is_evil(character)

    @staticmethod
    def get_enum(name: str):
        if name == 'positions':
            return SimpleNamespace(POS_RESTING=SimpleNamespace(value=6))
        if name == "wellKnownObjectVnums":
            return SimpleNamespace(OBJ_VNUM_PIT=SimpleNamespace(value="999"))
        if name == "wearFlags":
            return SimpleNamespace(ITEM_TAKE=SimpleNamespace(value=1))
        if name == "itemFlags":
            return SimpleNamespace(
                ITEM_INVENTORY=SimpleNamespace(value=1),
                ITEM_HAD_TIMER=SimpleNamespace(value=2),
                ITEM_SELL_EXTRACT=SimpleNamespace(value=4),
            )
        if name == "actBits":
            return SimpleNamespace(ACT_IS_CHANGER=SimpleNamespace(value=1), ACT_IS_HEALER=SimpleNamespace(value=2))
        return SimpleNamespace()

    @staticmethod
    def is_immortal(character) -> bool:
        return bool(getattr(character, "is_immortal", False))

    @staticmethod
    def is_npc(character) -> bool:
        return bool(getattr(character, "is_npc", False))

    @staticmethod
    def owned_items(character):
        return list(getattr(character, "loot", []) or [])

    @staticmethod
    def find_owned_item(character, wanted):
        return character.find_inventory_item(wanted)

    @staticmethod
    def can_see(_actor, _target, _room) -> bool:
        return True

    @staticmethod
    def pos_value(name):
        assert name == "POS_RESTING"
        return 5

    @staticmethod
    def position_value(character):
        return getattr(getattr(character, 'character_attributes', None), 'position', 8)

    @staticmethod
    def is_set(value: int, bit: int) -> bool:
        return (int(value or 0) & int(bit or 0)) != 0

    @staticmethod
    def enum_bit(enum_obj, name: str) -> int:
        member = getattr(enum_obj, name, None)
        return int(getattr(member, "value", 0) or 0) if member is not None else 0

    @staticmethod
    def unset_bit(value: int, bit: int) -> int:
        return int(value or 0) & ~int(bit or 0)

    @staticmethod
    def set_bit(value: int, bit: int) -> int:
        return int(value or 0) | int(bit or 0)

    @staticmethod
    def set_affected_by_name(character, affected_bits, name, enabled):
        bit = _CharacterApi.enum_bit(affected_bits, name)
        raw = getattr(character.status_flags, "affected_by", 0)
        character.status_flags.affected_by = raw | bit if enabled else raw & ~bit

    @staticmethod
    def _enums_map():
        return {}

    @staticmethod
    def wait_state(character, pulses: int):
        character.wait = int(pulses)
        return character.wait


class _ItemApi:
    @staticmethod
    def sacrifice_silver_value(item):
        silver = max(1, int(getattr(item, "level", 0) or 0) * 3)
        if "corpse" not in str(getattr(item, "item_type", "")).lower():
            silver = min(silver, int(getattr(item, "cost", 0) or 0))
        return max(3, silver)

    @staticmethod
    def can_see_object(room, character, item):
        return True

    @staticmethod
    def is_newbie_pit(item):
        return item is not None and str(getattr(item, "vnum", "")) == "999"

    @staticmethod
    def find_item_occupant(room, item):
        return next((entity for entity in room.people() if getattr(entity, "on", None) is item), None) if room and item else None

    @staticmethod
    def flags_to_int(raw) -> int:
        return int(raw or 0)

    @staticmethod
    def has_item_flag(item, item_flags_enum, *flag_names) -> bool:
        for name in flag_names:
            member = getattr(item_flags_enum, name, None)
            if member is not None:
                return (int(getattr(item, "extra_flags", 0) or 0) & int(getattr(member, "value", 0) or 0)) != 0
        return False

    @staticmethod
    def item_takeable(item, wear_flags_enum) -> bool:
        if not hasattr(item, "wear_flags"):
            return bool(getattr(item, "takeable", True))
        take_flag = getattr(getattr(wear_flags_enum, "ITEM_TAKE", None), "value", 0)
        if not take_flag:
            return True
        return (int(getattr(item, "wear_flags", 0) or 0) & int(take_flag)) != 0

    @staticmethod
    def is_container_closed(item) -> bool:
        return bool(getattr(item, "closed", False))

    @staticmethod
    def is_no_sac(item) -> bool:
        return bool(getattr(item, "no_sac", False))

    @staticmethod
    def is_set(value: int, bit: int) -> bool:
        return (int(value or 0) & int(bit or 0)) != 0


class _CommunicationsUtil:
    @staticmethod
    def ensure_message_break(text: str) -> str:
        rendered = str(text or "")
        if rendered and not rendered.endswith("\r\n"):
            rendered += "\r\n"
        return rendered

    @staticmethod
    def split_first(text: str):
        raw = str(text or "").strip()
        if not raw:
            return "", ""
        parts = raw.split(maxsplit=1)
        if len(parts) == 1:
            return parts[0], ""
        return parts[0], parts[1]


class _ItemUtil:
    @staticmethod
    def parse_raw_arguments(result, parameters):
        text = (result if isinstance(result, str) else "").strip()
        if not text:
            text = " ".join(parameters or []).strip()
        words = text.split()
        if not words:
            return "", ""
        arg1 = words[0]
        remaining = words[1:]
        if remaining and remaining[0].lower() in {"from", "in", "on"}:
            remaining = remaining[1:]
        return arg1, " ".join(remaining)

    @staticmethod
    def find_room_item(room, wanted):
        if room is None:
            return None
        query = str(wanted or "").strip().lower()
        if not query:
            return None
        for item in room.contents.values():
            name = str(getattr(item, "name", "") or "").lower()
            if name == query or name.startswith(query):
                return item
        return None

    @staticmethod
    def find_container(character, room, wanted):
        query = str(wanted or "").strip().lower()
        found = character.find_inventory_item(query) if hasattr(character, "find_inventory_item") else None
        if found is not None:
            return found
        return _ItemUtil.find_room_item(room, query)

    @staticmethod
    def item_in_use(_context):
        return False

    @staticmethod
    def sacrifice_silver_value(item) -> int:
        silver = max(1, int(getattr(item, "level", 0) or 0) * 3)
        if "corpse" not in str(getattr(item, "item_type", "") or "").lower():
            silver = min(silver, int(getattr(item, "cost", 0) or 0))
        return max(3, silver)

    @staticmethod
    def find_item(character, room, wanted):
        return character.find_inventory_item(wanted) if hasattr(character, "find_inventory_item") and character.find_inventory_item(wanted) is not None else _ItemUtil.find_room_item(room, wanted)

    @staticmethod
    def find_in_contains(container, wanted):
        query = str(wanted or "").strip().lower()
        for item in list(getattr(container, "contains", []) or []):
            name = str(getattr(item, "name", "") or "").lower()
            if name == query or name.startswith(query):
                return item
        return None

    @staticmethod
    def add_to_inventory(character, item):
        character.add_item(item)

    @staticmethod
    def remove_from_contains(container, item):
        container.remove_contained_item(item)

    @staticmethod
    def equipped_slot_of(character, item):
        return character.equipped_slot_of(item)

    @staticmethod
    def unequip_item(character, slot_name: str):
        return character.unequip_item(slot_name)

    @staticmethod
    def item_takeable(item) -> bool:
        return bool(getattr(item, "takeable", True))

    @staticmethod
    def is_nodrop(item, _item_flags=None) -> bool:
        return bool(getattr(item, "nodrop", False))

    @staticmethod
    def can_see_object(_room, _character, _item) -> bool:
        return True

    @staticmethod
    def is_newbie_pit(item) -> bool:
        return item is not None and str(getattr(item, "vnum", "") or "") == "999"

    @staticmethod
    def is_container_like(item) -> bool:
        item_type = str(getattr(item, "item_type", "") or "").lower()
        return "container" in item_type or "corpse" in item_type

    @staticmethod
    def is_container(item) -> bool:
        item_type = str(getattr(item, "item_type", "") or "").lower()
        return "container" in item_type

    @staticmethod
    def is_closed_container(item) -> bool:
        return _ItemApi.is_container_closed(item)

    @staticmethod
    def has_flag(raw_flags, bit_value: int) -> bool:
        return (int(raw_flags or 0) & int(bit_value or 0)) != 0

    @staticmethod
    def create_object(item):
        clone = SimpleNamespace(**getattr(item, "__dict__", {}).copy())
        clone.id = f"clone-{getattr(item, 'id', 'item')}"
        return clone

    @staticmethod
    def short(item) -> str:
        return str(getattr(item, "short_description", getattr(item, "name", "it")) or "it")


class _Context(SimpleNamespace):
    handler_service = None
    @staticmethod
    def look_keyword_matches(token: str, keyword: str) -> bool:
        q = str(token or "").strip().lower()
        words = [word for word in str(keyword or "").strip().lower().split() if word]
        return any(word == q or word.startswith(q) for word in words)

    def finish(self):
        self.done = True


class _SpellApi:
    def __init__(self, *_args, **_kwargs):
        return None


class _FightUtil:
    @staticmethod
    def spell_handler_name(spell_name: str) -> str:
        return "spell." + str(spell_name or "").strip().lower().replace(" ", "_")

    @staticmethod
    def find_spell(spell_registry, spell_name: str):
        if spell_registry is None:
            return None
        want_handler = _FightUtil.spell_handler_name(spell_name)
        for spell in spell_registry.all_spells():
            handler_id = str(getattr(spell, "handler_id", "") or "").strip().lower()
            name = str(getattr(spell, "name", "") or "").strip().lower()
            if handler_id == want_handler or name == str(spell_name or "").strip().lower():
                return spell
        return None


class _RandomNumberGenerator:
    def number_range(self, start: int, end: int) -> int:
        return int(start)

    def number_percent(self) -> int:
        return 1


for package_name in ("api", "area", "combat", "game", "interp", "item", "player", "server", "skill", "util"):
    _stub_package(package_name)


_stub_package("interp.commands")


_ensure_injector()


_stub_module("server.LoggerFactory", LoggerFactory=_LoggerFactory)


_stub_module("api.CharacterApi", CharacterApi=_CharacterApi)


_stub_module("api.ItemApi", ItemApi=_ItemApi)


_stub_module("api.MovementApi", MovementApi=SimpleNamespace())


_stub_module("util.CommunicationsUtil", CommunicationsUtil=_CommunicationsUtil)


_stub_module("util.FightUtil", FightUtil=_FightUtil)


_stub_module("util.MovementUtil", MovementUtil=SimpleNamespace())


_stub_module("util.MobileUtil", MobileUtil=SimpleNamespace())


_effect_handler = SimpleNamespace(apply_item_effects=lambda *_args, **_kwargs: None, remove_item_effects=lambda *_args, **_kwargs: None,
                                  affect_strip=lambda *_args: None)


_stub_module("util.EffectUtil", EffectUtil=SimpleNamespace(handler=lambda: _effect_handler, apply_item_effects=_effect_handler.apply_item_effects, remove_item_effects=_effect_handler.remove_item_effects))


_stub_module("util.ItemUtil", ItemUtil=_ItemUtil)


_stub_module("item.ItemFactory", ItemFactory=SimpleNamespace(create=_ItemUtil.create_object))


_stub_module(
    "util.PlayerUtil",
    PlayerUtil=SimpleNamespace(
        get_target=lambda _character, wanted, room: next(
            (
                entity
                for entity in list(getattr(room, "characters", {}).values()) + list(getattr(room, "mobiles", {}).values())
                if str(getattr(entity, "name", "") or "").lower().startswith(str(wanted or "").strip().lower())
            ),
            None,
        )
        if room is not None and str(wanted or "").strip()
        else None
    ),
)


_stub_module("util.SkillUtil", SkillUtil=_load_module("object_skill_util", "util/SkillUtil.py").SkillUtil)


_stub_module("skill.Ability", Ability=SimpleNamespace(check_improve=lambda *_args, **_kwargs: None))


_stub_module("game.RandomNumberGenerator", RandomNumberGenerator=_RandomNumberGenerator)


_stub_module("game.RegistryService", RegistryService=object)


_stub_module("game.WeatherHandler", WeatherHandler=object)


_stub_module("interp.Context", Context=_Context)


_stub_module("item.Item", Item=object)


_stub_module("player.Character", Character=object)


_stub_module("combat.CombatHandler", FightHandler=object)


_stub_module("skill.SpellContext", SpellContext=object)


_stub_module("api.SpellApi", SpellApi=_SpellApi)


_load_module("util.GenericUtil", "util/GenericUtil.py")


GamePayload = _load_module("game.GamePayload", "game/GamePayload.py").GamePayload


_load_module("interp.HelpEntry", "interp/HelpEntry.py")


_load_module("interp.InterpView", "interp/InterpView.py")


_load_module("game.action", "game/action/__init__.py")


Item = _load_module("item.Item", "item/Item.py").Item


Equipped = _load_module("game.Equipped", "game/Equipped.py").Equipped


CarryItemApi = _load_module("object_carry_item_api", "api/ItemApi.py").ItemApi


_ItemApi.carried_count = staticmethod(CarryItemApi.carried_count)


_ItemApi.carried_weight = staticmethod(CarryItemApi.carried_weight)


with patch.dict(sys.modules, {"mobile.Mobile": SimpleNamespace(Mobile=type("ClanMobile", (), {}))}):
    ClanCharacterApi = _load_module("object_clan_character_api", "api/CharacterApi.py").CharacterApi


_CharacterApi.is_clan = staticmethod(ClanCharacterApi.is_clan)


_load_module("skill.SpellContext", "skill/SpellContext.py")


_load_module("util.InterpUtil", "util/InterpUtil.py")


Shop = _load_module("area.Shop", "area/Shop.py").Shop


InterpApi = _load_module("api.InterpApi", "api/InterpApi.py").InterpApi


Object = _load_module("interp.commands.Object", "interp/commands/Object.py").Object


def _snake(text: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", str(text or "")).lower()


class _Command:
    def __init__(self, payload: dict):
        self.name = payload["name"]
        self.payload = GamePayload(
            to_char={_snake(key): value for key, value in (payload.get("payload", {}).get("toChar", {}) or {}).items()},
            to_room={_snake(key): value for key, value in (payload.get("payload", {}).get("toRoom", {}) or {}).items()},
            to_victim={_snake(key): value for key, value in (payload.get("payload", {}).get("toVictim", {}) or {}).items()},
            to_wiznet={_snake(key): value for key, value in (payload.get("payload", {}).get("toWiznet", {}) or {}).items()},
        )
        self.guards = []
        for entry in list(payload.get("guards", []) or []):
            self.guards.append(
                {
                    "predicate": entry["predicate"],
                    "channel": str(entry.get("channel", "") or "").strip(),
                    "message_key": _snake(entry.get("messageKey", "")),
                    "fallback": str(entry.get("fallback", "") or ""),
                    "token_factory": str(entry.get("tokenFactory", "") or "").strip(),
                }
            )

    def render_message(self, channel: str, key: str, fallback: str = "", **values) -> str:
        return self.payload.render(channel, key, fallback=fallback, **values)


def _load_command(name: str):
    with open(COMMANDS_PATH, "r", encoding="utf-8") as handle:
        commands = json.load(handle)
    for entry in commands:
        if entry.get("name") == name:
            payload = deepcopy(entry)
            return _Command(payload)
    raise KeyError(name)


class _Item(SimpleNamespace):
    owner = None
    extra_flags = 0
    def __init__(self, **kwargs):
        kwargs.setdefault("contains", [])
        super().__init__(**kwargs)


class _Room(SimpleNamespace):
    def people(self):
        return list(getattr(self, "characters", {}).values()) + list(getattr(self, "mobiles", {}).values())

    def __init__(self, **kwargs):
        kwargs.setdefault("room_flags", 0)
        kwargs.setdefault("characters", {})
        kwargs.setdefault("mobiles", {})
        super().__init__(**kwargs)
        for item in self.contents.values():
            if item is not None and not hasattr(item, "item_type"):
                item.item_type = "ITEM_TRASH"
        for mobile in list(getattr(self, "mobiles", {}).values()):
            for item in list(getattr(mobile, "inventory", []) or []):
                if item is not None and not hasattr(item, "item_type"):
                    item.item_type = "ITEM_WEAPON"

    def add_item_to_room(self, item):
        self.contents[item.id] = item

    def remove_item_from_room(self, item):
        self.contents.pop(item.id, None)

    def find_room_item(self, wanted):
        query = str(wanted or "").strip().lower()
        for item in list(getattr(self, "contents", {}).values()):
            name = str(getattr(item, "name", "") or "").lower()
            if name == query or name.startswith(query):
                return item
        return None

    def player_targets(self, character):
        return [ch for ch in list(getattr(self, "characters", {}).values()) if getattr(ch, "id", None) != getattr(character, "id", None)]

    def to_not_victim(self, victim):
        return [ch for ch in list(getattr(self, "characters", {}).values()) if getattr(ch, "id", None) != getattr(victim, "id", None)]


class _Container(SimpleNamespace):
    owner = None
    value1 = 0
    def __init__(self, **kwargs):
        kwargs.setdefault("contains", [])
        kwargs.setdefault("weight", 0)
        kwargs.setdefault("value4", "100")
        super().__init__(**kwargs)
        for item in self.contains:
            if item is not None and not hasattr(item, "item_type"):
                item.item_type = "ITEM_TRASH"

    def find_contained_item(self, wanted):
        query = str(wanted or "").strip().lower()
        for item in list(getattr(self, "contains", []) or []):
            name = str(getattr(item, "name", "") or "").lower()
            if name == query or name.startswith(query):
                return item
        return None

    def remove_contained_item(self, item):
        self.contains.remove(item)


class ObjectGetDynamicCommandsFixture(Fixture):

    def _commands(self, room, *, shop_registry=None, weather_handler=None, skill_registry=None, spell_registry=None, spell_api=None, fight_handler=None, item_registry=None):
        room_registry = SimpleNamespace(all_rooms=lambda: [room], get_or_none=lambda **kwargs: room if kwargs.get('id') == room.id else None, get=lambda **kwargs: room if kwargs.get('id') == room.id else None)
        registry_service = SimpleNamespace(interp_registry=SimpleNamespace(get=lambda **kwargs: _load_command(kwargs['name'])), room_registry=room_registry, character_registry=SimpleNamespace(playing={}, register=Mock()), item_registry=item_registry or SimpleNamespace(get_or_none=lambda **_kwargs: None, all_items=lambda: []), mobile_registry=SimpleNamespace(), shop_registry=shop_registry or SimpleNamespace(find_by_keeper_vnum=lambda _keeper_vnum: None), skill_registry=skill_registry or SimpleNamespace(get_or_none=lambda **_kwargs: None), spell_registry=spell_registry or SimpleNamespace(get_or_none=lambda **_kwargs: None, all_spells=lambda: []))
        enum_provider = SimpleNamespace(get=lambda _name: _enum_like(OBJ_VNUM_SCHOOL_BANNER=SimpleNamespace(value=3716), OBJ_VNUM_SCHOOL_DAGGER=SimpleNamespace(value=3701), OBJ_VNUM_SCHOOL_HELMET=SimpleNamespace(value=3706), OBJ_VNUM_SCHOOL_SHIELD=SimpleNamespace(value=3704), OBJ_VNUM_SCHOOL_VEST=SimpleNamespace(value=3703)) if _name == 'wellKnownObjectVnums' else SimpleNamespace())
        commands = Object(registry_service=registry_service, enum_provider=enum_provider, interp_api=InterpApi(), weather_handler=weather_handler, spell_api=spell_api or SimpleNamespace(), fight_handler=fight_handler or SimpleNamespace(is_safe=lambda *_args, **_kwargs: (False, ''), is_safe_spell=lambda *_args, **_kwargs: False, check_killer=lambda *_args: {}, multi_hit=lambda *_args, **_kwargs: {}, build_round_payload=lambda *_args: {}, character_service=SimpleNamespace(queue_save_character=lambda _character: True)), effect_handler=_effect_handler)
        commands.item_types = _enum_like(ITEM_WEAPON=SimpleNamespace(value=5))
        commands.item_flags = _enum_like(ITEM_INVENTORY=SimpleNamespace(value=1), ITEM_HAD_TIMER=SimpleNamespace(value=2), ITEM_SELL_EXTRACT=SimpleNamespace(value=4), ITEM_NOREMOVE=SimpleNamespace(value=8), ITEM_BLESS=SimpleNamespace(value=16), ITEM_BURN_PROOF=SimpleNamespace(value=32), ITEM_MELT_DROP=SimpleNamespace(value=64))
        commands.weapon_type = SimpleNamespace(WEAPON_FLAMING=SimpleNamespace(value=1), WEAPON_FROST=SimpleNamespace(value=2), WEAPON_VAMPIRIC=SimpleNamespace(value=4), WEAPON_SHARP=SimpleNamespace(value=8), WEAPON_VORPAL=SimpleNamespace(value=16), WEAPON_SHOCKING=SimpleNamespace(value=64), WEAPON_POISON=SimpleNamespace(value=128))
        commands.act_bits = SimpleNamespace(ACT_IS_CHANGER=SimpleNamespace(value=1), ACT_IS_HEALER=SimpleNamespace(value=2))
        commands.PlayerActBits = SimpleNamespace(PLR_THIEF=SimpleNamespace(value=1 << 25))
        commands.GameParameters = SimpleNamespace(MAX_LEVEL=SimpleNamespace(value=60), PULSE_VIOLENCE=SimpleNamespace(value=12))
        commands.room_flags = SimpleNamespace(ROOM_PET_SHOP=SimpleNamespace(value=1))
        commands.wear_flags = _enum_like(ITEM_TAKE=SimpleNamespace(value=1 << 0), ITEM_WEAR_BODY=SimpleNamespace(value=1 << 0), ITEM_WIELD=SimpleNamespace(value=1 << 1), ITEM_HOLD=SimpleNamespace(value=1 << 2), ITEM_WEAR_SHIELD=SimpleNamespace(value=1 << 3), ITEM_WEAR_HEAD=SimpleNamespace(value=1 << 4))
        return commands

    @staticmethod
    def _build_shop(*, keeper='100', profit_buy=120, profit_sell=50):
        return Shop(id=f'shop-{keeper}', area_id='area-1', comment='', keeper=int(keeper), buy_type0=5, buy_type1=0, buy_type2=0, buy_type3=0, buy_type4=0, profit_buy=profit_buy, profit_sell=profit_sell, open_hour=0, close_hour=23)

    @staticmethod
    def _build_character(*items, is_immortal=False, is_npc=False, name='Tester', level=10, max_items=10, max_weight=100, sex='male', act=0, skills=None, fighting=None):
        inventory = list(items)
        for item in inventory:
            if item is not None and (not hasattr(item, 'item_type')):
                item.item_type = 'ITEM_TRASH'
        character = SimpleNamespace(id=f'{name.lower()}-id', name=name, short_description=name if is_npc else '', room_id='room-1', loot=inventory, gold=0, silver=0, level=level, is_immortal=is_immortal, is_npc=is_npc, sex=sex, status_flags=SimpleNamespace(act=act, pulse_wait=0, pulse_daze=0, drunk=0), character_attributes=SimpleNamespace(max_items=max_items, max_weight=max_weight), character_class=SimpleNamespace(name='mage', weapon='OBJ_VNUM_SCHOOL_DAGGER'), equipped=Equipped(), skills=list(skills or []), fighting=fighting, master=None)

        def _find_inventory_item(wanted):
            query = str(wanted or '').strip().lower()
            for item in inventory:
                name = str(getattr(item, 'name', '') or '').lower()
                if name == query or name.startswith(query):
                    return item
            return None

        def _add_item(item):
            inventory.append(item)

        def _remove_item(item):
            inventory.remove(item)

        def _carry_count():
            return len(inventory)

        def _carry_weight():
            item_weight = sum((int(getattr(item, 'weight', 0) or 0) for item in inventory))
            coin_weight = int(int(getattr(character, 'silver', 0) or 0) / 10 + int(getattr(character, 'gold', 0) or 0) * 2 / 5)
            return item_weight + coin_weight

        def _max_items():
            return int(getattr(character.character_attributes, 'max_items', 0) or 0)

        def _max_weight():
            return int(getattr(character.character_attributes, 'max_weight', 0) or 0)
        character.find_inventory_item = _find_inventory_item
        character.find_owned_item = _find_inventory_item
        character.add_item = _add_item
        character.remove_item = _remove_item
        character.carry_count = _carry_count
        character.carry_weight = _carry_weight
        character.max_items = _max_items
        character.max_weight = _max_weight
        character.skill_level = lambda wanted: next((entry.get('level', 1) for entry in character.skills if entry.get('name') == wanted), 1)
        character.size_value = lambda: 2
        character.large_size_value = lambda: 3
        character.ensure_equipped = lambda: character.equipped
        character.equip_item = lambda item, slot: Equipped.equip_item(character, item, slot)
        character.equipped_slot_of = lambda item: character.equipped.slot_of(item)
        character.unequip_item = lambda slot: Equipped.unequip_item(character, slot)
        character.owned_items = lambda: list(character.loot or []) + [item for item in getattr(character.equipped, '__dict__', {}).values() if item is not None]
        return character

    @staticmethod
    def _build_context(raw, room, character, command_name='get'):
        return _Context(player_handler=lambda: SimpleNamespace(communications_commands=SimpleNamespace(do_yell=lambda _context: {})), character=character, result=raw, parameters=raw.split(), room=room, command=_load_command(command_name), done=False)

    @staticmethod
    def _outfit_proto(item_id: str, vnum: str, name: str, short: str, item_type: str, wear_flags: int):
        return SimpleNamespace(id=f'proto-{item_id}', vnum=vnum, name=name, short_description=short, item_type=item_type, wear_flags=wear_flags, level=0, weight=1, extra_flags=0, value2='0', weapon_too_heavy=lambda _character: False, is_two_handed_weapon=lambda: False, weapon_skill_feedback_key=lambda _character: '', can_remove=lambda _item_flags: True)
