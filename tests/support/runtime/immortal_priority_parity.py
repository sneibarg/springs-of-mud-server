from tests.support.isolation import Fixture
import asyncio
from concurrent.futures import Future
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock
from tests.support.runtime import runtime as fixtures
from api.CharacterApi import CharacterApi
from interp.commands.Wiz import Wiz
from mobile.Mobile import Mobile
from player.CharacterRegistry import CharacterRegistry
from player.PlayerHandler import PlayerHandler
from server.RuntimeControl import RuntimeControl
from server.handlers.ConnectionHandler import ConnectionHandler
from server.session.SessionHandler import SessionHandler
from util.EntityExtractor import EntityExtractor


def resolved(value):
    future = Future()
    future.set_result(value)
    return future


class PunishmentGuardsFixture(fixtures.RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.actor.level = self.actor.trust = 60
        CharacterApi.set_act_flags(self.actor, self.enums.get('playerActBits').PLR_HOLYLIGHT)
        self.victim = self.character('victim')
        self.victim.room_id = self.room.id
        self.room.add_player_to_room(self.victim)
        self.registry = CharacterRegistry()
        self.registries.character_registry = self.registry
        for value in (self.actor, self.victim):
            self.registry.register(value)
        self.wiz = Wiz.__new__(Wiz)
        self.wiz.character_registry = self.registry
        self.wiz.room_registry = self.rooms
        self.wiz.interp_api = self.api
        self.wiz.CommFlagsEnum = self.enums.get('commFlags')
        self.wiz.PlayerActBitsEnum = self.enums.get('playerActBits')
        self.wiz.character_service = NS(queue_save_character=Mock())

    def execute(self, name, text):
        context = self.context(name, text)
        ph = NS(character_registry=self.registry, room_registry=self.rooms)
        context.handler_service = NS(get_handler=lambda key: ph)
        return self.wiz.execute(self.actor, context)


from tests.support.builders.mobiles import mobile_entity


class WizlockFixture(fixtures.RuntimeFixture, Fixture):
    pass


class ExtractionFixture(fixtures.RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.registry = CharacterRegistry()
        self.registry.register(self.actor)
        self.registry.set_playing(self.actor)
        self.mobile = mobile_entity('body', self.actor.status_flags)
        self.mobile.room_id = self.room.id
        self.room.add_mobile_to_room(self.mobile)
        self.registry.register(self.mobile)
        self.registries = NS(character_registry=self.registry, room_registry=self.rooms)

        def stop(value, both):
            opponent = value.fighting
            value.fighting = None
            if both and opponent is not None:
                opponent.fighting = None
        self.fight = NS(stop_fighting=Mock(side_effect=stop), effect_handler=Mock())
        self.wiz = NS(current_session=lambda value: None, return_character=Mock())
        self.extractor = EntityExtractor(self.registries, self.fight, self.wiz)


class SavedShutdownFixture(fixtures.RuntimeFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.sessions = SessionHandler()
        session = self.sessions.create_session('player')
        session.character = self.actor
        self.events = []

        async def pause():
            self.events.append('pause')
        self.game = NS(pause_updates=AsyncMock(side_effect=pause), resume_updates=Mock(), stop=Mock())
        self.saves = NS(queue_save_character=Mock(side_effect=lambda value: self.save(value)))
        self.manager = NS(close_all=AsyncMock())
        self.control = RuntimeControl(self.game, self.saves, self.sessions, self.manager)
        self.listener = NS(close=Mock(), wait_closed=AsyncMock())
        self.control.bind_listener(self.listener)

    def save(self, value):
        self.events.append('save:' + value.id)
        return resolved(True)


class PurgePersistenceFixture(fixtures.RuntimeFixture, Fixture):
    pass
