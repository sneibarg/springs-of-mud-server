from tests.support.isolation import Fixture
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from tests.support.runtime.gameplay import SharedFixture, item
from api.CharacterApi import CharacterApi
from api.MovementApi import MovementApi
from area.Exit import Exit
from area.Room import Room
from interp.Context import Context
from interp.commands.Movement import Movement
from skill.Ability import Ability
from player.PlayerHandler import PlayerHandler


class MovementFixture(SharedFixture):
    def setUp(self):
        super().setUp()
        self.room.vnum = '100'
        self.destination = Room(id='destination', vnum='101', area_id='area', sector_type=0)
        self.temple = Room(id='temple', vnum='3001', area_id='temple-area', sector_type=0)
        self.world = [self.room, self.destination, self.temple]
        self.rooms.all_rooms = lambda: self.world
        self.rooms.get_or_none = lambda **kw: next((room for room in self.world if all(str(getattr(room, key)) == str(value) for key, value in kw.items())), None)
        self.registries.room_registry = self.rooms
        self.fight = NS(stop_fighting=Mock(side_effect=lambda character, **kw: setattr(character, 'fighting', None)),
                        aggressive_entry_rounds=lambda *args: [])
        self.movement = Movement(self.registries, NS(), self.fight, self.enums, self.api, self.skill_api, self.effects)
        self.exit_flags = self.enums.get('exitFlags')
        self.exit = Exit(0, '', 'gate', int(self.exit_flags.EX_ISDOOR), 99, 101, self.destination.id, self.room.id)
        self.reverse = Exit(2, '', 'gate', int(self.exit_flags.EX_ISDOOR), 99, 100, self.room.id, self.destination.id)
        self.room.exits = [self.exit]
        self.destination.exits = [self.reverse]
        self.key = item('key', vnum='99')
        self.actor.loot.append(self.key)

    def ctx(self, name, text='', character=None):
        character = character or self.actor
        context = Context(character=character, command=self.command(name), parameters=[], result=text,
                          room=self.rooms.get_or_none(id=character.room_id), registry_service=self.registries)
        return context

    def attempt(self, name, text='', character=None):
        return getattr(self.movement, 'do_' + name)(character or self.actor, self.ctx(name, text, character))

    def portal(self, charges=0, gates=0, flags=0):
        portal = item('portal', itemType='portal', value0=str(charges), value1=str(flags),
                      value2=str(gates), value3=self.destination.vnum, value4='99')
        self.room.add_item_to_room(portal)
        return portal

    def follower(self, name='follower'):
        follower = self.character(name)
        follower.master = self.actor
        follower.character_attributes.position = CharacterApi.pos_value('POS_STANDING')
        follower.room_id = self.room.id
        self.room.add_player_to_room(follower)
        return follower

    @staticmethod
    def message_keys(payload):
        return ([payload['message_key']] if payload.get('message_key') else []) + [key for entry in payload.get('payloads', []) for key in MovementFixture.message_keys(entry)]


class TravelRulesFixture(MovementFixture, Fixture):
    pass


class RecallRulesFixture(MovementFixture, Fixture):
    pass


class LockRulesFixture(MovementFixture, Fixture):
    pass


class PortalRulesFixture(MovementFixture, Fixture):
    pass


class PostureAndVisibilityFixture(MovementFixture, Fixture):

    def bed(self, flags=None):
        furniture = self.enums.get('furnitureFlags')
        bed = item('bed', itemType='furniture', value0='1', value2=str(int(flags if flags is not None else furniture.SLEEP_ON | furniture.REST_ON | furniture.SIT_ON | furniture.STAND_ON)), value3='200', value4='150')
        self.room.add_item_to_room(bed)
        return bed
