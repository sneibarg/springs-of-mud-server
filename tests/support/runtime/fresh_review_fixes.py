from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import asyncio
import json
import unittest
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from tests.support.runtime.runtime import RuntimeFixture
from api.CharacterApi import CharacterApi
from combat.CombatHandler import FightHandler
from tests.support.collections import load_collections
from game.EntityUpdateHandler import EntityUpdateHandler
from game.Equipped import Equipped
from interp.Context import Context
from item.Effect import Effect
from item.EffectHandler import EffectHandler
from item.Item import Item
from item.ItemUpdateHandler import ItemUpdateHandler
from mobile.Mobile import Mobile
from notes.InGameNote import InGameNote
from notes.NoteHandler import NoteHandler
from player.Character import Character
from player.CharacterService import CharacterService
from player.PlayerHandler import PlayerHandler
from server.session.SessionHandler import SessionHandler
from server.messaging.MessageBus import MessageBus
from server.session.SessionState import SessionStatus
from skill.Spell import Spell
from util.EffectUtil import EffectUtil
from util.EntityExtractor import EntityExtractor
from item.ItemFactory import ItemFactory
from util.WizUtil import WizUtil


from tests.support.builders.items import item


def restore(character):
    return Character.from_json(json.loads(json.dumps(CharacterService._serialize_character(character))))


class EquipmentEffectFixture(RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.effects = EffectHandler(self.enums)

    def ring(self, identifier, modifier=2):
        return item(identifier, effects=[dict(type='ring', where='TO_OBJECT', duration=-1, location='APPLY_STR', modifier=modifier)])


class CombatModifierFixture(RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.effects = EffectHandler(self.enums)

    def spell(self, name):
        documents = load_collections(REPO_ROOT / 'resources/collections', ['spells'])
        record = deepcopy(next((doc for doc in documents['spells'].documents if doc['name'] == name)))
        record.setdefault('levelByClass', {})
        record.setdefault('ratingByClass', {})
        return Spell.from_json(record)


class WorldLookupFixture(RuntimeFixture, Fixture):
    pass


class NestedSocialFixture(RuntimeFixture, Fixture):
    pass


class NoteCursorFixture(RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.notes = [InGameNote(id='a', type=0, to_list='all', subject='FIRST', date_stamp=123), InGameNote(id='b', type=0, to_list='all', subject='SECOND', date_stamp=123)]
        self.handler = NoteHandler(None, NS(get_notes_by_type=lambda kind: list(reversed(self.notes))), None, self.api)

    async def read(self, text=''):
        return (await self.handler.execute(self.actor, self.context('note', text)))['to_char']


class RetirementFixture(RuntimeFixture, Fixture):

    def quit_handler(self, save):
        handler = PlayerHandler.__new__(PlayerHandler)
        handler.command_audit = None
        handler.info_commands = NS(do_quit=lambda ctx: {'to_char': 'Bye', 'to_room': 'Left'})
        handler.room_registry = self.rooms
        handler.character_registry = NS(remove_playing=Mock(), set_playing=Mock(), all_characters=lambda: [])
        registries = NS(room_registry=self.rooms, character_registry=handler.character_registry)
        registries.area_registry = NS(get_or_none=lambda **kw: None)
        handler.registry_service = registries
        handler.entity_extractor = EntityExtractor(registries, Mock(), NS(current_session=lambda entity: None))
        handler.character_service = NS(save_character_async=save)
        sessions = SessionHandler()
        session = sessions.create_session('session')
        session.character, session.status = (self.actor, SessionStatus.PLAYING)
        handler.message_bus = NS(session_handler=sessions, send_to_character=AsyncMock(), text_to_message=lambda text: text)
        handler.message_bus.send_notifications = MessageBus.send_notifications.__get__(handler.message_bus)
        return handler

    def updater(self, send):
        return EntityUpdateHandler(NS(room_registry=self.rooms, area_registry=NS(get_or_none=lambda **kw: None)), self.enums, Mock(), NS(tick_effects=AsyncMock(), tick_status_effects=AsyncMock()), NS(send_to_character=send, text_to_message=lambda text: text), NS(current_session=lambda entity: None))

    def item_updater(self, messages=None):
        effects = EffectHandler(self.enums)
        return ItemUpdateHandler(NS(room_registry=self.rooms, shop_registry=NS(find_by_keeper_vnum=lambda vnum: None)), self.enums, NS(effect_handler=effects, expired_messages=Mock(side_effect=messages or (lambda obj, key: []))), NS(text_to_message=lambda text: text, send_to_character=AsyncMock(), send_to_room=AsyncMock()))
