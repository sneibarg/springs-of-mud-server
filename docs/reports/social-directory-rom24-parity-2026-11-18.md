# ROM24 parity review of the socials directory

Reviewed on 2026-11-18. Scope: the `socials` directory command, its relationship to the live social registry, help dependencies, arguments, position/communication restrictions, recipients and paging. Prior social reviews cover execution, recipient rendering and NPC reactions; this review addresses discovery of available socials. [Earlier execution review](archive/repository-rom24-parity-2026-10-30.md)

Review only: no gameplay source, collection documents or permanent tests were changed.

## 1. The directory omits 40 live socials and advertises two absent ones

**Verified current-data defect.** ROM24's `do_socials` walks `social_table`, the same table searched by social dispatch. Springs' bundled `socials` command instead replaces the context result with `socials` and invokes `PlayerHandler.do_help`. The resulting directory is the static SOCIALS help article, independent of `SocialRegistry`. [ROM24 directory](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:586) · [ROM24 dispatch table lookup](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:536) · [Bundled command routing](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:2990) · [Help article](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Helps.json:1886) · [Available registry enumeration](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/SocialRegistry.py:15)

The probe loaded all bundled socials into the production SocialRegistry and all help documents into HelpRegistry, dispatched `socials` through the public interpreter with paging disabled, and compared the delivered help list with the registered names. It found **244 live names, 206 listed names, 204 shared names, 40 omissions and 2 stale entries**. List extraction excluded the article's two introductory lines; every remaining whitespace-separated token was treated as a listed name.

The omitted names are:

```text
accept agree anticipate bat buff camel conspire contemplate cramp fatality
gack leer life liver make mischievous moo mull noogie peer
polite pound powertrip romeo sage shudder silly stagger support sweep
tag tie tight toast tweak wait whip wrestle wrist yowl
```

The stale entries are `differ` and `ignore`. This is observable beyond a text comparison: public `accept` produced `You accept the proferred apology graciously.\r\n`, while `differ` and `ignore` each produced `Huh?\r\n` with bundled commands and socials. Players cannot discover some supported actions through the directory and are directed toward unavailable ones. [Bundled accept](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Socials.json:2946) · [Python social dispatch](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/InterpHandler.py:90)

The help article's stated completeness does not match the registry. No documented intentional omission policy was found. The counts concern the bundled Python collections; they are not a claim that every authored social or message is identical to ROM24 content.

## 2. Registry changes and empty registries do not affect the directory

**Verified engine/content binding defect.** A new Social named `paritywave` was registered during the probe. Public interpreter execution immediately returned its authored `You make a parity wave.` message, but `socials` still omitted it. Replacing the interpreter's live registry with an empty SocialRegistry also left the displayed directory unchanged. ROM24 lists the current social table directly, so its output follows that table's contents, including no output when the table is empty. [ROM24 enumeration and empty case](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:594) · [Python routing](C:/Users/scott/PycharmProjects/springs-of-mud-server/resources/collections/SOMDB.Commands.json:2993) · [Python help renderer](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/commands/Info.py:111)

This matters for the designer workflow: adding a social currently requires manually maintaining a second list in help content to keep discovery accurate. SocialService supports collection reloads and registers social models independently of help content. The probe changed registry contents in memory; it did not exercise an HTTP reload. [Social loading and reload entry point](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/interp/SocialService.py:18)

The dependency also creates a failure mode unrelated to social availability. With the help registry empty, public `socials` returned `No help on that word.\n\r`. A ROM24 directory does not require a help topic. The live social registry remained available for this dependency check; the earlier empty-registry experiment was separate.

## 3. Help routing makes the directory modal

**Confirmed delivery discrepancy; the desired paging policy is unresolved.** ROM24 sends each name directly using `send_to_char`; it does not call `page_to_char`. Springs' help handler opts its response into paging. With an eight-line scroll limit, the bundled directory produced one initial page, four queued pages and `paging_active=True`. The first transmitted text contained eight article lines plus the spacer and continuation notice. [ROM24 direct delivery](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:596) · [Python help paging](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/player/PlayerHandler.py:156) · [MessageBus paging setup](C:/Users/scott/PycharmProjects/springs-of-mud-server/src/server/messaging/MessageBus.py:44)

Thus invoking `socials` can hand subsequent input to the pager, while ROM24's directory leaves ordinary command input available. This is a consequence of this command's help delegation, rather than a defect in the now-explicit paging opt-in mechanism. The intended paging choice for this particular directory was not documented. The existing scroll review covers continuation and dismissal; those mechanics were not re-audited here. [Scroll review](scroll-pager-rom24-parity-2026-11-17.md)

## Other branches and formatting

| Case | ROM24 | Observed Springs result | Assessment |
| --- | --- | --- | --- |
| Full `socials` command | Directory at level zero, POS_DEAD | Same metadata | Matches registration |
| Trailing argument | Ignored | Replaced with fixed help topic; `socials ignored` equals `socials` | Matches for this input |
| Sleeping player | Directory remains accessible | Full directory returned | Matches |
| COMM_NOEMOTE set | No directory restriction | Full directory returned, including when sleeping | Matches; execution restrictions need not hide discovery |
| Recipients | Caller only | No messages delivered to Bob | Matches |
| Empty live registry | No names and no final newline | Static help article still returned | Finding 2 |
| Missing SOCIALS help | Irrelevant | Help failure response | Finding 2 |
| Newly registered social | Table enumeration includes it | Omitted even while executable | Finding 2 |

ROM24 emits table order, six columns and minimum 12-character cells, followed by a newline for an incomplete final row. It adds no heading. Springs preserves an authored article with two introductory lines and manually spaced names, including tabs near the end. Its delivered article had 37 lines. The heading, wording and table order are presentation differences with unrecorded intent; they are not additional correctness findings. This review does not propose hard-coding the imported names or replacing designer-authored social messages. [ROM24 formatting](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/act_info.c:596) · [ROM24 registration](C:/Users/scott/PycharmProjects/PyRom/Rom24/src/interp.c:132)

## Validation and lint triage

- Queried the `socials` command, the matching help entry and the social collection summary through `python -m src.devtools` before using the collection loader for a compact set comparison.
- Ran Ruff 0.17.5 with `--no-fix --no-fix-only --no-cache --output-format concise` on only `Info.py`, `SocialRegistry.py` and `HelpRegistry.py`. Its nine diagnostics concerned module naming, imports, parentheses and unrelated exception catches. They did not explain directory drift. Subsequent reads followed the command lambda, help dispatch, live social lookup and paging entry point; no incidental lint changes were made.
- `python -m unittest tests.test_help_topic_lookup`: **17 passed**.
- `python -m unittest tests.test_social_rom24_parity`: **12 passed**.
- `python -m unittest tests.test_message_bus`: **3 passed**.
- One temporary async unittest passed with assertions for exact bundled help output, ignored arguments, newly registered social execution and omission, executable omitted `accept`, rejected stale entries, unchanged output after an empty-registry replacement, missing-help response, pager activation and sleeping/NOEMOTE access. It used actual MessageBus delivery with real sessions and mocked connections. An initial probe failed because its room-registry fixture lacked `get`; the fixture was completed and the same probe rerun successfully.
- Ruff was temporarily installed because the project environment lacked it. Removed the installation and probe after use. Source-reference validation and `git diff --check` passed.

C behavior was derived from the local source, not a compiled differential run. Live sockets, remote service reloads, concurrent edits, the complete set of social execution branches and general command-prefix behavior are outside scope. A focused follow-up can bind directory enumeration to the existing social registry while leaving social content designer-authored, and explicitly choose this directory's paging and presentation policy.
