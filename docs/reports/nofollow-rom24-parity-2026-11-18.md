# ROM24 parity review of nofollow

This review covers the player `nofollow` toggle, existing master and follower relationships, charmed pets, group links, subsequent follow attempts, and movement. The earlier automatic-settings review covered the six `auto*` toggles. This review examines the relationship cleanup specific to `nofollow`. [Earlier automatic-settings review](player-automatic-settings-rom24-parity-2026-11-17.md)

## Enabling nofollow leaves existing relationships intact

ROM24 sets `PLR_NOFOLLOW`, sends the enabling acknowledgment, and invokes `die_follower`. Springs toggles the bit and renders the acknowledgment. Its handler performs no relationship cleanup. In a public-interpreter probe, Alice was following Cara, Bob was following Alice, and a charmed pet in a different room also belonged to Alice. After `nofollow ignored`, Springs reported “You no longer accept followers.” All three master relationships, their leader relationships, Alice's pet pointer, and the pet's charm flag remained intact. [ROM24 toggle](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:932) · [Springs toggle](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:823) · [Bundled command](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:3594)

ROM24's cleanup has the following consequences. These expectations come from the local C helpers.

| Relationship before enabling | ROM24 result |
| --- | --- |
| The caller follows another character | Detaches the caller, clears the caller's leader, and clears the old master's pet pointer when it refers to the caller |
| Another character has the caller as master | Detaches that follower regardless of its room |
| A detached follower is charmed | Clears AFF_CHARM and strips charm-person effects |
| The caller owns a pet attached as a follower | Clears ownership and follow links while the pet remains in the world |
| A character has the caller as group leader but has a different master | Sets that character's leader to itself |

The C loop walks the global character list. It calls `stop_follower` before checking the group-leader link for each character, so a follower detached in that first branch has a null leader afterward. Springs has a reusable follower-detachment helper used elsewhere, but `nofollow` does not call it or visit the world population. [ROM24 relationship cleanup](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_comm.c:1584) · [ROM24 follower detachment](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_comm.c:1538) · [Springs detachment helper](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/util/EntityExtractor.py:74)

The stale relationships affect play. The probe reattached Bob after exercising the new-follow guard, moved Alice north through the production movement handler, and observed Bob move to the same destination despite Alice's NOFOLLOW bit. Movement selects followers by master identity and posture, and it has no reason to remove a relationship that the toggle left in place. ROM24's enabling cleanup would already have detached Bob. [Springs follower selection](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Movement.py:983) · [Springs movement eligibility](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Movement.py:1002)

ROM24 also emits stop-following notices through `stop_follower` when its master-visibility and room-presence checks permit them, after the enabling acknowledgment. The Springs probe delivered only the acknowledgment and no relationship-change notices to Bob or Cara. The lack of messages follows from the missing cleanup. [ROM24 stop notices](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_comm.c:1553)

## Switched mobiles receive a false toggle response

ROM24 returns silently if the current body is an NPC. Springs' shared mutation helper returns without changing NPC flags, then the handler chooses a message by examining the body's raw act mask. The switched-body probe produced “You now accept followers.” while leaving the original player's NOFOLLOW setting unchanged. A body with the corresponding raw bit set would take the opposite feedback branch without performing a toggle. [ROM24 NPC return](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:934) · [Springs mutation guard](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/CharacterApi.py:244) · [Springs feedback selection](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:823)

## Matching paths

Disabling NOFOLLOW clears the bit and preserves existing relationships in both implementations. The probe confirmed that Bob remained attached after the disabling command. With NOFOLLOW enabled, a new mortal `follow Alice` attempt was denied and left the follower unattached. The C and Python guards both exempt immortal followers and NPC targets from the player-specific refusal. A successful follow command clears the follower's own NOFOLLOW setting before attaching them to their new master. Both full toggle commands accept trailing input and are available at level zero from POS_DEAD. [ROM24 follow branches](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_comm.c:1463) · [Springs refusal helper](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/CommunicationsApi.py:177) · [Springs successful follow](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Communications.py:475) · [ROM24 command entry](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:163)

## Validation

Ruff ran read-only against three relevant Python files. Its ten diagnostics concerned imports, naming, annotations, shared defaults, and other command branches. Focused source reads followed the toggle, follow guard, cleanup helpers, and movement selection. Probes used bundled command records, the production interpreter, in-memory characters and connections, and the production movement handler. All 88 existing focused tests passed across communications, entry/following, and information commands. ROM24 expectations were derived from C source. Live socket gameplay and every charm-effect variant were outside the probes.
