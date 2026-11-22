from tests.support.isolation import Fixture
import unittest
from dataclasses import asdict
from unittest.mock import Mock, patch
from tests.support.runtime.world_updates import Character  # Initialize isolated package imports.
from mobile.ArmorClass import ArmorClass
from mobile.Dice import Dice
from mobile.Mobile import Mobile
from mobile.MobileFactory import MobileFactory


class MobileArmorIsolationFixture(Fixture):

    def setUp(self):
        self.prototype = Mobile.from_json(dict(id='prototype', area_id='area', room_id='', name='guard', sex='male', level=10, gold=0, silver=0, vnum='100', short_description='a guard', long_description='A guard is here.', description='A guard.', race='human', flags='', alignment='0', group='', dam_type='slash', size='medium', material='flesh', hit_roll=3, hit_dice=Dice(2, 6, 5), mana_dice=Dice(1, 6, 0), damage_dice=Dice(1, 4, 0), armor_class=ArmorClass(pierce=70, slash=60, bash=50, exotic=40)))
        self.enums = Mock()
        for name in ('_apply_mob_stat_bonuses', '_apply_affected_by'):
            patcher = patch.object(MobileFactory, name)
            patcher.start()
            self.addCleanup(patcher.stop)
