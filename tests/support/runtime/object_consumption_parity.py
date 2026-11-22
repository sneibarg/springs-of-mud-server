from tests.support.isolation import Fixture


"""Pill casting and ingested poison, derived from ROM24 act_obj.c."""


import sys
import unittest
from enum import IntEnum
from types import SimpleNamespace as NS
from unittest.mock import patch
from tests.support.runtime import object_get_dynamic_commands as h


EffectUtil = h._load_module("consumption_effect_util", "util/EffectUtil.py").EffectUtil


with patch.dict(sys.modules, {"util.EffectUtil": NS(EffectUtil=EffectUtil)}):
    EffectHandler = h._load_module("consumption_effect_handler", "item/EffectHandler.py").EffectHandler
    SpellApi = h._load_module("consumption_spell_api", "api/SpellApi.py").SpellApi


RNG = h._load_module("consumption_rng", "game/RandomNumberGenerator.py").RandomNumberGenerator


class Where(IntEnum):
    TO_AFFECTS = 0
    TO_OBJECT = 1
    TO_WEAPON = 5


class Apply(IntEnum):
    APPLY_NONE = 0


class Affected(IntEnum):
    AFF_POISON = 4096


class ObjectConsumptionParityFixture(Fixture):

    def setUp(self):
        self.fixture = h.ObjectGetDynamicCommandsFixture()
        self.actor = self.fixture._build_character()
        self.actor.effects = []
        self.actor.status_flags.hunger = 0
        self.actor.status_flags.fullness = 0
        self.actor.status_flags.thirst = 0
        self.actor.status_flags.drunk = 0
        self.actor.status_flags.affected_by = 0
        self.actor.status_flags.assign_bitfield = lambda name, value: setattr(self.actor.status_flags, name, value)
        self.room = h._Room(id='room-1', contents={}, characters={})
        self.witness = NS(id='witness', name='', status_flags=NS(act=0, affected_by=0))
        self.room.characters[self.witness.id] = self.witness
        self.commands = self.fixture._commands(self.room)
        enums = {'whereAffect': Where, 'applyTypes': Apply, 'affectedBy': Affected, 'itemFlags': IntEnum('ItemFlags', {}), 'weaponType': IntEnum('WeaponType', {})}
        self.effects = EffectHandler(NS(get=enums.__getitem__))
        self.commands.effect_handler = self.effects
        self.commands.spell_api = SpellApi(self.effects, self.commands.interp_api)
        self.commands.cast_observations = []
        swap = patch.object(sys.modules[h.Object.__module__], 'RandomNumberGenerator', RNG)
        swap.start()
        self.addCleanup(swap.stop)
        swap = patch.object(RNG, 'number_bits', return_value=1)
        swap.start()
        self.addCleanup(swap.stop)

    @staticmethod
    def item(name='food', **kwargs):
        values = dict(id=name, area_id='area', vnum='1', name=name, short_description=name, long_description='', material='food', item_type='food', extra_flags='0', wear_flags='1', value0='5', value1='0', value2='', value3='0', value4='', condition='100', level=1, weight=1, cost=1, affect_data=[], contains=[])
        values.update(kwargs)
        return h.Item(**values)

    def eat(self, item):
        self.actor.loot.append(item)
        context = self.fixture._build_context(item.name, self.room, self.actor, 'eat')
        result = self.commands.do_eat(self.actor, context)
        self.assertTrue(context.done)
        return result

    def drink(self, item, raw=None):
        self.room.contents[item.id] = item
        context = self.fixture._build_context(item.name if raw is None else raw, self.room, self.actor, 'drink')
        return self.commands.do_drink(self.actor, context)

    def spell(self, name):
        return NS(name=name, handler_id='spell.' + name, target='CHAR_DEFENSIVE', lambdas=['lambda ctx: ctx.handler.cast_observations.append((ctx.spell.name, ctx.level, ctx.target, len(ctx.actor.loot)))', "lambda ctx: ctx.send(to_char=ctx.spell.name + ' effect.\\r\\n')", 'lambda ctx: ctx.mark_performed()'])

    def register_spells(self, *spells):
        self.commands.spell_registry = NS(all_spells=lambda: spells)

    def assert_poison(self, level, duration):
        self.assertEqual(1, len(self.actor.effects))
        effect = self.actor.effects[0]
        self.assertEqual(('spell.poison', level, duration, 'APPLY_NONE', 0, 'AFF_POISON'), (effect.type, effect.level, effect.duration, effect.location, effect.modifier, effect.bitvector))
        self.assertEqual(Affected.AFF_POISON, self.actor.status_flags.affected_by)
