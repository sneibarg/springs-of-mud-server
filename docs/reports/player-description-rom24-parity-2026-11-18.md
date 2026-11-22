# ROM24 parity review of the description editor

Reviewed on 2026-11-18. Scope: the `description` command's display, replacement, append and last-line removal branches; text normalization; the 1024-character check; acknowledgments; and ownership while controlling an NPC. Previous sampling identified a blank-line deletion defect, now fixed, and an unresolved profile tilde policy. This review expands that coverage to the editor's complete normal-input branch structure. [Earlier profile review](archive/repository-rom24-parity-2026-11-03-aftermath-profile-review.md)

This is an investigation report. No gameplay code, collection documents or permanent tests were changed. C expectations below come from the local source; Python results come from public-interpreter probes using bundled command data, real characters/mobile bodies, Info, PlayerHandler and MessageBus with mocked connections.

## 1. The append limit is checked at a different point

**Verified parity mismatch; the intended size policy is unresolved.** ROM24 copies the existing description into its work buffer only for `+`, checks whether that existing buffer is at least 1024 characters, then adds the incoming text and a line ending. Springs constructs the complete proposed description, including the new line ending, and rejects it when its final length is at least 1024. This makes Springs' effective maximum stored length 1023 for this command. The difference is observable with ordinary short command lines. [ROM24 append and limit](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:2462) · [Springs construction and limit](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:544)

Starting from an empty description, issue `description ` followed by 200 ASCII `a` characters, then append four more 200-character lines using `description + `. Both paths produce five lines totaling 1010 characters, counting two characters per line ending. Now append 20 `b` characters:

| Implementation | Result |
| --- | --- |
| ROM24 | Existing buffer is 1010, so accepts the append and stores 1032 characters |
| Springs | Proposed result is 1032, so returns `Description too long.` and preserves the five existing lines |

The six-command sequence was executed against Springs and produced exactly that rejection. Every command in the example is below ROM24's 256-character input buffer limit, and the expected final description is below its 4608-character working buffer. The finding does not depend on oversized network input or C buffer overflow. [ROM24 buffer constants](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/merc.h:114) · [ROM24 input limit](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1129)

Additional boundary probes:

| Existing length | Input | ROM24 | Springs |
| --- | --- | --- | --- |
| 1021 | `+` | Stores 1023 | Stores 1023 |
| 1022 | `+` | Stores 1024 | Rejects; leaves 1022 |
| 1024 | `+ next` | Rejects; unchanged | Rejects; unchanged |
| 1024 | `short` | Replaces with `short` and line ending | Same |

The practical difference is how much text a player can append near the limit. Springs has a stricter final-size policy; no explicit decision establishing that policy was found. A follow-up should resolve the intended limit before changing it. ROM24's unchecked concatenation is not a safe general-purpose implementation requirement.

## 2. Tilde normalization changes both text and branch selection

**Confirmed discrepancy, retaining the earlier unresolved policy classification.** ROM24 calls `smash_tilde(argument)` before checking the first character. That helper replaces each `~` with `-`. Springs deletes tildes from the incoming argument instead. The difference therefore extends beyond punctuation to the edit operation itself. [ROM24 normalization and branch selection](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:2419) · [ROM24 replacement character](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/db.c:3116) · [Springs normalization](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:530)

| Initial description | Command argument | ROM24 result | Observed Springs result |
| --- | --- | --- | --- |
| `old` plus line ending | `a~b` | Replaces with `a-b` plus line ending | Replaces with `ab` plus line ending |
| One `old` line | `~text` | Becomes `-text`; removes the line and reports `Description cleared.` | Replaces with a `text` line |
| Stored `a~b` line | `+ next` | Preserves the existing `a~b` line and appends `next` | Rewrites the existing line to `ab`, then appends `next` |

The third case uses a seeded description, representing data received from outside this editor. C sanitizes the incoming argument only; Springs' append expression also removes tildes from the existing description. The probe confirmed this previously stored text mutation. Whether Springs intends a different profile sanitation contract remains unresolved, as in the earlier report. The character persistence serializer passes the description through directly; it does not restore the removed characters. Persistence service round trips were not executed. [Springs append normalization](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:546) · [Persistence snapshot field](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/CharacterService.py:101)

## 3. Trailing whitespace is lost before storing a line

**Verified text mismatch, with no documented intentional policy found.** ROM24's command parser discards leading separator whitespace but leaves trailing argument spaces. Its description handler concatenates the remaining argument unchanged after tilde substitution. Springs receives the remainder through the interpreter but calls `.strip()` on it in the description handler. [ROM24 argument remainder](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:714) · [ROM24 text append](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:2477) · [Springs parameter extraction](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/util/InterpUtil.py:114) · [Springs stripping](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:526)

With two spaces after `text` in `description text  `, ROM24 stores those two spaces before the line ending. The public Springs probe stored `text\r\n`. This affects deliberately padded profile lines. Interior spacing is preserved: the existing regression and the new probe both retain three spaces in `Two   spaces.`. The append branch's additional leading whitespace after `+` is intentionally removed in both implementations.

## 4. Displaying an allocated empty description adds a placeholder

**Minor confirmed presentation discrepancy.** C chooses `(None).` only when the description pointer is null. A non-null empty string receives the heading followed by no description text. Springs uses truthiness and displays `(None).` for both `None` and `""`. [ROM24 display](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:2483) · [Springs display](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:555)

This state is reachable without unusual data: removing the only line stores an empty string. Issuing `description` afterward therefore prints a placeholder in Springs where C prints only `Your description is:` and its line ending. The probe separately exercised `None` and empty-string display and observed the same Springs placeholder for each. No assumption that Python must preserve C pointer identity is needed; the difference is limited to visible output after clearing.

## Matching branches and ownership

| Branch | Observed Springs result | ROM24 comparison |
| --- | --- | --- |
| Display nonempty description | Heading followed by unchanged stored text | Matches apart from the repository's line-ending convention |
| Replace with ordinary text | Discards old text, stores one line, displays it | Matches |
| Append ordinary text | Retains previous lines, strips whitespace immediately after `+`, adds one line | Matches below the differing limit |
| Bare `+` | Appends an empty line | Matches |
| Remove last line from `first`, blank, `last` | Retains `first` and the intervening blank line | Matches; earlier defect remains fixed |
| Remove using `-ignored` | Selects removal by first character | Matches |
| Remove the only line | Empty string; `Description cleared.` | Matches |
| Remove from empty description | No mutation; `No lines left to remove.` | Matches |
| Replace after an oversized stored description | New short description succeeds | Matches |
| Controlled NPC | Edits body description; original player's description unchanged | Matches C's current-character mutation |
| Bundled `desc`, `descrip`, `descript` shortcuts | Reach editor and store the requested text | Verified for these explicit shortcuts |
| Recipients | Caller only; no Bob/room messages in branch probes | Matches |

The local C command and bundled command are enabled at level zero and `POS_DEAD`; C has no NPC early return in this handler. The bundled lambda delegates to `PlayerHandler.do_description`, which delivers the returned acknowledgment to the current character. There are no command-specific guards or payload rewrites hiding an alternative implementation. [ROM24 registration](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:160) · [Bundled definition](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:3572) · [Delivery handler](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:272)

## Validation and lint triage

- Queried the full `description` document through `python -m src.devtools` before inspecting collection source locations.
- Ran Ruff 0.17.5 with `--no-fix --no-fix-only --no-cache --output-format concise` against only `Info.py` and `PlayerHandler.py`. Seven diagnostics concerned module naming, import order, parentheses and exception handling outside the editor. None explained these behaviors, so subsequent reads followed only description dispatch, normalization, persistence snapshotting and the local C helpers. No incidental lint changes were made.
- `python -m unittest tests.test_info_dynamic_commands`: **18 passed**.
- Existing public-input regressions `test_stored_description_keeps_spacing` and `test_description_removes_only_the_last_line`: **2 passed**.
- A temporary asynchronous unittest exercised 12 table-driven text/display/removal scenarios, the short-input append sequence, boundary states, replacement after rejection, explicit shortcuts and a controlled NPC. Assertions covered stored text and exact delivered replies in the table-driven cases, and confirmed no messages to Bob. It passed. These assertions characterize the observed Python behavior; the discrepancies above are derived by comparing it with the C source.
- Ruff was installed into a temporary workspace directory because it was absent from the project environment. Removed that installation and the temporary probe afterward. Source links and `git diff --check` were verified.

The ROM24 executable, live sockets, service persistence, arbitrary imported line-ending formats, Unicode byte-length semantics and the general command-prefix policy were not tested. C byte counts and Python character counts agree for the ASCII examples used here. No C buffer overflow or undefined behavior is proposed as a parity target.
