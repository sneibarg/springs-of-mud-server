# ROM24 parity review of the notes package

Reviewed on 2026-11-18 against the current working tree and the local ROM24 checkout. **Package: `src/notes`, all five Python files, 547 source lines.** This review covers the model, registry, service and every handler action, together with the command definitions, read-cursor methods, persistence fields and background-I/O integration needed to establish gameplay behavior.

**Result:** several ROM24 gaps remain despite the existing tests passing. The most consequential are NPC posting, missing unread-summary functionality, authored posts entering the unread queue, and a previously reported fetch-failure/catchup consistency defect. Earlier fixes for editing authority, draft attachment, explicit read selectors and clan recipients remain in place.

Review only: no runtime source, command data, dependency declarations or permanent tests were changed. Existing uncommitted reports were preserved.

## Package inventory and execution path

| File | Lines | Responsibility and review coverage |
| --- | ---: | --- |
| `__init__.py` | 0 | Empty package marker |
| `InGameNote.py` | 44 | Five board constants; dataclass defaults; camelCase input normalization; unknown-field filtering; wire serialization |
| `NoteRegistry.py` | 52 | Locked lookup/snapshots; board filtering; registration; atomic full replacement; removal and clearing |
| `NoteService.py` | 73 | Initial fetch; per-board GET; create/update/delete HTTP operations; registry publication; failure fallbacks |
| `NoteHandler.py` | 378 | Dispatch; listing; explicit and next-unread reading; removal/deletion; catchup; all draft actions; visibility; sorting; formatting and payload messages |

The five bundled board commands delegate through `PlayerHandler.do_note_command` to `NoteHandler.execute`; standard payload delivery handles the returned text and optional paging. Blocking service operations run through the ordered ContentIO worker. Draft construction and read-cursor updates happen on the calling event loop; service writes receive newly constructed notes or a detached copy for recipient removal. Registry publication is lock-protected. Bootstrapper binds the package's registry, handler and service, and the startup tests exercise an empty note collection successfully. [Handler entry](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:44) · [Player delegation](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:613) · [Background I/O](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/BackgroundIO.py:1) · [Bindings](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/Bootstrapper.py:151)

ROM24 implements the corresponding behavior in `note.c`: five board wrappers call `parse_note`; `is_note_to` controls visibility; `hide_note` adds unread exclusions; `note_remove` mutates recipients or removes the note; and the file loader/save functions provide persistence. All five Python board constants match the C values 0–4. REST-backed storage is an accepted implementation difference. [ROM24 wrappers](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:122) · [ROM24 board constants](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/merc.h:442)

## Confirmed findings

### F1 — P2: Controlled NPCs can compose and post notes

**Trigger:** control a mobile and issue `note to all`, `note subject MOBILE_POST`, then `note post`.

ROM24 returns immediately from `parse_note` for every NPC, before reading or editing any board. Python has no corresponding entry guard. Its command authority policy allows commands from a controlled body, and the handler attaches a draft and calls the note service using that body's name. [ROM24 NPC return](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:551) · [Python entry and dispatch](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:44) · [Draft posting](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:234)

**Observed:** a real Mobile with `controller_original` metadata reached `create_note` through public interpreter dispatch, and the in-memory service recorded the `MOBILE_POST` note. This did not contact a live backend. ROM24 would silently perform no operation. The discrepancy permits publication through a body excluded by the reference and applies beyond posting because the missing guard precedes all handler branches. NPC read behavior was source-traced rather than separately executed for every branch.

### F2 — P2: Authored posts enter the next-unread queue

ROM24's `hide_note` excludes the reader's own notes even when their timestamp is newer than the watermark. Those notes remain available to explicit reading and listing. Python's `_read_next_unread` checks only visibility and read state; visibility intentionally admits the sender. It therefore selects the reader's own post before a later incoming note. [ROM24 author exclusion](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:500) · [Python unread selection](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:102) · [Python sender visibility](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:276)

**Observed on all five boards:** with a fresh cursor, an Alice-authored public note at timestamp 100 followed by a Bob-authored note addressed to Alice at 200, the bare board command displayed Alice's `OWN` note. ROM24 would display Bob's `OTHER` note. The probe used sufficient staff trust for the penalty board, so this finding does not imply mortal access to that board. The consequence is that next-unread navigation makes players consume their own outgoing messages.

### F3 — P2: The unread-summary command has no implementation binding

ROM24's `do_unread` counts `hide_note`-eligible records across news, changes, notes and ideas, adds penalties only at ANGEL trust, and prints a no-unread response when appropriate. The Python `unread` command exists but has an empty lambda list, and this package supplies no equivalent aggregate operation. [ROM24 summary](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:73) · [Bundled unread command](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:4635)

**Observed:** public `unread` returned `Huh?\r\n`, the command executor's empty-script response. The missing behavior is established through both the actual command binding and execution, not inferred from a missing Python function name. Players cannot ask which boards contain new messages. A correction would need both a reusable summary capability and a command-data binding, retaining the reference's penalty authority rule.

### F4 — P2: Fetch fallback can resurrect deleted notes and advance catchup past unseen notes

**Reconfirmed previously reported runtime consistency defect.** A successful per-board fetch registers returned notes but never removes cached notes omitted by the response. A later failed fetch returns that accumulated registry as if it were a normal result. The handler receives no success/staleness indication. [Per-board fetch and fallback](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteService.py:28) · [Handler consumption](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:271) · [Earlier finding](archive/server-exception-handling-2026-11-12.md)

Two executed cases demonstrate the effects:

1. Cache note `stale`; make a successful GET return `[]`; make the next GET time out. The first call returns no notes, but the timeout fallback returns `stale`. An authoritative absence has not pruned the cache.
2. Empty the cache; make GET time out; execute `note catchup` with time fixed at 1000. The handler returns `Ok.` and records a cursor that considers an unseen note at timestamp 999 read. Existing snapshot serialization can persist that cursor.

ROM24's catchup acts on its authoritative in-process store and has no corresponding HTTP/cache distinction. The Python defect is the loss of fetch status across the service boundary, not the use of a different storage technology. A safe stale-cache display policy must be distinguished from authority to advance read state or select mutations. [Catchup](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:163) · [ROM24 catchup](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:743) · [Persisted cursor fields](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/CharacterService.py:129)

### F5 — P3: Clear imposes draft restrictions absent from ROM24

ROM24's `clear` succeeds even with no draft and discards an existing draft regardless of its board, after the current board's editing-authority check. Python calls `_matching_draft` first, rejecting both an absent draft and a draft from another board. [ROM24 clear](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:880) · [Python clear](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:221)

**Observed:** `note clear` with no draft replied `You have no note in progress.`. After `note subject KEEP`, `idea clear` replied `You aren't working on that kind of note.` and preserved the draft. ROM24 replies `Ok.` and leaves no draft in either case. This differs from `show` and `post`, where matching-board checks are appropriate and present in C. No documented deliberate change to clear semantics was found.

### F6 — P3: ROM24 note subcommand abbreviations are rejected

ROM24 applies ordered `str_prefix` checks to `read`, `list`, `remove`, `delete`, `catchup`, `subject`, `to`, `clear`, `show`, `post` and `send`. Python recognizes exact action strings. It supports prefixes for the separate `next` selector, but that does not provide action-prefix behavior. [ROM24 action parsing](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:583) · [ROM24 subject](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:849) · [Python action dispatch](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:44) · [Python tokenization](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:354)

**Observed:** `note sub replacement` returned `Read which number?` and preserved the prior subject. ROM24 recognizes `sub` as `subject` and replaces it. This is parsing inside the note command, separate from the repository's general command-name shortcut policy. Intent for this subcommand restriction is unrecorded; ordered resolution is relevant if restored because some short prefixes are ambiguous.

## Additional confirmed discrepancies with unresolved policy or presentation intent

| Area | Local ROM24 behavior | Current Python behavior and evidence |
| --- | --- | --- |
| Empty recipients on imported notes | Visible only to sender unless another recipient rule matches | Empty recipient set is public. Existing posting rejects empty recipients, but imported/service records can reach `_can_read`. Recipient-matrix probe confirms it. The bundled notes snapshot is empty, so production exposure was not established. |
| Extra recipient syntax | Exact recipient words including `all`, `immortal`, clan and reader name | Also accepts comma/semicolon separators and `imm`/`immortals`. Preserve as extensions unless policy says otherwise. |
| Unread markers in list output | `[numberN]` for a visible unread note, a space otherwise | `_format_note_list` prints no unread indicator and has no reader parameter. The five-board probe confirmed its absence. Whether to restore the indicator is an unresolved UI choice. |
| Empty `to` / `subject` values | Clears the chosen field and acknowledges; required fields are checked at posting | Rejects empty values and preserves the prior field. The empty-subject probe confirmed `KEEP` remained. |
| Appended text bound | Rejects when existing text length plus incoming text is at least 4096; adds line ending afterward | Uses joined lines without the stored final line ending and rejects only when its calculated size is greater than 4096. Twenty 200-character lines plus 56 characters were accepted by Python at the C rejection boundary. All individual commands fit the C input limit. |
| Tildes and trailing whitespace | `parse_note` rewrites argument tildes to hyphens; preserves trailing argument spaces | Handler preserves tildes and strips trailing whitespace. `note subject a~b` retained the tilde in the probe. REST storage removes the historical tilde-delimited-file necessity; the intended sanitation policy remains unverified. |
| List arguments | `list` ignores its remainder | `list N` limits output to the last N visible notes and rejects nonnumeric remainders. This added behavior is source-confirmed; not removed as part of review. |
| Formatting and acknowledgments | Reference header order, original line endings, some silent successful branches | Python adds labeled Date/Subject fields and acknowledgments in several branches. These are presentation choices, not additional execution defects. |

[ROM24 visibility](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:343) · [Python visibility](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:276) · [ROM24 list marker](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:655) · [Python list formatter](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:325) · [Python field edits](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:185) · [ROM24 append limit](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:785) · [Python append limit](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:201) · [ROM24 sanitation](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:581)

## Matching behavior, prior fixes and established extensions

| Area | Result of this review |
| --- | --- |
| Board routing | Five command bindings and enum values map to the appropriate boards. Penalty remains an L7/immortal command; the other board commands use their authored lower entry requirements. |
| News/changes editing | News requires MAX_LEVEL−7 and changes MAX_LEVEL−1. Existing tests cover all editing actions below the boundary and posting at it; new public probes verified subject edits immediately below and at 53/59. Reading/catchup remain before this restriction. |
| Draft creation | `to`, `subject`, `+` and `-` attach missing drafts. Cross-board editing protection remains in place. Earlier missing-attachment defect is resolved. |
| Read selectors | Empty/next/prefix-next, explicit index and `all` are implemented. `all` reads the first visible note, matching this checkout's early return. Earlier missing-selector defect is resolved. |
| Clan addressing | Exact clan name works; a prefix does not. Current guild membership helper includes independent clans. Earlier missing-clan visibility defect is resolved. |
| Numbering | Python's one-based visible numbering is established by tests and the earlier report. This review does not prescribe C's zero-based numbering. |
| Equal timestamps | Per-ID boundary tracking intentionally lets timestamp peers be read independently, including after save/load and late arrival. Five existing cursor tests passed. This extends C's timestamp-only cursor and is retained. |
| Explicit reads | Visible sender-owned notes remain readable. C's authored-note exclusion belongs to next-unread selection, not all visibility. |
| Removal | Author or last individual recipient can delete the whole note; another recipient is removed from the recipient list; `all`/clan tokens can remain. Existing tests cover these paths and a failed recipient update preserving the live record. |
| Administrative deletion | Requires MAX_LEVEL−1, and selection still comes from notes visible to the caller. Existing 55/59 boundary tests pass. |
| Failed posting | Service failure returns a failure acknowledgment and retains the draft for retry. The public probe confirmed the entire draft stayed unchanged. |
| Service write publication | Create/update publish returned records only after HTTP success. Delete unregisters only after HTTP success. Mocked timeout tests preserved the registry, and success probes verified create/update/delete publication. |
| Startup and replacement | Missing/duplicate IDs fail full replacement before publication. Invalid startup data raises rather than replacing good data. Atomic-preservation probes passed. |
| I/O ownership | Service calls yield off the event loop; cursor updates happen after the awaited fetch. The slow-fetch regression passed. Detached objects are supplied for writes that would otherwise mutate existing recipient data. |

[Earlier note fixes](archive/repository-rom24-parity-2026-10-30-notes-review.md) · [Handler restrictions](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:64) · [Removal](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:133) · [Detached draft post](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteHandler.py:234) · [Read cursor](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/Character.py:159) · [Registry replacement](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteRegistry.py:36)

## Service, model and retention boundaries

`InGameNote.from_json` normalizes camelCase keys, filters unknown fields and defaults `valid`; `to_json` emits the REST fields and integer board/timestamp values. A probe verified `toList` and `dateStamp` normalization and ignored an extra field. This is not full schema validation: remote IDs, type/timestamp values and field shapes remain service-contract assumptions. Normal fetched records use the service's `id`; the empty bundled notes snapshot provides no current persisted-document sample.

NoteRegistry returns a copied membership list under a lock, not deep copies of note objects. The reviewed handler does not mutate those returned objects for recipient updates; it constructs a detached update. Full replacement validates IDs and swaps the dictionary atomically. Per-board service refresh is a merge, which causes F4's stale-cache behavior. Startup full refresh is a replacement and does not have that particular omission problem. [Model](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/InGameNote.py:26) · [Registry snapshots](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteRegistry.py:26) · [Service startup load](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/notes/NoteService.py:20)

ROM24 discards notes older than 14 days and ideas older than 28 days while loading; penalties/news/changes have no age cutoff. This package loads all records provided by the service and contains no equivalent retention filter. **Retention parity is unresolved at the service boundary:** the backend may enforce retention, and no live backend was inspected. The review does not infer an absent end-to-end policy from the Python package alone. [ROM24 retention](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:200) · [ROM24 expiration test](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/note.c:261)

## Lint triage and verification

Ruff 0.17.5 ran early over exactly `src/notes` with `--no-fix --no-fix-only --no-cache --output-format concise`. It reported **16 diagnostics**: N999=4, I001=3, UP035=1, UP045=1, UP006=2, BLE001=4 and SIM103=1. These concern module naming, import order, annotations, broad catches and a simplification suggestion. The broad catches focused the service-failure reads; the visibility suggestion directed inspection of `_can_read`. No incidental lint fixes were made, and lint did not establish the gameplay findings.

All source in the five package files was read, with symbol-scoped reads into the relevant callers/helpers and the complete corresponding note.c behavior. Collection-query inspected the five board bindings, `unread`, payloads, and the notes collection summary; the summary contained zero bundled notes. Existing reports were used to distinguish prior fixes and known unresolved issues from new findings.

| Existing verification command | Result |
| --- | ---: |
| `python -m unittest tests.test_note_commands` | 15 passed |
| `python -m unittest tests.test_fresh_review_fixes.NoteCursorTests` | 5 passed |
| `python -m unittest tests.test_review_application_fixes.NoteCursorAndRoomTests` | 3 passed |
| `python -m unittest tests.test_input_wait_and_persistence.TestPersistenceBoundary.test_slow_note_fetch_yields_before_domain_read_state_changes` | 1 passed |
| `python -m unittest tests.test_server_bootstrap` | 7 passed |
| **Total existing tests** | **31 passed** |

Four temporary probe methods also passed:

1. Public command matrix across all five boards, own-note unread selection, missing aggregate command, clear/subject/abbreviation behavior, reachable append boundary, failed-post draft preservation and controlled-NPC posting.
2. Actual NoteService with mocked GET responses/timeouts: stale cache after an empty authoritative response and cursor advancement after failed catchup.
3. Real model/registry and mocked service writes: normalization, duplicate/missing-ID atomicity, failed startup preservation, failure non-publication and successful CRUD publication.
4. Real visibility helpers: sender/name/all/clan/immortal rules and extensions, plus public board-edit authority boundaries and tilde preservation.

Initial probe setup errors were corrected before the final successful run: penalty access needed staff authority, and the recipient-only fixture needed an initialized context. Characterization assertions intentionally confirm the current Python behavior, including discrepancies; their passing is not a parity certification. The temporary Ruff installation and probe were removed afterward. No project dependency was added. Source-reference validation and `git diff --check` passed.

## Follow-up priorities and limits

Address the NPC boundary and authoritative-fetch/catchup semantics first. Restore sender exclusion for next-unread navigation and bind an aggregate `unread` operation. Clear semantics and note subcommand parsing can then receive focused C-derived regressions. Resolve presentation, recipient extensions, sanitation, size limits and retention policy explicitly before changing them. Ordinary note content, board messages and command bindings should remain designer-editable; reusable visibility, summary and consistency behavior belongs in the runtime.

This was a package-wide source review with focused execution, not exhaustive state-space testing. No compiled C run, live socket session, real content-service transaction, concurrent reload stress test, server-side retention audit or arbitrary malformed-service-data campaign was performed. Mocked write failures verify local state preservation; they do not establish remote non-commit after an ambiguous timeout or retry idempotency. Standard newline representation, REST storage and the established cursor/numbering extensions are not presented as defects.
