# ROM24 parity review of nosummon

Reviewed on 2026-11-18. Scope: the `nosummon` command's player and NPC branches, its messages and flag ownership while switched, and the immediate consumption of those flags by `summon` and `gate`. The earlier magic review examined travel-spell prerequisites; it did not examine the command that changes summon protection. [Earlier magic review](archive/magic-c-magic2-c-magic-h-rom24-parity-2026-10-22.md)

## Finding: NPC summon immunity never toggles

**Verified behavioral defect.** When an immortal controls an NPC and issues `nosummon`, ROM24 toggles that body's `IMM_SUMMON` immunity. Springs calls the player-only act-bit helper, which returns immediately for an NPC. The command then sends a confirmation despite leaving immunity unchanged. Neither enabling nor disabling works for a controlled mobile. There is no documented intentional exemption for this command branch. [ROM24 command](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:950) · [Springs command](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:834) · [Player-only helper](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/CharacterApi.py:244)

The feedback has the same root cause: `_player_act_enabled` reads `status_flags.act` using `PLR_NOSUMMON`, even for an NPC. NPC immunity lives in `status_flags.imm`. Consequently, an unrelated action-mask bit determines which acknowledgment the mobile receives. [Feedback lookup](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:1346) · [NPC immunity reader](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/SpellApi.py:525)

The public-interpreter probe used the bundled command, the production player handler, real mobile objects and `StatusFlags`, and actual MessageBus delivery to a mocked connection. Its controlled body had `context.controller_original` pointing to the player. Both the body's action flags and the controller's flags remained unchanged in every case.

| NPC immunity before command | NPC action mask contains numeric PLR_NOSUMMON bit | ROM24 immunity afterward | Springs immunity afterward | Springs reply |
| --- | --- | --- | --- | --- |
| Clear | No | Set | Clear | You are no longer immune to summon. |
| Clear | Yes | Set | Clear | You are now immune to summoning. |
| Set | No | Clear | Set | You are no longer immune to summon. |
| Set | Yes | Clear | Set | You are now immune to summoning. |

In these fixtures, `IMM_SUMMON` was 1 and `PLR_NOSUMMON` was 65536. The action-mask test demonstrates the wrong-field feedback; it does not treat the player flag as a meaningful NPC flag. ROM24 chooses both mutation and feedback from `imm_flags` for NPCs. The controller's own player protection should remain unchanged, as it did in Springs. [ROM24 NPC branch](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:952) · [Controller authority during command access](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/CommandAccess.py:58)

**Gameplay consequence:** an initially vulnerable controlled NPC remains a valid summon or gate target, subject to the other spell prerequisites and saving throw, even after receiving an enabling acknowledgment. An initially immune NPC remains protected after a disabling acknowledgment. The spell consumers correctly read immunity, so changing only the confirmation text would leave the behavioral defect intact. [Summon immunity guard](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Spells.json:2403) · [Gate immunity guard](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Spells.json:4245)

## Branch comparison

ROM24 registers the command at level zero and `POS_DEAD`. The bundled command uses the same level and position, routes to `PlayerHandler.do_nosummon`, and supplies the two ROM acknowledgments through its payload. The handler passes the current body to Info and sends the returned text to that body's connection. [ROM24 registration](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:165) · [Bundled command](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:3642) · [Handler and delivery](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:396)

| State or operation | ROM24 | Springs | Assessment |
| --- | --- | --- | --- |
| Player protection clear | Sets PLR_NOSUMMON; enabling acknowledgment | Same | Matches |
| Player protection set | Clears PLR_NOSUMMON; disabling acknowledgment | Same | Matches |
| Other player action bits | Preserved by bit mutation | Preserved by assign/set/unset helpers | Matches |
| Player immunity field | Unchanged | Unchanged | Matches by source inspection |
| NPC protection clear or set | Toggles IMM_SUMMON; action flags unchanged | No mutation; message reads action mask | Finding above |
| Switched controller's player flags | Body command does not toggle original player | Original flags unchanged in probe | Matches |
| Message recipients | Current character only | Current body connection only | Matches in command probe |

The player probe initialized `PLR_NOFOLLOW`, issued `nosummon` twice, and observed action masks 196608 then 131072. It received exactly “You are now immune to summoning.\r\n” then “You are no longer immune to summon.\r\n”. This exercises actual payload wording, so the unused alternative strings passed into the toggle helper are not reported as output mismatches. The player mutation helper uses the repository's guarded bitfield API. [Flag writes](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/CharacterApi.py:216)

## Spell consumers

The local C distinguishes player protection from NPC immunity. `summon` rejects a player with `PLR_NOSUMMON` and an NPC with `IMM_SUMMON`. `gate` rejects an NPC with `IMM_SUMMON` but does not consult player `PLR_NOSUMMON`. The bundled lambda order and shared flag readers preserve those distinctions. [ROM24 summon](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/magic.c:4315) · [ROM24 gate](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/magic.c:2883) · [Summon lambdas](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Spells.json:2393) · [Gate lambdas](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Spells.json:4236) · [Player flag reader](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/SpellApi.py:1346)

An eight-case execution probe used real bundled spell lambdas with valid travel fixtures, no other blocking condition, and a forced unsuccessful NPC saving throw:

| Target | Protection | Summon | Gate |
| --- | --- | --- | --- |
| Player | Clear | Target moves to caster | Caster moves to target |
| Player | PLR_NOSUMMON set | Fails; target stays | Caster moves to target |
| NPC | Clear | Target moves to caster | Caster moves to target |
| NPC | IMM_SUMMON set | Fails; target stays | Fails; caster stays |

All eight matched the local C. Existing focused tests also verify immunity rejection precedes NPC saving throws. Other spells that consume `IMM_SUMMON`, the general casting pipeline, persistence, and the mechanics of entering or leaving a switched body are outside this focused review.

## Validation and lint triage

- Ran Ruff 0.17.5 without fixes or cache against only `Info.py`, `CharacterApi.py`, `PlayerHandler.py`, and the subsequently traced `SpellApi.py`. There were 14 diagnostics across the first three files and 6 in SpellApi. None explained the NPC branch defect. Used rule counts before reading SpellApi diagnostics, then followed only the named flag helpers and spell lambdas. No incidental lint changes were made.
- Ran `tests.test_info_dynamic_commands`: **18 tests passed**.
- Ran five existing `TestTableDamageSpells` methods in `tests.test_spell_affect_payload_messages`: `test_summon_protected_targets_reject_before_npc_save`, `test_summon_valid_target_moves_then_receives_summoner_notice_and_look`, `test_portal_nexus_gate_target_guards_and_typed_npc_saves`, `test_gate_pet_moves_only_when_initially_colocated_and_not_on_failure`, and `test_portal_nexus_gate_source_restrictions_and_npc_clan_save_order`: **5 tests passed**. This module required `PYTHONPATH=src`; the initial invocation without it failed to import `item` and was rerun with that configuration.
- Ran six public command cases: two player transitions and four controlled-NPC flag combinations. Ran a separate temporary unittest containing the eight spell cases above. These probes used mocked connections, spell lookup fixtures and deterministic saves; they were not a live network-server or compiled-C comparison.
- Ruff was installed into a temporary workspace directory because it was absent from the project environment. Removed that installation and both temporary probes afterward. No dependency, gameplay code, or collection changes are included.

Only this report was added for this review. A focused correction should select the NPC immunity field for NPC bodies and derive its acknowledgment from the resulting immunity state, retaining designer-authored payload messages. Regression coverage should exercise both NPC directions, unrelated action bits, unchanged controller flags, and the existing player behavior.
