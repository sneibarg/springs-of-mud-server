from tests.support.isolation import prepare_fixture
from tests.support.isolation import Fixture


"""ROM act_obj put capacity, loaded shop types, and obj_cast_spell targeting."""


from tests.support.paths import REPO_ROOT
import json
import sys
import unittest
from enum import IntEnum
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from tests.support.runtime import object_consumption_parity as consumption


h = consumption.h


RealItemApi = h._load_module("container_parity_item_api", "api/ItemApi.py").ItemApi


GameApi = sys.modules[h.Item.__module__].GameApi


ROOT = REPO_ROOT


class ObjectContainerShopSpellParityFixture(Fixture):

    def setUp(self):
        self.base = prepare_fixture(self, consumption.ObjectConsumptionParityFixture)
        self.actor, self.room, self.commands = (self.base.actor, self.base.room, self.base.commands)
        self.fixture = self.base.fixture
        data = json.loads((ROOT / 'resources/collections/SOMDB.GameData.json').read_text(encoding='utf-8'))[0]
        self.enums = {name: IntEnum(name, values) for name, values in data['enums'].items()}
        self.item_table = data['itemTable']
        self.swap(GameApi, 'item_table_map', return_value=self.item_table)
        self.swap(RealItemApi, 'get_enum', side_effect=self.enums.__getitem__)
        self.swap(RealItemApi, 'can_see_object', return_value=True)
        for module in (sys.modules[h.Object.__module__], sys.modules[h.InterpApi.__module__]):
            self.swap(module, 'ItemApi', new=RealItemApi)
        self.commands.item_types = self.enums['itemTypes']
        self.commands.item_flags = self.enums['itemFlags']
        self.commands.wear_flags = self.enums['wearFlags']
        self.commands.fight_handler = NS(is_safe=Mock(return_value=(False, '')), is_safe_spell=Mock(return_value=False))

    def swap(self, target, name, **kwargs):
        swap = patch.object(target, name, **kwargs)
        result = swap.start()
        self.addCleanup(swap.stop)
        return result

    @staticmethod
    def item(name='gem', **kwargs):
        kwargs.setdefault('item_type', 'gem')
        return consumption.ObjectConsumptionParityFixture.item(name, **kwargs)

    def put(self, obj, container):
        self.actor = self.fixture._build_character(obj, container)
        self.room.contents = {}
        context = self.fixture._build_context(obj.name + ' ' + container.name, self.room, self.actor, 'put')
        payload = self.commands.do_put(self.actor, context)
        self.assertTrue(context.done)
        return payload

    def bag(self, **kwargs):
        values = dict(item_type='container', weight=2, value0='10', value3='5', value4='100')
        values.update(kwargs)
        return self.item('bag', **values)

    def assert_put_blocked(self, obj, bag, message):
        original = list(bag.contains)
        payload = self.put(obj, bag)
        self.assertEqual(message + '\r\n', payload['to_char'])
        self.assertIn(obj, self.actor.loot)
        self.assertEqual(original, bag.contains)
        self.assertNotIn('to_room', payload)

    def cast(self, category, target=None, command='recite'):
        spell = self.base.spell('test')
        spell.target = category
        self.commands.cast_observations.clear()
        self.commands.spell_api.start_offensive_combat = Mock()
        context = self.fixture._build_context('', self.room, self.actor, command)
        result = self.commands._cast_item_spell(self.actor, self.room, self.item(value0='17'), spell, target=target, target_name='unused', command_context=context)
        return result
