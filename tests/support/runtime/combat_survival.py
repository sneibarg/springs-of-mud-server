from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import asyncio
import importlib.util
import json
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from tests.support.runtime import combat_handler_aggression as fixtures


ROOT = REPO_ROOT


Runtime = sys.modules[fixtures.FightHandler.__module__]


def _load_components():
    replacements = {name: SimpleNamespace(**{attr: object}) for name, attr in (
        ("api.FightApi", "FightApi"), ("api.InterpApi", "InterpApi"), ("api.SkillApi", "SkillApi"),
        ("api.SpellApi", "SpellApi"), ("game.WeatherHandler", "WeatherHandler"),
        ("item.Effect", "Effect"), ("skill.SpellContext", "SpellContext"),
        ("util.MovementUtil", "MovementUtil"), ("util.PlayerUtil", "PlayerUtil"),
        ("util.MobileUtil", "MobileUtil"),
        ("game.HandlerService", "HandlerService"), ("server.session.SessionHandler", "SessionHandler"),
        ("server.connection.ConnectionManager", "ConnectionManager"))}
    replacements["api.InterpApi"] = SimpleNamespace(InterpApi=SimpleNamespace(
        command_payload=lambda key, **fields: dict(message_key=key, **fields)))
    replacements["util.MovementUtil"] = SimpleNamespace(
        MovementUtil=SimpleNamespace(DIR_NAME=["north", "east", "south", "west", "up", "down"]))
    replacements["combat.CombatHandler"] = SimpleNamespace(FightHandler=Runtime.FightHandler)
    replacements["api.MovementApi"] = SimpleNamespace(MovementApi=SimpleNamespace(
        flag_value=lambda enums, *names: next((int(getattr(getattr(enums, name, None), "value", 0))
                                             for name in names if getattr(enums, name, None) is not None), 0),
        has_flag=lambda flags, bit: bool(flags & bit)))
    replacements["player.CharacterAdvancement"] = SimpleNamespace(
        CharacterAdvancement=SimpleNamespace(gain_experience=Mock()))
    with patch.dict(sys.modules, replacements):
        loaded = {}
        for name, path in (
            ("game.Equipped", "game/Equipped.py"),
            ("player.CharacterAttributes", "player/CharacterAttributes.py"),
            ("game.AnimateEntity", "game/AnimateEntity.py"),
            ("interp.Context", "interp/Context.py"),
            ("interp.commands.Fight", "interp/commands/Fight.py"),
            ("interp.commands.Movement", "interp/commands/Movement.py"),
            ("combat.CombatEscapeHandler", "combat/CombatEscapeHandler.py"),
        ):
            spec = importlib.util.spec_from_file_location(name, ROOT / "src" / path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            loaded[name] = module
    return loaded


Components = _load_components()


EscapeHandler = Components["combat.CombatEscapeHandler"].CombatEscapeHandler


AnimateEntity = Components["game.AnimateEntity"].AnimateEntity


Equipped = Components["game.Equipped"].Equipped


class CombatSurvivalFixture(Fixture):

    def setUp(self):
        self.fixtures = fixtures.FightHandlerAggressionFixture()

    def _escape(self, *, npc=False, connected=True):
        self.attacker = self.fixtures._player('attacker')
        self.victim = self.fixtures._mob('victim') if npc else self.fixtures._player('victim')
        self.victim.name = 'Victim'
        self.victim.hit, self.victim.max_hit = (20, 100)
        self.victim.movement = 20
        self.victim.character_attributes.wimpy = 20
        self.victim.status_flags.pulse_wait = 0
        self.room = self.fixtures._safety_room(self.attacker, self.victim)
        self.room.id, self.room.area_id = ('room-1', 'area-1')
        self.registry = SimpleNamespace(room_registry=SimpleNamespace(get_or_none=Mock(return_value=self.room)), interp_registry=SimpleNamespace(get_or_none=Mock(side_effect=lambda **kw: SimpleNamespace(name=kw['name']))))
        self.fight = SimpleNamespace(do_flee=Mock(return_value={'to_char': 'flee'}))
        self.movement = SimpleNamespace(do_recall=Mock(return_value={'to_char': 'recall'}))
        self.player_handler = SimpleNamespace(_emit_standard_payload=AsyncMock(return_value=[]))
        sessions = SimpleNamespace(get_session_by_character=Mock(return_value=SimpleNamespace(character=self.victim)))
        self.connection = SimpleNamespace(is_closed=Mock(return_value=False)) if connected else None
        connections = SimpleNamespace(get_connection_by_character=Mock(return_value=self.connection))
        self.enums = {'actBits': fixtures._ActBits, 'affectedBy': fixtures._AffectBits, 'gameParameters': SimpleNamespace(PULSE_VIOLENCE=SimpleNamespace(value=12))}
        handler = EscapeHandler(self.fight, self.movement, self.registry, SimpleNamespace(player_handler=self.player_handler), sessions, connections, SimpleNamespace(get=self.enums.get))
        handler.rng = Mock(number_range=Mock(return_value=0), number_bits=Mock(return_value=0))
        return handler
