# Item package ROM24 parity review

Date: 2026-11-19. Reviewed package: `src/item`, all **15 Python files / 2,384 lines**. Applied `rom24-parity`, `python-lint-triage`, and `collection-query`. Compared with the local `C:/Users/scott/PycharmProjects/PyRom/Rom24/src` checkout.

Review only: no runtime, test, or collection changes. Existing unrelated reports were preserved.

## Results

Three demonstrated gameplay discrepancies remain:

1. **P2:** Filling or pouring a different liquid updates its name but retains the destination's old drinking effects and color. An emptied wine flask refilled with water can still make its drinker drunk.
2. **P2:** Object-affect expiration messages reveal an invisible object's full name to observers who cannot see it.
3. **P3:** Drink-volume descriptions use fractional quarter thresholds instead of ROM's integer thresholds, producing different descriptions for reachable amounts in bundled containers.

A separate package export defect breaks `from item import *`; no runtime caller using that import was found. Zero-capacity filling also differs from ROM, but no bundled drink container has zero capacity.

**194 existing tests passed across 20 isolated suite/class selections**, after a documented import workaround for three suites. Three temporary production-path probes passed. All **1,266** item snapshots built successfully after conversion to a service-shaped document. This is package-wide source coverage, not exhaustive proof of every item command, spell, or live-service contract.

## Scope and approach

Read the repository's architecture, shared-skills, collection-data, runtime-pattern, and testing guidance. The review covers item models, prototypes and instances, ownership traversal/detachment, effects and periodic damage coordination, decay/spilling, inspection, and death-part construction. Traced neighboring command handlers and update consumers where needed to establish behavior.

Relevant ROM paths include `db.c` object construction/cloning; `handler.c` affects, money, object count and weight; `update.c` character/object effects and decay; `act_obj.c` fill/pour/drink; `act_info.c` container inspection; `fight.c` corpse/death-part generation; and `comm.c` recipient-specific object substitutions.

The earlier [update.c review](C:/Users/scott/PycharmProjects/springs-of-mud-server/docs/reports/archive/update-c-rom24-parity-2026-10-24.md) documents repaired decay routing and player-corpse preservation. Those repairs were rechecked rather than reported again as open defects. Dynamic enums, content-owned messages, service-backed prototypes, and ownership traversal are accepted Python design choices.

## Lint triage

Ruff was absent from the project's environment and PATH. Installed **Ruff 0.17.5** into a temporary workspace directory, without modifying dependencies or lock files, then removed it after the review. Commands:

```text
python -m ruff check --no-fix --no-fix-only --no-cache --statistics -- src/item
python -m ruff check --no-fix --no-fix-only --no-cache --output-format concise --select F,E9,B -- src/item
```

| Rule | Count | Significance here |
| --- | ---: | --- |
| N999 | 14 | Existing module naming convention. |
| I001 | 11 | Import ordering. |
| UP045 | 9 | Optional annotation modernization. |
| BLE001 | 4 | Broad exception handling; inspected relevant fallbacks. |
| SIM102 | 4 | Nested-condition simplification. |
| B010 | 3 | Constant-name `setattr`; no demonstrated behavior defect. |
| UP035 | 2 | Deprecated typing imports. |
| UP006 | 1 | Annotation modernization. |
| F811 | 1 | Duplicate import of the same `DisplayUtil`. |
| **Total** | **49** | Ruff exit 1: diagnostics, not tool failure. |

The targeted pass emitted four diagnostics: three B010 and [EffectUpdateHandler.py:14](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/EffectUpdateHandler.py:14)'s duplicate import. Both imports refer to the same class; no gameplay failure follows from that diagnostic. No syntax or undefined-name diagnostic was emitted by this targeted pass.

Used counts and selected locations to avoid reading 49 repetitive diagnostic messages. Followed behavioral symbols and content records after lint; lint did not identify the gameplay discrepancies. No fixes or cache writes were requested. Actual token savings were not measured.

## Demonstrated gameplay discrepancies

### 1. P2: Liquid replacement leaves drinking metadata stale

Python: [Item.fill_from_source](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/Item.py:471), [Item.pour](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/Item.py:413), and the consumers [Object.do_fill](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Object.py:2136) and [Object.do_drink](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Object.py:2000).

ROM: [do_fill](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_obj.c:941), [do_pour](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_obj.c:1009), and [drink liquid lookup](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_obj.c:1181). ROM selects serving size and condition gains from the liquid table using the object's current liquid ID.

Trigger: empty a red-wine container, fill it from a water fountain, then drink. Bundled vnum **3417**, `flask wineflask`, has capacity 30 and starts with red wine, so this state is reachable without adding content. Filling changes `value2` to `water` and restores its amount, but leaves `liquid_affect_data` and `liquid_color` from wine. Pouring into an empty container with another previous liquid has the same omission. The command handlers do not refresh those fields afterward.

Observed using actual liquid definitions:

| State | Liquid name | Effect columns | Color |
| --- | --- | --- | --- |
| Emptied red-wine bottle | red wine | `[30, 1, 8, 1, 5]` | burgundy |
| After Python fill | water | `[30, 1, 8, 1, 5]` | burgundy |
| Required for water | water | `[0, 1, 10, 0, 16]` | clear |

The probe executed production `Object.do_fill` with the bundled command and its guards, then production `Object.do_drink` with a real character whose conditions started at zero. Drinking the refilled bottle consumed **5** units and increased drunkenness to **4**. ROM water would consume **16** units from this full bottle and add **0** drunkenness. The probe separately confirmed the metadata mismatch in production `Item.pour`. It constructed the bottle state directly using actual liquid metadata; it did not issue an interactive emptying command first.

Consequence: drink effects, serving sizes, and inspection color can describe or apply the previous liquid. The issue belongs in reusable runtime liquid-state handling, not hard-coded corrections to individual item documents. A fix should update name, color, and effect columns together, or resolve derived properties from the current liquid at use time. Preserve ROM's existing poison-field rules separately; this finding does not request copying poison on transfer.

Suggested regressions: empty wine → water fill → drink; empty water → wine pour → drink; inspection after both transfers; same-liquid transfers; ensure copied effect arrays do not alias mutable source state.

### 2. P2: Affect expiration reveals invisible object names

Python: [ItemUpdateHandler._emit_item_message](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/ItemUpdateHandler.py:116) takes a different rendering branch for affect expiration than decay. Non-decay text uses [Item.format_message](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/Item.py:144), replacing `$p` with the actual short description for every observer. The decay branch already uses observer-aware visible tokens.

ROM: [obj_update affect-expiration delivery](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/update.c:875) goes through `act`; [the `$p` substitution](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:2521) checks `can_see_obj(to, obj)` and substitutes `something` when the observer cannot see it.

Trigger: an invisible object lies directly in a room, an observer lacks detection, and its fireproof effect expires. The bundled fireproof payload is `$p's protective aura fades.`

Evidence: the probe used a real Item with `ITEM_INVIS`, a zero-duration `spell.fireproof` effect, the actual fireproof payload, production effect/item update handlers, and real MessageBus delivery to fixture connections. `ItemApi.can_see_object(room, observer, item)` returned **False**, but the observer received:

```text
secret blade's protective aura fades.
```

ROM substitutes `something` for the hidden name (and capitalizes the rendered sentence). This is an information disclosure within gameplay: an observer learns a hidden item's identity. It is not the previously repaired problem of messages escaping nested containers; this object was directly on the floor, and room delivery itself was appropriate.

A fix should reuse recipient-specific visibility rendering for affect notices while keeping text in ability payloads and keeping nested ownership silent. Add tests for hidden/visible items, observers with different detection abilities, direct carriers, nested contents, and current decay behavior. Casing and resting-position eligibility are additional router differences visible in the source; this finding's runtime reproduction specifically establishes name visibility.

### 3. P3: Quarter thresholds in volume descriptions use different arithmetic

Python: [Item.container_volume_description](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/Item.py:568), called by [ItemHandler.look_in_item](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/ItemHandler.py:32).

ROM: [drink-container inspection](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1084) compares amount with integer `capacity / 4` and `3 * capacity / 4`.

Python uses floating-point `/`, so a capacity-5 container containing 3 units is described as **about half-filled** (`3 < 3.75`). ROM describes it as **more than half-filled** (`3 < 3` is false after integer division). Bundled vnum **5006**, `cactus`, has capacity 5; reaching 3 units through pouring is possible. The helper probe reproduced the Python description with that capacity and amount. It did not execute the entire look command pipeline for this boundary.

The content scan found **20 drink/fountain definitions** with positive capacity not divisible by four; this count is a candidate set, not a claim that every definition exhibits a reachable mismatch. The cactus provides a concrete example.

Consequence: inspection wording differs at discrete boundary amounts. Use ROM's integer thresholds for nonnegative valid capacities if strict parity is desired. Add boundary cases immediately below, at, and above each threshold. Whitespace differences in ROM's original text were not treated as a separate defect.

## Other observations, separated from gameplay findings

### Package export list is invalid

[item.__all__](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/__init__.py:1) contains `ItemApi.py` while `__getattr__` exposes `ItemApi`. A clean Python process executing `from item import *` raises `ModuleNotFoundError: No module named 'item.ItemApi'`. No production wildcard-import caller was found in `src`. This is a reproducible, low-priority Python package API defect, not a ROM parity finding or demonstrated server startup failure. Explicit supported imports should remain the preferred runtime pattern.

### Zero-capacity fill differs; no current content affected

`Item.inspect_fill` checks fullness only when capacity is positive, and `fill_from_source` substitutes the source amount for a nonpositive destination capacity. A synthetic empty capacity-0 container was allowed and acquired 100 units from a fountain. ROM's unconditional `amount >= capacity` check rejects this state as full.

No bundled `drink` definition has zero capacity. Whether zero denotes a deliberate designer extension was not established. Treat this as an unresolved input-domain discrepancy, not an active content defect. The same positive-capacity qualification also merits checking in pour validation if support for zero-capacity designer inputs is specified.

## Complete package inventory

| File | Lines | Reviewed responsibilities and conclusions |
| --- | ---: | --- |
| `__init__.py` | 12 | Lazy Item/ItemApi exposure; invalid wildcard export reproduced above. |
| `BodyForm.py` | 64 | Runtime enum construction, bit masks, reset and default player form. Accepted designer-owned enums; no new defect established. |
| `BodyParts.py` | 131 | Death rolls 2–7, required part flags, prototype selection, 4–7 timer, victim naming, poisonous/non-edible food handling. Compared with ROM death_cry and existing variant/missing-part tests. |
| `DeathLoot.py` | 15 | Shared PC/NPC victim name and `%s` templates. Valid templates follow ROM; malformed-template recovery is defensive behavior, not a parity requirement. |
| `Effect.py` | 78 | JSON conversion, enum/numeric location and bit helpers, item-source ownership, expression evaluation and dispel weakening. Focused ownership/affect suites passed. |
| `EffectHandler.py` | 456 | Add/remove/join, flag restoration, stat/resource/armor changes, defense fields, wield-weight checks, wearer refresh, spell target filtering, dispel, enchantment and tick lifetimes. Existing regressions passed; full enchantment roll-space and all effect orderings were not exhaustively compared. |
| `EffectUpdateHandler.py` | 209 | Expiry message ownership, poison/plague/wound precedence, plague spread on tick/entry, mana/movement drain and typed periodic damage delegation. Dynamic spell payloads are present; no missing-message claim was inferred from absent hard-coded strings. Duplicate import is incidental lint. |
| `ExtraDescriptionData.py` | 50 | Mapping/JSON/legacy parsing, linked-description traversal and cycle guard. Typoed error labels do not establish gameplay divergence. Service round trips for every legacy shape were not exercised. |
| `Item.py` | 635 | Construction, recursive contents, type aliases, timers/lights, count/weights, charges, fill/pour, equipment checks and display. Findings 1 and 3 apply. Corrupt cyclic trees are guarded by traversal helpers, but recursive weight/count are not claimed safe for arbitrary cycles. |
| `ItemFactory.py` | 316 | Snapshot/service normalization, prototype spawning, fresh IDs, independent clones/effects, money variants, affect parsing, liquid metadata, spell references, attack/condition conversion. All snapshots built after explicit export-metadata conversion. Legacy C old-format generation is not claimed covered. |
| `ItemHandler.py` | 114 | Room/inventory rendering, container inspection, indexed object/extra-description selection. Followed external look guards for missing, closed and invalid targets; their absence inside this renderer is not itself a defect. Volume text is finding 3. |
| `ItemOwnership.py` | 98 | Live room/character/mobile/equipment/nested traversal, identity-based detachment, effect cleanup and newest-vnum lookup. Existing ownership, world-lookup and retirement tests passed. |
| `ItemRegistry.py` | 20 | Prototype identity/vnum and area filtering. Prototypes are distinct from live instances; registry membership alone does not establish update eligibility. |
| `ItemService.py` | 42 | Fetch/build/register and candidate-registry reload through shared service support. Reload snapshot tests passed; no live REST/content-service request was made. |
| `ItemUpdateHandler.py` | 144 | Effects before timer expiry, ownership recheck, shop credit, corpse/float spill, synchronous mutations before async notices, direct-recipient routing. Finding 2 applies; existing decay/ownership regressions passed. |
| **Total** | **2,384** | **15 files** |

## Behavior that matched in the inspected paths

- Positive item timers decrement and expire on reaching zero; zero/negative timers remain unchanged. Effect duration 1 becomes zero on one tick and is removed on the next; negative duration remains permanent. Positive-duration effects can lose one level on a one-in-five roll. Compared with [obj_update](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/update.c:849) and covered by focused tests. Global RNG stream identity and every same-type effect ordering were not established.
- Shared character flags are rechecked after removal without reapplying sibling stat modifiers. Item effects carry an explicit item-source ID and refresh a wearer's derived contributions. Save/load, unequip, clone, object expiration and duplicate ownership-reference regressions passed. This representation need not reproduce C's separate prototype-affect linked lists.
- Poison is suppressed by slow; plague level 1 stops before spread/drain; spread weakens level, applies STR -5, and uses different tick/entry chance bits. Plague drains mana/movement before typed periodic damage. Compared with [char_update](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/update.c:738) and entry spread in handler.c; existing tests cover representative branches. Lethal combat internals were followed only to the delegated interface and relevant death suites.
- Player-corpse contents survive decay, floating contents spill appropriately, ordinary container/NPC-corpse contents are not given the PC-corpse preservation policy, nested expiration notices remain silent, and shopkeepers receive cost/5 silver without decay notices. Compared with [spill routing](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/update.c:951); exercised by update/ownership/death tests.
- Recursive object count excludes container, money, gem and jewelry shells; weight applies container multipliers per child, and true weight omits the current container's multiplier. Compared with [object count and weights](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/handler.c:2310) for valid nonnegative inputs. No requirement to emulate C behavior on negative/corrupt weights was inferred.
- Money denomination selection, value-slot assignment, cost, weight and invalid-input clamping follow [create_money](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/handler.c:2248). Prototype spawning separates IDs and mutable state; cloning retains instance state and recursively copies allowed contents. Compared with [create_object](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:1824) and [clone_object](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:1969), with modern designer-backed prototypes as the supported scope.
- Death-part selection and food poison/edibility handling follow [death_cry](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/fight.c:1542). Adjacent cry and corpse placement are responsibilities of combat callers; they were traced without treating their absence in BodyParts as missing behavior.

## Validation record

Environment: project `.venv`, Python **3.14.0**. Existing selections ran in separate processes because tests replace imported modules with fixture stubs.

| Existing suite/class selection | Passed |
| --- | ---: |
| `tests.test_item_util_normalization` | 6 |
| `tests.test_item_ownership` | 3 |
| `tests.test_item_persistence` | 10 |
| `tests.test_effect_util_affects` | 17 |
| `tests.test_effect_util_ownership` | 5 |
| `tests.test_corpse_currency` | 5 |
| `tests.test_object_consumption_parity` | 12 |
| `tests.test_object_fountain_commands` | 6 |
| `tests.test_object_loot_and_sacrifice_parity` | 14 |
| `tests.test_effect_weapon_prompt_parity` | 9 |
| `tests.test_item_activation_followup_parity` | 6 |
| `tests.test_combat_state_effects` | 7 |
| `tests.test_update_handler_active_players` | 33 |
| `tests.test_fresh_review_fixes.EquipmentEffectTests` | 4 |
| `tests.test_fresh_review_fixes.WorldLookupTests` | 1 |
| `tests.test_fresh_review_fixes.RetirementTests` | 7 |
| `tests.test_wiz_force_clone_parity` | 11 |
| `tests.test_reload_and_live_autosave.ReloadSnapshotTests` | 11 |
| `tests.test_fullness_hunger_parity` | 14 |
| `tests.test_combat_death_rules` | 13 |
| **Total** | **194** |

Initial plain unittest runs of corpse currency, combat state effects, and combat death rules failed during import: the shared fixture replaces `player` with an empty-path stub before AnimateEntity imports CharacterAttributes. All three passed after preloading the production API before invoking unittest, for example:

```text
python -c "import api.CharacterApi; import unittest; unittest.main(module=None, argv=['unittest', 'tests.test_corpse_currency'])"
```

That workaround changes test import order, not runtime code; it is not a claim that their default standalone invocations pass. No test files were changed.

Temporary probe results: **3 passed**, covering fill → drink with real command guards, pour metadata, invisible-object expiry through real MessageBus delivery, all 1,266 prototypes, volume arithmetic and synthetic zero capacity. Mongo export conversion replaced `_id.$oid` with `id`, omitted `_class`, and supplied empty `contains`; this tested service-shaped records, not raw Mongo exports as REST responses. Factory warnings were suppressed during the bulk scan, so successful construction does not certify that every spell reference or attack label resolved without a warning. All drink/fountain objects had initialized liquid metadata. The separate clean-process wildcard-import check reproduced the package export failure.

The temporary probe and Ruff installation were removed after validation. Source links were checked and `git diff --check` passed. No live server, REST endpoint, actual socket client, deployment, exhaustive random simulation, or compilation/execution of the C checkout was used. C expectations come from source traces and integer calculations. Whole combat, command, visibility, and persistence subsystems remain outside this package-wide claim.
