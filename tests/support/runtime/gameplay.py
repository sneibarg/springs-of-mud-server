from tests.support.isolation import Fixture
import json
import unittest
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from tests.support.runtime.runtime import ROOT, RuntimeFixture
from tests.support.builders.items import item
from api.CharacterApi import CharacterApi
from api.GameApi import GameApi
from api.ItemApi import ItemApi
from api.FightApi import FightApi
from api.SkillApi import SkillApi
from area.Room import Room
from area.RoomHandler import RoomHandler
from combat.CombatHandler import FightHandler
from tests.support.collections import load_collections
from game.StatusFlags import StatusFlags
from interp.Context import Context
from interp.commands.Movement import Movement
from interp.commands.Info import Info
from item.Effect import Effect
from item.EffectHandler import EffectHandler
from item.ItemFactory import ItemFactory
from player.Character import Character
from player.CharacterService import CharacterService
from player.PlayerHandler import PlayerHandler
from mobile.Mobile import Mobile
from skill.Ability import Ability
from skill.Skill import Skill


class SharedFixture(RuntimeFixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        data = load_collections(ROOT / 'resources/collections', ['skills', 'items'])
        cls.skill_documents = {doc['name']: doc for doc in data['skills'].documents}
        cls.ring_document = next(doc for doc in data['items'].documents if doc['vnum'] == '6601')

    def setUp(self):
        super().setUp()
        Ability.configure_learning(None)
        self.addCleanup(Ability.configure_learning, None)
        self.skills = {name: Skill.from_json(deepcopy(doc)) for name, doc in self.skill_documents.items()}
        self.skill_registry = NS(get=lambda **kw: self.skills[kw['name']],
                                 get_or_none=lambda **kw: self.skills.get(kw.get('name')),
                                 all_skills=lambda: list(self.skills.values()))
        self.weather = NS(weather_info=NS(sunlight=self.enums.get('timeAndWeather').SUN_LIGHT))
        self.registries = NS(skill_registry=self.skill_registry, spell_registry=NS(all_spells=lambda: []),
                             room_registry=self.rooms,
                             group_registry=NS(all_groups=lambda: []),
                             character_registry=NS(get=lambda **kw: self.actor),
                             interp_registry=NS(get_or_none=lambda **kw: self.command(kw['name'])))
        CharacterApi.lazy_load(self.weather, self.registries)
        self.effects = EffectHandler(self.enums)
        self.skill_api = SkillApi(self.skill_registry, self.enums)
        self.actor.character_class.name = 'thief'
        self.actor.level = 20
        self.actor.character_attributes.position = self.enums.get('positions').POS_STANDING
        self.room.name = 'Visible room'
        self.room.description = 'Visible description'
        self.room.sector_type = self.enums.get('sectorTypes').SECT_FIELD
        self.victim = self.character('hidden target')
        self.victim.character_class.name = 'thief'
        self.victim.level = 20
        self.victim.room_id = self.room.id
        self.victim.character_attributes.position = self.enums.get('positions').POS_STANDING
        self.movement = Movement.__new__(Movement)
        self.movement.skill_registry = self.skill_registry
        self.movement.skill_api = self.skill_api
        self.movement.effect_handler = self.effects
        self.movement.affected_bits = self.enums.get('affectedBy')

    def flag(self, actor, name, enabled=True):
        CharacterApi.set_affected_by_name(actor, self.enums.get('affectedBy'), name, enabled)

    def npc(self):
        return Mobile(id='npc', area_id=self.room.area_id, room_id=self.room.id,
                      name='npc', sex='1', level=20, gold=0, silver=0, vnum='1',
                      short_description='npc', long_description='npc', description='',
                      race='human', flags='', alignment='0', group='', dam_type='bash',
                      size='medium', material='flesh', hit_roll=0,
                      character_attributes=deepcopy(self.actor.character_attributes),
                      status_flags=StatusFlags.default())


class ResourceAndDefenseParityFixture(SharedFixture, Fixture):
    pass


class SkillProficiencyParityFixture(SharedFixture, Fixture):
    pass


class PerceptionParityFixture(SharedFixture, Fixture):
    pass


class AutomaticRoomViewParityFixture(SharedFixture, Fixture):

    def setUp(self):
        super().setUp()
        self.bus = NS(send_to_character=AsyncMock(), text_to_message=lambda text: text)
        self.rooms_handler = RoomHandler(self.bus, NS(), self.registries)
        self.player_handler = PlayerHandler.__new__(PlayerHandler)
        self.player_handler.command_audit = None
        self.player_handler.message_bus = self.bus
        self.player_handler.info_commands = NS(PlayerActBits=self.enums.get('playerActBits'))
        self.player_handler.print_players_in_room = AsyncMock()
        self.mobile_handler = NS(print_mobiles_in_room=AsyncMock())
        self.context = NS(room_handler=lambda: self.rooms_handler, mobile_handler=lambda: self.mobile_handler)

    def context_for_look(self):
        handlers = {'rh': self.rooms_handler, 'mh': self.mobile_handler}
        return Context(character=self.actor, command=self.command('look'), room=self.room, registry_service=self.registries, result='', parameters=[], handler_service=NS(get_handler=handlers.get))
