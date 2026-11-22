# ROM24 parity review of the area package

Reviewed on **2026-11-19** against the current Python checkout and local PyRom ROM24 source. Scope: **all 19 files in `src/area`, 2,078 source lines**, plus the directly relevant reset publication, movement, item visibility, command guards and shop callers.

**Result:** four confirmed runtime/parity defects remain: successful reset reloads leave execution stale; shop purchases omit keeper item visibility; shop matching rejects valid multiword keywords; and door keywords reject ROM24 prefixes. A separate floor-item combining discrepancy needs presentation-policy confirmation. The bundled data also contains **100 non-command reset records that the runtime model rejects**, creating a conditional startup/content-service contract risk.

This review adds only this report. Runtime code, collections, dependency declarations, permanent tests and reference-C files were not changed. Existing uncommitted reports were preserved.

## Package inventory

| File | Lines | Responsibility and review coverage |
| --- | ---: | --- |
| `__init__.py` | 1 | Package export names |
| `Area.py` | 80 | Metadata, level-range parsing, occupancy and empty-area age transitions |
| `AreaHandler.py` | 362 | Reset clock; M/O/P/G/E/D/R execution; live population/item counts and pet stock marking |
| `AreaRegistry.py` | 24 | Area lookup and registration-order enumeration |
| `AreaService.py` | 58 | Loading, runtime area/room associations and reload restrictions |
| `Exit.py` | 71 | Exit parsing, direction labels, door names and lock-state reset |
| `Reset.py` | 32 | Reset record and wire-name normalization |
| `ResetRegistry.py` | 29 | ID lookup and ordered per-area reset enumeration |
| `ResetService.py` | 35 | Initial and subsequent reset fetches |
| `Room.py` | 424 | Occupancy, light, item/people lookup, privacy/darkness, rendering and exit shuffling |
| `RoomHandler.py` | 140 | Room/exits/direction output and room-view gates |
| `RoomRegistry.py` | 17 | Room lookup by ID and vnum |
| `RoomService.py` | 97 | Room construction, strict bulk exit parsing, extra descriptions and live-world reload guard |
| `Shop.py` | 465 | Hours, keeper/stock selection, pricing, haggling, purchases, sales, timers and pet acquisition |
| `ShopRegistry.py` | 25 | Shop lookup by keeper vnum and area |
| `ShopService.py` | 35 | Shop definition loading/reload |
| `Special.py` | 71 | Legacy/current special record normalization and lambda lists |
| `SpecialRegistry.py` | 46 | Area/vnum assignment lookup and named-delegate cache |
| `SpecialService.py` | 66 | Definition publication and prototype/live-mobile rebinding |

The service-backed schema and designer-authored content are accepted design choices. The comparison concerns resulting gameplay and consistency, not matching C's linked lists, files or memory layout. The reference paths are `db.c` reset scheduling/execution, `handler.c` room predicates and keyword matching, `act_move.c` door lookup, and `act_obj.c`/`act_info.c` shop and display behavior.

## F1 — P2 runtime consistency: Reset reload succeeds while old resets still execute

ResetRegistry keeps two views: its base registry storage and a separate `_ordered_resets` list. Registration appends to the latter; `all_resets_by_area_id` reads it. The generic reload publisher swaps only `_items`, `_registry` and `state`, leaving `_ordered_resets` untouched. ResetService has no publication override. [Ordered registry](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/ResetRegistry.py:14) · [Reload entry](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/ResetService.py:19) · [Generic publisher](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/FetchAndRegisterMixin.py:99)

**Executed reproduction:** register reset `old`, bind an Area's reset list, then mock the service response with replacement reset `new` and invoke the real `reload_resets`.

| Operation after successful reload | Observed result |
| --- | --- |
| Reload return value | `True` |
| ID lookup for `new` | Returns the new record |
| `all_resets_by_area_id` | Still returns `old` |
| `_reset_area` on the bound Area | Executes `old` |
| Subsequent successful reload with `[]` | Base registry becomes empty, but ordered enumeration still returns `old` |

There is a second stale layer: AreaService caches the enumerated list in `area.resets`, and AreaHandler iterates that cached list. Publishing a fresh ordered list alone would not update already bound areas. Both views must be addressed for a reload to change execution. [Binding](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/AreaService.py:48) · [Execution](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/AreaHandler.py:87)

**Consequence:** designer changes or removals can be acknowledged as loaded while the old spawn/equipment/door instructions remain active. This is a consistency defect in the supported reload extension, not a demand to add a C reload command; ROM24 executes its area's current ordered reset list directly. [C reset iteration](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:1217)

## F2 — P2: A buyer can purchase stock the keeper cannot see

ROM24's `get_obj_keeper` requires the item to be unworn and visible to **both** keeper and buyer. Python's `keeper_visible_stock` tests only the buyer, and `get_keeper_stock_item` uses that list. The existing `keeperCannotSee` buy guard concerns the keeper's ability to see the buyer, not the stock item. No later guard restores the omitted item check. [C purchase selection](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_obj.c:2421) · [Python visibility filter](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Shop.py:149) · [Purchase lookup](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Shop.py:193) · [Keeper/buyer gate](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Shop.py:59)

**Executed transaction:** place an ITEM_INVIS sword in a keeper's stock. The buyer has detect-invisibility, the keeper does not, and the room is lit. Production ItemApi confirms the buyer sees the item and the keeper does not. Run the actual Object.do_buy path with the bundled buy guards and haggling disabled for isolation:

- The item is selected at a price of 120 silver-equivalent.
- The guarded purchase succeeds.
- The same item leaves keeper stock and becomes owned by the buyer.
- Buyer total falls from 100,000 to 99,880; keeper total rises by 120.

Keeper/shop discovery was supplied as a controlled valid result; visibility helpers, stock selection, guards, purchase logic and currency/item transfers were production code. ROM24 returns no purchasable match in the equivalent state. [Buy preparation](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Object.py:1031)

**Correction boundary:** do not blindly add the keeper visibility restriction to every stock renderer. This local C checkout's `do_list` tests buyer visibility only, whereas `get_obj_keeper` tests both parties. Preserve that distinction between displaying stock and purchasing it. [C listing filter](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_obj.c:2800)

## F3 — P3: Shop matching rejects valid multiword keyword selectors

ROM24's `is_name` requires each requested word to prefix a keyword in the entity's name list. Words need not be adjacent or in the same order. Python's Shop.matches_name recognizes whole-string equality/prefix and single-word equality/prefix, but does not split a multiword query into components. [C matcher](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/handler.c:809) · [Python matcher](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Shop.py:405)

**Observed:** an item named `sword longsword iron` matches the C selector `iron swo`. Python's matcher and stock lookup reject it, and the real buy-preparation path leaves `buy_item=None`. A single-word `swo` control selects the item correctly. This is keyword parsing within a command, separate from the repository's general command-name abbreviation policy.

**Consequence:** players cannot disambiguate some stock using valid combinations of authored keywords. The helper also feeds shop list filtering and pet keyword matching; those callers share the limitation by source inspection, although the execution probe focused on ordinary stock purchase selection. [Stock selection](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Shop.py:193) · [Pet selection](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Shop.py:96)

## F4 — P3: Door keyword prefixes do not resolve

ROM24's `find_door` searches door keywords with `is_name`, supporting `ga` for an exit keyword `gate`. Room.find_door instead requires an exact keyword string or exact word from that string. MovementApi uses this helper to build the ordinary door action state. [C door lookup](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_move.c:287) · [Python lookup](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Room.py:146) · [Movement integration](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/MovementApi.py:233)

**Executed:** a valid closed door named `gate` returned no exit for `ga`. The real movement `open ga` path left it closed; `open gate` opened the same door. Direction names and their single-letter aliases are separate and remain implemented. No documented deliberate restriction on door-keyword prefixes was found.

## F5 — Confirmed display discrepancy: Room floor items ignore COMBINE

ROM24's room look passes floor contents through `show_list_to_char`, which combines identical formatted descriptions when COMM_COMBINE is enabled. Python's Room.item_description_lines always emits one line per visible item, and RoomHandler.print_room sends those lines without consulting the flag. [C room look](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1051) · [C combining branch](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:166) · [Python floor renderer](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Room.py:386) · [Room output](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/RoomHandler.py:86)

**Observed through actual room rendering:** two different item instances with the same vnum and identical long description produced two `A polished bronze sword is here.` lines with combine off, and the same two lines with combine on. ROM24 produces a combined quantity row in the enabled state.

Inventory/container combining already has separate behavior and tests. This report does not infer that all room presentation changes are accidental. **Whether Springs intends room-floor combining is unresolved**; the flag has no effect on this path today. Preserve current visibility gates and designer-authored descriptions if the presentation is aligned.

## F6 — Content-contract risk: 100 bundled reset documents lack executable fields

The collection contains **5,196 reset records**, of which **100 have no command field**. The model requires command and arg1–arg4. A representative record contains only ID, areaId and an empty comment after Mongo metadata is normalized to a service-view ID. Calling Reset.from_json on it raises TypeError for the five missing required fields. [Representative record](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Resets.json:55) · [Reset model](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Reset.py:6)

**Executed startup condition:** mock the reset endpoint response with that normalized record and invoke the real ResetService.load_resets. Startup raises RuntimeError, because bulk construction fails before registration. The remaining **5,096 executable reset records parsed successfully**. All of their referenced room, mobile and item vnums were found in the corresponding bundled collections. [Reset load](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/ResetService.py:22) · [Bulk load boundary](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/FetchAndRegisterMixin.py:49)

ROM24's loader consumes comments and section terminators without creating executable reset nodes. The origin of the 100 metadata-only records was not independently established; they must not be assumed to represent valid commands. Fixing the export/service boundary is preferable to silently inventing arguments for malformed executable resets. [C comment/terminator handling](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:739)

**Deployment status is unverified:** a real content service may filter these documents or serialize missing values differently. This is a demonstrated snapshot/runtime-shape incompatibility and conditional startup failure, not a claim that the running server currently fails to boot.

## Reset behavior and occupancy coverage

| Path | Current behavior and validation |
| --- | --- |
| Reset scheduling | Age increment, initial age<3 gate, inhabited/uninhabited thresholds, empty-area threshold 31 and school grace age 13 matched **264 C-derived combinations** of age, occupancy, empty state and school identity. |
| Reset notices | Reset occurs before the wiznet notice and age update. Existing occupancy tests exercise ordering and recipients. Designer reset_msg is not substituted for C's wiznet reset notice. |
| Boot reset | initialize_world resets areas, then starts age at zero and marks areas active. Source-traced; no real world boot populated from the full snapshots was performed. |
| M | Global and per-room live counts gate creation; reset origin area and pet-stock marking are assigned; live character registration occurs. Existing reset/equipment/pet-shop tests pass. |
| O | Suppressed by area occupancy or an existing matching floor object; newly created object cost becomes zero. Source matches the reference decision structure. |
| P | Container/world lookup, prior-reset condition for carried containers, occupancy gate, old/unlimited limit interpretations, over-limit random exception, target quantity and prototype lock restoration are implemented. Existing ownership/container tests exercise these paths. |
| G/E | Previous success and live mob required; shop stock gets INVENTORY; ordinary reset limits and random exceptions remain; E goes through runtime equipment handling. Existing effect/ownership tests pass. |
| D | Open/closed/locked state changes preserve unrelated bits. New probe checked **48 combinations** of masks and states, including exits lacking ISDOOR, which the reference reset executor can still mutate. |
| R | Swaps sparse directional slots, including absent exits, then updates direction properties. New probe matched the C shuffle for **seven bounds 0–6** with deterministic upper-end choices. Existing reset tests cover additional cases. |
| World counts | Object traversal includes room floors, inventories, equipment and nested contents, with identity deduplication. Mobile counts use live room membership. These implement population limits without relying on C index counters. |
| Occupancy | Players increment/decrement area count; NPC entry does not. First entry to an empty area activates it and resets age; room/area binding handles pre-existing occupants. Ten focused occupancy tests passed. |

[C reset clock](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:1171) · [C reset executor](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:1217) · [Python reset executor](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/AreaHandler.py:87) · [Container resets](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/AreaHandler.py:188) · [Equipment resets](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/AreaHandler.py:237) · [Room occupancy](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Room.py:164)

## Room, exit, shop and service coverage

| Area | Assessment |
| --- | --- |
| Room privacy/darkness | Owner/PRIVATE/SOLITARY/IMP_ONLY checks count both PCs and NPCs. Light takes precedence over DARK; inside/city precede nighttime darkness. Matches the local C predicates by source comparison. |
| Entry/removal | Membership and light contributions are guarded against duplicate admission; location fields are set before entry effects; removing furniture clears users' on references. Existing movement/equipment/occupancy tests pass. |
| People ordering | Mixed entry order is tracked for lookups and special selection. Display methods still enumerate separate player/mobile lists; exact room-list ordering was not elevated to a defect without establishing intended presentation. |
| Room/exits output | Shared room-view gates handle dead/blind/dark cases; automatic BRIEF suppresses descriptions; exits suppress closed/missing/ineligible destinations; directional look reports door state. Existing display/consider and movement suites pass. F4/F5 are the identified keyword/display exceptions. |
| Exit input | JSON and literal mappings are accepted; direction labels are bounded. Strict bulk room loading validates exit shapes before publication. All bundled room records passed that constructor path. |
| Area/room reload | Loaded areas and bound/populated rooms reject definition replacement requiring world migration. The existing reload suite verifies preservation rather than silently replacing live objects. This is an explicit boundary, not a parity defect. |
| Area directory order | AreaRegistry exposes registration-order enumeration; prior directory fixes remain present. AreaHandler's set-based update ordering is not a compiled-C deterministic scheduling certification. |
| Shop hours | Inclusive open/close bounds and keeper-sees-buyer check are present. Invalid negative clock input is permissive; only valid game-hour behavior was compared with C. |
| Pricing | Buy/sell profit ratios, duplicate-stock discounts, charged wand/staff scaling, integer haggling and sale wealth caps are implemented. Fifteen haggle tests and related shop suites pass. Arbitrary negative authored costs/charges were not certified. |
| Transactions | Ownership transfer, coin changes, quantity checks, stock grouping, inventory cloning, worn-item exclusions, timers/HAD_TIMER and trash/SELL_EXTRACT handling are covered by current shop/equipment suites. F2 is a gap despite those tests passing. |
| Pet shops | Price is 10×level², stock-room routing includes New Thalos's exceptional mapping, pets gain PET/CHARM and communication restrictions, and owner/follower links are set. Existing pet-shop and mobile binding tests pass. |
| Special assignments | Area/vnum lookup remains separate from named library lookup. Reload stages prototype/live-mobile bindings and respects override IDs. Existing tests cover moved mobs, overrides, delegate replacement, failed reload preservation and removal. |
| Registry cache publication | SpecialRegistry invalidates/rebuilds its named cache based on the current item collection. Area registration order also follows the published ID index. ResetRegistry's separate ordered list is the exceptional stale state in F1. |

[C room predicates](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/handler.c:2356) · [Room methods](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Room.py:312) · [Room reload guard](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/RoomService.py:41) · [Shop pricing and transactions](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/Shop.py:133) · [Special publication](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/area/SpecialService.py:31)

The legacy RoomHandler.move_player method does not provide ordinary movement's full rules, but a source search found no runtime caller. It is not reported as an exploitable movement bypass. Exact room formatting, categorical area level labels beyond the current snapshot, duplicate special-assignment policy and every delegated combat/spell branch remain outside the verified behavioral claims.

## Lint triage and content validation

Ruff **0.17.5** ran early over exactly `src/area` with `--no-fix --no-fix-only --no-cache --statistics`. It reported **63 diagnostics**: N999=18, I001=17, UP006=11, UP035=5, F541=2, SIM103=2, UP037=2, and one each of SIM114, RUF012, UP045, TRY004, RUF022 and F401. Follow-up concise output was restricted to the eight non-formatting/selected diagnostics. Those reads covered reset dispatch, room aliases/conditions and exit input validation. Incidental lint issues were left unchanged; they did not prove the gameplay findings.

Collection-query was used before inspecting collection content. Probe loading translated Mongo ID metadata into the service-view ID shape and removed `_class`; it did not rewrite collections or otherwise repair the records. Results:

| Collection | Records checked | Parsed | Rejected |
| --- | ---: | ---: | ---: |
| areas | 49 | 49 | 0 |
| rooms | 3,127 | 3,127 | 0 |
| resets | 5,196 | 5,096 | 100 |
| shops | 62 | 62 | 0 |
| specials | 413 | 413 | 0 |

Among executable resets, the command inventory was M=2189, E=1519, G=534, D=508, O=174, R=95 and P=77. The required room/mobile/item vnum references for those commands had **zero missing targets** in the corresponding bundled snapshots. This checks reference existence, not every constraint on counts, wear slots, door validity or runtime reachability.

## Test results and probe boundaries

Each suite ran in a separate Python process because repository fixtures can install global module stubs. **163 existing tests passed:**

| Suite | Passed |
| --- | ---: |
| `tests.test_area_occupancy` | 10 |
| `tests.test_exit_door_resets` | 1 |
| `tests.test_equipment_reset_ownership_parity` | 26 |
| `tests.test_object_container_shop_spell_parity` | 16 |
| `tests.test_object_shop_equipment_parity` | 15 |
| `tests.test_object_haggle_parity` | 15 |
| `tests.test_area_pet_shop_resets` | 1 |
| `tests.test_room_display_consider_parity` | 7 |
| `tests.test_reload_and_live_autosave.ReloadSnapshotTests` | 11 |
| `tests.test_mobile_special_binding` | 5 |
| `tests.test_area_api` | 12 |
| `tests.test_server_bootstrap` | 7 |
| `tests.test_movement_rules_parity` | 37 |

Six temporary probe methods also passed:

1. Real ResetService publication with mocked fetches: new-ID lookup, stale ordered view, old bound-area execution and empty reload.
2. Shop selectors and the complete guarded keeper-invisible purchase, with actual ownership/currency transfer and haggling isolated.
3. RoomHandler delivery for identical floor descriptions with COMBINE both off and on.
4. The 264-case area clock matrix, 48 door reset cases and seven sparse-exit shuffle bounds.
5. All five content-model groups, conditional startup rejection of a non-command reset and executable-reset reference existence.
6. Door keyword prefix lookup through MovementApi and actual open behavior, with the full keyword as a successful control.

The initial content probe failed on the first missing-command record; the final probe explicitly asserted and reported that rejection class. Its eventual success does not mean the 100 records became valid. Characterization assertions intentionally confirm current Python behavior, including the demonstrated differences.

Ruff was temporarily installed because it was absent from the project environment. The installation and temporary probe were removed afterward; no project dependency was added. Source-reference checks and `git diff --check` passed.

## Follow-up priorities and limitations

Make reset reload publication consistent across the ordered registry and bound areas, restore the keeper's stock visibility check specifically for purchases, and align keyword matching within shops and doors. Confirm floor-combining policy and the reset endpoint/export shape before applying those changes. Keep resets, stock, messages and special programs designer-authored; shared matching, publication and visibility are runtime responsibilities.

This was a package-wide source review with focused execution. It did not run compiled ROM24, contact a live content service, simulate a complete production world boot, stress concurrent reloads, validate every legacy C area record, or exercise all delegated spells and combat paths. Mocked HTTP results prove local publication/failure behavior, not live service filtering or persistence contracts. Existing tests passing is not comprehensive parity certification.
