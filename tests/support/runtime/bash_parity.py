from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from tests.support.runtime.combat_survival import Components


Module = Components["interp.commands.Fight"]


class BashParityFixture(Fixture):

    def setUp(self):
        self.commands = Module.Fight.__new__(Module.Fight)
        self.actor = self.entity()
        self.actor.id = 'actor'
        self.victim = self.entity()
        self.victim.id = 'victim'
        self.skill = SimpleNamespace(name='bash', beats=13)
        self.room = SimpleNamespace(contents={}, characters={})
        self.context = SimpleNamespace(finish=Mock())
        self.commands.game_parameters = SimpleNamespace(PULSE_VIOLENCE=SimpleNamespace(value=10))
        self.commands.AffectBits = object()
        self.commands.skill_registry = SimpleNamespace(get=Mock(return_value=SimpleNamespace(name='dodge')))
        self.commands.skill_api = SimpleNamespace(get_rating=Mock(side_effect=lambda actor, skill: 80 if skill.name == 'bash' else 0))
        self.commands.fight_api = SimpleNamespace(build_fight_view=Mock(return_value=SimpleNamespace(skill=self.skill, room=self.room, victim=self.victim)), evaluate_guards_only_view=Mock(return_value=None))
        self.commands.fight_handler = SimpleNamespace(_mob_has_off=Mock(return_value=False), damage=Mock(return_value={}), build_round_payload=Mock(return_value={'to_char': 'round'}))
        for name, options in (('is_npc', {'side_effect': lambda entity: entity.is_npc}), ('is_awake', {'return_value': True}), ('get_attribute_bonus', {'return_value': {'defensive': 0}}), ('is_affected_by_name', {'return_value': False}), ('set_position', {'side_effect': lambda entity, name: setattr(entity.character_attributes, 'position', name)})):
            patcher = patch.object(Module.CharacterApi, name, create=True, **options)
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def entity():
        return SimpleNamespace(equipped=None, is_npc=False, level=20, size=2, carry_weight=lambda: 0, armor_class=SimpleNamespace(bashing=0), status_flags=SimpleNamespace(pulse_wait=0, pulse_daze=0), character_attributes=SimpleNamespace(strength=18, dexterity=15, position='POS_FIGHTING'))
