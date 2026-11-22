from tests.support.isolation import prepare_fixture
from tests.support.isolation import Fixture


"""ROM24 bulk put selection, limits, silent skips, and transfer messages."""


import sys
import unittest
from unittest.mock import patch
from tests.support.runtime import object_container_shop_spell_parity as container_tests
from tests.support.runtime.object_loot_and_sacrifice_parity import RealItemApi


h = container_tests.h


class ObjectBulkPutParityFixture(Fixture):

    def setUp(self):
        self.base = prepare_fixture(self, container_tests.ObjectContainerShopSpellParityFixture)
        self.commands, self.room = (self.base.commands, self.base.room)
        self.enums, self.fixture = (self.base.enums, self.base.fixture)
        self.commands.container_state = self.enums['containerState']
        self.base.swap(RealItemApi, 'get_enum', side_effect=self.enums.__getitem__)
        self.commands.well_known_object_vnums = self.enums['wellKnownObjectVnums']
        for module in (sys.modules[h.Object.__module__], sys.modules[h.InterpApi.__module__]):
            self.base.swap(module, 'ItemApi', new=RealItemApi)
        self.visibility = self.base.swap(RealItemApi, 'can_see_object', side_effect=lambda room, actor, item: not getattr(item, 'hidden', False))
        self.actor = self.fixture._build_character()
        self.bag = self.base.bag()
        self.room.contents = {self.bag.id: self.bag}

    def item(self, name='gem', **kwargs):
        return self.base.item(name, **kwargs)

    def put(self, raw='all bag'):
        context = self.fixture._build_context(raw, self.room, self.actor, 'put')
        payload = self.commands.do_put(self.actor, context)
        self.assertTrue(context.done)
        return payload
