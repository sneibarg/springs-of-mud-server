from tests.support.builders.characters import build_character_data, Positions, AffectedBy
from tests.support.isolation import Fixture
from tests.support.paths import REPO_ROOT
import asyncio
import os
import sys
import unittest
from enum import IntEnum
from types import ModuleType
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch


SRC_PATH = os.path.abspath(os.path.join(str(REPO_ROOT), "src"))


from game.UpdateHandler import UpdateHandler
from game.EntityUpdateHandler import EntityUpdateHandler
from game.AnimateEntity import AnimateEntity
from mobile.Mobile import Mobile
from combat.CombatHandler import FightHandler
from item.EffectUpdateHandler import EffectUpdateHandler
from item.ItemUpdateHandler import ItemUpdateHandler
from item.Item import Item
from area.Room import Room
from game.GamePayload import GamePayload
from item.Effect import Effect
from player.Character import Character


class UpdateHandlerActivePlayersFixture(Fixture):

    def setUp(self):
        from api.CharacterApi import CharacterApi
        self.enterContext(patch.object(CharacterApi, 'GameParameters', IntEnum('GameParameters', {'LEVEL_IMMORTAL': 52})))

    def _object_update_fixture(self):
        self.enterContext(patch('api.CharacterApi.CharacterApi.positions', Positions, create=True))
        self.enterContext(patch('util.LookupUtil.LookupUtil.object_visible', return_value=True))
        handler, registries, bus = self._handler([])
        handler = handler.item_update_handler
        handler.ItemTypes = SimpleNamespace(ITEM_CORPSE_PC=SimpleNamespace(name='ITEM_CORPSE_PC'))
        handler.WearLocation = SimpleNamespace(WEAR_FLOAT=SimpleNamespace(value=17))
        handler.WearFlags = SimpleNamespace(ITEM_TAKE=SimpleNamespace(value=1))
        handler.enum_provider.get.return_value = SimpleNamespace(OBJ_VNUM_PIT=SimpleNamespace(value=999))
        registries.shop_registry.find_by_keeper_vnum.return_value = None
        room = SimpleNamespace(contents={}, characters={}, mobiles={}, players_in_room=lambda: [SimpleNamespace(id='observer', character_attributes=None)])
        room.player_targets = lambda actor: [ch for ch in room.players_in_room() if ch is not actor]
        room.remove_item_from_room = lambda item: room.contents.pop(item.id, None)
        registries.room_registry.all_rooms.return_value = [room]
        handler.effect_update_handler.expired_messages = Mock(return_value=[])
        item = SimpleNamespace(id='stock', short_description='a trinket', item_type='ITEM_TRASH', cost=29, timer=1, wear_loc=-1, contains=[])
        return (handler, registries, bus, room, item)

    def _handler(self, playing_characters):
        registry_service = Mock()
        registry_service.character_registry.all_characters.return_value = []
        registry_service.room_registry.all_rooms.return_value = []
        registry_service.skill_registry = Mock()
        registry_service.spell_registry = Mock()
        registry_service.combat_registry = Mock()
        message_bus = Mock()
        message_bus.text_to_message.side_effect = lambda text: text
        message_bus.send_to_character = AsyncMock()
        message_bus.send_to_room = AsyncMock()
        message_bus.send_prompt = AsyncMock()
        session_handler = Mock()
        session_handler.get_playing_sessions.return_value = [SimpleNamespace(character=character, metadata={}) for character in playing_characters]
        effect_handler = Mock()
        effect_handler.tick_effects.return_value = SimpleNamespace(expired_effects=[])
        enum_provider = Mock(get=Mock(return_value=None))
        fight_handler = Mock()
        fight_handler.PositionsEnum = Positions
        fight_handler.apply_periodic_damage = AsyncMock()
        effect_updates = EffectUpdateHandler(registry_service, enum_provider, effect_handler, fight_handler, message_bus)
        item_updates = ItemUpdateHandler(registry_service, enum_provider, effect_updates, message_bus)
        entity_updates = EntityUpdateHandler(registry_service, enum_provider, fight_handler, effect_updates, message_bus, SimpleNamespace(current_session=lambda entity: None))
        handler = UpdateHandler(weather_handler=Mock(), area_handler=Mock(), mobile_handler=Mock(), fight_handler=fight_handler, character_service=Mock(), session_handler=session_handler, enum_provider=enum_provider, entity_update_handler=entity_updates, item_update_handler=item_updates, advancement_handler=Mock(flush=AsyncMock()), wiz_handler=Mock(wiznet_targets=Mock(return_value=[])), message_bus=message_bus)
        handler.entity_update_handler.PositionsEnum = Positions
        handler.entity_update_handler.AffectedBits = AffectedBy
        effect_updates.PositionsEnum = Positions
        effect_updates.AffectedBits = AffectedBy
        effect_updates.rng = handler.entity_update_handler.rng
        registry_service.room_registry.get_or_none.return_value = SimpleNamespace(
            heal_rate=100, mana_rate=100, area_id='area')
        return (handler, registry_service, message_bus)

    @staticmethod
    def _spell_payload(name: str, handler_id: str, payload: dict):
        game_payload = GamePayload.from_json(payload)
        return SimpleNamespace(id=handler_id, name=name, handler_id=handler_id, message=lambda channel, key, fallback='', **tokens: game_payload.render(channel, key, fallback=fallback, **tokens))
