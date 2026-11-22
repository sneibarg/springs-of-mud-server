from tests.support.isolation import module_replacements
from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import importlib.util
import sys
import types
import unittest
from types import SimpleNamespace


ROOT = REPO_ROOT


SRC = ROOT / "src"




class _Mobile:
    pass


class _GameApi:
    pass


def _load_character_api():
    module_name = '_test_character_api_module'
    player_package = types.ModuleType('player')
    player_package.__path__ = []
    mobile_package = types.ModuleType('mobile')
    mobile_package.__path__ = []
    replacements = {'mobile': mobile_package, 'mobile.Mobile': types.SimpleNamespace(Mobile=_Mobile), 'player': player_package, 'player.Character': types.SimpleNamespace(Character=object), 'api.GameApi': types.SimpleNamespace(GameApi=_GameApi), 'game.AnimateEntity': types.SimpleNamespace(AnimateEntity=object), 'util.GenericUtil': types.SimpleNamespace(GenericUtil=types.SimpleNamespace(to_int=lambda value, default=0: int(value))), 'game.RandomNumberGenerator': types.SimpleNamespace(RandomNumberGenerator=lambda: SimpleNamespace())}
    with module_replacements(replacements):
        spec = importlib.util.spec_from_file_location(module_name, SRC / 'api' / 'CharacterApi.py')
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module.CharacterApi


CharacterApi = _load_character_api()


CharacterApi.GameParameters = SimpleNamespace(
    LEVEL_IMMORTAL=SimpleNamespace(value=55),
    HERO=SimpleNamespace(value=51),
)


CharacterApi.get_trust = classmethod(lambda cls, character: getattr(character, "level", 0))


class CharacterApiImmortalFixture(Fixture):
    pass
