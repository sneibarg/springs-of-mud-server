from tests.support.isolation import module_replacements
from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import importlib.util
import ast
import json
import re
import sys
import types
import unittest
from enum import IntEnum
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = REPO_ROOT


SRC = ROOT / "src"


def _module(name: str, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


from item.ItemFactory import ItemFactory
from util.DisplayUtil import RecipientText
from util.InterpUtil import InterpUtil


class _CharacterApi:
    @staticmethod
    def current_stat(entity, name):
        return max(3, min(25, getattr(entity.character_attributes, name)))

    @staticmethod
    def is_npc(entity):
        return bool(getattr(entity, "is_npc", False))

    @staticmethod
    def is_same_group(left, right):
        return (getattr(left, 'leader', None) or left) is (getattr(right, 'leader', None) or right)


class _Item:
    @staticmethod
    def short(item):
        return str(getattr(item, "short_description", "") or getattr(item, "name", "something"))


class _Logger:
    def error(self, *_args, **_kwargs):
        return None


class _LoggerFactory:
    @staticmethod
    def get_logger(_name):
        return _Logger()


def _load_spell_api():
    module_name = '_test_spell_api_module'
    replacements = {'api': _module('api'), 'api.GameApi': _module('api.GameApi', GameApi=SimpleNamespace()), 'api.CharacterApi': _module('api.CharacterApi', CharacterApi=_CharacterApi), 'api.InterpApi': _module('api.InterpApi', InterpApi=object), 'item.EffectHandler': _module('item.EffectHandler', EffectHandler=object), 'item.Item': _module('item.Item', Item=_Item), 'item.Effect': _module('item.Effect', Effect=object), 'util': _module('util'), 'util.ElementalExposure': _module('util.ElementalExposure', ElementalExposure=object), 'util.DisplayUtil': _module('util.DisplayUtil', RecipientText=RecipientText, DisplayUtil=SimpleNamespace(has_player_controller=lambda entity: not _CharacterApi.is_npc(entity), combat_act=lambda *_args, **_kwargs: [], display_effect_message=lambda message: str(message or '').strip(), entity_name=lambda entity, is_npc: str(getattr(entity, 'name', 'someone') or 'someone'), visible_tokens=lambda entities, observer, room: {key: str(getattr(entity, 'name', 'someone')) if observer is not None and _CharacterApi.can_see(observer, entity, room) else 'someone' for key, entity in entities.items()}, room_text=lambda text, render, room: text, room_listeners=lambda actor, room: [listener for listener in room.player_targets(actor) if _CharacterApi.position_value(listener) >= _CharacterApi.pos_value('POS_RESTING')])), 'util.GenericUtil': _module('util.GenericUtil', GenericUtil=SimpleNamespace(camel_to_snake_case=lambda dictionary: _camel_to_snake_case(dictionary), to_int=lambda value, default=0: int(value or default), trunc_div=lambda a, b: abs(a) // abs(b) * (-1 if (a < 0) != (b < 0) else 1))), 'util.FightUtil': _module('util.FightUtil', FightUtil=SimpleNamespace(spell_handler_name=lambda name: f"spell.{name.replace(' ', '_')}")), 'util.EffectUtil': _module('util.EffectUtil', EffectUtil=SimpleNamespace(handler=lambda: Mock())), 'util.ItemUtil': _module('util.ItemUtil', ItemUtil=SimpleNamespace()), 'util.PlayerUtil': _module('util.PlayerUtil', PlayerUtil=SimpleNamespace()), 'server.LoggerFactory': _module('server.LoggerFactory', LoggerFactory=_LoggerFactory), 'skill.SpellContext': _module('skill.SpellContext', SpellContext=object), 'skill.SpellSpeech': _module('skill.SpellSpeech', SpellSpeech=SimpleNamespace(utterance=lambda *_args, **_kwargs: '')), 'skill.Ability': _module('skill.Ability', Ability=SimpleNamespace(check_improve=Mock()))}
    scan_spec = importlib.util.spec_from_file_location('util.ScanUtil', SRC / 'util' / 'ScanUtil.py')
    scan_module = importlib.util.module_from_spec(scan_spec)
    replacements['util.ScanUtil'] = scan_module
    replacements['util.InterpUtil'] = _module('util.InterpUtil', InterpUtil=InterpUtil)
    with module_replacements(replacements):
        scan_spec.loader.exec_module(scan_module)
        spec = importlib.util.spec_from_file_location(module_name, SRC / 'api' / 'SpellApi.py')
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module.SpellApi


SpellApi = _load_spell_api()


def _camel_to_snake_case(dictionary):
    def convert(key: str) -> str:
        s1 = re.sub("(.)([A-Z][a-z]+)", r"\1_\2", str(key))
        return re.sub("([a-z0-9])([A-Z])", r"\1_\2", s1).lower()

    return {convert(key): value for key, value in (dictionary or {}).items()}


def _load_spell_class():
    replacements = {'api.CharacterApi': _module('api.CharacterApi', CharacterApi=_CharacterApi), 'game.RandomNumberGenerator': _module('game.RandomNumberGenerator', RandomNumberGenerator=lambda: SimpleNamespace()), 'player.Character': _module('player.Character', Character=object), 'player.CharacterAdvancement': _module('player.CharacterAdvancement', CharacterAdvancement=object), 'server.LoggerFactory': _module('server.LoggerFactory', LoggerFactory=_LoggerFactory), 'util.GenericUtil': _module('util.GenericUtil', GenericUtil=SimpleNamespace(camel_to_snake_case=_camel_to_snake_case, to_int=lambda value, default=0: int(value or default))), 'item.Effect': _module('item.Effect', Effect=SimpleNamespace(from_json=lambda value: value))}
    loaded = []
    with module_replacements(replacements):
        for name, relative in [('game.GamePayload', 'game/GamePayload.py'), ('skill.Ability', 'skill/Ability.py'), ('skill.Spell', 'skill/Spell.py')]:
            spec = importlib.util.spec_from_file_location(name, SRC / relative)
            module = importlib.util.module_from_spec(spec)
            assert spec.loader is not None
            sys.modules[name] = module
            loaded.append(name)
            spec.loader.exec_module(module)
        return sys.modules['skill.Spell'].Spell


Spell = _load_spell_class()


class _Spell:
    name = "haste"


class SpellAffectPayloadMessagesFixture(Fixture):
    pass


class TableDamageSpellsFixture(Fixture):

    @classmethod
    def setUpClass(cls):
        replacements = {'api.CharacterApi': _module('api.CharacterApi', CharacterApi=_CharacterApi), 'util.DisplayUtil': _module('util.DisplayUtil', DisplayUtil=SpellApi.send.__globals__['DisplayUtil'])}
        with patch.dict(sys.modules, replacements):
            spec = importlib.util.spec_from_file_location('_table_spell_context', SRC / 'skill/SpellContext.py')
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            cls.Context = module.SpellContext
        cls.documents = {d['name']: d for d in json.loads((ROOT / 'resources/collections/SOMDB.Spells.json').read_text(encoding='utf-8'))}
        data = json.loads((ROOT / 'resources/collections/SOMDB.GameData.json').read_text(encoding='utf-8'))[0]
        cls.enums = {name: IntEnum(name, values) for name, values in data['enums'].items()}
        cls.item_table = data['itemTable']
        position_base = type('_PositionBase', (), {'is_set': staticmethod(lambda raw, bit: bool(int(raw) & int(bit)))})
        with patch.dict(sys.modules, {'api.GameApi': _module('api.GameApi', GameApi=position_base), 'mobile.Mobile': _module('mobile.Mobile', Mobile=type('_PositionMobile', (), {})), 'player.Character': _module('player.Character', Character=object), 'game.RandomNumberGenerator': _module('game.RandomNumberGenerator', RandomNumberGenerator=lambda: SimpleNamespace()), 'util.GenericUtil': _module('util.GenericUtil', GenericUtil=SpellApi.eval_int.__globals__['GenericUtil'])}):
            spec = importlib.util.spec_from_file_location('_sleep_character_api', SRC / 'api/CharacterApi.py')
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            cls.PositionApi = module.CharacterApi
            cls.PositionApi.positions = cls.enums['positions']
            cls.PositionApi.is_npc = staticmethod(_CharacterApi.is_npc)
        with patch.dict(sys.modules, {'item.Item': _module('item.Item', Item=_Item)}):
            spec = importlib.util.spec_from_file_location('_spell_equipped', SRC / 'game/Equipped.py')
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            cls.Equipped = module.Equipped
        with patch.dict(sys.modules, {'api.CharacterApi': _module('api.CharacterApi', CharacterApi=_CharacterApi), 'area.Exit': _module('area.Exit', Exit=SimpleNamespace(DIRECTION_NAMES=('north', 'east', 'south', 'west', 'up', 'down'))), 'mobile.Mobile': _module('mobile.Mobile', Mobile=object), 'item.ExtraDescriptionData': _module('item.ExtraDescriptionData', ExtraDescriptionData=object), 'util.PlayerUtil': _module('util.PlayerUtil', PlayerUtil=object), 'util.GenericUtil': _module('util.GenericUtil', GenericUtil=SpellApi.eval_int.__globals__['GenericUtil'])}):
            spec = importlib.util.spec_from_file_location('_spell_travel_room', SRC / 'area/Room.py')
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            cls.TravelRoom = module.Room
        with patch.dict(sys.modules, {'api.CharacterApi': _module('api.CharacterApi', CharacterApi=_CharacterApi), 'util.GenericUtil': _module('util.GenericUtil', GenericUtil=SpellApi.eval_int.__globals__['GenericUtil'])}):
            spec = importlib.util.spec_from_file_location('_spell_advancement', SRC / 'player/CharacterAdvancement.py')
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            cls.advancement_module = module

    def setUp(self):
        self.effects = Mock()
        self.api = SpellApi(self.effects, Mock())
        self.api._queue_apply_affect_messages = Mock()
        self.api._queue_damage_payload = Mock()
        self.fight = SimpleNamespace(damage=Mock(return_value={}), _check_immunity=Mock(return_value='IS_NORMAL'))
        self.api._fight_handler = Mock(return_value=self.fight)
        self.api._effect_active = Mock(return_value=False)
        self.api.saves_spell = Mock(return_value=False)
        self.victim = SimpleNamespace(id='target', name='Target')
        self.enterContext(patch.object(_CharacterApi, 'is_awake', side_effect=self.PositionApi.is_awake, create=True))
        self.enterContext(patch.object(_CharacterApi, 'set_position', side_effect=self.PositionApi.set_position, create=True))
        self.enterContext(patch.object(_CharacterApi, 'pos_value', side_effect=self.PositionApi.pos_value, create=True))
        self.enterContext(patch.object(_CharacterApi, 'position_value', side_effect=self.PositionApi.position_value, create=True))
        self.enterContext(patch.object(_CharacterApi, 'is_immortal', return_value=False, create=True))
        self.enterContext(patch.object(_CharacterApi, 'can_see', return_value=True, create=True))

    def context(self, name, level):
        document = dict(self.documents[name], levelByClass={}, ratingByClass={})
        spell = Spell.from_json(document)
        registry = SimpleNamespace(all_spells=lambda: [Spell.from_json(dict(self.documents[name], levelByClass={}, ratingByClass={})) for name in ('blindness', 'curse', 'bless', 'frenzy')])
        registries = SimpleNamespace(spell_registry=registry, room_registry=SimpleNamespace(all_rooms=lambda: [], get_or_none=lambda **_: None))
        return self.Context(actor=SimpleNamespace(id='caster', level=level), spell=spell, handler=SimpleNamespace(spell_api=self.api, registry_service=registries), room=SimpleNamespace(characters={}, mobiles={}), target=self.victim, cast_level=level)

    def game_api(self):

        def flags_to_int(value):
            try:
                return int(value or 0)
            except ValueError:
                return sum((1 << ord(c) - ord('A') for c in str(value)))
        return SimpleNamespace(get_enum=self.enums.get, item_table_map=lambda: self.item_table, flags_to_int=flags_to_int, is_set=lambda v, bit: bool(int(v) & int(bit)), flags_to_letters=str, unset_bit=lambda v, bit: int(v) & ~int(bit))

    def guard_context(self, name, level=20):
        ctx = self.room_context(name, level)
        for entity in (ctx.actor, ctx.victim):
            entity.level = level
            entity.is_npc = False
            entity.master = entity.leader = None
            entity.sex = '1'
            entity.effects = []
            entity.status_flags = SimpleNamespace(affected_by=0, act=0, off=0, imm=0, invis_level=0)
            entity.status_flags.assign_bitfield = lambda field, value, owner=entity: setattr(owner.status_flags, field, value)
            if name in ('sleep', 'calm'):
                self.PositionApi.set_position(entity, 'POS_STANDING')
        self.enterContext(patch.dict(SpellApi.character_flag.__globals__, GameApi=self.game_api()))
        self.enterContext(patch.object(SpellApi.is_affected.__globals__['CharacterApi'], 'get_enum', side_effect=self.enums.get, create=True))
        self.enterContext(patch.object(SpellApi.is_affected.__globals__['CharacterApi'], 'is_affected_by_name', side_effect=lambda entity, enums, flag: bool(int(entity.status_flags.affected_by) & int(enums[flag])), create=True))
        self.api._effect_active = SpellApi._effect_active.__get__(self.api)
        self.fight.is_safe = Mock(return_value=(False, ''))
        self.api._room_flag = Mock(return_value=False)
        return ctx

    def live_sleep_context(self):
        return self.live_effect_context('sleep')

    def object_context(self, name, level=20):
        from tests.support.runtime.effect_util_affects import _load_effect_runtime, EffectUtil as RealEffects
        Handler, Effect, Generic, _ = _load_effect_runtime()
        ctx, room, destination, rooms = self.travel_context(name, level)
        self.api.effect_handler = Handler(SimpleNamespace(get=self.enums.get))
        self.enterContext(patch.dict(SpellApi.eval_int.__globals__, GenericUtil=Generic, EffectUtil=RealEffects))
        game = self.game_api()
        game.set_bit = lambda raw, bit: int(raw) | int(bit)
        game.flags_to_letters = lambda raw: ''.join((chr(ord('A') + bit) for bit in range(26) if raw & 1 << bit))
        game.liquids_map = lambda: {'water': {'color': 'clear', 'affect': [0, 1, 10, 0, 16]}, 'beer': {'color': 'amber'}}
        self.enterContext(patch.dict(SpellApi.eval_int.__globals__, GameApi=game))
        with patch.dict(sys.modules, {'interp.Command': _module('interp.Command', Command=object), 'interp.InterpView': _module('interp.InterpView', InterpView=object), 'interp.Context': _module('interp.Context', Context=object), 'server.LoggerFactory': _module('server.LoggerFactory', LoggerFactory=_LoggerFactory), 'api.CharacterApi': _module('api.CharacterApi', CharacterApi=_CharacterApi), 'api.GameApi': _module('api.GameApi', GameApi=game), 'player.Character': _module('player.Character', Character=object), 'item.ExtraDescriptionData': _module('item.ExtraDescriptionData', ExtraDescriptionData=object), 'item.Effect': _module('item.Effect', Effect=Effect), 'util.GenericUtil': _module('util.GenericUtil', GenericUtil=Generic)}):
            loaded = {}
            for mod, path in [('util.InterpUtil', 'util/InterpUtil.py'), ('util.LookupUtil', 'util/LookupUtil.py'), ('item.Item', 'item/Item.py')]:
                spec = importlib.util.spec_from_file_location(mod, SRC / path)
                module = importlib.util.module_from_spec(spec)
                loaded[mod] = module
                sys.modules[mod] = module
                spec.loader.exec_module(module)
        self.enterContext(patch.dict(sys.modules, loaded))
        RealItem = loaded['item.Item'].Item
        self.enterContext(patch.object(SpellApi.find_carried_object.__globals__['ItemApi'], 'can_see_object', return_value=True, create=True))

        def item(item_name='ring', kind='armor', **extras):
            args = dict(id=item_name, area_id='', vnum='900', name=item_name, short_description=item_name, long_description='', material='metal', item_type=kind, extra_flags='', wear_flags='', value0='0', value1='0', value2='0', value3='0', value4='0', condition='100', level=10, weight=25, cost=100, affect_data=[], contains=[], effects=[], enchanted=False)
            args.update(extras)
            return RealItem(**args)
        ctx.actor.owned_items = lambda: list(ctx.actor.loot) + [v for v in ctx.actor.equipped.__dict__.values() if v is not None]
        ctx.actor.equipped_slot_of = ctx.actor.equipped.slot_of
        obj = item()
        ctx.actor.loot.append(obj)
        ctx.set_target(obj)
        ctx.actor.his_her = lambda: 'his'
        self.PositionApi.set_position(ctx.actor, 'POS_STANDING')
        tree = ast.parse((SRC / 'combat/CombatHandler.py').read_text())
        fight_class = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'FightHandler'))
        methods = [n for n in fight_class.body if isinstance(n, ast.FunctionDef) and n.name in ('update_pos', '_set_position')]
        isolated = ast.Module(body=[ast.ClassDef(name='PositionRecovery', bases=[], keywords=[], body=methods, decorator_list=[])], type_ignores=[])
        namespace = dict(GenericUtil=Generic, CharacterApi=_CharacterApi, FightUtil=SimpleNamespace(entity_position_value=self.PositionApi.position_value))
        exec(compile(ast.fix_missing_locations(isolated), str(SRC / 'combat/CombatHandler.py'), 'exec'), namespace)
        recovery = namespace['PositionRecovery']()
        recovery.PositionsEnum = self.enums['positions']
        self.fight.update_pos = Mock(side_effect=recovery.update_pos)
        self.enterContext(patch.object(SpellApi.create_object.__globals__['ItemFactory'], 'create', side_effect=lambda prototype: item('created-' + str(len(room.contents) + len(ctx.actor.loot)), kind=getattr(prototype, 'item_type', 'container')), create=True))
        return (ctx, obj, item, Effect, room, destination)

    def travel_context(self, name, level=40):
        ctx = self.guard_context(name, level)
        del self.api._find_room_for_entity
        source = self.TravelRoom(id='source', vnum='100', area_id='area1')
        destination = self.TravelRoom(id='destination', vnum='200', area_id='area2')
        rooms = [source, destination]
        for entity, room in ((ctx.actor, source), (ctx.victim, destination)):
            entity.room_id, entity.area_id = (room.id, room.area_id)
            entity.guild = ''
            entity.trust = 0
            entity.fighting = None
            entity.movement = 81
            entity.equipped = self.Equipped()
            entity.loot = []
            room.add_player_to_room(entity)
        ctx.victim.level = 20
        ctx.victim.vnum = '1'
        for room in rooms:
            observer = self.effect_room_member(room.id + '-observer')
            observer.loot = []
            observer.room_id, observer.area_id = (room.id, room.area_id)
            room.add_player_to_room(observer)

        def get_room(**kwargs):
            return next((r for r in rooms if all((str(getattr(r, k)) == str(v) for k, v in kwargs.items()))), None)
        registry = SimpleNamespace(all_rooms=lambda: rooms, get_or_none=get_room)
        shops = SimpleNamespace(find_by_keeper_vnum=Mock(return_value=None))
        prototype = SimpleNamespace(vnum='25', name='portal')
        ctx.handler.registry_service.room_registry = registry
        ctx.handler.registry_service.shop_registry = shops
        ctx.handler.registry_service.item_registry = SimpleNamespace(get_or_none=lambda **kw: prototype if kw.get('vnum') == '25' else None)
        ctx.room = source
        ctx.target_name = 'Target'
        ctx.aliases['room'] = source
        self.api._find_world_character = Mock(return_value=ctx.victim)
        self.api._room_flag = SpellApi._room_flag.__get__(self.api)
        self.enterContext(patch.object(_CharacterApi, 'get_enum', side_effect=self.enums.get, create=True))
        self.enterContext(patch.object(_CharacterApi, 'enum_bit', side_effect=lambda enum, name: int(enum[name]), create=True))
        self.enterContext(patch.object(_CharacterApi, 'is_set', side_effect=lambda raw, bit: bool(int(raw) & int(bit)), create=True))
        self.enterContext(patch.object(_CharacterApi, 'is_clan', side_effect=self.PositionApi.is_clan, create=True))
        self.enterContext(patch.object(self.PositionApi, 'get_enum', side_effect=self.enums.get, create=True))
        self.enterContext(patch.object(self.PositionApi, 'flags_to_int', side_effect=self.game_api().flags_to_int, create=True))
        self.enterContext(patch.object(self.PositionApi, 'get_trust', side_effect=lambda e: getattr(e, 'trust', 0) or e.level))
        self.enterContext(patch.object(self.PositionApi, 'is_immortal', side_effect=lambda e: _CharacterApi.is_immortal(e)))
        self.enterContext(patch.object(_CharacterApi, 'can_see_room', side_effect=self.PositionApi.can_see_room, create=True))
        self.enterContext(patch.dict(sys.modules, {'game.Equipped': _module('game.Equipped', Equipped=self.Equipped)}))
        created = []

        def create(_prototype):
            portal = SimpleNamespace(id='portal-' + str(len(created)), name='a portal', short_description='a portal')
            created.append(portal)
            return portal
        self.enterContext(patch.object(SpellApi.create_portals.__globals__['ItemFactory'], 'create', side_effect=create, create=True))
        ctx.set_alias('created_portals', created)
        return (ctx, source, destination, rooms)

    def live_effect_context(self, name, level=20):
        from tests.support.runtime.effect_util_affects import _load_effect_runtime
        Handler, _Effect, Generic, _Rng = _load_effect_runtime()
        ctx = self.guard_context(name, level)
        for entity in (ctx.actor, ctx.victim):
            entity.hit_roll, entity.dam_roll = (10, 20)
            entity.fighting = None
            self.PositionApi.set_position(entity, 'POS_STANDING')
            entity.status_flags.assign_bitfield = lambda field, value, owner=entity: setattr(owner.status_flags, field, value)
        self.api.effect_handler = Handler(SimpleNamespace(get=self.enums.get))
        self.enterContext(patch.dict(sys.modules, {'util.GenericUtil': SimpleNamespace(GenericUtil=Generic)}))
        return ctx

    def effect_room_member(self, name, *, npc=False, level=20, leader=None):
        member = SimpleNamespace(id=name, name=name, is_npc=npc, level=level, leader=leader, equipped=None, character_attributes=SimpleNamespace(position=int(self.enums['positions'].POS_STANDING)), status_flags=SimpleNamespace(affected_by=0, act=0, imm=0, off=0, invis_level=0), effects=[], hit_roll=10, dam_roll=20, fighting=None)
        member.status_flags.assign_bitfield = lambda field, value: setattr(member.status_flags, field, value)
        self.PositionApi.set_position(member, 'POS_STANDING')
        return member

    def guard_object(self, name, kind='weapon', flags=0, weapon_flags=0):
        ctx = self.guard_context(name)
        item = SimpleNamespace(item_type=kind, name='Item', short_description='the item', extra_flags=flags, value4=weapon_flags, value3='0', level=40, effects=[])
        ctx.set_target(item)
        return (ctx, item)

    def room_context(self, name, level=8):
        ctx = self.context(name, level)
        ctx.actor.id = 'actor'
        ctx.actor.name = 'Caster'
        ctx.actor.hit = 101
        ctx.actor.movement = 55
        ctx.actor.character_attributes = SimpleNamespace(alignment=0, position=self.enums['positions'].POS_STANDING)
        ctx.victim.id = 'victim'
        ctx.victim.character_attributes = SimpleNamespace(alignment=0, position=self.enums['positions'].POS_STANDING)
        ctx.room = SimpleNamespace(area_id='area', characters={'actor': ctx.actor, 'victim': ctx.victim}, mobiles={})
        ctx.room.people_newest_first = lambda: list(reversed([*ctx.room.characters.values(), *ctx.room.mobiles.values()]))
        self.api._find_room_for_entity = Mock(return_value=ctx.room)
        self.fight.is_safe_spell = Mock(return_value=False)
        return ctx

    def heat_context(self, kind='armor', worn=True, flags=0, weight=10, level=12, flaming=False):
        ctx = self.room_context('heat metal', 20)
        victim = ctx.victim
        victim.level = 20
        victim.race = 'human'
        victim.character_class = SimpleNamespace(attr_prime=3)
        victim.character_attributes.dexterity = 10
        victim.status_flags = SimpleNamespace(imm=0)
        item = SimpleNamespace(id='item', name='Equipment', short_description='some equipment', item_type=kind, extra_flags=flags, level=level, weight=weight, value4=int(self.enums['weaponType'].WEAPON_FLAMING) if flaming else 0)
        item.can_remove = lambda item_flags: not bool(item.extra_flags & int(item_flags.ITEM_NOREMOVE))
        victim.inventory = [] if worn else [item]
        victim.equipped = SimpleNamespace(torso=item if worn else None)
        victim.owned_items = lambda: list(victim.inventory) + [v for v in vars(victim.equipped).values() if v is not None]
        victim.equipped_slot_of = lambda obj: 'torso' if victim.equipped.torso is obj else None

        def unequip(slot):
            obj = getattr(victim.equipped, slot)
            setattr(victim.equipped, slot, None)
            victim.inventory.append(obj)
            return obj
        victim.unequip_item = Mock(side_effect=unequip)
        victim.remove_item = lambda obj: victim.inventory.remove(obj)
        ctx.room.contents = {}
        ctx.room.add_item_to_room = lambda obj: ctx.room.contents.update({obj.id: obj})
        return (ctx, item)

    def run_heat(self, ctx, saved=False, initial_save=False):
        self.api.saves_spell = Mock(side_effect=[initial_save, False, saved])
        with patch.dict(SpellApi.heat_equipment.__globals__, GameApi=self.game_api()), patch.dict(sys.modules, {'game.Equipped': SimpleNamespace(Equipped=self.Equipped)}), patch.object(_CharacterApi, 'is_immortal', return_value=False, create=True), patch.object(_CharacterApi, 'get_max_train', return_value=18, create=True), patch('random.randint', side_effect=lambda low, high: high):
            return self.api.execute_lambdas(ctx)

    def chain_context(self, level, extras=()):
        ctx = self.context('chain lightning', level)
        ctx.actor.id = 'actor'
        ctx.actor.name = 'Caster'
        ctx.victim.id = 'target'
        ctx.room = SimpleNamespace(characters={p.id: p for p in [ctx.actor, ctx.victim, *extras]}, mobiles={})
        self.api._find_room_for_entity = Mock(return_value=ctx.room)
        self.fight.is_safe_spell = Mock(side_effect=lambda actor, victim, area: victim is actor or getattr(victim, 'protected', False))
        return ctx

    def drain_context(self, victim_level=20, self_target=False):
        ctx = self.context('energy drain', 25)
        ctx.actor.hit = 98
        ctx.actor.max_hit = 100
        ctx.actor.character_attributes = SimpleNamespace(alignment=-980)
        if self_target:
            ctx.set_target(ctx.actor)
        ctx.victim.level = victim_level
        ctx.victim.hit = 98 if self_target else 200
        ctx.victim.mana = 101
        ctx.victim.movement = 81
        ctx.victim.character_race = SimpleNamespace(class_mult=100)
        ctx.victim.character_attributes = SimpleNamespace(alignment=0 if self_target else 100, points=40, experience=200, accumulated_experience=victim_level * 1000 + 200, experience_per_level=1000)
        return ctx
