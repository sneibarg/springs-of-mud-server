# ROM24 parity review of compact mode and prompt spacing

Reviewed on 2026-11-18. Scope: `compact` mutation and acknowledgments, leading prompt spacing, prompt-disabled output, paging suppression and preference ownership while switched. The earlier automatic-settings review checked the compact row in `autolist`; it did not trace this toggle through prompt delivery. Earlier prompt reviews covered room visibility and exit rendering. Structured prompt fields and the repository's established prompt presentation are retained as design constraints. [Automatic-settings review](player-automatic-settings-rom24-parity-2026-11-17.md) · [Earlier prompt review](archive/repository-rom24-parity-2026-10-30-effects-prompt-review.md)

Investigation only: no runtime, collection or permanent test changes were made. The findings below compare the local C path with executed Python probes; the ROM24 executable was not run.

## 1. Delivery inserts the newline that compact mode removes

**Verified defect in the toggle's observable effect.** ROM24 selects the descriptor's original player when switched, adds a line break only when `COMM_COMPACT` is clear, and separately decides whether to print a prompt. Springs' prompt renderer correctly omits its leading line break with compact enabled. `MessageBus.send_prompt` then unconditionally replaces the beginning of the rendered text with one CRLF, erasing the effect of compact mode. [ROM24 spacing and prompt decisions](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1269) · [Springs renderer](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/PromptFormat.py:254) · [Springs delivery rewrite](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/messaging/MessageBus.py:97)

The probe used an empty structured field selection, producing `<>` as the prompt body so that only framing was under test. Prompt content is not expected to match ROM24's default format. With `COMM_PROMPT` enabled:

| Compact | Raw PromptFormat text | Text passed to connection | Encoded telnet bytes |
| --- | --- | --- | --- |
| Off | `\r\n<>` | `\r\n<>` | `\r\n<>\r\n` |
| On | `<>` | `\r\n<>` | `\r\n<>\r\n` |

Both encoded outputs are identical. The result held with no preceding message, with `output\r\n` immediately before the prompt, and with `output\r\n\r\n` before it. In the ordinary response case ending with one newline, compact mode still leaves an extra blank line before the prompt. The bus records `last_trailing_breaks` in session metadata, but no source consumer reads that field to preserve the compact preference. [Spacing bookkeeping](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/messaging/MessageBus.py:173)

The encoded-byte check used `MessageCodec.encode_text` on the delivered message. Production TelnetProtocol delegates to that same codec, and TelnetConnection writes the encoded result. Its final CRLF is an existing protocol behavior, recorded here as context rather than a separate requested change to prompt presentation. [Codec](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/MessageCodec.py:24) · [Telnet protocol encoding](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/TelnetProtocol.py:58) · [Connection write](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/connection/TelnetConnection.py:31)

ROM24's noncompact separator is independent of `COMM_PROMPT`. Springs returns before sending anything when prompts are disabled and the communication mask is nonzero. Thus its prompt-disabled path also omits the separator that ROM24 retains with compact off. This is the other side of coupling spacing to prompt emission. [ROM24 independent decisions](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1270) · [Springs early return](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/messaging/MessageBus.py:86)

## 2. An all-zero communication mask bypasses prompt suppression

**Verified boundary defect.** Springs tests `comm_raw > 0` before honoring a clear `COMM_PROMPT` bit. A zero mask therefore reaches rendering even though prompts are disabled. ROM24 checks the prompt bit directly for every mask. [ROM24 prompt bit check](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1274) · [Springs mask guard](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/messaging/MessageBus.py:86)

| Communication mask | Meaning in probe | Springs send_prompt result | ROM24 prompt body |
| --- | --- | --- | --- |
| 4096 | BRIEF on; PROMPT and COMPACT off | No message | No prompt body; noncompact separator remains |
| 6144 | BRIEF and COMPACT on; PROMPT off | No message | No prompt body and no compact separator |
| 0 | All flags off | Sends `\r\n<>` | No prompt body; noncompact separator remains |

All three were executed using real StatusFlags. The fixture enums confirmed `COMM_COMPACT=2048` and `COMM_PROMPT=8192`, matching the numeric masks currently used by both Python prompt paths. The issue demonstrated here is the zero-mask condition, not a claim that a configured enum value presently differs.

The zero mask is a valid flag state; the probe seeded it directly. It did not require that a new character's default mask be zero. This is an edge case distinct from the normal compact-enabled case in finding 1.

## 3. Switched prompt eligibility follows body preferences after they diverge

**Verified parity mismatch.** ROM24's output loop takes COMPACT and PROMPT from `d->original` when present, while rendering the current body's prompt. Springs' bus reads `character.status_flags.comm` from the body passed to `send_prompt`. Its renderer also uses the body's mask for compact spacing. [ROM24 original selection](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1269) · [Springs body mask](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/messaging/MessageBus.py:86) · [Springs renderer mask](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/PromptFormat.py:256)

Springs' production `WizHandler.switch_character` copies the original's communication mask, prompt format and carriage-return preference onto the target. This initially conceals the distinction. A subsequent public `prompt` command toggles only the body's bit, leaving the original unchanged. The probe executed that production switch operation and then dispatched `prompt` through the interpreter:

| Original PROMPT | Body PROMPT after toggle | ROM24 prompt eligibility | Springs observed eligibility |
| --- | --- | --- | --- |
| On | Off | Render current body's prompt | Suppressed |
| Off | On | Suppressed | Rendered |

In both cases the original's mask was asserted unchanged. The original also had compact enabled, keeping both body masks nonzero and separating this finding from the zero-mask defect. Connections and session bindings were mocked, while the preference-copy operation, toggle and send_prompt logic were production code. [Switch copying](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/game/WizHandler.py:81) · [Body prompt toggle](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:1023)

The same ownership issue applies to the compact preference by source inspection. Its visible spacing is additionally masked by finding 1's unconditional newline, so this report does not claim an independently observable compact-only switched spacing difference in the current pipeline.

## Toggle and matching branches

The `compact` command itself matches the local C mutation. It toggles the current character's `COMM_COMPACT` bit, has no NPC early return, and emits `Compact mode set.` or `Compact mode removed.`. The public probe toggled both directions while retaining an unrelated BRIEF bit. Springs also synchronized its character and PromptFormat carriage-return booleans with the resulting mode. Those fields are part of its structured prompt implementation, not parity defects. [ROM24 toggle](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:834) · [Springs toggle](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:795)

Both command registrations use level zero and `POS_DEAD`. The bundled lambda routes through PlayerHandler, and its authored payload supplies the matching acknowledgments. [ROM24 registration](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:159) · [Bundled command](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:3548) · [Player handler](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:376)

An active pager suppresses the ordinary prompt in both implementations. The probe set `paging_active`, called send_prompt and asserted no connection send. It did not re-audit pager continuation or dismissal, which has a separate review. Normal command processing calls send_prompt after command dispatch, so the observed bus behavior is on the command response path rather than a dormant renderer. [ROM24 pager branch](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1225) · [Springs pager gate](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/messaging/MessageBus.py:82) · [Command-loop prompt](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/handlers/ConnectionHandler.py:403)

## Validation and lint triage

- Queried the complete `compact` document through `python -m src.devtools` before inspecting collection source locations.
- Ran Ruff 0.17.5 without fixes or cache on only `Info.py`, `PromptFormat.py` and `MessageBus.py`. The 20 concise diagnostics concerned module naming, imports, annotations, parentheses, logging, exception catches and a nested condition. None identified the flag or newline defects. Subsequent reads followed only the toggle, prompt renderer, delivery gates, codec and switch preference-copy path; incidental diagnostics were left unchanged.
- `python -m unittest tests.test_info_dynamic_commands`: **18 passed**.
- `python -m unittest tests.test_message_bus`: **3 passed**.
- `python -m unittest tests.test_player_handler_cast_prompt`: **3 passed**.
- A temporary async unittest passed with assertions for both toggle directions, preservation of BRIEF, synchronized carriage-return fields, six compact/prior-output combinations, three prompt-disabled masks, pager suppression and two switched original/body preference combinations. It used a TelnetConnection-spec mocked connection, real session objects and real bundled command dispatch. MessageCodec provided the recorded wire bytes; no live client or socket write was exercised.
- Ruff was installed into a temporary workspace directory because it was absent from the project environment. The installation and temporary probe were removed afterward. Source-reference validation and `git diff --check` passed.

Existing suites passing does not establish parity for these newly probed cases. Prompt value formulas, custom prompt layout, AFK indicators, telnet GA, combat wound notices, persistence, login spacing and unsolicited-output scheduling are outside scope. A focused correction can preserve structured prompt content while separating spacing from prompt eligibility and selecting the original player's preferences where ROM24 does so.
