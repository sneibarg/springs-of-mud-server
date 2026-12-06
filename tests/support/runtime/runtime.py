from tests.support.isolation import Fixture, runtime_state
from tests.support.paths import REPO_ROOT
import asyncio
import json
import threading
import unittest
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
import requests
from tests.support.builders.characters import build_character_data
from tests.support.runtime.world_updates import Character
from api.CharacterApi import CharacterApi
from api.GameApi import GameApi
from api.InterpApi import InterpApi
from area.Area import Area
from area.Room import Room
from area.RoomService import RoomService
from area.Shop import Shop
from combat.CombatHandler import FightHandler
from combat.CombatRegistry import CombatRegistry
from tests.support.collections import load_collections
from game.AnimateEntity import RegenerationContext
from game.EnumProvider import EnumProvider
from game.GameData import GameData
from interp.Command import Command
from interp.CommandAccess import CommandAccess
from interp.CommandExecutor import CommandExecutor
from interp.Context import Context
from interp.InterpHandler import InterpHandler
from interp.commands.Communications import Communications
from interp.commands.Info import Info
from item.Effect import Effect
from item.EffectHandler import EffectHandler
from mobile.Mobile import Mobile
from mobile.MobileFactory import MobileFactory
from notes.InGameNote import InGameNote
from notes.NoteHandler import NoteHandler
from player.CharacterRegistry import CharacterRegistry
from player.CharacterService import CharacterService
from player.PlayerHandler import PlayerHandler
from server.connection.ConnectionManager import ConnectionManager
from server.handlers.ConnectionHandler import ConnectionHandler
from server.session.SessionHandler import SessionHandler
from server.session.AuthenticationService import AuthenticationService
from server.session.SessionState import SessionStatus
from server.messaging.MessageBus import MessageBus
from util.EntityExtractor import EntityExtractor
from util.GenericUtil import GenericUtil


ROOT = REPO_ROOT


class RuntimeFixture(Fixture):

    @classmethod
    def setUpClass(cls):
        collections = load_collections(ROOT / 'resources/collections', ['commands', 'gamedata'])
        cls.documents = {doc['name']: doc for doc in collections['commands'].documents}
        cls.game_document = collections['gamedata'].documents[0]

    def setUp(self):
        self.enterContext(runtime_state())
        GameApi.reset_for_tests()
        self.addCleanup(GameApi.reset_for_tests)
        data = GameData.from_json(deepcopy(self.game_document))
        self.enums = EnumProvider({name: GenericUtil.build_int_enum(name, values) for name, values in data.enums.items()})
        GameApi.configure(data, self.enums)
        self.registries = NS(skill_registry=NS(all_skills=lambda: []), spell_registry=NS(all_spells=lambda: []))
        CharacterApi.lazy_load(None, self.registries)
        self.actor = self.character('actor')
        self.room = Room(id=self.actor.room_id, area_id=self.actor.area_id)
        self.room.add_player_to_room(self.actor)
        self.rooms = NS(all_rooms=lambda: [self.room], get_or_none=lambda **kw: self.room)
        self.registries.room_registry = self.rooms
        self.api = InterpApi()

    def character(self, name):
        document = build_character_data(name)
        document['name'] = name
        return Character.from_json(document)

    def command(self, name):
        data = deepcopy(self.documents[name])
        for key, value in [('shortcuts', ''), ('usage', '')]:
            data.setdefault(key, value)
        return Command.from_json(data)

    def context(self, name, text=''):
        return Context(character=self.actor, command=self.command(name), room=self.room, registry_service=self.registries, result=text, parameters=[], conn=NS(close=AsyncMock(), is_closed=lambda: False))


class QuitPersistenceFixture(RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.registry = CharacterRegistry()
        self.registry.register(self.actor)
        self.registry.set_playing(self.actor)
        self.service = CharacterService.__new__(CharacterService)
        self.service.logger = Mock()
        self.service.characters_endpoint = 'http://content.invalid/characters'
        self.service.character_registry = self.registry
        info = Info.__new__(Info)
        info.interp_api = self.api
        self.handler = PlayerHandler.__new__(PlayerHandler)
        self.handler.command_audit = None
        self.handler.info_commands = info
        self.handler.registry_service = self.registries
        self.registries.area_registry = NS(get_or_none=lambda **kw: NS(id=self.room.area_id))
        self.handler.interp_api = self.api
        self.handler.character_service = self.service
        self.handler.character_registry = self.registry
        self.handler.room_registry = self.rooms
        self.sessions = SessionHandler()
        self.session = self.sessions.create_session('quit-session')
        self.session.character, self.session.status = (self.actor, SessionStatus.PLAYING)
        fight = FightHandler.__new__(FightHandler)
        fight.PositionsEnum = self.enums.get('positions')
        fight.combat_registry = CombatRegistry()
        fight.room_registry = self.rooms
        fight.effect_handler = EffectHandler(self.enums)
        self.registries.character_registry = self.registry
        self.handler.entity_extractor = EntityExtractor(self.registries, fight, NS(current_session=lambda entity: None))
        self.handler.message_bus = Mock(text_to_message=lambda text: text, send_to_character=AsyncMock(), session_handler=self.sessions)
        self.handler.message_bus.send_prompt = AsyncMock()
        self.handler.message_bus.send_notifications = MessageBus.send_notifications.__get__(self.handler.message_bus)

    def add_companions(self, *, pet_name='', cost=0):
        prototype = MobileFactory.from_data(dict(id='pet', name='pet', size='medium', hitDice='{"number": 1, "type": 1, "bonus": 10}', armorClass='{"pierce": 0, "slash": 0, "bash": 0, "exotic": 0}'), {})
        pet = Shop.complete_pet_purchase(self.actor, self.room, prototype, pet_name, cost, self.enums.get('actBits'), self.enums.get('affectedBy'), self.enums.get('commFlags'))
        self.registry.register(pet)
        follower = self.character('follower')
        follower.master = follower.leader = self.actor
        follower.context = {'reply_to': self.actor.id}
        self.room.add_player_to_room(follower)
        self.registry.register(follower)
        return (pet, follower)


class DeniedCharacterFixture(RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.account = NS(banned=False, current_characters=[], first_name='Test', last_name='Account')
        self.registry = CharacterRegistry()
        self.manager, self.sessions = (ConnectionManager(), SessionHandler())
        registries = NS(room_registry=self.rooms, character_registry=self.registry, player_registry=NS(get_or_none=lambda **kw: self.account, get=lambda **kw: self.account), area_registry=NS(get_or_none=lambda **kw: None))
        bus = Mock(send_to_character=AsyncMock(), send_prompt=AsyncMock(), text_to_message=lambda text: text)
        self.handler = ConnectionHandler(self.manager, self.sessions, bus, registries, Mock(), Mock(), Mock(), Mock(), Mock())

    def connection(self, sid):
        connection = Mock(session_id=sid, is_closed=Mock(return_value=False), send_text=AsyncMock(), close=AsyncMock())
        session = self.sessions.create_session(sid)
        session.player_id = self.actor.account_id
        self.manager.add_connection(connection)
        return (connection, session)


class FrozenInputFixture(RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.actor.status_flags.set_flag('act', self.enums.get('playerActBits').PLR_FREEZE)
        self.executors = NS(do_communications_command=AsyncMock())
        self.social = Mock(handle_social=AsyncMock())
        self.services = NS(get_handler=lambda name: {'ph': self.executors, 'sh': self.social}.get(name))
        self.say = self.command('say')
        self.commands = NS(get_or_none=lambda **kw: self.say if kw.get('name') == 'say' else None, all_commands=lambda: [self.say])
        self.bus = Mock(send_to_character=AsyncMock(), text_to_message=lambda text: text, connection_manager=NS(get_connection_by_character=lambda key: None))
        self.interp = InterpHandler.__new__(InterpHandler)
        self.interp.command_audit = None
        for key, value in dict(registry_service=NS(interp_registry=self.commands), interp_registry=self.commands, social_registry=NS(get_or_none=lambda **kw: object()), social_handler=self.social, message_bus=self.bus, handler_service=self.services, room_registry=self.rooms, connection_manager=self.bus.connection_manager, logger=Mock()).items():
            setattr(self.interp, key, value)
        self.nested = PlayerHandler.__new__(PlayerHandler)
        self.nested.command_audit = None
        self.nested.interp_registry = self.commands
        self.nested.social_registry = self.interp.social_registry
        self.nested.room_registry = self.rooms
        self.nested.message_bus = self.bus


class GroupTellFixture(RuntimeFixture, Fixture):
    pass


class NoteCursorAndRoomFixture(RuntimeFixture, Fixture):
    pass
