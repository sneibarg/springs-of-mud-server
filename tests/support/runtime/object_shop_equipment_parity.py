from tests.support.isolation import prepare_fixture
from tests.support.isolation import Fixture


"""ROM24 shop object visibility, paired-slot fallback, and wield capacity."""


import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
from tests.support.runtime import object_haggle_parity as haggle
from tests.support.runtime.object_loot_and_sacrifice_parity import RealItemApi


h = haggle.h


ObjectModule = sys.modules[h.Object.__module__]


class ShopEquipmentParityFixture(Fixture):

    def setUp(self):
        self.base = prepare_fixture(self, haggle.ObjectHaggleParityFixture)
        self.actor, self.room, self.commands = (self.base.actor, self.base.room, self.base.commands)
        self.keeper, self.shop = (self.base.keeper, self.base.shop)
        self.swap = self.base.base.swap
        self.enums = self.base.base.enums
        self.swap(RealItemApi, 'get_enum', side_effect=self.enums.__getitem__)
        for module in (ObjectModule, sys.modules[h.InterpApi.__module__]):
            self.swap(module, 'ItemApi', new=RealItemApi)
        self.keeper.is_npc = True
        self.keeper.status_flags = NS(act=0, affected_by=0)
        self.actor.status_flags.affected_by = 0
        self.room.is_room_dark = lambda: False
        self.swap(ObjectModule.CharacterApi, 'get_enum', side_effect=self.enums.__getitem__)
        self.swap(ObjectModule.CharacterApi, 'is_affected', create=True, side_effect=lambda ch, bit: bool(ch.status_flags.affected_by & bit))
        self.actor.character_attributes.strength = 10
        self.bonus = self.swap(ObjectModule.CharacterApi, 'get_attribute_bonus', create=True, side_effect=lambda attr, value: {'wield': int(value)})
        self.commands.container_state = self.enums['containerState']
        self.commands.effect_handler = NS(remove_item_effects=Mock(), apply_item_effects=Mock())

    def item(self, name='sword', **kw):
        return self.base.item(name, **kw)

    def command(self, name, raw):
        return self.base.command(name, raw)[0]

    def pair(self, slots, flag, cursed_first=True, cursed_second=False):
        first = self.item('first', item_type='armor', wear_flags=str(flag), extra_flags=str(self.enums['itemFlags'].ITEM_NOREMOVE.value if cursed_first else 0))
        second = self.item('second', item_type='armor', wear_flags=str(flag), extra_flags=str(self.enums['itemFlags'].ITEM_NOREMOVE.value if cursed_second else 0))
        new = self.item('new', item_type='armor', wear_flags=str(flag))
        self.actor.loot.extend([first, second, new])
        self.actor.equip_item(first, slots[0])
        self.actor.equip_item(second, slots[1])
        return (first, second, new)
