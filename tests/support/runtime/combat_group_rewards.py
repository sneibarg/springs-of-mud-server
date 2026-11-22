from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import importlib.util
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
import asyncio
from tests.support.runtime import combat_handler_aggression as fixtures


ROOT = REPO_ROOT


Runtime = sys.modules[fixtures.FightHandler.__module__]


def _advancement_class():
    spec = importlib.util.spec_from_file_location("_group_reward_advancement", ROOT / "src/player/CharacterAdvancement.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.CharacterAdvancement


Advancement = _advancement_class()


class CombatGroupRewardsFixture(Fixture):

    def setUp(self):
        self.fixtures = fixtures.FightHandlerAggressionFixture()
        self.killer = self._player('killer', 10)
        self.ally = self._player('ally', 20)
        self.ally.leader = self.killer
        self.pet = self.fixtures._mob('pet')
        self.pet.level = 9
        self.pet.leader = self.killer
        self.outsider = self._player('outsider', 50)
        self.victim = self.fixtures._mob('victim')
        self.victim.name = 'Victim'
        self.victim.hit = 1
        self.entities = [self.killer, self.ally, self.pet, self.outsider, self.victim]
        self.room = self.fixtures._safety_room(*self.entities)
        self.room.id = 'room-1'
        self.room.people = lambda: list(self.entities)
        self.room.player_targets = lambda actor: [x for x in self.entities if not x.is_npc and x is not actor]
        self.room.add_item_to_room = Mock()
        self.handler = self.fixtures._handler(self.room)
        config = json.loads((ROOT / 'resources/collections/SOMDB.GameData.json').read_text())[0]
        self.handler.group_reward_payload = Runtime.GamePayload.from_json(config['combat']['groupRewards']['payload'])
        self.handler.ItemFlags = SimpleNamespace(ITEM_ANTI_EVIL=1, ITEM_ANTI_GOOD=2, ITEM_ANTI_NEUTRAL=4)
        self.handler.effect_handler.remove_item_effects = Mock()
        self.handler.message_bus = SimpleNamespace(text_to_message=lambda text: text, send_to_character=AsyncMock(), send_to_room=AsyncMock(), connection_manager=self.handler.message_bus.connection_manager)
        self.advancement = patch.object(Runtime, 'CharacterAdvancement', Advancement)
        self.advancement.start()
        self.addCleanup(self.advancement.stop)
        self.flag_api = patch.object(Runtime, 'ItemApi', SimpleNamespace(has_item_flag=lambda item, enums, name: bool(item.extra_flags & getattr(enums, name))))
        self.flag_api.start()
        self.addCleanup(self.flag_api.stop)
        for name, predicate in (('is_good', lambda entity: entity.character_attributes.alignment >= 350), ('is_evil', lambda entity: entity.character_attributes.alignment <= -350), ('is_neutral', lambda entity: -350 < entity.character_attributes.alignment < 350)):
            patcher = patch.object(Runtime.CharacterApi, name, predicate, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _player(self, name, level):
        player = self.fixtures._player(name)
        player.name, player.level = (name, level)
        player.character_attributes.alignment = 0
        player.character_attributes.experience = 0
        player.character_attributes.points = 40
        player.character_race = SimpleNamespace(class_mult=100)
        player.character_attributes.accumulated_experience = level * 1000
        player.character_attributes.experience_per_level = 1000
        player.inventory = []
        player.equipped = SimpleNamespace()
        player.get_alignment = lambda: player.character_attributes.alignment
        player.set_alignment = lambda value: setattr(player.character_attributes, 'alignment', value)

        def unequip(slot):
            item = getattr(player.equipped, slot)
            setattr(player.equipped, slot, None)
            player.inventory.append(item)
        player.unequip_item = unequip
        player.remove_item = lambda item: player.inventory.remove(item)
        return player
