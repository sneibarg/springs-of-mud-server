# ROM24 room snapshot audit

Reference: local PyRom/Rom24 checkout, all 53 `area/*.are` files, including every file in `area.lst`. The 48 files containing rooms define 3,126 unique room vnums. All are present in `SOMDB.Rooms.json`; the additional SOM room `0` is preserved.

After correction, the audit reports zero differences for room names, descriptions, flags, sectors, exits, extra-description chains, healing/mana rates, and owners. No reference room defines a clan. Snapshot IDs, area IDs, exit IDs, destinations, and SOM-specific settings remain unchanged. All room area references are valid; existing nonpositive exit destinations are ROM sentinel `-1`.

## Corrections

- Updated 822 fields across 742 rooms in 41 area files.
- Restored source whitespace in 474 room descriptions (187 with differences beyond trailing spaces), two names, 41 exit descriptions, and three exit keywords.
- Restored 243 missing extra-description entries and source whitespace across 194 room description chains. Chain order follows ROM's prepend semantics, preserving keyword lookup precedence.
- Converted 134 exits from the area-file lock type `2` to `EX_ISDOOR | EX_PICKPROOF` (`33`), following `src/db.c:load_rooms`. The migrated `2` was incorrectly interpreted as `EX_CLOSED`.
- Restored the temple altar room 3054 healing and mana rates to 110, room 9710 owner to `Saska`, and source sector values `-1` for rooms 1221 and 7426.

## Scope and normalization

The reference is parsed using `src/db.c:load_rooms` and `fread_string` semantics: initial string whitespace is skipped, internal spaces/tabs and blank lines are retained, and room vnums 3000–3399 receive `ROOM_LAW`. Area lock codes are converted to exit flags. ROM CR/LF conventions are normalized to LF, and terminal newlines are omitted to match the snapshot convention. Extra descriptions use the existing serialized `next` chain contract.

The comparison checks room definitions, not reset-driven door state or gameplay engine behavior. The runtime adds its own initial description indentation. This content update does not change that formatter. Area membership was checked for valid IDs and a single consistent SOM area per reference file. Area documents, resets, mobiles, and items were outside the editing scope.

## Validation

The collection-modify CLI validated each field in a staging snapshot before writing. A typed schema example preserved numeric metadata when adding fields. Original collection layout was preserved, with whole-document equality checked against the CLI result. Representative corrected values were re-queried through collection-query.

Focused checks: 33 tests across the room audit tool, room display, repository extra-description loading, guild movement, and collection API boundaries. The audit tests include an all-room comparison when the local reference checkout is available.

## Repeat the audit

```powershell
.venv/Scripts/python.exe tools/audit_rom_rooms.py --area-dir C:/Users/scott/PycharmProjects/PyRom/Rom24/area --report room-audit.json
```

The command is read-only by default. Its JSON report contains detailed old/new values and an edit plan. To validate a reviewed plan, pass `--apply-plan room-audit.json --report validation.json`. Add `--write` to apply that plan. New exits and room additions require separate destination/ID resolution; the tool rejects those unsupported changes.

## Per-area results

| Area file | Reference rooms | Rooms corrected | Fields corrected |
| --- | ---: | ---: | ---: |
| air.are | 40 | 0 | 0 |
| arachnos.are | 56 | 0 | 0 |
| astral.are | 80 | 66 | 73 |
| canyon.are | 55 | 3 | 3 |
| catacomb.are | 69 | 4 | 4 |
| chapel.are | 67 | 7 | 9 |
| daycare.are | 19 | 0 | 0 |
| draconia.are | 44 | 22 | 36 |
| dream.are | 36 | 0 | 0 |
| drow.are | 51 | 1 | 1 |
| dwarven.are | 51 | 15 | 17 |
| dylan.are | 88 | 2 | 2 |
| eastern.are | 47 | 2 | 2 |
| galaxy.are | 61 | 15 | 16 |
| gnome.are | 89 | 12 | 12 |
| grave.are | 33 | 1 | 1 |
| group.are | 0 | 0 | 0 |
| grove.are | 22 | 5 | 5 |
| haon.are | 71 | 60 | 61 |
| help.are | 0 | 0 | 0 |
| hitower.are | 183 | 111 | 114 |
| hood.are | 70 | 2 | 2 |
| immort.are | 22 | 14 | 16 |
| limbo.are | 2 | 1 | 1 |
| mahntor.are | 100 | 24 | 30 |
| marsh.are | 18 | 6 | 7 |
| mega1.are | 28 | 4 | 4 |
| midennir.are | 52 | 6 | 7 |
| midgaard.are | 143 | 51 | 57 |
| mirror.are | 86 | 15 | 15 |
| mobfact.are | 25 | 0 | 0 |
| moria.are | 121 | 20 | 25 |
| newthalos.are | 257 | 39 | 41 |
| nirvana.are | 60 | 29 | 36 |
| ofcol.are | 8 | 1 | 1 |
| ofcol2.are | 100 | 15 | 15 |
| olympus.are | 50 | 6 | 7 |
| plains.are | 44 | 4 | 4 |
| proto.are | 0 | 0 | 0 |
| pyramid.are | 60 | 22 | 29 |
| quifael.are | 6 | 4 | 4 |
| redferne.are | 17 | 13 | 17 |
| rom.are | 0 | 0 | 0 |
| school.are | 59 | 5 | 6 |
| sewer.are | 177 | 71 | 78 |
| shire.are | 58 | 10 | 10 |
| smurf.are | 29 | 2 | 2 |
| social.are | 0 | 0 | 0 |
| thalos.are | 81 | 2 | 2 |
| tohell.are | 141 | 44 | 44 |
| trollden.are | 5 | 0 | 0 |
| valley.are | 84 | 0 | 0 |
| wyvern.are | 61 | 6 | 6 |
