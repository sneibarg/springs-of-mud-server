"""Standalone scan regressions derived from ROM24 src/scan.c."""
import unittest
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from tests.support.runtime.movement import MovementFixture
from api.CharacterApi import CharacterApi
from area.Exit import Exit
from area.Room import Room
from interp.CommandAccess import CommandAccess
from interp.CommandExecutor import CommandExecutor
from interp.InterpService import InterpService
from interp.commands.Info import Info
from player.PlayerHandler import PlayerHandler


class ScanTests(MovementFixture, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        super().setUp()
        self.info = Info.__new__(Info)
        self.info.room_registry = self.rooms
        self.observer = self.follower('Observer')

    def occupant(self, room, name):
        entity = self.character(name)
        entity.room_id = room.id
        entity.character_attributes.position = CharacterApi.pos_value('POS_STANDING')
        room.add_player_to_room(entity)
        return entity

    def scan(self, argument=''):
        context = self.ctx('scan', argument)
        result = self.info.do_scan(self.actor, context)
        self.assertTrue(context.done)
        return result['payloads']

    @staticmethod
    def lines(payloads):
        return [p['to_char'] for p in payloads if 'to_char' in p]

    def chain(self, door=0, count=4):
        current = self.room
        result = []
        self.room.exits.clear()
        generation = len(self.world)
        for depth in range(1, count + 1):
            room = Room(id=f'chain{generation}-{depth}', vnum=str(200 + len(self.world)),
                        area_id='area', sector_type=0)
            self.world.append(room)
            current.exits.append(Exit(door, '', 'gate', int(self.exit_flags.EX_CLOSED),
                                      0, room.vnum, room.id, current.id))
            self.occupant(room, f'Depth{depth}')
            result.append(room)
            current = room
        return result

    def test_default_lists_current_and_all_six_neighbors_only(self):
        self.room.exits.clear()
        exits = []
        for door, direction in enumerate(self.command('scan').rules['directions']):
            rooms = self.chain(door, 2)
            # Keep the earlier exits while adding the next direction.
            exits.append(self.room.exits[0])
            self.assertEqual(2, len(rooms))
        self.room.exits = exits
        lines = self.lines(self.scan())
        self.assertEqual('Looking around you see:\r\n', lines[0])
        self.assertIn('Observer, right here.\r\n', lines)
        for direction in self.command('scan').rules['directions']:
            self.assertIn(f'Depth1, nearby to the {direction}.\r\n', lines)
        self.assertFalse(any('Depth2' in line or 'actor,' in line for line in lines))

    def test_directional_range_closed_doors_aliases_and_ignored_tail(self):
        for door, direction in enumerate(self.command('scan').rules['directions']):
            self.chain(door)
            for argument in (direction, direction[0], direction.upper() + ' ignored'):
                with self.subTest(argument=argument):
                    self.assertEqual([
                        f'You peer intently {direction}.\r\n',
                        f'Depth1, nearby to the {direction}.\r\n',
                        f'Depth2, not far {direction}.\r\n',
                        f'Depth3, off in the distance {direction}.\r\n',
                    ], self.lines(self.scan(argument)))
        self.assertEqual(self.room.id, self.actor.room_id)

    def test_invalid_direction_emits_only_error_without_room_notice(self):
        for argument in ('ne', 'nor', 'somebody'):
            self.assertEqual([{'to_char': 'Which way do you want to scan?\r\n'}], self.scan(argument))

    def test_missing_and_unresolved_exits_are_safe(self):
        self.room.exits.clear()
        self.assertEqual(['You peer intently north.\r\n'], self.lines(self.scan('n')))
        self.room.exits.append(self.exit)
        self.exit.to_room_id = 'missing'
        self.assertEqual(['You peer intently north.\r\n'], self.lines(self.scan('n')))

    def test_exit_vnum_fallback_and_npc_description(self):
        self.exit.to_room_id = ''
        npc = self.npc()
        npc.short_description = 'a watchful guard'
        npc.room_id = self.destination.id
        self.destination.add_mobile_to_room(npc)
        self.assertIn('a watchful guard, nearby to the north.\r\n', self.lines(self.scan('n')))

    def test_hidden_invisible_incognito_and_wizinvis_targets_are_filtered(self):
        target = self.occupant(self.destination, 'Target')
        for flag in ('AFF_HIDE', 'AFF_INVISIBLE'):
            self.flag(target, flag)
            self.assertFalse(any('Target,' in line for line in self.lines(self.scan('n'))))
            self.flag(target, flag, False)
        for attr in ('invis_level', 'incog_level'):
            setattr(target.status_flags, attr, CharacterApi.get_trust(self.actor) + 1)
            self.assertFalse(any('Target,' in line for line in self.lines(self.scan('n'))))
            setattr(target.status_flags, attr, 0)
        self.flag(target, 'AFF_INVISIBLE')
        self.flag(self.actor, 'AFF_DETECT_INVIS')
        self.assertIn('Target, nearby to the north.\r\n', self.lines(self.scan('n')))

    def test_visibility_uses_viewer_room_darkness_and_blindness(self):
        self.occupant(self.destination, 'Target')
        dark = int(self.enums.get('roomFlags').ROOM_DARK)
        self.destination.room_flags = dark
        self.assertIn('Target, nearby to the north.\r\n', self.lines(self.scan('n')))
        self.room.room_flags = dark
        self.assertEqual(['You peer intently north.\r\n'], self.lines(self.scan('n')))
        self.flag(self.actor, 'AFF_INFRARED')
        self.assertIn('Target, nearby to the north.\r\n', self.lines(self.scan('n')))
        self.flag(self.actor, 'AFF_BLIND')
        self.assertEqual(['You peer intently north.\r\n'], self.lines(self.scan('n')))

    def test_room_notices_respect_visibility_and_sleeping_witnesses(self):
        sleeper = self.follower('Sleeper')
        sleeper.character_attributes.position = CharacterApi.pos_value('POS_SLEEPING')
        self.flag(self.actor, 'AFF_INVISIBLE')
        for argument, expected in (('', 'Someone looks all around.\r\n'),
                                   ('n', 'Someone peers intently north.\r\n')):
            notice = next(p for p in self.scan(argument) if 'to_room' in p)
            self.assertEqual([self.observer], notice['targets'])
            self.assertEqual(expected, notice['to_room'].for_recipient(self.observer.id))

    def test_pers_rechecks_visibility_after_scan_list(self):
        self.room.remove_player_from_room(self.observer)
        target = self.occupant(self.destination, 'Sneaker')
        with patch.object(CharacterApi, 'can_see', side_effect=[True, False]) as visible:
            self.assertEqual(['You peer intently north.\r\n', 'someone, nearby to the north.\r\n'],
                             self.lines(self.scan('n')))
        self.assertEqual(2, visible.call_count)
        self.assertTrue(all(call.args == (self.actor, target, self.room) for call in visible.call_args_list))

    def test_service_command_with_missing_null_empty_or_partial_rules(self):
        self.chain()
        service = InterpService.__new__(InterpService)
        service.help_registry = Mock(find_topic=Mock(return_value=None))
        for rules in ('missing', None, {}, {'directions': ['north', 'east', 'south', 'west', 'up', 'down']},
                      {'distances': ['right here.', 'nearby to the {direction}.',
                                     'not far {direction}.', 'off in the distance {direction}.']}):
            with self.subTest(rules=rules):
                document = deepcopy(self.documents['scan'])
                if rules == 'missing':
                    document.pop('rules')
                else:
                    document['rules'] = rules
                command = service._build_fetch_item(document)
                for argument, expected in (('', 'Observer, right here.\r\n'),
                                           ('n', 'Depth3, off in the distance north.\r\n')):
                    context = self.ctx('scan', argument)
                    context.command = command
                    lines = self.lines(self.info.do_scan(self.actor, context)['payloads'])
                    self.assertIn(expected, lines)
                    self.assertFalse(any('Depth4' in line for line in lines))

    def test_partial_rules_preserve_content_distance_and_range_overrides(self):
        self.chain()
        context = self.ctx('scan', 'n')
        context.command.rules = {'distances': ['here!', 'close {direction}!']}
        self.assertEqual(['You peer intently north.\r\n', 'Depth1, close north!\r\n'],
                         self.lines(self.info.do_scan(self.actor, context)['payloads']))

    async def test_collection_lambda_dispatches_and_delivers_payloads(self):
        handler = PlayerHandler.__new__(PlayerHandler)
        handler.info_commands = self.info
        handler.message_bus = Mock(text_to_message=lambda text: text,
                                   send_to_character=AsyncMock(), send_to_room=AsyncMock())
        context = self.ctx('scan')
        # Exercise a response from an older content service through the real
        # command lambda and delivery path, rather than only the local snapshot.
        document = deepcopy(self.documents['scan'])
        document.pop('rules')
        service = InterpService.__new__(InterpService)
        service.help_registry = Mock(find_topic=Mock(return_value=None))
        context.command = service._build_fetch_item(document)
        context.handler_service = NS(get_handler=lambda name: handler if name == 'ph' else None)
        before = (self.actor.mana, self.actor.movement, self.actor.room_id)
        await CommandExecutor.execute(context.command, context, authorization=CommandAccess.check,
                                      message_bus=handler.message_bus)
        sent = [call.args[1] for call in handler.message_bus.send_to_character.call_args_list]
        self.assertIn('Looking around you see:\r\n', sent)
        self.assertIn('Observer, right here.\r\n', sent)
        handler.message_bus.send_to_room.assert_awaited_once()
        self.assertEqual(before, (self.actor.mana, self.actor.movement, self.actor.room_id))

    def test_command_position_and_shortcut_metadata(self):
        command = self.command('scan')
        self.assertEqual('sca', command.shortcuts)
        self.assertIn('sc', self.command('score').shortcuts.split(', '))
        self.actor.character_attributes.position = CharacterApi.pos_value('POS_RESTING')
        self.assertIsNone(CommandAccess.check(self.actor, command))
        self.actor.character_attributes.position = CharacterApi.pos_value('POS_SLEEPING')
        self.assertEqual('command_position_sleeping', CommandAccess.check(self.actor, command).message_key)
