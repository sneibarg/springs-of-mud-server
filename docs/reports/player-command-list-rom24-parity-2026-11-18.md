# ROM24 parity review of the player commands listing

Reviewed on 2026-11-18. Scope: `commands` dispatch, listing eligibility, symbolic command levels, hidden definitions, switched-body trust, name formatting and output delivery. Searches of the parity reports found an earlier `wizhelp` review but no detailed review of this player-facing listing. That review established support for designer-authored `show: false` and symbolic command levels. [Earlier wizhelp findings and resolution](archive/immortal-command-parity-2026-10-27.md)

This review adds findings only. Gameplay source, collection data and permanent tests were not changed.

## 1. Listing eligibility admits staff commands and ignores symbolic level requirements

ROM24's `do_commands` requires **both** `command.level < LEVEL_HERO` and `command.level <= get_trust(ch)`. Its separate `wizhelp` listing handles commands at or above the hero threshold. Springs applies a trust comparison without the hero cutoff and converts `command.level` through `GenericUtil.to_int(..., 0)`. The bundled staff commands use symbols such as `IM`, `L1` and `ML`; those strings become zero in this listing. [ROM24 commands and wizhelp](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:747) · [Springs eligibility](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:610) · [Integer fallback](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/util/GenericUtil.py:39)

**Verified current-data defect:** in a public-interpreter probe, a player with level and trust 52, the fixture's `LEVEL_IMMORTAL`, received all 221 bundled command names, including 62 with role `immortal`. `advance` appeared even though its authored level is `ML`, which resolves to 60. Calling the production authorization check on that same actor and command returned `command_not_allowed`. ROM24 excludes `advance` from `commands` even for maximum-trust callers. [Bundled advance requirement](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:7823) · [Symbol resolver](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/CommandAccess.py:39) · [Execution eligibility](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/CommandAccess.py:101) · [ROM24 advance entry](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:283)

Two additional metadata probes separated the causes:

- A numeric `LEVEL_HERO` command was listed when the caller's trust equaled `LEVEL_HERO`. ROM24's strict hero cutoff excludes it regardless of sufficient trust.
- A player-role command with level `L1` was listed for a level-10 player. Its role passed the player filter and the symbolic requirement became zero. A numeric level-11 control was correctly excluded for that same player.

The consequence is an inaccurate command directory, including commands above the caller's authority. This is not an execution authorization bypass: the separate execution policy rejected the demonstrated `advance` case. A controlled NPC with `controller_original` pointing to the level-52 player reproduced the same listing result. That inherited trust is correct; the listing predicates are the source of the discrepancy. [ROM24 original-character trust](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/handler.c:706) · [Springs controller trust](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/CharacterApi.py:52)

## 2. The supported show flag does not hide player-list entries

ROM24 tests `cmd_table[cmd].show` before emitting a name. Springs' `Command` model supports a `show` boolean, defaulting to true, but `Info.do_commands` never reads it. With a valid level-zero, enabled, player-role command named `hidden` and `show=False`, public command dispatch still delivered `hidden` in the listing. **This is a verified metadata-handling defect**: designers cannot hide a command from this listing using the existing field. [ROM24 show check](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:755) · [Command model](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/Command.py:31) · [Springs omitted predicate](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:614)

There is also a separate content discrepancy. The collection-query CLI reported no explicitly authored `show` value on any of the 221 bundled commands, so all default to visible. A level-10 player's actual 159-name listing included these 16 names whose local ROM24 entries have `show=0`: `north`, `east`, `south`, `west`, `up`, `down`, `hit`, `alia`, `.`, `,`, `;`, `murde`, `rescue`, `go`, `qui`, and `rent`. These names were obtained by comparing the delivered listing with the local C table, rather than inferring visibility from names. [ROM24 hidden directions](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:69) · [ROM24 hidden alia](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:147) · [ROM24 hidden qui](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:263)

Whether Springs intends all of those default visibility choices is **unresolved**; no documented decision was found. Restoring the runtime predicate alone will not change those defaults. Any desired visibility changes should remain designer-authored command data.

## 3. Names longer than 12 characters are truncated

ROM24 prints each name with `%-12s`, which sets a minimum width and preserves the complete name. Springs' shared `_column_lines` slices every name to 12 characters before padding. A valid synthetic name `longcommandname` was delivered as `longcommandn`, immediately followed by the next column's `zeta`. **Verified formatting mismatch for supported metadata**, with no current bundled occurrence: none of the 221 command names exceeds 12 characters. [ROM24 formatter](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:757) · [Springs truncation](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:1328)

This can make future designer-authored command names impossible to recover from the listing. The helper serves other lists too; this review does not authorize a broad change to every caller.

## Branches and presentation checked

| Case | Observed result | Comparison |
| --- | --- | --- |
| Enabled level-zero player command | Listed | Matches |
| Numeric requirement above trust | Excluded | Matches |
| Disabled definition | Excluded | Consistent with Springs' supported enabled field |
| Immortal role for a level-10 player | Excluded | Preserves the repository's role gate |
| Explicit hidden definition | Listed | Finding 2 |
| Symbolic player requirement above trust | Listed | Finding 1 |
| Hero-level numeric entry at equal trust | Listed | Finding 1 |
| Controlled NPC | Uses original player's trust | Trust matches; same listing defects remain |
| Zero eligible entries | Empty text; handler sends no message | Matches ROM24's empty loop |
| 1, 6 and 7 ordinary-length entries | Six columns, 12-character cells; final CRLF as needed | Same row boundaries, with repository line-ending convention |
| Name above cell width | Truncated | Finding 3 |

The listing uses a set and alphabetical sort. ROM24 emits names in command-table order. The actual level-10 Springs first row was `,`, `.`, `;`, `affects`, `afk`, `alia`; eligible ROM24 entries start with `cast`, `auction`, `buy`, `channels`, `exits`, and `get`. This ordering difference is recorded as an **unresolved presentation choice**, not a required correction. Deduplication and blank-name omission also differ from the literal C loop; duplicate/blank definitions were not treated as a gameplay defect. [ROM24 table order](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:76) · [Springs sorted output](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:629)

Both registrations permit `commands` from `POS_DEAD` at level zero. The bundled lambda delegates through PlayerHandler, whose output goes only to the caller with paging disabled by the MessageBus default. The probe used real command documents, interpreter dispatch, Info, real character/mobile objects and MessageBus delivery to mocked connections. It did not treat current posture or temporary restrictions on executing other commands as reasons to hide their directory entries. [ROM24 registration](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:114) · [Bundled registration](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:2495) · [Handler](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:341) · [Paging default](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/messaging/MessageBus.py:35)

## Validation and lint triage

- Ran Ruff 0.17.5 with `--no-fix --no-fix-only --no-cache --output-format concise` against only `Info.py`, `Command.py` and `CommandAccess.py`. Its 13 diagnostics concerned naming, imports, annotations, a mutable class default, parentheses and broad exception catches. The trust fallback diagnostic at Info:1292 directed a narrow read of that helper; the behavior findings required tracing the eligibility predicates and shared formatter. No incidental lint fixes were made.
- Queried bundled `commands` and `advance` through `python -m src.devtools`, then queried distinct `level` and `show` values. Symbolic levels are present in real data; explicit show values are absent.
- `python -m unittest tests.test_info_dynamic_commands`: **18 passed**.
- `python -m unittest tests.test_command_authorization`: **20 passed**.
- A temporary focused asynchronous unittest passed with assertions covering bundled mortal/immortal listings, execution denial for listed `advance`, switched-body behavior, hidden and symbolic metadata, numeric hero/trust boundaries, disabled/role controls, long names, and empty/partial/full row boundaries. It inherited the public-input fixture but ran only the new probe method. Existing tests passing does not establish parity for these newly probed branches.
- Ruff was temporarily installed in the workspace because the project environment lacked it. The installation and temporary probe were removed afterward. `git diff --check` and source-reference validation passed.

C expectations were derived from the local source; the ROM24 executable was not run. Network sockets, persistence, dynamic reload races, general authorization policy and the complete `wizhelp` path are outside scope. A focused follow-up can reuse the existing symbolic resolver, honor `show`, and establish the desired player/staff directory boundary while preserving data-authored visibility and messages.
