from tests.support.isolation import prepare_fixture
from tests.support.isolation import Fixture


"""ROM24 currency drop merging and pickup/sacrifice autosplit regressions."""


import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from tests.support.runtime import object_container_shop_spell_parity as fixtures
from tests.support.runtime.object_loot_and_sacrifice_parity import RealItemApi, ItemFactory


h = fixtures.h


ObjectModule = sys.modules[h.Object.__module__]


CommunicationsApi = ObjectModule.CommunicationsApi


class ObjectCurrencyParityFixture(Fixture):

    def setUp(self):
        self.base = prepare_fixture(self, fixtures.ObjectContainerShopSpellParityFixture)
        self.commands, self.room, self.actor = (self.base.commands, self.base.room, self.base.actor)
        self.fixture = self.base.fixture
        self.enums = self.base.enums
        self.commands.PlayerActBits = self.enums['playerActBits']
        self.commands.well_known_object_vnums = self.enums['wellKnownObjectVnums']
        self.room.characters = {self.actor.id: self.actor}
        self.actor.gold, self.actor.silver = (20, 100)
        self.actor.status_flags.act = self.enums['playerActBits'].PLR_AUTOSPLIT.value
        for module in (ObjectModule, sys.modules[h.InterpApi.__module__]):
            self.base.swap(module, 'ItemApi', new=RealItemApi)
        self.base.swap(ObjectModule, 'ItemFactory', new=ItemFactory)
        self.base.swap(RealItemApi, 'get_enum', side_effect=self.enums.__getitem__)
        self.base.swap(ObjectModule.CharacterApi, 'is_same_group', create=True, side_effect=lambda a, b: getattr(a, 'leader', None) is getattr(b, 'leader', None))
        self.base.swap(CommunicationsApi, 'is_charmed', side_effect=lambda ch: getattr(ch, 'charmed', False))
        self.base.swap(RealItemApi, 'can_see_object', return_value=True)
        self.prototypes = {}
        for name, silver, gold, text in [('SILVER_ONE', 1, 0, 'a silver coin'), ('GOLD_ONE', 0, 1, 'a gold coin'), ('SILVER_SOME', 0, 0, '%d silver coins'), ('GOLD_SOME', 0, 0, '%d gold coins'), ('COINS', 0, 0, '%d silver and %d gold coins')]:
            vnum = getattr(self.commands.well_known_object_vnums, 'OBJ_VNUM_' + name).value
            self.prototypes[str(vnum)] = self.base.item(name, vnum=vnum, item_type='money', value0=str(silver), value1=str(gold), short_description=text)
        self.commands.item_registry = NS(get=lambda **kw: self.prototypes[kw['vnum']])

    def context(self, name, raw):
        return self.fixture._build_context(raw, self.room, self.actor, name)

    def drop(self, raw):
        return self.commands.do_drop(self.actor, self.context('drop', raw))

    def member(self, name='ally', **kwargs):
        ch = self.fixture._build_character()
        ch.id, ch.name, ch.silver, ch.gold = (name, name, 0, 0)
        ch.__dict__.update(kwargs)
        self.room.characters[name] = ch
        return ch

    def money(self, silver, gold=0):
        return ItemFactory.create_money(gold, silver, self.commands.item_registry, self.commands.well_known_object_vnums)

    def pickup(self, silver, gold=0, container=None):
        money = self.money(silver, gold)
        if container is None:
            self.room.contents[money.id] = money
        else:
            container.contains.append(money)
        return self.commands._get_one(self.actor, self.room, self.context('get', 'coins'), money, container)
