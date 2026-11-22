# ROM24 parity review of the mobile package

Reviewed on **2026-11-19** against the current Python checkout and local PyRom ROM24 source. Scope: **all 13 files in `src/mobile`, 1,271 source lines**, with the external callers and helpers needed to establish loading, spawning, cloning, autonomous pulses, messaging and pet persistence behavior.

**Result:** five actionable findings remain: missing effective racial flags in a shipped prototype, missing spawn communication restrictions, inconsistent use of the supported wealth field, skipped mobile activity after relocation within a pulse, and an exception boundary that lets a generic special abort the remaining pulse. Two additional observations concern shared mutable dice and kill-counter buckets; their current gameplay impact is limited or unproven. Earlier fixes for armor isolation, attack bonuses, class-stat accumulation, special bindings and shop top-ups remain present.

This is a report-only review. No runtime source, collection document, dependency declaration or permanent test was changed. Existing uncommitted reports were preserved.

## Inventory and execution boundaries

| File | Lines | Responsibility and review coverage |
| --- | ---: | --- |
| `__init__.py` | 4 | Public Mobile/KillTable exports |
| `ArmorClass.py` | 22 | Four armor values and JSON-string decoding |
| `Dice.py` | 23 | Dice triple and JSON-string decoding/fallback |
| `KillTable.py` | 7 | Prototype and death counters |
| `Mobile.py` | 106 | Runtime model, identity, special binding, expired-stock credit and NPC regeneration bases |
| `MobileContext.py` | 85 | Special aliases, completion/performed state, payload queue, expression evaluation and API delegation |
| `MobileFactory.py` | 376 | Content normalization, spawn rules, class/size/affect initialization and live-state cloning |
| `MobileFlags.py` | 6 | Legacy empty flag container; active flags live in StatusFlags |
| `MobileHandler.py` | 484 | Pulse ordering, shop replenishment, special execution, payload validation/delivery and counters |
| `MobileRace.py` | 15 | Race data container; factory currently accepts GameData race mappings |
| `MobileRegistry.py` | 19 | Prototype lookup by ID/vnum and area enumeration |
| `MobileService.py` | 49 | Fetch/reload, prototype construction and area/vnum special binding |
| `PetSnapshot.py` | 75 | Detached pet snapshots, equipment restoration and legacy snapshot compatibility |

MobileService builds prototypes through MobileFactory and binds their designer-authored specials. Area resets create independent runtime identities and admit mobiles to rooms. UpdateHandler calls the mobile pulse; room occupants, rather than the prototype registry, supply the live actors. MobileContext delegates gameplay primitives to MobileApi; this package schedules those primitives and emits their payloads. Pet snapshots are called from character persistence and restored before world admission. Bootstrapper wires these registries, services and handlers. [Service](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileService.py:15) · [Spawn](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileFactory.py:109) · [Pulse caller](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/game/UpdateHandler.py:75) · [Pet snapshot](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/PetSnapshot.py:22)

The C reference paths are `db2.c:load_mobiles`, `db.c:create_mobile`/`clone_mobile`, `update.c:mobile_update` and NPC resource gains, `special.c` delegates, and `save.c` pet save/load. New-format content is the relevant comparison; reimplementing C's old-area-file conversion is not required for the normalized service workflow.

## F1 — P2: A shipped human mobile loses racial body/form defaults

**Trigger and evidence:** load and spawn the bundled potion brewer, vnum 3070. Its service snapshot has `statusFlags.form=0` and `parts=0`; MobileFactory copies those values without combining race defaults. GameData's human values are form **2101377** and parts **2047**. Both the Python prototype and spawned mobile retain zeros. [Bundled mobile record](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Mobiles.json:39157) · [Flag normalization](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileFactory.py:257) · [Factory entry](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileFactory.py:26)

This is grounded in the equivalent C record, not an assumption that every mobile should inherit every race flag. The local Midgaard vnum 3070 is human, authors `0 0` for form/parts, and has no subsequent `F` removal directives. ROM24's loader ORs each authored value with its human race value before spawning. The C human race row supplies the same bits as GameData. [C area record](C:/Users/scott/PycharmProjects/PyRom/Rom24/area/midgaard.are:566) · [C race defaults](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/const.c:178) · [C form/parts merge](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db2.c:237)

**Observed consumer behavior:** the production combat helpers `_entity_form` and `_entity_parts` returned zero for the spawned brewer; they do not recover race defaults. Death-cry part selection therefore cannot select its human head, heart, limbs, guts or brains. The C death-cry path tests the corresponding effective part bits. Form flags also inform whether dropped body-part food is edible or poisonous. A full lethal fight was not run for this probe. [Python consumer](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/combat/CombatHandler.py:1368) · [C death parts](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/fight.c:1542) · [Dropped-part form use](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/BodyParts.py:122)

The bundled snapshot contains **969 of 986 mobiles with zero parts** and **972 with zero form**. Those counts indicate the potential extent of the import/contract problem; they do not prove every zero is incorrect. Other races, authored exclusions and explicit removal directives must be checked individually. The immediate fix boundary is the effective-flag contract between import/content service and runtime. Do not blindly OR race flags over deliberately authored exclusions or hard-code this brewer's anatomy in Python.

## F2 — P2: Spawns omit ROM24's NPC communication restrictions

ROM24's new-format spawn initializes `COMM_NOCHANNELS | COMM_NOSHOUT | COMM_NOTELL` independently of its prototype's other flags. Python creates a StatusFlags copy from the prototype without adding this spawn mask. The shipped brewer has a zero communication mask and remains zero after creation. [C spawn initialization](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:1562) · [Python flag copy](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileFactory.py:175)

**Executed consequence:** the probe admitted a real factory-created brewer to a room and dispatched `gossip spawned mobile speaks` through the production interpreter and communications path. Bob received the gossip. After assigning the three reference restrictions, the same path no longer broadcast to Bob. The fixture enum values gave a combined reference mask of **7340032**, compared with the actual spawn mask **0**. Gossip's authored guard already honors NOCHANNELS, so this gap is in initialization rather than missing channel enforcement. [Gossip guard](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Communications.py:618) · [NPC factory](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileFactory.py:109)

This probe establishes what happens when an NPC command is dispatched, such as through an order or special; it does not claim that ordinary NPCs autonomously choose to gossip. Explicit special behavior such as the mayor's yell already has a helper that removes NOSHOUT deliberately. Restore the spawn defaults without suppressing such explicit special overrides. [Special yell override](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileHandler.py:101)

## F3 — P2: The supported wealth field does not control starting money

MobileFactory normalizes `wealth` separately, with legacy `gold` as its fallback. MobileHandler uses `mob.wealth` for shop replenishment. Spawn creation nevertheless rolls starting wealth from `prototype.gold`, not `prototype.wealth`. [Normalization](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileFactory.py:337) · [Spawn money](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileFactory.py:147) · [Shop money](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileHandler.py:197)

**Observed supported-data case:** take the valid brewer prototype, remove legacy `gold`, and author `wealth=5000`. Normalization produces `prototype.wealth=5000` and `prototype.gold=0`, but the spawn has zero total coins. ROM24 with prototype wealth 5000 rolls a total between 2500 and 7500 silver-equivalent, then splits that total into gold and silver. [C wealth calculation](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:1541)

The current shipped brewer uses legacy `gold=5000` and follows the correct roll path. This finding concerns the explicit field the runtime already accepts, and conflicting `wealth`/`gold` values can also make starting money and replenishment targets disagree. No claim is made that the shipped snapshot currently contains a wealth-only mobile. A focused correction should establish one canonical authored wealth value while retaining the legacy field fallback.

## F4 — P3: A mobile moved by an earlier actor misses its current pulse

The handler snapshots `(room, mobile)` pairs and sorts actors newest first. Before acting it calls `_resolve_room_for_mobile`, then requires the mobile still be in that room's membership dictionary. The resolver constructs a context with the old room and calls `MobileApi.require_in_room`, which only tests whether that context room is non-null; it never looks up the mobile's current room. [Snapshot and membership gate](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileHandler.py:136) · [Resolver](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileHandler.py:449) · [Helper](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/MobileApi.py:77)

**Executed sequence:** two ordinary standing mobiles start in one room. The newer mobile's special moves the older mobile into a second room using the production room remove/add operations and returns false. The current pulse evaluates only the newer mobile. The following pulse evaluates both. The older mobile remains alive and correctly admitted to the destination throughout.

ROM24's char-list loop reads each actor's current `in_room` when its turn arrives, so the older mobile remains eligible in the destination in this equivalent state. This is an observable one-pulse activity delay, not a request to duplicate C's linked-list structure. Retain extraction/membership protection while resolving the current room. The movement was driven by a controlled special callback in the probe, not by executing a complete summon spell. [C live-room gate and loop](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/update.c:383)

## F5 — P2 runtime robustness: A generic special error aborts remaining actors

This is an implementation correctness finding in the designer-script runtime, rather than a direct C syntax-parity requirement. Bound specials use `_execute_lambda_sequence`, which catches compilation and invocation errors. Generic/nested specials use `execute_special_by_name`, whose try block covers only `eval`; `func(active_context)` runs outside it. `_execute_generic_special` and `mobile_update` do not contain that runtime failure. [Bound special error boundary](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileHandler.py:274) · [Nested invocation](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileHandler.py:233) · [Generic execution](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileHandler.py:379)

**Observed:** `lambda ctx: 1/0` in a bound special is logged and returns false. The same expression in the generic library raises ZeroDivisionError out of the pulse. With two live actors present, only the first reaches its bound-special check before the generic error prevents the second actor from being processed. The configured script was deliberately faulty for this probe; no such division expression was found in the shipped content.

UpdateHandler awaits mobile_update before later phases, so the exception also escapes that update call. This review does not claim a permanent server crash; outer scheduler handling was not stress-tested. Error containment should preserve the remaining actors' opportunity to update and clearly report the failed script, with an explicit policy for any state already changed before failure. [Update caller](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/game/UpdateHandler.py:75)

## Additional constrained observations

### Shared mutable dice after ordinary spawning

`create` assigns the prototype's hit, mana and damage Dice objects directly. Two ordinary spawns share each dice object with the prototype. The probe changed one spawn's `damage_dice.number` to 99 and observed both its sibling and prototype change. ArmorClass and StatusFlags were independent, and `copy_instance` deep-copied dice correctly. C copies runtime damage-array values, so a runtime damage-dice edit cannot alter its index or sibling. [Python sharing](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileFactory.py:159) · [C damage copy](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:1577)

This is verified shared state with a conditional gameplay consequence. A search found no current source assignment to these Dice attributes outside construction/restoration. Do not describe it as an observed live combat corruption. If runtime dice edits are supported, isolate them per spawn; otherwise make and document the immutable-data assumption.

### Kill counters use a different upper bucket

Python clamps prototype/death counts to 0–100; C clamps to 0–MAX_LEVEL−1. With the configured MAX_LEVEL=60, a level-60 probe was counted and killed in Python bucket 60, while C uses 59. The counter container and increment paths otherwise agree in purpose. No current Python gameplay consumer beyond counter maintenance was found, so the immediate user-facing impact is unproven. [Python buckets](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/MobileHandler.py:113) · [C prototype bucket](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:580) · [C death bucket](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/fight.c:1671)

## Behavior verified or source-confirmed to match

| Path | Result and evidence boundary |
| --- | --- |
| Identity and current resource initialization | Fresh runtime ID; rolled current/max hit and mana; movement fields available; start/default position and authored hitroll preserved. Existing resource and identity tests pass. |
| Armor isolation | All four values copied per spawn; sibling/prototype changes isolated; clone preserves current armor independently. Five focused tests passed. |
| Class/size stats | All four class flags accumulate independently; FAST adds two dexterity; size strength and truncated constitution adjustment agree. New matrix: 10 levels × 6 sizes × 16 class combinations × 2 FAST states = **1,920 cases**, all matched C-derived expectations. |
| Attack fallback | Correct alternatives 3, 7 and 11 reached with controlled range choices; prior zero-dice RNG defect remains fixed. Probabilities were not statistically sampled. |
| Initial spell affects | Sanctuary, haste and protection effects follow the C level/duration/modifier setup by source inspection. Effects use the shared effect engine; full stacking combinations were not exhaustively executed. |
| Regeneration bases | **56 cases** spanning seven levels, four postures and regeneration on/off matched hit, mana and movement base formulas. Shared room/furniture/condition modifiers are outside these base checks. |
| Pulse gates/order | Charm and empty-area/UPDATE_ALWAYS gates precede the bound special; a successful special suppresses later work; shop replenishment precedes the standing gate; scavenge precedes wander. Existing pulse tests pass. Relocation exception is F4. |
| Shop replenishment | Wealth target and independent gold/silver integer rolls match C. Nonstanding keepers can replenish; successful specials skip replenishment. Shipped brewer wealth propagation fix remains present. |
| Special binding | Assignment is resolved by area/vnum; prototypes, spawns and clones have independent lambda lists. Existing binding tests pass through load/reset/clone behavior. |
| Special state | `done` stops the current sequence; `performed` determines whether generic actions follow. Async bound expressions are awaited. Nested synchronous dispatch explicitly warns and skips awaitables; async nested scripts are not supported by that API. |
| Payload routing | Ordinary, command-context, combat, room-view, area and global routes are handled. Invalid dictionaries/targets and cyclic nested payloads are rejected. Existing recipient/room-access and restored-special tests pass. |
| Clone state | Live resources, current damage modifier, status and effects are retained after fresh spawn setup; trust resets. New clone probe and existing equipment/identity tests pass. |
| Pet snapshot | Current resources/damage modifier round-trip; wait/daze cleared in snapshot; fighting posture normalized; original object remains unchanged; restored master/leader point to owner. Current and legacy damage-bonus formats pass existing tests. |
| Pet possessions | Nested item restoration, inventory/equipment identity reuse and legacy item metadata fallback remain in place. Broader identity/persistence tests pass; no live backend round trip was performed. |
| Loading/reload | All bundled prototypes parsed. Existing generic reload tests include mobile-service failure preserving the old registry, and server startup wiring tests pass. |

The prior mobile and special-function reviews supply history; the current source and test results above were used to reassess their fixes. The complete MobileApi primitive library, every combat/spell branch it calls, and every special-family random outcome were not independently re-audited in this package review. [Earlier special review](archive/mobile-specials-rom24-parity-2026-11-15-followup.md) · [Earlier damage-stage review](archive/repository-rom24-parity-2026-11-13.md) · [Earlier wealth/pet review](archive/repository-rom24-parity-2026-11-14-followup.md)

## Pet save compatibility and deliberate boundaries

PetSnapshot serializes schema fields, excludes room/master/leader/combat pointers, reconstructs flags/attributes/armor/dice/effects/items, and associates equipment effects with the restored wearer. It distinguishes snapshots where the dice bonus has already been moved into dam_roll. This prevents double application of the authored mobile damage bonus, as verified by existing and new probes. [Snapshot exclusions](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/PetSnapshot.py:16) · [Restoration](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/mobile/PetSnapshot.py:34)

The local C pet writer contains `pet->position = POS_FIGHTING ? POS_STANDING : pet->position`, an assignment that sets the live pet to standing. Python only normalizes fighting state in its detached snapshot. The review does not recommend copying this incidental C mutation. JSON snapshots, nested item preservation, current-data fallback for legacy records, and data-authored special programs are implementation/product choices rather than structural parity defects. [C pet writer](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/save.c:331)

ArmorClass expects a JSON string; Dice accepts a JSON string and falls back to zeros for undecodable strings. The reviewed service snapshots use these encodings. These helpers are not complete schema validators: direct object input, malformed field types, invalid size names and arbitrary incomplete snapshots were not treated as supported inputs merely because they can be constructed in Python. All 986 bundled prototypes parsed through the actual factory, but that does not validate arbitrary future content. Special source compilation also does not guarantee helper existence or successful execution on every branch.

## Lint triage and verification

Ruff **0.17.5** ran early over exactly `src/mobile` with `--no-fix --no-fix-only --no-cache`. Rule-count output avoided flooding context: **34 diagnostics**, N999=12, UP045=8, I001=7, G201=3, SIM102=1, UP035=1, UP006=1 and RUF022=1. Follow-up concise output was restricted to G201/SIM102. That directed source reads to special exception handling and payload validation; the gameplay findings still required tracing formulas, flags and callers. No incidental lint fixes were made.

Collection-query inspected mobile/special counts, the brewer, communication/body flags and GameData race values before the probe loader was used. The current snapshots contain **986 mobile prototypes**, **413 special records** and **1,177 special lambda entries**. The final probe parsed every prototype and compiled every special expression successfully without executing the whole library. Ordinary script compilation cannot rule out F5's runtime failures.

| Existing isolated unittest suite | Passed |
| --- | ---: |
| `tests.test_mobile_armor_isolation` | 5 |
| `tests.test_stat_mobile_resources` | 6 |
| `tests.test_accuracy_mobile_class_parity` | 3 |
| `tests.test_mobile_pulse` | 8 |
| `tests.test_mobile_special_binding` | 5 |
| `tests.test_mobile_special_room_access` | 8 |
| `tests.test_restored_mobile_specials` | 25 |
| `tests.test_wiz_identity_targeting_parity` | 37 |
| `tests.test_reload_and_live_autosave.ReloadSnapshotTests.test_all_other_reload_entrypoints_preserve_existing_registry_on_failure` | 1 |
| `tests.test_server_bootstrap` | 7 |
| `tests.test_area_pet_shop_resets` | 1 |
| `tests.test_wire_codec` | 7 |
| **Total existing tests** | **113** |

Six temporary probe methods additionally passed:

1. Shipped spawn flags, combat flag consumers and public NPC gossip with/without C restrictions.
2. Wealth-only input and dice/armor/status sharing distinctions.
3. Clone and pet state/timer/owner checks plus the 56-case regeneration matrix.
4. Bound versus nested special invocation failure and payload-cycle rejection.
5. Relocation before a mobile's turn and a generic error stopping the rest of the pulse.
6. All prototype parsing, all special-expression compilation, the 1,920-case stat matrix, attack alternatives and the kill-counter boundary.

Probes used real domain models, factory operations, room admission/removal, helpers and handlers. Connections and selected special callbacks were mocked; no real network service was contacted. One initial probe invocation also discovered inherited fixture tests; the final run selected only the six new methods explicitly. Passing characterization assertions confirms the recorded Python behavior, including its mismatches, rather than certifying parity.

Ruff was installed in a temporary workspace directory because it was absent from the project environment; that installation and the probe were removed. No project dependency was added. Source-reference checks and `git diff --check` passed.

## Follow-up priorities and limits

First establish effective prototype flags at the content boundary and restore spawn communication defaults. Use canonical wealth consistently, then resolve actors against their current rooms and contain generic-special invocation failures. Add focused regressions for those demonstrated cases before considering shared-dice isolation or counter-bucket policy. Keep ordinary mobile content, messages, race data and special assignments designer-authored.

This is a package-wide source review with targeted execution, not exhaustive end-to-end certification. It excludes a compiled-C differential run, live sockets/content-service persistence, concurrent reload stress, every racial removal directive, old-format C area conversion, exhaustive pet offline recovery and all delegated spell/combat outcomes. The 969/972 zero-mask counts are inventory evidence, not proof that every affected prototype needs the same flags. No reference-C files were modified.
