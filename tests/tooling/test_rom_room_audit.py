import json
import tempfile
import unittest
from pathlib import Path

from tests.support.collections import load_collections
from tests.support.paths import COLLECTIONS_ROOT
from tools.audit_rom_rooms import apply_plan, compare, edit_plan, extra_entries, flags, parse_rooms


class RomRoomAuditTests(unittest.TestCase):
    def test_parser_preserves_layout_and_reconstructs_rom_load_semantics(self):
        text = '''#ROOMS
#3001
The Temple~
  First paragraph.
   Second paragraph.

Last paragraph.
~
0 CD 0
H 110 M 120
D0
A passage.
   More detail.
~
door~
2 -1 3054
E
first~
First detail.~
E
second~
Second detail.~
O
Saska~
S
#0
#RESETS
S
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'sample.are'
            path.write_text(text, encoding='utf-8')
            room, = parse_rooms(path)
        self.assertEqual('First paragraph.\n   Second paragraph.\n\nLast paragraph.', room['description'])
        self.assertEqual(12 | (1 << 18), room['roomFlags'])
        self.assertEqual((110, 120, 'Saska'), (room['healRate'], room['manaRate'], room['owner']))
        self.assertEqual(['second', 'first'], [entry['keyword'] for entry in room['extras']])
        self.assertEqual(33, room['exits'][0]['exit_flags'])
        self.assertEqual('A passage.\n   More detail.', room['exits'][0]['description'])

    def test_numeric_and_letter_flags_match_rom_bit_positions(self):
        self.assertEqual(262156, flags('CDS'))
        self.assertEqual(262156, flags('262156'))
        self.assertEqual(1 << 26, flags('a'))
        with self.assertRaises(ValueError):
            flags('?')

    def test_edit_plan_retains_exit_ids_and_extra_description_precedence(self):
        exit_ = dict(direction=0, description='', keyword='door', exit_flags=2,
                     key=-1, to_room_vnum=2, room_id='origin', to_room_id='destination')
        room = dict(vnum='1', exits=[json.dumps(exit_)], extraDescription='{}')
        extras = [dict(keyword='second', description='Two', valid=True),
                  dict(keyword='first', description='One', valid=True)]
        report = {'changes': [
            dict(vnum='1', source='sample.are', field='exits', new=[dict(exit_, exit_flags=33)]),
            dict(vnum='1', source='sample.are', field='extraDescription', new=extras),
        ]}
        edits = edit_plan(report, [room])
        updated = json.loads(edits[0]['new'][0])
        self.assertEqual(('origin', 'destination', 33),
                         (updated['room_id'], updated['to_room_id'], updated['exit_flags']))
        self.assertEqual(extras, extra_entries(edits[1]['new']))

    def test_parser_rejects_unknown_room_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'invalid.are'
            path.write_text('#ROOMS\n#1\nRoom~\nDescription~\n0 0 0\nX\n#0\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'unknown room tag'):
                parse_rooms(path)

    def test_restored_snapshot_content_and_metadata(self):
        rooms = {room['vnum']: room for room in load_collections(COLLECTIONS_ROOT, ['rooms'])['rooms'].documents}
        self.assertEqual(['mountains', 'pine tree trees pines'],
                         [entry['keyword'] for entry in extra_entries(rooms['324']['extraDescription'])])
        self.assertEqual(['altar', 'statue Mota king god'],
                         [entry['keyword'] for entry in extra_entries(rooms['3054']['extraDescription'])])
        self.assertEqual((110, 110), (rooms['3054']['healRate'], rooms['3054']['manaRate']))
        self.assertEqual('Saska', rooms['9710']['owner'])
        self.assertEqual(-1, rooms['1221']['sectorType'])
        exits = [json.loads(raw) for raw in rooms['919']['exits']]
        self.assertEqual(33, next(exit_ for exit_ in exits if exit_['direction'] == 0)['exit_flags'])

    def test_cli_validated_edits_preserve_layout_and_reject_stale_values(self):
        room = {'_id': {'$oid': 'original'}, 'vnum': '1', 'description': 'Before',
                'areaId': 'area', 'roomFlags': 0, 'sectorType': 0,
                'extraDescription': '{}', 'spawnTimer': 0,
                'exits': [], '_class': 'RoomDocument'}
        original = '[' + json.dumps(room, indent=2) + ']\n'
        edits = [dict(vnum='1', field='description', old='Before', new='After', add=False),
                 dict(vnum='1', field='healRate', old=None, new=110, add=True)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'SOMDB.Rooms.json'
            path.write_bytes(original.encode())
            apply_plan(path, edits)
            self.assertEqual(original.encode(), path.read_bytes())
            apply_plan(path, edits, write=True)
            expected = original.replace('"Before"', '"After"').replace(
                '  "_class":', '  "healRate": 110,\n  "_class":')
            self.assertEqual(expected.encode(), path.read_bytes())
            with self.assertRaisesRegex(AssertionError, 'Stale audit'):
                apply_plan(path, edits, write=True)
            self.assertEqual(expected.encode(), path.read_bytes())

    def test_every_available_reference_room_matches_snapshot(self):
        reference = Path('C:/Users/scott/PycharmProjects/PyRom/Rom24/area')
        if not reference.is_dir():
            self.skipTest('Local ROM24 reference checkout is unavailable')
        rooms = load_collections(COLLECTIONS_ROOT, ['rooms'])['rooms'].documents
        report = compare(reference, rooms)
        self.assertEqual([], report['missing'])
        self.assertEqual([], report['changes'])
