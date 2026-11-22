from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import asyncio
import sys
import types
import unittest
from enum import IntEnum
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch


ROOT = REPO_ROOT


SRC = ROOT / "src"




for name in ("api", "area", "combat", "game", "interp", "item", "mobile", "notes", "player", "server", "skill", "util"):
    if name not in sys.modules:
        package = types.ModuleType(name)
        package.__path__ = [str(SRC / name)]
        sys.modules[name] = package


from api.CharacterApi import CharacterApi
from tests.support.collections import load_collections
from game.GamePayload import GamePayload
from interp.Command import Command
from interp.CommandAccess import CommandAccess
from interp.Context import Context
from interp.InterpHandler import InterpHandler
from mobile.Mobile import Mobile
from player.Character import Character
from player.PlayerHandler import PlayerHandler


class CommandAuthorizationFixture(Fixture):

    @classmethod
    def setUpClass(cls):
        collections = load_collections(ROOT / 'resources' / 'collections', ['commands', 'gamedata'])
        cls.documents = {doc['name']: doc for doc in collections['commands'].documents}
        enums = collections['gamedata'].documents[0]['enums']
        cls.parameters = IntEnum('Parameters', enums['gameParameters'])
        cls.positions = IntEnum('Positions', enums['positions'])

    def setUp(self):
        self.enterContext(patch.object(CharacterApi, 'get_enum', side_effect=lambda name: {'gameParameters': self.parameters, 'positions': self.positions}.get(name)))
        self.enterContext(patch.object(CharacterApi, 'GameParameters', self.parameters, create=True))
        self.enterContext(patch.object(CharacterApi, 'positions', self.positions, create=True))
        self.actor = self._actor()

    def _actor(self, *, level=6, trust=0, role='player', position='POS_STANDING', mobile=False):
        actor = (Mobile if mobile else Character).__new__(Mobile if mobile else Character)
        actor.id = 'mobile' if mobile else 'actor'
        actor.name = 'Tester'
        actor.room_id = 'room'
        actor.context = {}
        actor.aliases = {}
        actor.level = level
        actor.trust = trust
        actor.role = role
        actor.character_attributes = SimpleNamespace(position=self.positions[position].value)
        return actor

    def _command(self, name='say', **changes):
        doc = self.documents[name]
        data = dict(_id='command', id='command', name=doc['name'], shortcuts=doc.get('shortcuts', ''), role=doc['role'], position=doc['position'], enabled=doc['enabled'], level=doc['level'], lambdas=doc.get('lambdas', []), usage='', max_arguments=doc.get('maxArguments', 0), pipeline=doc.get('pipeline', False), payload=GamePayload.from_json(doc.get('payload')))
        data.update(changes)
        return Command(**data)

    def _interpreters(self, command):
        player_commands = SimpleNamespace(do_wiz_command=AsyncMock(), do_communications_command=AsyncMock())
        services = SimpleNamespace(get_handler=lambda key: player_commands if key == 'ph' else None)
        registry = SimpleNamespace(get_or_none=lambda **kw: command if kw.get('name') == command.name else None, all_commands=lambda: [command])
        bus = SimpleNamespace(text_to_message=lambda text: text, send_to_character=AsyncMock(), connection_manager=SimpleNamespace(get_connection_by_character=lambda _id: None))
        normal = InterpHandler.__new__(InterpHandler)
        normal.command_audit = None
        normal.logger = Mock()
        normal.message_bus = bus
        normal.registry_service = SimpleNamespace(interp_registry=registry)
        normal.interp_registry = registry
        normal.social_registry = SimpleNamespace(get_or_none=lambda **kw: None)
        normal.handler_service = services
        normal.connection_manager = bus.connection_manager
        normal.room_registry = SimpleNamespace(get_or_none=lambda **kw: None, all_rooms=lambda: [])
        normal.registry_service.room_registry = normal.room_registry
        self.registries = normal.registry_service
        normal.command_not_found_message = 'Huh?\r\n'
        nested = PlayerHandler.__new__(PlayerHandler)
        nested.command_audit = None
        nested.message_bus = bus
        nested.interp_registry = registry
        nested.social_registry = normal.social_registry
        nested.room_registry = normal.room_registry
        nested.interp_api = SimpleNamespace(render_message_key=lambda *args, **kw: {})
        return (normal, nested, services, player_commands, bus)
