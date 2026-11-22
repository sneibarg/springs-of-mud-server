# Player package ROM24 parity review

Date: 2026-11-19. Reviewed **all 15 Python files in `src/player`, totaling 2,492 lines**. Applied `rom24-parity`, `python-lint-triage`, and `collection-query` against the local ROM24 checkout.

Scope: player/account and character models, race/class data, advancement, persistence, registries, quit/retirement, command routing and payload delivery. Delegated command implementations and shared APIs were followed where necessary; their entire packages were not audited.

Review only: no runtime, collection or permanent test changes. Existing unrelated reports were preserved.

## Results

Three current gameplay defects were reproduced:

1. **P1:** `read` calls its helper with the wrong signature. The resulting TypeError escapes command dispatch and terminates the connection's gameplay loop.
2. **P2:** `examine` bypasses the closed-container guard and displays the contents of a closed chest.
3. **P3:** Examining money omits ROM's denomination/count details.

A fixture-only adapter also established an additional read-routing problem hidden behind the signature failure: `read Bob` does not behave like `look Bob` even when the argument mismatch is bypassed.

Validation: **214 existing tests passed across 17 isolated selections**, plus **5 temporary probes**. A source-derived XP-cost matrix matched ROM in **605 cases**. Passing tests did not cover the reproduced public read/examine failures and do not establish complete package parity.

## Method and lint triage

Read the repository architecture, shared-skills, testing, runtime-pattern and collection-data guidance. Used collection-query summaries/fields and targeted command guards before inspecting data. Compared local ROM `act_info.c`, `update.c`, `skills.c` and relevant save/lifecycle responsibilities with the Python owners and consumers.

Ruff was absent from the project environment and PATH. Installed **Ruff 0.17.5** into a temporary workspace directory, then removed it without changing dependencies. Commands:

```text
python -m ruff check --no-fix --no-fix-only --no-cache --statistics -- src/player
python -m ruff check --no-fix --no-fix-only --no-cache --output-format concise --select F,E9,B -- src/player
```

| Configured rule | Count | Review treatment |
| --- | ---: | --- |
| N999 | 14 | Existing module naming convention. |
| I001 | 11 | Import ordering. |
| UP006 | 6 | Annotation modernization. |
| UP045 | 6 | Optional annotation modernization. |
| BLE001 | 3 | Broad exception handling; inspected relevant fallback paths. |
| UP035 | 2 | Typing imports. |
| RUF010 | 2 | Explicit f-string conversions. |
| G201 | 2 | Redundant exception logging configuration. |
| UP037 | 2 | Quoted annotations. |
| B010 | 1 | Constant-name `setattr`. |
| **Total** | **49** | Exit 1 for diagnostics; no automatic fixes. |

The selected pass emitted only B010 at [Character.py:354](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/Character.py:354). No syntax or undefined-name diagnostic appeared. That setter supports dictionary/object learned-entry shapes; its style diagnostic does not establish a behavior defect.

Counts and selected diagnostics reduced repetitive output. Symbol tracing and public-path probes found the defects that lint missed. A supplementary AST call-shape scan compared direct PlayerHandler calls into its six command collaborators; it identified the missing argument to `Info.do_read`. This was a targeted check, not a general Python type analysis. Token savings were not measured.

## Findings

### 1. P1: Every routed `read` attempt raises a helper-signature error

Python: [PlayerHandler.do_read](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:401) invokes `self.info_commands.do_read(context)`, but [Info.do_read](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:844) requires `(character, context)` after `self`.

ROM: [do_read](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1242) delegates directly to `do_look` with the same character and argument.

Trigger: a connected player issues the bundled `read` command, with or without an argument. The mismatched call occurs before argument-specific branches. The probe used `read Bob` after confirming that `look Bob` successfully displayed the other character's description.

Observed exception:

```text
TypeError: Info.do_read() missing 1 required positional argument: 'context'
```

This exception originates in a runtime helper, so CommandExecutor logs and rethrows it rather than treating it as an authored-script-only failure. It propagates through the interpreter to [ConnectionHandler._game_loop](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/handlers/ConnectionHandler.py:358), whose exception branch logs and breaks the loop. The outer connection handler then follows its cleanup/close path.

Evidence: first asserted the TypeError through production public dispatch. Then executed the production game loop with the real interpreter and two queued GAME messages, `read Bob` followed by `look Bob`. The loop returned after receiving only the first message and logged its error. This establishes premature loop termination; no real socket login/disconnect was performed. It is a player-session failure, not evidence that the whole server process crashes.

Correcting only the helper call is necessary but insufficient for full ROM read parity. A **fixture-only adapter** supplied the missing character argument without changing runtime source. With that adapter, `read Bob` returned `You do not see that here.` while `look Bob` displayed the character. PlayerHandler's nonempty read path routes only to object/extra-description rendering rather than the complete look path. That downstream difference is masked by the current exception in normal operation.

Suggested fix scope: route read through the same complete look operation, preserving argument parsing, authorization, visibility, targets/directions, containers and pagination. Add public-dispatch regressions for bare read, character, direction, ordinary object and `read in container`, plus a connection-loop check that a later command still executes. No runtime fix was applied by this review.

### 2. P2: Examine displays the contents of closed containers

Python: [PlayerHandler.do_examine](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:421) calls ItemHandler's object-description renderer, then directly calls [ItemHandler.look_in_item](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/item/ItemHandler.py:32) for a container. The direct renderer does not apply the look command's closed-container guard. [Info.do_examine](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:852) checks its authored action, but the bundled examine guards contain only the missing-argument predicate.

ROM: [do_examine](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1247) invokes `do_look` for the object and then `do_look("in ...")` for container contents. The latter hits [CONT_CLOSED handling](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1098) and prints `It is closed.` instead of contents.

Trigger: a visible closed chest containing a visible secret gem. Through the production interpreter, real command guards, real ItemHandler and MessageBus, the same player received:

| Input | Delivered text |
| --- | --- |
| `look in chest` | `It is closed.` |
| `examine chest` | `chest`, `chest holds`, `a secret gem` |

The container carried both closeable and closed flags, and remained closed. This is not a failure to filter invisible contents: the issue is revealing any contents through an alternate entry point.

Consequence: players bypass ordinary container concealment simply by examining the container. Use the shared guarded inspection path for examine's second stage rather than invoking its renderer directly. Preserve ordinary object descriptions and the current visible floor/inventory/equipment lookup.

The earlier [container review](C:/Users/scott/PycharmProjects/springs-of-mud-server/docs/reports/archive/repository-rom24-parity-2026-10-30-container-review.md) repaired visibility/location/list rendering. Its resolved status does not establish that the currently reproduced closed-container examine path is guarded. This report does not reopen its three original findings.

Suggested regressions: compare `look in` and `examine` for closed/open/locked containers, held/carried/floor containers and corpses; verify that blind/dark-room checks are also honored through the shared path. Only the visible closed-container disclosure was runtime-reproduced here.

### 3. P3: Money examination omits denomination details

Python: [the same examine route](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:421) prints an object/extra description and conditionally inspects container-like objects, but has no money-specific result.

ROM: [money examination](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1273) distinguishes no coins, a single coin, one denomination and mixed denominations; the mixed branch reports gold and silver counts.

Reproduction: place a valid money Item on the floor with `value0=12` silver, `value1=7` gold and long description `Coins lie here.`, then publicly dispatch `examine coins`. Python delivered only the long description. ROM additionally reports:

```text
There are 7 gold and 12 silver coins in the pile.
```

The probe used a constructed valid money state, not a selected persisted pile. Value-slot meanings and the C count branch were inspected directly.

Consequence: examination loses useful information about a coin pile. Add a reusable examination result/message selection for money, with designer-owned text where appropriate, rather than rewriting every money prototype description. Test zero/singular/plural and both-denomination cases; the runtime probe established the mixed-denomination omission only. Jukebox examination is another C special case, but its broader feature support was not established and is not counted as a defect here.

## Advancement and persistence checks that matched

### Experience arithmetic

[CharacterAdvancement.experience_per_level](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/CharacterAdvancement.py:62) matches the local [exp_per_level](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/skills.c:625), including its unusual points-below-40 branch: the multiplier division occurs before multiplication by 1,000. Treating that rounding as a Python bug would contradict this checkout.

A source-derived comparison covered points **0–120** and multipliers **0, 100, 125, 150, 200**: **605 matches**. The zero-multiplier cases exercise the C helper's specified fallback/arithmetic, not a claim that all such configurations are valid player races. No C binary was executed.

XP gains recalculate cost from creation points, maintain the total-XP minimum, keep progress separately, stop normal gain at hero, and invoke advancement per earned level. Compared with [gain_exp](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/update.c:118). Existing tests cover cost recomputation, debt/floor recovery and per-level save/notice coordination. Python's separate progress/total fields are retained as an architectural choice.

[advance_level](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/update.c:61) and Python use CON HP bonus plus class range, INT/WIS mana range with non-mana-class halving, CON/DEX movement range, 90% scaling and minimum gains 2/2/6, wisdom practice and one train. Title lookup is delegated to the shared facade. Every random/stat/class combination and C's permanent-resource/last-level bookkeeping were not exhaustively validated.

### Character snapshots and lifecycle

- [CharacterService](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/CharacterService.py:39) prepares detached payloads before submitting HTTP work to the single [BackgroundIO worker](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/BackgroundIO.py:8). Queued saves preserve submission order; async callers shield the queued operation. Blocking compatibility save entry points still exist and should not be mistaken for owner-loop-safe async interfaces.
- The temporary round trip preserved nested item state, distinct alias keys `go_home`/`gohome`, group ownership and note IDs sharing a timestamp. Changing a restored nested item's name did not change the original. Existing wire/equipment tests cover additional effects and prompt fields. This is not a full live backend schema validation.
- Playtime snapshots at the same timestamp were repeatable and did not mutate live played time; stopping the visit committed the elapsed time once. Character serialization uses that detached snapshot. Existing quit/reconnect tests cover more lifecycle branches.
- Quit retires the character and removes it from active world ownership before awaiting its final save. Failure restores membership/session state; success proceeds through extraction and disconnect. Existing quit and retirement suites passed. Current pet snapshot selection and backend echo checking were inspected; no external pet-save request was made.
- Player accounts, account-to-character lists and service-backed persistence have no direct ROM account-model equivalent. Their Python-specific contracts were reviewed without demanding flat-file or password-flow imitation.

## Complete package inventory

| File | Lines | Reviewed responsibility and conclusion |
| --- | ---: | --- |
| `__init__.py` | 1 | Empty package marker. |
| `AdvancementHandler.py` | 31 | Per-level save submission and queued WIZ_LEVELS notification; existing test verifies notices drain once. |
| `ArmorClass.py` | 16 | Named armor categories over shared ArmorValues; JSON construction. No new divergence established. |
| `Character.py` | 605 | JSON/model assembly, equipment wearer links, inventory, learned entries, groups/notes, race and resource accessors, playtime, conditions/lights and player regeneration bases. Relevant focused suites and snapshot probe passed. |
| `CharacterAdvancement.py` | 208 | XP costs, total/progress, floor/hero gate, multi-level gains, observer, stat growth and title assignment. 605 cost comparisons matched; full random growth space not covered. |
| `CharacterAttributes.py` | 32 | Typed stat/resource/creation-point state and default construction. Defaults are runtime placeholders, not a player creation policy. |
| `CharacterClass.py` | 22 | Class model normalization, growth/adept/THAC0 and group metadata. No live class-service mapping test run. |
| `CharacterFlags.py` | 29 | Legacy boolean flag model. Gameplay uses shared canonical status/flag helpers; duplicate representations were not treated as defects without a mismatching path. |
| `CharacterRace.py` | 112 | Flat and table-shaped race data, class multiplier selection, stats/maxima and name fallback. Unknown/custom class and legacy string-only race enrichment were not exhaustively verified. |
| `CharacterRegistry.py` | 29 | Stored characters and separate live `playing` identity map. Reconnect and lifecycle consumers were traced. |
| `CharacterService.py` | 193 | Fetch/register/reload, snapshot saves, wire fields, prompt/race serialization and pet validation. Focused save/reload/wire tests passed; backend calls were mocked. |
| `Player.py` | 44 | Account model, lock, current-character list initialization and service-name normalization. Account behavior is Python-specific. |
| `PlayerHandler.py` | 1,066 | Quit, information/movement/combat/object/communication delegation, nested force/order/at, purge, room display, payload resolution and victim prompts. Findings 1–3 occur at routing boundaries. Delegated implementations were not individually audited in full. |
| `PlayerRegistry.py` | 16 | Account ID registry. No direct C account-table parity requirement. |
| `PlayerService.py` | 88 | Account fetch/register/reload and explicit queued/blocking save schemas. Detached serialization tests passed; no real account data or credentials were printed. |
| **Total** | **2,492** | **15 files** |

## Other reviewed behavior and boundaries

- Player condition changes honor NPC/immortal exclusions, the disabled `-1` sentinel, 0–48 bounds and hunger/thirst/sobering messages, matching [gain_condition](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/update.c:333). Large-race tick penalties and light burn-out were covered by existing suites.
- Regeneration bases follow the inspected player branches for current stats, fast healing/meditation, class mana behavior, position and hunger/thirst. Shared room/furniture rates, affect penalties and resource clamping were followed into AnimateEntity; this was not a new complete regeneration subsystem audit.
- Learned entries support dictionaries/objects, exact and optional prefix selection, visibility gates and 0–100 proficiency. The `spell_level` compatibility method returns at least 1, but no production caller establishing an unknown-spell gameplay defect was found; normal cast authorization uses other paths.
- Standard payload handling resolves content message keys, recipient variants, actor/victim/room/global channels, advancement messages and victim prompts. Nested command execution shares CommandAccess/CommandExecutor. Existing authorization/executor tests passed; all payload shapes and every asynchronous recipient-ordering race were not exercised.
- Existing help trust and structured prompt issues are documented in the [interpreter-core report](C:/Users/scott/PycharmProjects/springs-of-mud-server/docs/reports/interp-core-package-rom24-parity-2026-11-19.md). Existing alias/title/count/automatic-setting reports were context, not new findings in this pass.
- Collection-query found two character snapshots and four ROM class/race records each. Their field shapes were inspected; full raw-export startup loading was not tested. Runtime fixtures, equivalent service-shaped records and serializer round trips were used for execution. Mongo exports and REST responses were not assumed identical. There is no local `players` snapshot in the listed collections; account validation used synthetic fixtures.

## Validation record

Environment: project `.venv`, **Python 3.14.0**. Existing selections ran in separate processes to avoid fixture module-stub contamination.

| Existing suite/class selection | Passed |
| --- | ---: |
| `tests.test_advancement_parity` | 3 |
| `tests.test_item_persistence` | 10 |
| `tests.test_wire_codec` | 7 |
| `tests.test_reload_and_live_autosave` | 18 |
| `tests.test_input_wait_and_persistence` | 11 |
| `tests.test_training_stats_carry_parity` | 19 |
| `tests.test_fullness_hunger_parity` | 14 |
| `tests.test_update_handler_active_players` | 33 |
| `tests.test_player_handler_cast_prompt` | 3 |
| `tests.test_command_authorization` | 20 |
| `tests.test_command_executor` | 19 |
| `tests.test_object_lookup_parity` | 10 |
| `tests.test_review_application_fixes.QuitPersistenceTests` | 12 |
| `tests.test_fresh_review_fixes.RetirementTests` | 7 |
| `tests.test_connection_reconnect` | 16 |
| `tests.test_experience_summary_parity` | 8 |
| `tests.test_fresh_review_fixes.EquipmentEffectTests` | 4 |
| **Total** | **214** |

Five temporary probes passed: closed look/examine comparison; public read exception/game-loop exit plus isolated downstream routing; money examination; the 605-case XP-cost comparison; and persistence/playtime. The initial exploratory read probe raised the production TypeError; the final probe explicitly asserted that failure and the loop's early return. Those expected runtime error logs remained visible. Passing here means the assertions verified the defect, not that read worked.

The downstream read experiment adapted the helper signature **only on the fixture instance**; no source patch was applied. It isolates behavior after a potential fix and must not be presented as the current unmodified read response.

Ruff and the temporary probe were removed. Report links were checked and `git diff --check` passed. No C executable, live client/server, real HTTP service, deployment, full repository test run, exhaustive race/class/model migration, or per-command/subsystem audit was performed. The main source-guided comparisons and exact reproduction limits above define the report's claims.
