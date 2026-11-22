from tests.support.isolation import Fixture


"""ROM act_obj ownership and sacrifice rules through real collection guards."""


import builtins
import sys
import unittest
from enum import IntEnum
from types import SimpleNamespace as NS
from unittest.mock import patch
from tests.support.runtime import object_get_dynamic_commands as harness


RealItemApi = harness._load_module("loot_parity_item_api", "api/ItemApi.py").ItemApi


from api.ItemApi import ItemApi


ItemFactory = harness._load_module("parity_item_factory", "item/ItemFactory.py").ItemFactory


class WearFlags(IntEnum):
    ITEM_TAKE = 1
    ITEM_NO_SAC = 32768


class PlayerFlags(IntEnum):
    PLR_CANLOOT = 128


class ContainerFlags(IntEnum):
    CONT_CLOSED = 4


class ObjectLootAndSacrificeParityFixture(Fixture):

    def setUp(self):
        self.fixture = harness.ObjectGetDynamicCommandsFixture()
        object_module = sys.modules[harness.Object.__module__]
        interp_module = sys.modules[harness.InterpApi.__module__]
        for module in (object_module, interp_module):
            for name, value in (('ItemApi', RealItemApi),):
                swap = patch.object(module, name, value)
                swap.start()
                self.addCleanup(swap.stop)
        enums = {'wearFlags': WearFlags, 'playerActBits': PlayerFlags, 'containerState': ContainerFlags, 'wellKnownObjectVnums': NS(OBJ_VNUM_PIT=NS(value=999))}
        swap = patch.object(RealItemApi, 'get_enum', side_effect=enums.__getitem__)
        swap.start()
        self.addCleanup(swap.stop)
        swap = patch.object(RealItemApi, 'can_see_object', return_value=True)
        swap.start()
        self.addCleanup(swap.stop)
        swap = patch.object(harness._CharacterApi, 'is_same_group', create=True, side_effect=lambda a, b: (a.leader or a) is (b.leader or b))
        swap.start()
        self.addCleanup(swap.stop)
        self.actor = self.character('Tester')
        self.owner = self.character('Owner')
        self.room = harness._Room(id='room-1', contents={}, characters={self.actor.id: self.actor})
        self.other_room = harness._Room(id='room-2', contents={}, characters={self.owner.id: self.owner})
        self.commands = self.fixture._commands(self.room)
        self.commands.wear_flags = WearFlags
        self.commands.room_registry.all_rooms = lambda: [self.room, self.other_room]
        self.commands.registry_service.character_registry = NS(playing={self.actor.id: self.actor, self.owner.id: self.owner}, all_characters=lambda: [self.actor, self.owner])

    def character(self, name, **kwargs):
        character = self.fixture._build_character(name=name, **kwargs)
        character.leader = None
        return character

    @staticmethod
    def item(name='gem', **kwargs):
        values = dict(id=name, area_id='area-1', vnum='1', name=name, short_description=name, long_description='', material='stone', item_type='treasure', extra_flags='0', wear_flags='1', value0='0', value1='0', value2='0', value3='0', value4='0', condition='100', level=4, weight=1, cost=12, affect_data=[], contains=[])
        values.update(kwargs)
        return harness.Item(**values)

    def run_command(self, name, raw):
        context = self.fixture._build_context(raw, self.room, self.actor, name)
        return getattr(self.commands, 'do_' + name)(self.actor, context)

    def corpse(self, **kwargs):
        gem = self.item()
        corpse = self.item('corpse', item_type='pc_corpse', owner='Owner', contains=[gem], **kwargs)
        self.room.contents[corpse.id] = corpse
        return (corpse, gem)
