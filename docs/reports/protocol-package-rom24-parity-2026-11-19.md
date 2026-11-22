# Protocol package ROM24 parity review

Date: 2026-11-19. Reviewed `src/server/protocol`: **5 files, 210 lines**, including all methods and exports. Applied `rom24-parity` and `python-lint-triage`. Compared with the local ROM24 C checkout, tracing Python connection, authentication, message delivery and interpreter consumers as needed.

Review only: no runtime, test, dependency or collection changes. Temporary lint tooling and probes were removed. Other reports were preserved.

## Results

Three demonstrated input-parity gaps affect ordinary player commands:

- **P2:** CR-only lines wait for LF; embedded CR separators combine commands into one message.
- **P2:** Backspace bytes reach command lookup unchanged instead of editing the input line.
- **P2:** `!` command recall is missing from the connected-input path.

Two additional Python protocol defects were reproduced separately from C parity: successful authentication text is dropped by the text encoder, and Telnet subnegotiation containing LF leaks its remaining payload into a later game command. Raw input limits and invalid-byte handling also differ from ROM; their intended policy is unresolved.

Validation: **52 focused current tests passed**, and **5 temporary probes passed**. The archived protocol suite ran 25 tests: **13 passed, 11 errored, 1 failed**, because it expects obsolete message types. These failures are not concealed by the passing current-suite count.

No explicit guidance making CR-only incompatibility, missing editing, or missing recall intentional was found in the reviewed material. Findings identify observed discrepancies; they do not authorize implementation changes or require replacing the structured transport with C's architecture.

## Scope and lint triage

Read the repository guidelines and architecture, shared-skills and testing references. Core Python files:

| File | Lines | Coverage |
| --- | ---: | --- |
| `__init__.py` | 5 | Public exports; imports exercised by probes. |
| `Message.py` | 46 | Dataclass defaults, timestamps, dictionaries, type lookup and convenience accessors. |
| `MessageCodec.py` | 75 | JSON and text encoding/decoding, blank input, authentication prefix, JSON detection and error paths. |
| `MessageTypes.py` | 8 | All four current enum members: SYSTEM, ERROR, AUTH, GAME. |
| `TelnetProtocol.py` | 76 | Option stripping, subnegotiation scanning, codec delegation, ANSI formatting. |
| **Total** | **210** | **All 5 package files** |

Boundary traces included `TelnetConnection`, `ConnectionHandler._game_loop`, `AuthenticationService.authenticate_with_payload`, interpreter dispatch and alias substitution. Their whole packages were not reviewed. ROM comparisons use `comm.c` descriptor read/canonicalization/output and the descriptor/input declarations in `merc.h`.

Ruff was absent from the project environment and PATH. Installed **Ruff 0.17.5** into a temporary workspace directory, then removed it. Commands:

```text
python -m ruff check --no-fix --no-fix-only --no-cache --statistics -- src/server/protocol
python -m ruff check --no-fix --no-fix-only --no-cache --output-format concise --select F,E9,B -- src/server/protocol
```

| Rule | Count | Treatment |
| --- | ---: | --- |
| N999 | 4 | Existing module naming. |
| UP006 | 4 | Annotation modernization. |
| UP045 | 3 | Optional annotation modernization. |
| I001 | 3 | Import ordering. |
| UP035 | 2 | Typing-import modernization. |
| F401 | 2 | Unused imports in TelnetProtocol. |
| BLE001 | 1 | JSON-decoding catch; inspected resulting ERROR path. |
| UP018 | 1 | Empty-string construction. |
| RUF022 | 1 | Export ordering. |
| **Total** | **21** | Ruff exit 1 for diagnostics. |

The selected correctness-oriented pass emitted only unused `Callable` and `MessageType` imports in [TelnetProtocol](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/TelnetProtocol.py:1). No syntax, undefined-name or duplicate-definition diagnostic was emitted by that pass. No fixes were applied. Counts and selected locations reduced repetitive diagnostic context; behavioral symbol tracing found the actual issues. Token savings were not measured.

## Demonstrated ROM input-parity gaps

### 1. P2: Carriage return is not a command boundary

Python: [TelnetConnection.receive_message](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/connection/TelnetConnection.py:41) awaits `StreamReader.readline()`. [MessageCodec.decode_text](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/MessageCodec.py:45) removes trailing CR/LF but does not split embedded CR characters. [TelnetProtocol.decode_input](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/TelnetProtocol.py:60) delegates to that codec.

ROM: [read_from_buffer](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1105) recognizes either CR or LF as the end of a command and consumes consecutive terminators before retaining subsequent input.

| Input bytes | Python observation | ROM expectation |
| --- | --- | --- |
| `look\r` with stream still open | No message until LF arrives. | A complete `look` command. |
| `north\rsouth\n` | One GAME payload containing `north\rsouth`. | Two commands, `north` then `south`. |

The probe fed real in-memory StreamReaders through production TelnetConnection. A bounded wait on bare CR timed out without closing the connection; adding LF released `look`. The mixed-separator example produced one payload. This is framing behavior, not a claim about TCP packet boundaries.

Consequence: clients or macros submitting CR without LF cannot issue commands normally, and mixed separators can alter command interpretation. A fix belongs at the stream-framing boundary, preserving queued command order and incomplete data. Regressions should cover CR, LF, CRLF, LFCR, multiple commands and split terminator pairs. Structured authentication payloads and Telnet subnegotiation require consideration before choosing where to frame.

### 2. P2: Backspace editing is missing before lookup

Python: [TelnetProtocol.strip_telnet_commands](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/TelnetProtocol.py:28) removes IAC commands but passes ordinary control bytes through; [text decoding](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/MessageCodec.py:67) preserves them. The resulting text reaches [InterpHandler.handle_command](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/InterpHandler.py:73) unchanged.

ROM: [canonical input processing](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1127) removes the previous buffered character on ASCII backspace when one exists; other nonprintable bytes are ignored. This checkout does not treat DEL as backspace, so a fix should not assume that extra behavior is required for parity.

Trigger: send `sayx\b hello\r\n`. ROM canonicalizes this to `say hello`. Python delivers the backspace inside the command name and replies **`Huh?`**. The probe traversed actual receive/decode and the bundled-command interpreter with real player fixtures. No visual terminal behavior was assumed; command lookup itself failed.

Consequence: correcting a command with an emitted backspace can turn a valid command into an unknown one. Canonicalization should happen once before history/alias/command processing, with explicit handling for Unicode rather than wholesale replacement by C's ASCII filter. Add leading/repeated backspaces, edits in arguments, and mixed valid text/control-byte cases.

### 3. P2: `!` does not recall the previous command

ROM: [read_from_buffer history substitution](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:1196) replaces an input line beginning with `!` with the descriptor's previous canonical command before interpreter dispatch. Ordinary input updates that descriptor history.

Python: the codec emits GAME text `!`; [ConnectionHandler](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/handlers/ConnectionHandler.py:390) passes it to the interpreter, and [alias substitution](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/api/AliasApi.py:140) has no previous-input substitution. No corresponding history state was found in the reviewed connected-input path.

Evidence: fed `say hello\r\n`, then `!\r\n`, through production receive and interpreter handling. The player received:

```text
You say 'hello'
Huh?
```

ROM would execute `say hello` twice. This is not an argument that history belongs in MessageCodec; C's descriptor responsibility can map naturally to a Python connection/session collaborator. Tests should establish the initial empty-history case, blank lines, leading `!` with suffix text, aliases/prefixes, switched control and session replacement. Those extended combinations were not reproduced in this review. ROM's repeat/spam logging threshold was read but not independently audited against Python's command auditing.

## Additional Python protocol defects

### 4. P3: Authentication success messages encode as a blank line

[MessageCodec.encode_text](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/MessageCodec.py:24) copies `data.text` only for GAME and ERROR. AUTH and SYSTEM messages retain the initial empty string, which becomes `b'\r\n'`.

This affects a real caller: [AuthenticationService](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/session/AuthenticationService.py:54) sends an AUTH message with `Authentication successful. Logging in as ...`. The probe ran that service with an authorized account/character, a real TelnetConnection and a recording writer. Authentication returned success, but the writer received **only `b'\r\n'`**. A separate SYSTEM encoding assertion reproduced the same omission; no current production SYSTEM text caller was established.

Consequence: the successful-login confirmation is silently lost. This is an internal Python message-contract mismatch, not a requirement to reproduce ROM's different login flow. Define the intended textual representation or explicitly use a displayable message type at the caller. It does not establish failed authentication or lost world-entry output.

### 5. P3: Subnegotiation spanning LF leaks payload into a command

[strip_telnet_commands](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/protocol/TelnetProtocol.py:28) scans only its current byte buffer and keeps no parser state. The connection divides input on LF before calling it.

Probe bytes, with IAC/SB/SE shown symbolically:

```text
IAC SB 0x18 alpha LF beta IAC SE look LF
```

The first receive returned empty text; the second returned **`betalook`**. The remaining subnegotiation payload `beta` was treated as player input because the second decode had lost the earlier SB state. The expected behavior of this Python stripping abstraction is to suppress the whole subnegotiation, leaving `look` as the game text. This is a parser-contract finding; ROM's simpler ASCII canonicalizer is not used as proof that it implements the same negotiation parser.

Ordinary TCP fragmentation alone does **not** reproduce this: feeding a DO sequence in two chunks before the terminating LF worked because readline combined the chunks. The probe also verified **1,024** complete option cases (DO/DONT/WILL/WONT × all 256 option bytes) directly against the stripping helper. Those helper checks do not prove complete stream behavior for option bytes containing line separators.

No bundled client was shown to emit multiline subnegotiation; the defect is conditional on such input. Retain parser state across reads and frame commands from application data after negotiation processing if this input must be supported. Preserve existing complete-sequence handling when adding regression coverage.

## Policy and robustness discrepancies

These are not automatically classified as runtime bugs or requests to restore C's limits:

- **Input length:** [ROM's MAX_INPUT_LENGTH](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/merc.h:115) is 256; canonicalization keeps at most 254 characters and emits `Line too long.`. Python accepted a 300-byte `say` line without a transport warning and executed all 296 body characters. The normal listener supplies no explicit stream limit at [server creation](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/MudServer.py:32); the probe's default reader accepted that input and closed on a line above 65,536 bytes. Raw input limits and alias/prefix expansion limits are separate: the latter do not truncate ordinary unexpanded input. Whether larger commands are intentional was not established. Do not blindly apply a C text-command cap to structured authentication envelopes.
- **Text encoding:** valid UTF-8, including `café`, round-trips successfully. ROM filters non-ASCII bytes. For invalid UTF-8 `lo\x80ok\n`, Python logs a receive failure and marks the connection closed; ROM's canonicalizer would filter that byte and produce `look`. Unicode support is an accepted transport extension here; invalid-byte recovery policy remains unspecified.
- **Malformed envelopes:** `{"type":"GAME","data":null}` decodes into a Message, but `get('text')` raises AttributeError. The gameplay consumer would encounter that error before command dispatch and its error branch exits the loop. The probe established decoding/accessor behavior; it did not run a full login/disconnect for that input. Validate shape at the external-message boundary if malformed messages should receive a recoverable error. No privilege escalation or cross-session effect was established; receive assigns the actual connection's session ID.
- **JSON routing:** brace-delimited invalid JSON becomes an ERROR message; the normal game loop processes GAME messages and does not itself display that decode error. A literal brace-delimited text input can therefore be consumed as an envelope attempt. Authentication and structured GAME messages are deliberate capabilities absent from ROM; their dispatch policy needs its own contract rather than C imitation.
- **Output layout:** text encoding always appends CRLF unless already present, including after prompt-like text. ROM can write prompts without trailing line breaks. The existing [compact-prompt report](C:/Users/scott/PycharmProjects/springs-of-mud-server/docs/reports/compact-prompt-spacing-rom24-parity-2026-11-18.md) already records this codec behavior as presentation context. This review does not reopen it as a new confirmed defect or change prompt policy.

## Checks that matched their current contracts

- All four MessageType values round-tripped through JSON with nested data, metadata, session ID, Unicode and a timestamp of **0**, which remained 0. Missing timestamps are generated; default message dictionaries are separate instances. Full schema validation is absent as described above.
- GAME text and ERROR text encoded to UTF-8 with the current CRLF convention; ERROR retained its prefix. Bytes supplied as valid text were decoded before re-encoding. Internal and leading/trailing spaces in nonblank plain input were preserved, apart from line terminators; blank input became empty GAME text.
- Both a complete JSON AUTH envelope mechanism and `logon {...}` parsing are present. The temporary probe checked the logon prefix and JSON round-trip, not the security of the entire authentication system.
- Complete option triples and a complete SB/SE sequence were removed; a two-chunk ordinary DO negotiation worked through the connection. Malformed/escaped/nested negotiation behavior is not certified by those cases.
- ANSI formatting returns input unchanged when disabled or without a color; enabled formatting adds the requested escape prefix and reset. This helper does not prove terminal capability negotiation or automatic color application on all output.
- Existing focused tests verified command wait ordering, hide-breaking boundaries, message delivery, reconnect authorization, connection cleanup and preservation of raw command spacing. These are consumer checks, not direct exhaustive tests of the protocol parser.

## Validation and limitations

Environment: project `.venv`, **Python 3.14.0**. Current selections ran in separate processes to avoid fixture module-stub interference:

| Current suite/class | Passed |
| --- | ---: |
| `tests.test_input_wait_and_persistence` | 11 |
| `tests.test_connection_reconnect` | 16 |
| `tests.test_message_bus` | 3 |
| `tests.test_repository_parity_remediation.PublicInputTests` | 17 |
| `tests.test_input_and_flee_parity.InputHideParityTests` | 5 |
| **Total** | **52** |

Also ran `python -m unittest discover -s tests/old-tests -p test_protocol.py`: **25 run, 13 pass, 11 errors, 1 failure**. The errors reference removed enum names such as COMMAND, INPUT, AUTH_SUCCESS, PROMPT and ROOM_DESCRIPTION; the failure expects AUTH_REQUEST to exist. The current enum has four members. No production regression was inferred solely from these outdated assertions, and the archived tests were not rewritten.

Five temporary async probes covered CR framing, backspace/recall through bundled-command dispatch, long/invalid input, 1,024 option combinations and fragmented negotiation, all message types/codec basics, ANSI formatting, malformed envelope access and successful authentication output. They used real StreamReaders, production protocol/connection/interpreter components and a mocked recording StreamWriter, without opening a listener or contacting external services. The expected malformed-JSON diagnostic remained visible. The temporary probe was removed after execution.

C was inspected but not compiled or executed; the tiny comparison canonicalizer used by the probe followed the local C source and was not a substitute for a complete C descriptor loop. No live MUD client, real network timing, authentication backend, all-client negotiation matrix, performance/load test or whole-server test run was performed. Actual resource-exhaustion impact, all repeat/spam combinations and every malformed JSON shape remain unassessed. Report source links were checked and `git diff --check` passed.
