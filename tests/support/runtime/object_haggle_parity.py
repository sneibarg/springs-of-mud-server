from tests.support.isolation import prepare_fixture
from tests.support.isolation import Fixture


"""ROM24 transaction haggle rolls, rounding, caps, guards, and learning."""


import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from tests.support.runtime import object_container_shop_spell_parity as fixtures


h = fixtures.h


ObjectModule = sys.modules[h.Object.__module__]


class ObjectHaggleParityFixture(Fixture):

    def setUp(self):
        self.base = prepare_fixture(self, fixtures.ObjectContainerShopSpellParityFixture)
        self.actor, self.room, self.commands = (self.base.actor, self.base.room, self.base.commands)
        self.shop = self.base.fixture._build_shop()
        self.shop.buy_type0 = self.base.enums['itemTypes'].ITEM_WEAPON.value
        self.shop.buy_type1 = self.base.enums['itemTypes'].ITEM_TRASH.value
        self.keeper = NS(id='keeper', vnum='100', inventory=[], short_description='the shopkeeper', gold=100, silver=0)
        self.room.mobiles = {self.keeper.id: self.keeper}
        self.commands._find_keeper = Mock(return_value=(self.keeper, self.shop, ''))
        self.actor.level = 20
        self.actor.gold, self.actor.silver = (100, 0)
        self.actor.skill_level = lambda name: 80
        self.actor.character_class = NS(name='thief')
        self.skill = NS(id='haggle-id', level_by_class={'thief': 1})
        self.commands.skill_registry = NS(get_or_none=lambda **kw: self.skill if kw.get('name') == 'haggle' else None)
        self.roll = self.base.swap(fixtures.consumption.RNG, 'number_percent', return_value=50)
        self.improve = self.base.swap(ObjectModule.Ability, 'check_improve')

    def item(self, name='sword', **kw):
        kw.setdefault('item_type', 'weapon')
        kw.setdefault('cost', 101)
        kw.setdefault('timer', 0)
        return self.base.item(name, **kw)

    def command(self, name, raw):
        context = self.base.fixture._build_context(raw, self.room, self.actor, name)
        payload = getattr(self.commands, 'do_' + name)(self.actor, context)
        self.assertTrue(context.done)
        return (payload, context)

    def wealth(self, actor):
        return actor.gold * 100 + actor.silver

    def pet_shop(self):
        proto = NS(level=3, short_description='a puppy')
        self.base.swap(h.Shop, 'is_pet_shop', return_value=True)
        self.base.swap(h.Shop, 'pet_stock_room', return_value=NS())
        self.base.swap(h.Shop, 'find_pet', return_value=proto)

        def purchase(actor, room, prototype, name, cost, *flags):
            h.Shop._deduct_money(actor, cost)
            actor.pet = NS(short_description='a puppy', name=name)
            return actor.pet
        return self.base.swap(h.Shop, 'complete_pet_purchase', side_effect=purchase)
