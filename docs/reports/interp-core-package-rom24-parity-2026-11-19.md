# Interpreter core package ROM24 parity review

Date: 2026-11-19. Reviewed the **22 direct Python modules in `src/interp`, totaling 1,246 lines**. Applied `rom24-parity`, `python-lint-triage`, and `collection-query` against the local ROM24 checkout.

Scope is the core package: command definitions, access, execution, context, audit, lookup/service integration, help/social handling and structured prompts. The `src/interp/commands` subpackage was traced for relevant consumers, not audited module by module. This is not a review of every command implementation.

Review only: no runtime, collection or permanent test changes. Existing reports were preserved.

## Results

Two demonstrated defects affect current content:

1. **P2:** The public help path ignores help-entry trust requirements. A level-20 player can read the bundled level-55 `LOG SNOOP` help.
2. **P2:** Structured prompt rendering merges resource fields or inserts a leading slash, disagreeing with its own displayed template. Of 64 combinations of six resource flags, 49 rendered differently from that template.

A third confirmed ROM discrepancy is social abbreviation lookup: `smile` succeeds, while `smil` produces `Huh?`; ROM accepts the prefix. Whether exact-only social lookup is a deliberate product choice was not established. An invalid package export list is a separate low-priority Python API issue.

Validation: **140 existing tests passed in 13 isolated selections**, plus **4 temporary probes**. All **221 command definitions, 251 help definitions and 244 socials** parsed after the stated document-shape preparation. Every nonblank command step compiled as an expression. Parsing and compilation are not proof that every command or authored guard executes correctly.

## Review method and lint triage

Read the repository guidelines and architecture, shared-skills, runtime-pattern and testing references. Used collection-query summary/targeted queries before inspecting content records through its loader. Traced local ROM `interp.c` command/social processing, `act_info.c` help and prompt commands, `comm.c` prompt expansion, and the `area/social.are` smile record.

Ruff was absent from the project environment and PATH. Installed **Ruff 0.17.5** into a temporary workspace directory, without changing project dependencies, then removed it. Scoped commands:

```text
python -m ruff check --no-fix --no-fix-only --no-cache --statistics -- src/interp/*.py
python -m ruff check --no-fix --no-fix-only --no-cache --output-format concise --select F,E9,B,RUF012,TRY401 -- src/interp/*.py
```

The wildcard covered direct modules only, matching the stated review scope.

| Configured rule | Count | Treatment |
| --- | ---: | --- |
| N999 | 21 | Existing module naming convention. |
| I001 | 16 | Import ordering. |
| UP045 | 7 | Optional annotations. |
| UP035 | 3 | Typing imports. |
| UP006 | 2 | Annotation modernization. |
| UP034 | 1 | Redundant parentheses. |
| UP033 | 1 | Unbounded-cache decorator modernization. |
| RUF012 | 1 | Class-level position-message mapping. |
| B010 | 1 | Constant-name `setattr` in context initialization. |
| TRY401 | 1 | Exception included in exception-logging text. |
| **Total** | **54** | Exit 1 for diagnostics; no fixes applied. |

The selected pass emitted four diagnostics: RUF012 at [CommandAccess.py:22](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/CommandAccess.py:22), B010 at [Context.py:44](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/Context.py:44), TRY401 at [InterpHandler.py:100](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/InterpHandler.py:100), and additionally selected B905 at [SocialHandler.py:116](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/SocialHandler.py:116). B905 is outside the 54 configured diagnostics. That zip pairs three fixed pronoun keys with three fixed values; truncation was not demonstrated. No undefined-name or syntax diagnostic appeared in this pass.

No diagnostic by itself established a gameplay defect. Counts and selected locations avoided repetitive style output; behavioral tracing then identified the issues below. Token savings were not measured.

## Demonstrated defects

### 1. P2: Help lookup and display ignore requester trust

Python: [HelpRegistry.find_topic](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/HelpRegistry.py:18) selects a matching entry without a requester or trust parameter. [Info.do_help](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:112) displays it without a level check. [PlayerHandler.do_help](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:156) passes only the argument string, despite receiving the character.

ROM: [do_help](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1745) calculates the required trust as `level` for nonnegative levels, or `-level - 1` for negative levels, and skips entries above `get_trust(ch)` before topic matching/display.

Trigger and reproduction: use a level-20 player and issue **`help snoop`** through the production interpreter and bundled command. The real HelpRegistry resolves `snoop` to the bundled **`LOG SNOOP`, level 55** entry. The normal player-handler/message-bus path delivers its text. ROM would not include that entry for trust 20. The probe asserted the actual delivered content, not merely a registry match.

The current snapshot contains **42 entries** with required trust above 20. This is the affected candidate set under the missing filter, not a claim that every possible topic/duplicate arrangement was individually dispatched. All 251 help records parsed. The normal `-1` records represent requirement 0 under ROM's rule; hiding every negative-level entry would be incorrect.

Consequence: mortal players can read staff-only help despite retained level metadata. This is disclosure of game documentation, not evidence that reading it grants command authority. CommandAccess still separately gates command execution.

No explicit policy making those retained requirements informational-only was found in the reviewed guidance. A fix should carry requester authority into help selection and filter before choosing among duplicate matches, while preserving the repository's explicit topic/disambiguation policy. Do not merely hide high-level text after selecting a duplicate if an accessible alternative may exist.

Suggested regressions: below/exact/above trust, negative-level requirement conversion, command-shortcut fallback, duplicate topics with accessible/inaccessible entries, ordinary no-help response, and switched control's chosen authority policy.

### 2. P2: Prompt rendering disagrees with the displayed structured template

Python: [PromptFormat.current_prompt_text](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/PromptFormat.py:127), [resource renderers](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/PromptFormat.py:170), and [render_prompt](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/PromptFormat.py:254). The public [Info.do_prompt](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:1023) sets the corresponding flags.

ROM reference: [prompt command](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:862) retains the selected format, and [bust_a_prompt](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1317) expands values while preserving separators. Springs' structured prompt architecture is accepted; this finding does not demand restoring arbitrary C format strings.

Reproduction: publicly dispatch `prompt %h/%H %m/%M %v/%V`, then render the resulting PromptFormat for HP 101/202, mana 303/404 and movement 505/606.

| Representation | Value |
| --- | --- |
| Package's current template | `<%h/%H %m/%M %v/%V>` |
| Expected expansion of that template | `<101/202 303/404 505/606>` |
| Actual renderer output | `<101/202303/404505/606>` |

The paired-current/maximum branches for mana and movement omit the separator added by their current-only branches. Maximum-only fields also always prepend `/`, despite the template representing a maximum alone without it. For example, max-health-only displays template `<%H>` but renders `</202>`.

The probe compared all **64 combinations** of health, max_health, mana, max_mana, movement and max_movement against `current_prompt_text()` expanded with distinct fixed values. **49 disagreed**. This includes both separator and maximum-only discrepancies; it is not 49 separate defects. The probe rendered the message after public command mutation; it did not write each combination to a real socket. MessageBus's surrounding newline handling does not supply missing separators inside the prompt.

Consequence: values merge into misleading numbers or gain punctuation the displayed selection does not show. A fix should give selected resource groups consistent separators and maximum-only rendering within the current structured design. Test the 64-case resource matrix, transitions between paired and unpaired groups, experience pairs, and defaults.

This is distinct from the previously reported [compact/newline and switched-preference issues](C:/Users/scott/PycharmProjects/springs-of-mud-server/docs/reports/compact-prompt-spacing-rom24-parity-2026-11-18.md); those were not counted again as new findings.

## Confirmed discrepancy with unresolved intent

### Social abbreviations require an exact name

[InterpHandler.handle_command](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/InterpHandler.py:73) asks the social registry for the exact parsed name. [SocialHandler.handle_social](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/SocialHandler.py:26) likewise uses exact name lookup when not supplied a social. Neither falls back to ordered prefix matching.

ROM [check_social](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:528) accepts the first social-table name starting with the supplied token. The reference [smile record](C:/Users/scott/PycharmProjects/PyRom/Rom24/area/social.are:33) is present.

The probe registered all 244 real socials and dispatched both names through the public interpreter. Player output:

```text
smile -> You smile happily.
smil  -> Huh?
```

ROM accepts `smil` as smile. This is a demonstrated execution-path difference, separate from the [social directory's stale help list](C:/Users/scott/PycharmProjects/springs-of-mud-server/docs/reports/social-directory-rom24-parity-2026-11-18.md). Intent is unresolved: explicit shortcuts are used elsewhere in Springs, and this review did not establish an approved general abbreviation policy. If restoring ROM matching, preserve command precedence and stable social order; include ambiguous prefixes, exact matches, and command/social collisions in tests.

## Other observations and exclusions

- **Invalid package exports:** [interp.__all__](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/__init__.py:1) names `InterpApi` and `InterpService` without exporting those attributes. A clean-process `from interp import *` raised `AttributeError: module 'interp' has no attribute 'InterpApi'`. No `from interp import ...` production caller was found. This is a low-priority package API issue, not demonstrated server startup failure or C parity defect.
- **Exact help topics are established behavior:** HelpEntry's explicit topics, quoted-name normalization, prose exclusion, deterministic duplicate selection and spell/command disambiguation are backed by the focused tests. They were retained as product behavior, not reported as missing ROM prefix/prose search. The missing trust filter is independent of that policy.
- **Prompt token semantics:** Python's `%X` maps to accumulated experience; ROM calculates experience remaining to the next level. Python's `%a` always returns numeric alignment; ROM uses good/evil/neutral at level 9 and below. The structured fields explicitly name accumulated experience, and existing tests expect numeric alignment. These semantic differences require a separate product decision; they are not silently classified as defects here.
- **Private lookup fallback:** `_call_lambda` finds `command_json` on registry failure without assigning it back to `command`. The normal public path supplies the canonical name, so the reviewed call sequence did not enter that branch. This is a static latent risk, not a reproduced gameplay failure. Registry replacement while dispatch is suspended was not simulated.
- **Trusted scripts:** CommandExecutor compiles expressions, permits synchronous/async callable steps, honors pipeline completion/jumps and exposes helpers intentionally. No sandbox or hostile-content guarantee was inferred. Cyclic authored jumps and execution-time limits were not exhaustively assessed.

## Complete core-module coverage

| Module | Lines | Reviewed responsibility and result |
| --- | ---: | --- |
| `__init__.py` | 1 | Public export declaration; wildcard import issue reproduced. |
| `Command.py` | 54 | JSON conversion, generated runtime IDs, payloads/guards and render delegation. All 221 definitions parsed; generated IDs are not assumed to be persistent content identities. |
| `CommandAccess.py` | 118 | Enabled flag, level aliases, role/trust, switched principal/cycle handling, freeze and body-position denials. Existing direct/nested authorization tests passed. |
| `CommandAudit.py` | 31 | LOG_NEVER redaction, LOG_ALWAYS/global/player logging, snoop input and secure wiznet recipients. Focused audit tests passed. |
| `CommandDefaults.py` | 22 | Bundled fallback payload lookup/cache and missing-key render behavior. This compatibility mechanism was not treated as replacing designer-authored live payloads. Arbitrary unknown command fallback remains outside the tested scenarios. |
| `CommandExecutor.py` | 98 | Required authorization callback, audit placement, empty commands, precompiled steps, sync/async results, pipeline jumps and exception classification. Executor tests passed; no exhaustive authored-loop analysis. |
| `Context.py` | 110 | Required registry, view unwrapping, character state, argument fallback, helper access, match counts, jumps, finish and disconnect. Existing context/executor tests passed. |
| `HelpEntry.py` | 51 | ID parsing, topics and legacy keyword conversion; all 251 records parsed. Metadata levels survive parsing. |
| `HelpRegistry.py` | 24 | Exact topic and deterministic duplicate selection. Finding 1 concerns authority filtering, not topic normalization. |
| `HelpService.py` | 28 | Fetch/build/register and shared candidate reload. No live REST call made. |
| `InterpActionDefinition.py` | 3 | Compatibility re-export of shared ActionDefinition; no independent execution policy. |
| `InterpCheck.py` | 3 | Compatibility re-export of ActionGuard. |
| `InterpHandler.py` | 102 | Input side effects, alias substitution, lookup, social fallback, canonical dispatch and script-error response. Public probes and tests exercised the path. |
| `InterpPlan.py` | 3 | Compatibility re-exports of ActionPlan and MessageRef. |
| `InterpRegistry.py` | 16 | Name/ID registry and ordered command list access. No claim that this matches every C table ambiguity rule. |
| `InterpService.py` | 59 | Atomic command reload, generated summary definition, help association, single-command load. Shared reload tests passed; embedded remote help shape was not integration-tested. |
| `InterpView.py` | 14 | Frozen context/payload view and handler delegation. |
| `PromptFormat.py` | 313 | Template flags, JSON representation, field renderers, room/exits, ANSI-independent text, AFK tag and callback arity. Finding 2; prior prompt-routing issues excluded from new counts. |
| `Social.py` | 29 | Social text model and JSON conversion; all 244 records parsed. |
| `SocialHandler.py` | 119 | No-emote/position gates, target lookup, self/other paths, NPC reactions, recipient visibility and pronouns. Current templates use only supported substitutions; prefix discrepancy described above. |
| `SocialRegistry.py` | 16 | Name/ID registry and social list exposure. |
| `SocialService.py` | 32 | Fetch/build/register, single social load and candidate reload. Service-shaped records parsed; no live service tested. |
| **Total** | **1,246** | **22 direct modules; child command implementations excluded from full coverage.** |

## Compared paths that matched within scope

- Authorizing commands before their runtime steps, enforcing minimum position with ROM-style denials, breaking hide on nonblank input, and rejecting frozen actors were traced against [interpret](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:367). The current principal/body split and explicit roles are accepted Python access concepts. General prefix selection and every switched/NPC command were not exhaustively compared.
- Audit redaction and logging occur before position-rejected command execution, following ROM's logging/snoop stage. Tests cover shared direct/nested auditing and LOG_NEVER behavior. Transport snoop formatting and all failure-time races were outside this package audit.
- Social NOEMOTE and dead/hurt/stunned/sleeping gates, the snore exception, no-target/self/other selection, visible target lookup and NPC response eligibility follow the inspected C branches. NPC rolls 0–8 mirror, 9–12 slap and 13–15 do nothing. Existing social suites passed. Delivery ordering between different recipients was not asserted identical to C.
- All current social template substitutions were in `{n, N, e, E, m, M, s, S}`, supported by SocialHandler. The 244-record scan did not execute every template for every recipient visibility/sex combination.
- Help output strips one leading dot, uses headings according to nonnegative level/imotd rules and is sent through the player's paginated output path. Trust filtering remains finding 1.
- Command/Help/Social services use the shared candidate-registry publication mechanism, retaining the injected registry object. This differs appropriately from static C tables. No live backend schema compatibility or reload-under-active-command race was established.

## Validation record

Environment: project `.venv`, **Python 3.14.0**. Each selection ran in a separate process because existing tests install module stubs.

| Existing suite/class selection | Passed |
| --- | ---: |
| `tests.test_command_executor` | 19 |
| `tests.test_command_authorization` | 20 |
| `tests.test_help_topic_lookup` | 17 |
| `tests.test_social_rom24_parity` | 12 |
| `tests.test_social_alias_prompt_regressions` | 4 |
| `tests.test_interp_util_argument_text` | 2 |
| `tests.test_info_dynamic_commands` | 18 |
| `tests.test_player_handler_cast_prompt` | 3 |
| `tests.test_effect_weapon_prompt_parity` | 9 |
| `tests.test_reload_and_live_autosave.ReloadSnapshotTests` | 11 |
| `tests.test_wiz_command_state_parity.CommandAuditTests` | 3 |
| `tests.test_input_and_flee_parity.InputHideParityTests` | 5 |
| `tests.test_repository_parity_remediation.PublicInputTests` | 17 |
| **Total** | **140** |

Four temporary probes passed: public help trust disclosure; exact/prefix social dispatch; public prompt selection plus the 64-case renderer/template matrix; and content parsing/command-step compilation/social-token scanning. The first social probe attempt lacked the fixture's `room_registry.get` alias and errored before the behavior under review; supplying the fixture alias fixed the setup, after which all four passed. No runtime source change was needed.

Content preparation: command snapshots received the same empty `shortcuts` and `usage` defaults used by the existing fixture; Social `_id.$oid` became service `id` and `_class` was omitted. HelpEntry accepts its Mongo ID directly and selects its supported fields. These checks establish parsing of equivalent service-shaped data, not that raw exports are valid REST responses. The separate clean-process package-export probe reproduced its AttributeError.

Temporary Ruff tooling and the compound probe were removed. Report source links were checked and `git diff --check` passed. No C executable, live server/client, external content service, full repository test run, all-command execution, exhaustive guard evaluation, or whole `commands` subpackage review was performed. Findings are grounded in local C source and the stated Python reproductions; passing tests do not certify complete interpreter parity.
