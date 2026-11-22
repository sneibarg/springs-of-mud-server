from tests.support.isolation import Fixture
import unittest
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from tests.support.runtime import runtime as fixtures
from tests.support.builders.mobiles import mobile_entity
from tests.support.runtime import runtime_factories as item_fixtures
from api.AreaApi import AreaApi
from api.CharacterApi import CharacterApi
from api.CommunicationsApi import CommunicationsApi
from api.GameApi import GameApi
from api.SkillApi import SkillApi
from api.SpellApi import SpellApi
from api.WizApi import WizApi
from area.Room import Room
from combat.CombatHandler import FightHandler
from combat.CombatRegistry import CombatRegistry
from tests.support.collections import load_collections
from game.WizHandler import WizHandler
from interp.CommandAccess import CommandAccess
from interp.InterpHandler import InterpHandler
from interp.commands.Communications import Communications
from interp.commands.Info import Info
from interp.commands.Movement import Movement
from interp.commands.Object import Object
from interp.commands.Wiz import Wiz
from item.Effect import Effect
from item.EffectHandler import EffectHandler
from mobile.Dice import Dice
from mobile.ArmorClass import ArmorClass
from mobile.MobileFactory import MobileFactory
from mobile.MobileHandler import MobileHandler
from mobile.PetSnapshot import restore_pet, snapshot_pet
from player.CharacterRegistry import CharacterRegistry
from player.PlayerHandler import PlayerHandler
from server.connection.ConnectionManager import ConnectionManager
from server.handlers.ConnectionHandler import ConnectionHandler
from server.protocol.Message import Message, MessageType
from server.session.SessionHandler import SessionHandler
from server.session.SessionState import SessionStatus
from skill.Skill import Skill
from skill.Spell import Spell
from skill.SpellContext import SpellContext
from util.WizUtil import WizUtil


class TargetingFixture(fixtures.RuntimeFixture):
    def setUp(self):
        super().setUp()
        self.actor.level = self.actor.trust = 60
        self.actor.role = 'immortal'
        CharacterApi.set_act_flags(self.actor, self.enums.get('playerActBits').PLR_HOLYLIGHT)
        self.room.vnum, self.room.name, self.room.light = '1', 'Origin', 1
        self.remote = Room(id='remote', area_id='other', vnum='2', name='Destination', light=1)
        self.room_list = [self.room, self.remote]
        self.rooms = NS(all_rooms=lambda: self.room_list, get_or_none=self.room_lookup)
        self.registry = CharacterRegistry()
        self.registry.register(self.actor)
        self.sessions, self.manager = SessionHandler(), ConnectionManager()
        self.registries = NS(character_registry=self.registry, room_registry=self.rooms)
        self.wiz_handler = WizHandler(self.registries, self.sessions, self.manager)
        self.wiz = Wiz.__new__(Wiz)
        self.wiz.character_registry = self.registry
        self.wiz.room_registry = self.rooms
        self.wiz.interp_api = self.api
        self.wiz.wiz_handler = self.wiz_handler
        self.wiz.CommFlagsEnum = self.enums.get('commFlags')
        self.wiz.PlayerActBitsEnum = self.enums.get('playerActBits')
        self.wiz.character_service = NS(queue_save_character=Mock())

    def room_lookup(self, **kwargs):
        return next((room for room in self.room_list if all(str(getattr(room, name)) == str(value)
                                                          for name, value in kwargs.items())), None)

    def player(self, identifier, name=None, room=None, live=True):
        player = self.character(identifier)
        player.name = name or identifier
        player.room_id = (room or self.remote).id
        self.registry.register(player)
        if live:
            (room or self.remote).add_player_to_room(player)
        return player

    def context(self, name, text=''):
        context = super().context(name, text)
        ph = NS(character_registry=self.registry, room_registry=self.rooms)
        context.handler_service = NS(get_handler=lambda key: self.wiz_handler if key == 'wh' else ph)
        return context

    def lookup(self, selector, **kwargs):
        return WizUtil.find_world_entity(self.registry, self.rooms, selector, observer=self.actor, **kwargs)

    def item(self, identifier, name=None):
        item = item_fixtures.RuntimeFactoryFixture().item(identifier)
        item.name = name or identifier
        return item


class WorldTargetingFixture(TargetingFixture, Fixture):
    pass


class SwitchedIdentityFixture(TargetingFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.body = mobile_entity('body', self.actor.status_flags)
        self.body.room_id = self.room.id
        self.room.add_mobile_to_room(self.body)
        self.registry.register(self.body)
        session = self.sessions.create_session('controller')
        session.character = self.actor
        session.status = SessionStatus.PLAYING
        self.manager.add_connection(NS(session_id=session.session_id, is_closed=lambda: False))
        self.manager.bind_character(self.actor.id, session.session_id)
        self.session = session

    def handler(self):
        handler = PlayerHandler.__new__(PlayerHandler)
        handler.command_audit = None
        handler.interp_api = self.api
        handler.wiz_handler = self.wiz_handler
        handler.message_bus = NS(connection_manager=self.manager, send_to_character=AsyncMock(), send_to_room=AsyncMock(), text_to_message=lambda text: text)
        handler._send_prompt = AsyncMock()
        return handler

    def death_fixture(self):
        self.body.hit = self.body.max_hit = 1
        self.body.character_attributes = deepcopy(self.actor.character_attributes)
        self.body.default_pos = CharacterApi.pos_value('POS_STANDING')
        CharacterApi.set_position(self.body, 'POS_STANDING')
        self.actor.status_flags.pulse_wait = 0
        killer = self.player('killer', room=self.room)
        killer.level = killer.trust = self.actor.level
        loot = self.item('carried')
        self.body.add_item(loot)
        prototype = NS(killed=0)
        fight = FightHandler.__new__(FightHandler)
        fight.logger = Mock()
        fight.registry_service = self.registries
        fight.room_registry = self.rooms
        fight.combat_registry = CombatRegistry()
        fight.wiz_handler = self.wiz_handler
        fight.effect_handler = EffectHandler(self.enums)
        fight.PositionsEnum = self.enums.get('positions')
        fight.AffectBits = self.enums.get('affectedBy')
        fight.ActBits = self.enums.get('actBits')
        fight.RoomFlags = self.enums.get('roomFlags')
        fight.shop_registry = NS(find_by_keeper_vnum=lambda _: None)
        fight.PlayerActBits = self.enums.get('playerActBits')
        fight.WellKnownObjectVnums = self.enums.get('wellKnownObjectVnums')
        fight.item_registry = NS(get=lambda **_: self.item('corpse', 'corpse'))
        fight.mobile_registry = NS(get_or_none=lambda **_: prototype)
        fight.mobile_handler = NS(record_mobile_kill=Mock())
        fight.death_handler = None
        fight.death_cry = Mock(return_value=[])
        fight.escape_handler = None
        fight.group_gain = Mock(return_value={'xp_gain': 0})
        self.wiz.fight_handler = fight
        return (fight, killer, loot, prototype)

    async def assert_return_after_death(self, fight, loot, prototype):
        self.assertIs(self.session.character, self.actor)
        self.assertTrue(self.manager.owns_character(self.actor.id, self.session.session_id))
        self.assertIsNone(self.manager.get_connection_by_character(self.body.id))
        self.assertNotIn('switched_original', self.session.metadata)
        self.assertNotIn('switched_original_id', self.session.metadata)
        self.assertNotIn('controller_original', self.body.context)
        self.assertNotIn('controller_original_id', self.body.context)
        self.assertNotIn(self.body.id, self.room.mobiles)
        self.assertIsNone(self.registry.get_or_none(id=self.body.id))
        corpse, = self.room.contents.values()
        self.assertEqual([loot], corpse.contains)
        self.assertEqual(1, prototype.killed)
        fight.mobile_handler.record_mobile_kill.assert_called_once_with(self.body)
        connection_handler = ConnectionHandler.__new__(ConnectionHandler)
        connection_handler.session_handler = self.sessions
        connection_handler.command_handler = NS(handle_command=AsyncMock())
        connection_handler.message_bus = NS(send_prompt=AsyncMock())
        connection_handler.logger = Mock()
        connection_handler._get_area_and_room = lambda _: (None, self.room)
        connection_handler._wait_for_message = AsyncMock(side_effect=[Message(MessageType.GAME, {'text': 'look'}), None])
        connection = self.manager.get_connection_by_character(self.actor.id)
        connection.is_closed = lambda: False
        await connection_handler._game_loop(connection, self.session, None, self.body)
        connection_handler.command_handler.handle_command.assert_awaited_once_with(self.actor, 'look')

    def area_attack_fixture(self):
        fight, *_ = self.death_fixture()
        self.remote.vnum = '3001'
        fight.OffenseTypes = self.enums.get('offenseTypes')
        fight.npc_skill_handler = None
        fight._skill_percent = Mock(return_value=0)
        self.body.status_flags.set_flag('off', fight.OffenseTypes.OFF_AREA_ATTACK)
        self.body.status_flags.set_flag('affected_by', fight.AffectBits.AFF_HASTE)
        primary = self.player('primary', room=self.room)
        secondary = self.player('secondary', room=self.room)
        fight.set_fighting(self.body, primary, self.room.id)
        fight.set_fighting(primary, self.body, self.room.id)
        fight.set_fighting(secondary, self.body, self.room.id)
        fight.dam_message = lambda _actor, victim, *_args, **_kwargs: {'to_char': '', 'to_room': '', 'to_victim': f'hit for {victim.name}'}
        return (fight, primary, secondary)

    def assert_attack_breaks_charm(self, damage):
        fight, killer, _, _ = self.death_fixture()
        self.body.hit = 10
        self.body.master = self.body.leader = killer
        charm = Effect(type='spell.charm_person', where='TO_AFFECTS', bitvector='AFF_CHARM', duration=5)
        fight.effect_handler.affect_to_char(self.body, charm)
        result = fight.damage(killer, self.body, damage, show=False)
        self.assertFalse(result['killed'])
        self.assertEqual(10 - damage, self.body.hit)
        self.assertIs(self.body.fighting, killer)
        self.assertIsNone(self.body.master)
        self.assertIsNone(self.body.leader)
        self.assertFalse(CharacterApi.is_affected_by_name(self.body, fight.AffectBits, 'AFF_CHARM'))
        self.assertNotIn(charm, self.body.effects)
