from tests.support.isolation import Fixture


"""Complete message bodies through interpreter execution and actual bus delivery."""


import unittest
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from tests.support.runtime.movement import MovementFixture
from interp.InterpHandler import InterpHandler
from interp.commands.Communications import Communications
from player.PlayerHandler import PlayerHandler
from server.messaging.MessageBus import MessageBus


class SpeechTextFixture(MovementFixture, Fixture):
    CHANNELS = {'gossip': 'COMM_NOGOSSIP', 'auction': 'COMM_NOAUCTION', 'music': 'COMM_NOMUSIC', 'question': 'COMM_NOQUESTION', 'quote': 'COMM_NOQUOTE', 'grats': 'COMM_NOGRATS'}

    def setUp(self):
        super().setUp()
        self.actor.name = 'Alice'
        self.bob, self.cara = (self.follower('Bob'), self.follower('Cara'))
        self.bob.leader = self.actor
        people = (self.actor, self.bob, self.cara)
        self.connections = {c.id: NS(is_closed=lambda: False, send_message=AsyncMock()) for c in people}
        sessions = NS(get_playing_sessions=lambda: [NS(character=c) for c in people], get_session_by_character=lambda identifier: None)
        manager = NS(get_connection_by_character=self.connections.get)
        self.bus = MessageBus(manager, sessions)
        self.commands = Communications(self.registries, sessions, NS(), self.enums, self.api)
        registry = NS(get_or_none=lambda **kw: next((c for c in people if c.id == kw['id']), None))
        self.commands.character_registry = registry
        player = PlayerHandler.__new__(PlayerHandler)
        player.command_audit = None
        player.communications_commands = self.commands
        player.character_registry, player.room_registry = (registry, self.rooms)
        player.message_bus, player._send_prompt = (self.bus, AsyncMock())
        self.interpreter = InterpHandler.__new__(InterpHandler)
        self.interpreter.command_audit = None
        self.interpreter.registry_service = self.registries
        self.interpreter.handler_service = NS(get_handler=lambda key: player)
        self.interpreter.connection_manager, self.interpreter.room_registry = (manager, self.rooms)
        self.interpreter.message_bus = self.bus

    async def execute(self, name, text='', command=None):
        for connection in self.connections.values():
            connection.send_message.reset_mock()
        await self.interpreter._handle_lambdas(self.actor, command or self.command(name), text, raw_command=f'{name} {text}'.rstrip())

    def messages(self, character):
        return [call.args[0].data['text'] for call in self.connections[character.id].send_message.call_args_list]
