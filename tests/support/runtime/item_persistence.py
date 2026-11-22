from tests.support.builders.items import build_item_data
from tests.support.isolation import Fixture
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from tests.support.builders.characters import build_character_data
from interp.Context import Context
from interp.commands.Movement import Movement
from item.Effect import Effect
from item.Item import Item
from player.Character import Character
from player.CharacterService import CharacterService
from item.ItemFactory import ItemFactory


class ItemPersistenceFixture(Fixture):

    @staticmethod
    def _document(item_id, *, contains=None):
        return build_item_data(item_id, contains=contains)

    def _nested_document(self):
        child = self._document('gem')
        child.update(itemType='treasure', timer=5, effects=[{'type': 'spell.bless', 'level': 10, 'duration': 3, 'bitvector': 0}])
        return self._document('bag', contains=[self._document('pouch', contains=[child])])

    def _assert_contents(self, bag):
        self.assertIsInstance(bag, Item)
        self.assertEqual('bag', bag.id)
        self.assertEqual(1, len(bag.contains))
        pouch = bag.contains[0]
        self.assertIsInstance(pouch, Item)
        self.assertEqual('pouch', pouch.id)
        self.assertEqual(1, len(pouch.contains))
        gem = pouch.contains[0]
        self.assertIsInstance(gem, Item)
        self.assertEqual('gem', gem.id)
        self.assertEqual(5, gem.timer)
        self.assertIsInstance(gem.effects[0], Effect)
        self.assertEqual('spell.bless', gem.effects[0].type)
