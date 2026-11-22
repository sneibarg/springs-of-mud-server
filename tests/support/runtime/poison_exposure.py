from tests.support.isolation import Fixture
import importlib.util
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from tests.support.runtime import acid_exposure as fixtures


with patch.dict(sys.modules, {'api.GameApi': SimpleNamespace(GameApi=fixtures.GameApi),
                              'item.Effect': fixtures.MODULES['item.Effect']}):
    spec = importlib.util.spec_from_file_location('_poison_exposure_test', fixtures.ROOT / 'src/util/PoisonExposure.py')
    MODULE = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(MODULE)


PoisonExposure = MODULE.PoisonExposure


class PoisonExposureFixture(Fixture):

    def setUp(self):
        self.effects = fixtures.EffectHandler(SimpleNamespace(get=fixtures.ENUMS.get))
        self.rng = Mock(number_range=Mock(return_value=1), number_percent=Mock(return_value=1))
        self.exposure = PoisonExposure(self.effects, fixtures.ENUMS['itemFlags'], fixtures.DATA['itemTable'], self.rng)

    @staticmethod
    def item(kind='food', **values):
        return SimpleNamespace(**dict(dict(item_type=kind, extra_flags=0, level=0, value0='10', value1='5', value3='0', contains=[]), **values))


class GasBreathIntegrationFixture(Fixture):
    pass
