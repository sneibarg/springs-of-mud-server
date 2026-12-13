"""Audit ROM24 room parity; applying a reviewed plan requires explicit --write."""

import argparse
import contextlib
import io
import json
import re
import runpy
import tempfile
from collections import Counter
from pathlib import Path


class Reader:
    def __init__(self, text):
        self.text = text
        self.pos = 0

    def token(self):
        self.skip()
        match = re.match(r'\S+', self.text[self.pos:])
        if not match:
            raise ValueError('Unexpected end of room section')
        self.pos += len(match[0])
        return match[0]

    def skip(self):
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1

    def string(self):
        self.skip()  # fread_string discards whitespace before the first character.
        end = self.text.index('~', self.pos)
        value = self.text[self.pos:end].replace('\r', '')
        self.pos = end + 1
        return value.rstrip('\n')  # Snapshot convention omits terminal line endings.

    def number(self):
        value = self.token()
        return sum(int(part) for part in value.split('|'))


def flags(value):
    if value.lstrip('-').isdigit():
        return int(value)
    result = 0
    for char in value:
        if 'A' <= char <= 'Z':
            result += 1 << (ord(char) - ord('A'))
        elif 'a' <= char <= 'z':
            result += 1 << (26 + ord(char) - ord('a'))
        elif char != '|':
            raise ValueError(f'Invalid flag: {value}')
    return result


def parse_rooms(path):
    text = path.read_text(encoding='utf-8')
    section = re.search(r'^#ROOMS\s*$', text, re.M)
    if section is None:
        return []
    reader = Reader(text[section.end():])
    rooms = []
    while True:
        marker = reader.token()
        assert marker.startswith('#'), (path, marker)
        vnum = int(marker[1:])
        if not vnum:
            return rooms
        room = dict(vnum=str(vnum), source=path.name, name=reader.string(),
                    description=reader.string())
        reader.number()  # Obsolete area number.
        room['roomFlags'] = flags(reader.token()) | ((1 << 18) if 3000 <= vnum < 3400 else 0)
        room['sectorType'] = reader.number()
        room.update(exits=[], extras=[], healRate=100, manaRate=100, owner='', clan='')
        while True:
            reader.skip()
            letter = reader.text[reader.pos]
            reader.pos += 1
            if letter == 'S':
                break
            if letter == 'D':
                direction = reader.number()
                description, keyword = reader.string(), reader.string()
                locks, key, target = reader.number(), reader.number(), reader.number()
                room['exits'].append(dict(direction=direction, description=description,
                                          keyword=keyword, exit_flags={0: 0, 1: 1, 2: 33, 3: 65, 4: 97}.get(locks, 0),
                                          key=key, to_room_vnum=target))
            elif letter == 'E':
                room['extras'].insert(0, dict(keyword=reader.string(), description=reader.string(), valid=True))
            elif letter in 'HM':
                room['healRate' if letter == 'H' else 'manaRate'] = reader.number()
            elif letter in 'CO':
                room['clan' if letter == 'C' else 'owner'] = reader.string()
            else:
                raise ValueError(f'{path.name} #{vnum}: unknown room tag {letter!r}')
        rooms.append(room)


def extra_entries(raw):
    result = []
    while raw:
        entry = json.loads(raw) if isinstance(raw, str) else raw
        if entry.get('valid'):
            result.append({key: entry[key] for key in ('keyword', 'description', 'valid')})
        raw = entry.get('next')
    return result


def compare(area_dir, documents):
    source = {}
    files = {}
    for path in sorted(area_dir.glob('*.are')):
        rooms = parse_rooms(path)
        files[path.name] = len(rooms)
        for room in rooms:
            assert room['vnum'] not in source, room['vnum']
            source[room['vnum']] = room
    actual = {str(room['vnum']): room for room in documents}
    assert len(actual) == len(documents), 'Duplicate snapshot vnums'
    changes = []
    for vnum in sorted(source.keys() & actual.keys(), key=int):
        expected, room = source[vnum], actual[vnum]
        def diff(field, old, new):
            if old != new:
                changes.append(dict(vnum=vnum, source=expected['source'], field=field, old=old, new=new))
        for field in ('name', 'description', 'roomFlags', 'sectorType'):
            diff(field, room[field], expected[field])
        for field, default in (('healRate', 100), ('manaRate', 100), ('owner', ''), ('clan', '')):
            diff(field, room.get(field, default), expected[field])
        diff('extraDescription', extra_entries(room['extraDescription']), expected['extras'])
        exits = [json.loads(exit_) if isinstance(exit_, str) else exit_ for exit_ in room['exits']]
        diff('exits', sorted([{key: exit_[key] for key in ('direction', 'description', 'keyword', 'exit_flags', 'key', 'to_room_vnum')} for exit_ in exits], key=lambda e: e['direction']),
             sorted(expected['exits'], key=lambda e: e['direction']))
    return dict(files=files, sourceRooms=len(source), snapshotRooms=len(actual),
                missing=sorted(source.keys() - actual.keys(), key=int),
                extra=sorted(actual.keys() - source.keys(), key=int), changes=changes)


def edit_plan(report, documents):
    actual = {str(room['vnum']): room for room in documents}
    edits = []
    for change in report['changes']:
        room = actual[change['vnum']]
        field, value = change['field'], change['new']
        if field == 'extraDescription':
            chain = None
            for entry in reversed(value):
                chain = dict(entry, **({'next': chain} if chain else {}))
            value = json.dumps(chain or {}, ensure_ascii=False)
        elif field == 'exits':
            expected = {exit_['direction']: exit_ for exit_ in value}
            exits = []
            for raw in room['exits']:
                exit_ = json.loads(raw)
                exit_.update(expected.pop(exit_['direction']))
                exits.append(json.dumps(exit_, ensure_ascii=False))
            assert not expected, 'Adding exits requires destination ID resolution'
            value = exits
        edits.append(dict(vnum=change['vnum'], source=change['source'], field=field,
                          old=room.get(field), new=value, add=field not in room))
    return edits


def apply_plan(path, edits, *, write=False):
    """Validate through collection-modify, retaining the snapshot's original layout.

    The CLI formats entire arrays. Validate focused documents in a temporary
    snapshot instead, then transplant only the validated field lines. Both the
    original values and the complete resulting documents are checked.
    """
    original = path.read_bytes()
    documents = json.loads(original)
    by_vnum = {str(room['vnum']): room for room in documents}
    modify = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                               '.codex/skills/collection-modify/scripts/collection_modify.py'))['main']
    grouped = {}
    for edit in edits:
        grouped.setdefault(edit['vnum'], []).append(edit)
    result = original.decode('utf-8')
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp) / 'SOMDB.Rooms.json'
        for vnum, changes in grouped.items():
            room = by_vnum[vnum]
            before = dict(room)
            # Supply the runtime's typed defaults as a schema example for new
            # fields; otherwise the CLI infers strings from unrelated siblings.
            schema = {'vnum': '__room_schema__', 'healRate': 100, 'manaRate': 100, 'owner': ''}
            stage.write_text(json.dumps([room, schema], ensure_ascii=False), encoding='utf-8')
            for edit in changes:
                field, value = edit['field'], edit['new']
                assert room.get(field) == edit['old'], (vnum, field, 'Stale audit')
                args = ['--collections-dir', temp, 'set', 'rooms', vnum, field,
                        json.dumps(value, ensure_ascii=False), '--json-value']
                if edit['add']:
                    args.extend(['--add-section', '--allow-new-convention'])
                else:
                    args.extend(['--expect-current', json.dumps(edit['old'], ensure_ascii=False)])
                with contextlib.redirect_stdout(io.StringIO()):
                    assert modify(args) == 0  # Mandatory dry run before staged write.
                    assert modify([*args, '--write']) == 0
                room[field] = value
            validated = json.loads(stage.read_text(encoding='utf-8'))[0]
            assert validated == room, (vnum, {key: (room.get(key), validated.get(key)) for key in room if room.get(key) != validated.get(key)})
            # Locate the document by its stable ID, preserving untouched bytes.
            oid_marker = f'"$oid": "{before["_id"]["$oid"]}"'
            oid_pos = result.index(oid_marker)
            block_start = result.rfind('"_id"', 0, oid_pos)
            block_end = result.find('\n}', oid_pos)
            assert block_end != -1
            block = result[block_start:block_end]
            def field_line(field, value):
                encoded = json.dumps(value, ensure_ascii=False, indent=2).replace('\n', '\n  ')
                return f'  {json.dumps(field)}: {encoded},'
            for edit in changes:
                field = edit['field']
                new_line = field_line(field, edit['new'])
                if edit['add']:
                    # Insert before the final _class field so commas remain valid.
                    position = block.index('  "_class":')
                    block = block[:position] + new_line + '\n' + block[position:]
                else:
                    old_line = field_line(field, edit['old'])
                    assert block.count(old_line) == 1, (vnum, field)
                    block = block.replace(old_line, new_line, 1)
            result = result[:block_start] + block + result[block_end:]
    assert json.loads(result) == documents, 'Layout-preserving result differs from CLI validation'
    assert path.read_bytes() == original, 'Snapshot changed during validation'
    if write:
        path.write_bytes(result.encode('utf-8'))
    print(f'{"Wrote" if write else "Validated dry run:"} {len(edits)} fields in {len(grouped)} rooms')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--area-dir', type=Path, required=True)
    parser.add_argument('--rooms', type=Path, default=Path('resources/collections/SOMDB.Rooms.json'))
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--apply-plan', type=Path, help='Validate a previously reviewed edit plan')
    parser.add_argument('--write', action='store_true', help='Apply the reviewed plan after CLI validation')
    args = parser.parse_args()
    if args.write and args.apply_plan is None:
        parser.error('--write requires --apply-plan')
    if args.apply_plan:
        apply_plan(args.rooms, json.loads(args.apply_plan.read_text(encoding='utf-8'))['edits'], write=args.write)
    documents = json.loads(args.rooms.read_text(encoding='utf-8'))
    report = compare(args.area_dir, documents)
    report['edits'] = edit_plan(report, documents)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key not in ('changes', 'files', 'edits')}, indent=2))
    print('Area files:', len(report['files']), 'Fields differing:', dict(Counter(c['field'] for c in report['changes'])))


if __name__ == '__main__':
    main()
