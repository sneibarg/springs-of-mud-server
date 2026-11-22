from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import asyncio
import json
import sys
import unittest
from enum import IntEnum
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from tests.support.runtime import combat_handler_aggression as fixtures
from game.StatusFlags import StatusFlags


Runtime = sys.modules[fixtures.FightHandler.__module__]


ROOT = REPO_ROOT


class Bits(IntEnum):
    AFF_SLEEP = 1
    AFF_INVISIBLE = 2
    AFF_SANCTUARY = 4
    AFF_PROTECT_EVIL = 8
    AFF_PROTECT_GOOD = 16


class CombatStateEffectsFixture(Fixture):

    def setUp(self):
        self.fixtures = fixtures.FightHandlerAggressionFixture()
        self.actor, self.victim, self.handler = self.fixtures._killer_pair()
        self.room = self.fixtures._safety_room(self.actor, self.victim)
        self.room.id = 'room-1'
        self.room.player_targets = lambda actor: [self.victim] if actor is self.actor else [self.actor]
        self.handler.room_registry.get_or_none = Mock(return_value=self.room)
        self.handler.room_registry.get = Mock(return_value=self.room)
        self.handler._find_room_for_entity = Mock(return_value=self.room)
        self.handler.AffectBits = Bits

    def reveal_setup(self):
        document = next((doc for doc in json.loads((ROOT / 'resources/collections/SOMDB.Spells.json').read_text()) if doc['name'] == 'invisibility'))
        self.assertEqual('spell.invis', document['handlerId'])
        payload = Runtime.GamePayload.from_json(document['payload'])
        self.handler.spell_registry = SimpleNamespace(get_or_none=Mock(return_value=SimpleNamespace(payload=payload)))
        self.actor.name = 'Attacker'
        self.actor.status_flags = StatusFlags.default()
        self.actor.status_flags.assign_bitfield('affected_by', int(Bits.AFF_INVISIBLE) | 128)
        self.handler.is_safe = Mock(return_value=(False, ''))
        self.handler.check_killer = Mock(return_value={})
        self.handler._set_fighting = Mock()
        self.handler._apply_damage = Mock(return_value={'to_char': 'hit', 'killed': False})
