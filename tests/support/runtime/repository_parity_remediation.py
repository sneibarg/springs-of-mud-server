from tests.support.isolation import prepare_fixture
from tests.support.isolation import Fixture


"""Regressions derived from the October 31 ROM24 review's five findings."""


import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from tests.support.runtime import speech_text_parity as speech
from tests.support.runtime.movement import MovementFixture, item
from api.CharacterApi import CharacterApi
from api.AliasApi import AliasApi
from api.SpellApi import SpellApi
from area.Area import Area
from area.AreaRegistry import AreaRegistry
from area.RoomHandler import RoomHandler
from combat.CombatEscapeHandler import CombatEscapeHandler
from combat.CombatHandler import FightHandler
from combat.CombatRegistry import CombatRegistry
from game.EntityUpdateHandler import EntityUpdateHandler
from interp.commands.Fight import Fight
from interp.commands.Info import Info
from interp.commands.Wiz import Wiz
from player.Character import Character
from player.CharacterService import CharacterService
from server.handlers.ConnectionHandler import ConnectionHandler
from server.protocol.MessageCodec import MessageCodec
from server.session.SessionHandler import SessionHandler
from server.session.SessionState import SessionStatus
from util.InterpUtil import InterpUtil
from mobile.MobileFactory import MobileFactory
from mobile.Dice import Dice
from player.CharacterAttributes import CharacterAttributes
from skill.SpellContext import SpellContext
from skill.SpellSpeech import SpellSpeech


class PublicInputFixture(Fixture):

    @classmethod
    def setUpClass(cls):
        speech.SpeechTextFixture.setUpClass()

    def setUp(self):
        self.fixture = f = prepare_fixture(self, speech.SpeechTextFixture)
        commands = {name: f.command(name) for name in f.documents}
        registry = NS(get_or_none=lambda **kw: commands.get(kw.get('name')), all_commands=lambda: list(commands.values()))
        f.registries.interp_registry = registry
        f.interpreter.interp_registry = registry
        f.interpreter.social_registry = NS(get_or_none=lambda **kw: None)
        f.interpreter.command_not_found_message = f.bus.text_to_message('Huh?\r\n')
        f.interpreter.logger, f.interpreter.command_audit = (Mock(), None)

    def setup_information_commands(self):
        f = self.fixture
        f.registries.help_registry = f.registries.area_registry = None
        sessions = SessionHandler()
        for character in (f.actor, f.bob, f.cara):
            session = sessions.create_session(character.id)
            session.character, session.status = (character, SessionStatus.PLAYING)
        player = f.interpreter.handler_service.get_handler('ph')
        player.info_commands = Info(f.registries, sessions, f.weather, f.enums, f.api)
        player.interp_api = f.api
        return sessions


class RuntimeParityFixture(MovementFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.actor.name = 'Alice'
        self.bob, self.cara = (self.follower('Bob'), self.follower('Cara'))
        self.actor.character_class.name = self.bob.character_class.name = 'mage'
        self.cara.character_class.name = 'cleric'

    def announcements(self, target=None, name='armor'):
        api = SpellApi.__new__(SpellApi)
        ctx = SpellContext(actor=self.actor, spell=NS(name=name), handler=NS(), room=self.room, target=target or self.actor, target_kind='char')
        api.queue_cast_announcement(ctx)
        output = {}
        for payload in ctx.payloads:
            if 'to_victim' in payload:
                output.setdefault(payload['victim'].id, []).append(payload['to_victim'])
            for observer in payload.get('targets', []):
                output.setdefault(observer.id, []).append(payload['to_room'])
        return (ctx, output)

    def ticker(self, mobile):
        self.room.add_mobile_to_room(mobile)
        self.registries.area_registry = NS(get_or_none=lambda **kw: None)
        self.registries.character_registry = NS(all_characters=lambda: [mobile, self.actor, self.bob, self.cara], unregister=Mock())
        fight = NS(stop_fighting=Mock(), effect_handler=self.effects)
        effects = NS(tick_effects=AsyncMock(), tick_status_effects=AsyncMock())
        bus = NS(send_to_character=AsyncMock(), text_to_message=lambda text: text)
        wiz = NS(current_session=Mock(return_value=None))
        ticker = EntityUpdateHandler(self.registries, self.enums, fight, effects, bus, wiz)
        ticker.rng = Mock(number_percent=Mock(return_value=1))
        mobile.regenerate = Mock()
        return ticker
