# Skill package ROM24 parity review

Date: 2026-11-19. Scope: every Python file in `src/skill` (17 files, 888 lines), with targeted traces into practice, group acquisition, casting, messaging, bootstrap, and collection loading. Review only: no runtime or collection changes.

## Results

Two reproducible gameplay discrepancies remain: practice forces a positive gain where ROM permits zero, and player-controlled NPC casters lose caster feedback. A separate service API defect prevents loading one group by name. Spell-name translation also differs for capitalization and unsupported punctuation, although all 97 bundled spell names produce the same translated text as ROM.

These are source-grounded discrepancies, not assertions about intended game policy. No explicit policy establishing the minimum practice gain or switched-caster silence was found in the reviewed guidance. Resolve that intent before implementing a parity change. The older [skills.c review](C:/Users/scott/PycharmProjects/springs-of-mud-server/docs/reports/archive/skills-c-rom24-parity-2026-10-24.md) already covers several repaired learning and group issues; this report rechecks the current package rather than repeating those as open defects.

Validation: **225 existing tests passed in 11 isolated suite runs**, plus one temporary compound probe covering current content and the findings below. Passing tests do not establish complete spell or server parity.

## Method and lint triage

Applied the repository's `rom24-parity` skill, the personal `python-lint-triage` skill, and `collection-query` for snapshot inspection. Read the architecture, shared-skills, runtime-pattern, and testing references. Compared against the local `PyRom/Rom24/src` checkout; no external ROM variant was substituted.

Ruff was unavailable in the project environment, so Ruff **0.17.5** was installed into a temporary workspace directory. No project dependency or lock file was changed. The directory was removed after validation. The scoped command was:

```text
python -m ruff check --no-fix --no-fix-only --no-cache --statistics -- src/skill
```

| Rule | Count | Review treatment |
| --- | ---: | --- |
| N999 | 16 | Existing module naming convention; no gameplay inference. |
| I001 | 8 | Import ordering; no automatic changes. |
| UP006 | 3 | Annotation modernization. |
| UP035 | 1 | Deprecated typing import. |
| UP045 | 1 | Optional annotation modernization. |
| G201 | 1 | Redundant logging exception configuration. |
| F821 | 1 | Verified under the actual interpreter before classification. |
| Total | 31 | Ruff exited 1 for diagnostics; no lint fixes applied. |

The F821 diagnostic points to [Spell.from_json](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/skill/Spell.py:26), whose return annotation names its enclosing class. Under this checkout's Python **3.14.0**, importing the class and resolving the method's annotations both succeed, and the return annotation resolves to `Spell`. It is not a demonstrated startup failure in this environment. Compatibility with older Python versions was not tested. G201 is at [SkillService.reload_groups](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/skill/SkillService.py:37); it does not invalidate the registry-preservation branch.

Statistics followed by targeted diagnostic reads avoided bringing dozens of incidental style messages into the review. Behavioral inspection then followed symbols, because lint did not detect the gameplay discrepancies. Token savings were not measured.

## Findings

### 1. P2: Practice guarantees a gain where ROM can grant zero

Python: [LearningService.practice_gain](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/skill/LearningService.py:65), used by [Info.do_practice](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:999).

ROM: [practice update](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:2600), [INT learning table](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/const.c:806), and [second attack definition](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/const.c:1860).

Trigger: an eligible mage of level 30 or higher, current INT 3, known `second attack` below the practice ceiling, an available practice session, and a valid practice trainer. Both snapshots and C give INT 3 a learning bonus of 8 and this mage ability a rating of 10.

ROM spends one session and adds integer `8 / 10`, which is **0**. Python computes the same quotient, then returns `max(1, gain)`, so it spends one session and adds **1**. The surrounding Python command decrements the session before calling this helper. Other eligible bundled examples include mage/cleric enhanced damage and thief third attack at sufficiently low INT.

Evidence: the temporary probe parsed the actual ability and attribute-table records, verified the mage requirement/rating, and invoked the production helper with the snapshot's learning bonus. It returned 1. The complete interactive practice command was traced statically for this scenario; the probe did not execute its trainer/guard path.

Consequence: low-INT characters can improve through practice where ROM would spend the session without progress. A strict parity fix would preserve zero quotients for valid positive ratings; this would reduce progress for affected players and needs an explicit policy decision. Add a command regression that verifies both session consumption and unchanged proficiency at this boundary, alongside ordinary gain and adept clamping.

### 2. P2: Switched NPC casters lose spell failure feedback

Python: [SpellContext.is_player_source](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/skill/SpellContext.py:131), [SpellContext.fail](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/skill/SpellContext.py:78), and [SpellApi.send](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/SpellApi.py:173). The normal command creates its context with `source="player"` in [Fight.do_cast](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Fight.py:157).

ROM: [spell_summon](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/magic.c:4315) sends `You failed.` to the caster when world lookup fails, without excluding NPC casters. A switched body's descriptor can receive that feedback.

Trigger: a connected player controls an NPC body and casts the bundled `summon` spell at a nonexistent character. The command permits NPC casting; however, the context's source predicate requires both player source and a non-NPC actor. `SpellApi.send` therefore drops every caster-directed message through that predicate. `SpellContext.fail` independently applies the same exclusion.

Evidence: executed the real bundled summon's lambdas with real PC and Mobile models, production `SpellContext` and `SpellApi`, a registered open connection for the controlled body, and a deterministic missing-world-target lookup. Both contexts stopped normally without a script error. PC payload: `You failed.\r\n`; controlled Mobile payload: empty. This isolates payload suppression before transport. It did not simulate logging in and issuing the switch command over a socket.

Consequence: a human controlling a mobile receives no explanation for the failed summon. Other content using the same caster-message path can be affected, but this review reproduced summon specifically. Autonomous NPC and item-source silence should be considered separately from connected controlled bodies. A focused fix needs a recipient policy that recognizes the controlling session, plus regressions for ordinary players, switched bodies, autonomous NPCs, and item casts.

### 3. P3: Single-group loading never matches a valid name

Python: [SkillService.load_group](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/skill/SkillService.py:47).

The method iterates the `groups` mapping's keys but compares the **value dictionary** with the supplied **name string**. Consequently, `load_group("rom basics")` returns `None` and registers nothing even though that key exists. The temporary probe reproduced this with actual game-data groups, then verified that `load_groups()` successfully registers all **27** groups.

This is a Python service API correctness issue, not a direct C-function parity finding: ROM has static group tables rather than this loader. A repository search found no caller of `load_group` beyond its definition. Bulk startup loading, reload, and the player's `gain` path do not use it, so this does **not** establish broken live group purchasing. Correct the key lookup if retaining this API, with a regression covering present and missing names.

## Additional discrepancies and limits

### Spell speech matches current names but differs on designer-input edges

[SpellSpeech.translate_spell_name](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/skill/SpellSpeech.py:61) uses case-sensitive prefix matching and copies unmatched characters. ROM's [say_spell loop](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/magic.c:180) uses [case-insensitive str_prefix](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:3164) and skips unmatched characters.

The probe extracted all **49** non-sentinel C syllable pairs and verified exact equality with the Python table. A C-loop-equivalent translator produced the same result as Python for **all 97 bundled spell names**. Synthetic inputs demonstrate the remaining difference:

| Input | Python | ROM loop |
| --- | --- | --- |
| `Magic Missile` | `Maouq Muggurz` | `waouq wuggurz` |
| `arcane-light` | `abraqaiz-dies` | `abraqaizdies` |

Classification: confirmed input-domain discrepancy, **no affected bundled spell identified**. Whether designer-authored names should retain capitalization/punctuation in incantations is unresolved. This is not presented as an active gameplay defect.

### Context retargeting leaves old convenience aliases

[SpellContext.set_target](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/skill/SpellContext.py:85) updates `target` and the applicable `victim` or `obj` alias, but does not remove the previous opposite alias. Thus mixed character/object retargeting can leave `resolve("victim")` or `resolve("obj")` referring to an earlier target while the corresponding property reflects the current target. Static contract risk only: no bundled spell causing harmful mixed-kind reuse was established. This is not counted as a demonstrated ROM parity defect.

## Complete package coverage

| File(s) | Responsibility and conclusion within reviewed scope |
| --- | --- |
| `__init__.py` | Lazy exports for Ability/Skill/Spell; no eager world construction required. Imports exercised by probes and suites. |
| `Ability.py` | Shared JSON normalization, class requirement/rating helpers, compatibility learning facades. All 135 bundled ability records parsed. Explicit learning binding and runtime reset covered by tests. Fallback class behavior was inspected, not exhaustively tested for arbitrary new classes. |
| `AbilityResolver.py` | Name/ID lookup prefers skills; effect-owner lookup prefers spells. Existing tests cover namespace precedence, prefixed effect aliases, and registry changes without stale caching. Exact ability lookup is distinct from the command layer's prefix lookup. |
| `GroupType.py`, `GroupRegistry.py` | Data conversion and name lookup. All 27 groups loaded; regenerated runtime IDs do not define player ownership. No service response integration test was run. |
| `GroupOwnership.py` | Ownership is explicit, case-insensitive membership in the player's group names, independent of member proficiency. Traced the consumer in Movement rather than inferring ownership from learned abilities. |
| `LearningMessages.py` | Character-local queue, ordered join, clear on take. Learning tests verify improvement notices; the whole persistence pipeline was not audited here. |
| `LearningService.py` | Reviewed practice requirements, ratings, class adept cap, gain, improvement eligibility, two-stage probability, success/failure increments, 100% cap, messages and XP. Minimum practice gain is finding 1. |
| `Skill.py`, `SkillRegistry.py` | Activation/fight-plan and Effect normalization; name/ID registry. Parsed all 38 bundled skills. Delegated combat executors were not individually audited. |
| `SkillService.py` | Fetch/build/register, bulk group load and candidate-registry reload. Single-group load is finding 3. Reload-preservation suite passed; bulk load mutates source group dictionaries by adding names, unlike the reload's copied input, but no gameplay defect from that difference was established. |
| `Spell.py`, `SpellRegistry.py` | Lambda-list, table/rule and Effect conversion; name/ID registry. Parsed all 97 bundled spells. Return annotation checked at runtime; no demonstrated current-interpreter import failure. |
| `SpellService.py` | Fetch/build/register and shared reload primitive. Followed candidate publication in FetchAndRegisterMixin. Actual REST calls and live content-service schema compatibility were not exercised. |
| `SpellContext.py` | Cast-level override (including explicit zero), aliases, target types, lifecycle, payload queue and dynamic API delegation. Finding 2 and the conditional stale-alias risk apply. |
| `SpellSpeech.py`, `SpellSyllable.py` | Immutable syllable records, translation and utterance formatting. Table and all current names matched; synthetic naming discrepancy described above. |

## Behavioral checks that matched

- Improvement eligibility rejects NPCs, missing definitions, insufficient level, nonpositive ratings, unlearned abilities, and mastered abilities before random draws. For valid positive ROM inputs, the integer first-stage chance, inclusive first-stage acceptance, strict second-stage comparison, success +1, failure +1–3 capped at 100, and `2 * rating` XP match [check_improve](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/skills.c:908). Existing tests cover the repaired above-adept improvement behavior; invalid/corrupt input behavior was not required to reproduce C undefined behavior.
- Practice still uses the class adept value as its ceiling; the improvement ceiling is separately 100. Current-stat lookup and capped INT are covered by training/stat tests. No claim that every possible class/table configuration was tested.
- Group acquisition resolves abilities before nested groups, initializes only absent/zero proficiency, and preserves learned progress: [Movement._add_group](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Movement.py:797), compared with [group_add](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/skills.c:1010). Current group data had no cycles. The only member lacking an exact definition name, `illusion` → `invis`, resolves through the production prefix helper to `invisibility`; it is not missing content.
- Reload builds a candidate registry before publication and retains the old registry on failure. This is a Python runtime contract, not a requirement to emulate C's static-table architecture.

## Validation record

Each existing suite ran in a separate Python process to avoid cross-suite module-stub contamination:

| Suite | Passed |
| --- | ---: |
| `tests.test_learning_parity` | 4 |
| `tests.test_cast_learned_contract` | 9 |
| `tests.test_spell_object_targeting_parity` | 3 |
| `tests.test_spell_list_level_parity` | 9 |
| `tests.test_object_design_contracts` | 10 |
| `tests.test_reload_and_live_autosave.ReloadSnapshotTests` | 11 |
| `tests.test_training_stats_carry_parity` | 19 |
| `tests.test_player_handler_cast_prompt` | 3 |
| `tests.test_info_dynamic_commands` | 18 |
| `tests.test_spell_affect_payload_messages` | 132 |
| `tests.test_server_bootstrap` | 7 |
| **Existing total** | **225** |

The temporary compound probe additionally checked all record parsers, annotation evaluation, group loading and member resolution, group cycles, C syllable-table equality, every bundled spell-name translation, synthetic translation edges, the low-INT practice quotient, and PC versus controlled-Mobile summon failure payloads. It was removed after execution; the scenarios above specify the relevant inputs and assertions for permanent regressions.

Limits: no live server deployment, network client session, REST service, exhaustive stochastic simulation, or per-spell audit of every lambda/effect implementation. The summon test stubbed only missing world-target lookup; it did not establish parity of summon's other eligibility or movement branches. Some existing suites use isolated collaborators/stubs, so their pass counts should be read together with the stated source traces and targeted production-object probes. Unrelated existing reports were preserved.
