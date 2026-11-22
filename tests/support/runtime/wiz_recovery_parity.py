from tests.support.isolation import Fixture


"""Isolate command methods from bootstrap dependencies; exercise ROM state transitions."""


from tests.support.paths import REPO_ROOT
import ast
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock


ROOT = REPO_ROOT


def methods(path, class_name, names, scope):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    cls.body = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    cls.decorator_list = []
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), path, 'exec'), scope)
    return scope[class_name]


class ImmortalRecoveryFixture(Fixture):

    def setUp(self):
        self.api = NS(is_npc=lambda v: v.npc, get_trust=lambda v: 60, enum_bit=lambda *a: 1, unset_act_flags=lambda v, bit: setattr(v, 'aggressive', False))
        scope = {'CharacterApi': self.api, 'GenericUtil': NS(to_int=lambda v, d: int(v)), 'FightUtil': NS(entity_position_value=lambda v: v.character_attributes.position), 'LookupUtil': NS(people=lambda room: [*room.characters.values(), *room.mobiles.values()])}
        Fight = methods('src/combat/CombatHandler.py', 'FightHandler', {'update_pos', '_set_position', '_set_default_combat_position', 'stop_fighting'}, scope)
        self.fight = Fight()
        self.fight.PositionsEnum = NS(**{name: NS(value=i) for i, name in enumerate(['POS_DEAD', 'POS_MORTAL', 'POS_INCAP', 'POS_STUNNED', 'POS_SLEEPING', 'POS_RESTING', 'POS_STANDING'])})
        self.fight.combat_registry = NS(get_by_combatant=lambda _: [])
        self.fight.room_registry = NS(all_rooms=lambda: [self.room])
        self.fight.effect_handler = NS(affect_strip=self.strip)
        self.WizApi = methods('src/api/WizApi.py', 'WizApi', {'restore_character'}, {})
        self.util = NS(argument_text=lambda result, params: params, room_of_entity=lambda registry, v: self.room if v.room_id else None, find_world_entity=lambda *a, **kw: self.target, display_name=lambda v: v.name)
        self.interp = NS(command_payload=lambda key, **kwargs: dict(message_key=key, **kwargs))
        Wiz = methods('src/interp/commands/Wiz.py', 'Wiz', {'do_restore', 'do_peace', '_actor_target_tokens'}, {'WizApi': self.WizApi, 'WizUtil': self.util, 'CharacterApi': self.api, 'InterpApi': self.interp})
        self.wiz = Wiz()
        self.actor = self.entity('admin')
        self.target = self.entity('target')
        self.room = NS(characters={'a': self.actor, 't': self.target}, mobiles={}, vnum=1)
        self.wiz.room_registry = NS(get_or_none=lambda **kw: self.room)
        self.wiz.character_registry = None
        self.wiz.interp_api = NS(evaluate_guards_only=lambda *a: None)
        self.wiz.fight_handler = self.fight
        self.wiz.ActBitsEnum = None
        self.wiz.GameParameters = NS(MAX_LEVEL=NS(value=60))
        self.wiz.wiz_handler = NS(session_handler=NS(get_playing_sessions=lambda: [NS(character=v) for v in [self.actor, self.target]]))

    @staticmethod
    def entity(name, npc=False, position=6, hit=10):
        return NS(id=name, name=name, npc=npc, character_attributes=NS(position=position), hit=hit, mana=1, movement=1, max_hit=100, max_mana=80, max_movement=60, effects=[], fighting=None, room_id='room', default_pos=5, aggressive=True)

    @staticmethod
    def strip(victim, name):
        victim.effects[:] = [e for e in victim.effects if e != name]

    def context(self, argument):
        return NS(character=self.actor, room=self.room, result=None, parameters=argument, command=NS(name='restore'), finish=Mock())
