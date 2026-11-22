# ROM24 parity review of the time command

This review covers the player-facing `time` command, including hour conversion, ordinal suffixes, weekday and month indexing, timestamp output, access, recipients, and state mutation. Earlier reviews addressed boot-calendar initialization and weather updates. This review holds calendar state fixed and compares the command's rendering. It does not reopen world-clock cadence or weather transitions. [Earlier boot-calendar review](archive/repository-rom24-parity-2026-11-03-aftermath-profile-review.md) · [Earlier update review](archive/update-c-rom24-parity-2026-10-24.md)

## Result

No gameplay mismatch was found in the reviewed calendar display. All 14,280 valid combinations of hour 0–23, internal day 0–34, and month 0–16 matched the first line derived from the local ROM24 source. The test reference used names extracted from the C arrays and a direct transcription of the C branch rules. It did not execute a C server or compiled C formatter. The remaining timestamp differences are documented below.

## Calendar branches

ROM24 and Springs add one to the zero-based internal day before formatting. They use the displayed day modulo seven to select the weekday. Thus the first day is the Day of the Bull, and the seventh day is the Day of the Moon. Both use the month index directly, with all 17 names matching between the implementations. [ROM24 tables and day conversion](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1669) · [Springs tables](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:36)

| Input state | Expected and observed calendar output |
| --- | --- |
| Hour 0 | 12 o'clock am |
| Hour 12 | 12 o'clock pm |
| Hour 23 | 11 o'clock pm |
| Internal days 0, 1, 2 | 1st, 2nd, 3rd |
| Internal days 10, 11, 12 | 11th, 12th, 13th |
| Internal days 20, 21, 22 | 21st, 22nd, 23rd |
| Internal days 30, 31, 32 | 31st, 32nd, 33rd |
| Internal day 34 | 35th |

Both implementations special-case displayed days five through nineteen as `th`, then inspect the final decimal digit. They display no year in the calendar line. The hour's am/pm branch uses the original 24-hour value, while the printed hour uses modulo twelve with zero replaced by twelve. [ROM24 formatter](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1683) · [Springs formatter](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:366)

## Dispatch, output and state

Both command records require level zero and permit execution from `POS_DEAD`. They ignore trailing arguments. Eight boundary cases were also exercised through the bundled command lambda, production interpreter, and real message bus with test connections. Each produced one Springs message to the caller and no message to either bystander. A separate dead-position dispatch succeeded. Springs returns its full response to the player handler, whereas C sends the calendar and timestamp sections separately. Both produce direct output without opting into the pager. [ROM24 command entry](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:136) · [Bundled command](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:3084) · [Springs delivery](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:247)

The exhaustive probe checked that rendering leaves hour, day, month, and year untouched. Springs also finishes its command context. When the clock dependency has no time record, it reports “Time is unavailable.” The C implementation reads a global time struct and has no corresponding absent-record branch. Invalid hour, day, or month values are outside the valid-state comparison. [Springs absent-clock branch](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:366)

## Timestamp differences

ROM24 captures its boot timestamp near process entry before loading the world. Springs captures it when the singleton information-command object is constructed. A slow startup can therefore produce different meanings for the reported startup instant. The probe fixed the display-time clock and confirmed that the boot string remains separate and unchanged. It did not measure a real startup delay. [ROM24 boot capture](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:365) · [Springs boot capture](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:95)

C formats wall time with `ctime`, which includes a trailing newline. Its surrounding format inserts another line break after the boot timestamp and places the system-time period after the newline returned by `ctime`. Python's `datetime.ctime()` omits that newline, producing compact timestamp lines with the period on the system-time line. C reads the loop's `current_time`; Python reads the local wall clock at command execution. These are verified presentation and sampling differences. No documented intent was found requiring identical timestamp spacing. [ROM24 timestamp output](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:1706) · [ROM24 loop time sampling](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/comm.c:642) · [Springs timestamp output](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:390)

## Validation

Ruff ran read-only on the information-command and weather files. Its nine diagnostics concerned naming, imports, conversions, and other command branches. Symbol searches then confined reads to the formatter, clock state, command route, and boot timestamps. The exhaustive probe froze Python's display-time clock and read C tables directly. All 44 existing focused tests passed across information commands, weather updates, and authorization. Live sockets, timezone configuration differences, and process-start timing were outside the probes.
