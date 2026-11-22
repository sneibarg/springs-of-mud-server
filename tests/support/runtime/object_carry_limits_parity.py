from tests.support.isolation import prepare_fixture
from tests.support.isolation import Fixture


"""Recursive object counts, carried weights, and command-specific carry limits."""


import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from tests.support.runtime import object_container_shop_spell_parity as fixtures


h = fixtures.h


ItemApi = fixtures.RealItemApi


stubs = {name: NS(**{attr: object}) for name, attr in (
    ("player.CharacterAttributes", "CharacterAttributes"), ("player.ArmorClass", "ArmorClass"),
    ("player.CharacterClass", "CharacterClass"), ("player.CharacterFlags", "CharacterFlags"),
    ("player.CharacterRace", "CharacterRace"), ("interp.PromptFormat", "PromptFormat"),
    ("game.StatusFlags", "StatusFlags"))}


with patch.dict(sys.modules, stubs):
    Entity = h._load_module("carry_entity", "game/AnimateEntity.py").AnimateEntity
    with patch.dict(sys.modules, {"game.AnimateEntity": NS(AnimateEntity=Entity)}):
        Character = h._load_module("carry_character", "player/Character.py").Character


class ObjectCarryLimitsParityFixture(Fixture):

    def setUp(self):
        self.base = prepare_fixture(self, fixtures.ObjectContainerShopSpellParityFixture)
        self.actor, self.room, self.commands = (self.base.actor, self.base.room, self.base.commands)
        self.actor.gold = self.actor.silver = 0
        self.wire(self.actor)

    def wire(self, actor):
        actor.carry_count = lambda: ItemApi.carried_count(actor)
        actor.carry_weight = lambda: ItemApi.carried_weight(actor)
        actor.max_items = lambda: actor.character_attributes.max_items
        actor.max_weight = lambda: actor.character_attributes.max_weight
        actor.character_attributes.max_items = 10
        actor.character_attributes.max_weight = 100

    def item(self, name='sword', **kw):
        kw.setdefault('item_type', 'weapon')
        return self.base.item(name, **kw)

    def bag(self, **kw):
        return self.base.bag(**kw)

    def get(self, item, container=None):
        context = self.base.fixture._build_context('sword', self.room, self.actor)
        if container is None:
            self.room.contents[item.id] = item
        else:
            container.contains.append(item)
        return self.commands._get_one(self.actor, self.room, context, item, container)
