from tests.support.isolation import Fixture
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from tests.support.runtime import mobile_armor_isolation as mobile_fixtures
from tests.support.runtime import item_persistence as item_fixtures
from game.Equipped import Equipped
from item.Effect import Effect
from item.ExtraDescriptionData import ExtraDescriptionData
from item.Item import Item
from item.ItemFactory import ItemFactory
from item.ItemService import ItemService
from mobile.MobileFactory import MobileFactory
from mobile.MobileService import MobileService


class RuntimeFactoryFixture(Fixture):

    def item(self, identifier):
        return Item.from_json(item_fixtures.ItemPersistenceFixture._document(identifier))
