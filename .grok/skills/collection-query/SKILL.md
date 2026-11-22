---
name: collection-query
description: Use the repository's skill-owned collection query CLI to inspect resources/collections/SOMDB.*.json without dumping large JSON files into context. Use when Codex needs to understand, search, compare, summarize, or modify collection data such as skills, spells, commands, items, mobiles, rooms, resets, socials, specials, helps, areas, classes, races, shops, characters, notes, or game data.
---

# Collection Query

The canonical script is maintained under `.codex/skills/`; matching Claude and Grok skill instructions use the same repository-relative command. The sibling `collection-modify` skill reuses this script's collection helpers, so helper changes affect both tooling test groups.

Use `python .codex/skills/collection-query/scripts/collection_query.py` from the repository root to inspect `resources/collections` before reading or editing collection JSON files directly. Prefer concise CLI output over `Get-Content`, PowerShell JSON parsing, or loading full collection files into context.

## Core Workflow

1. Start with `python .codex/skills/collection-query/scripts/collection_query.py list` to see available collection names and document counts.
2. Use `summary` or `fields` to understand shape before querying unfamiliar collections.
3. Use `find`, `get`, `values`, and `path` to answer targeted questions.
4. Use `$collection-modify` for safe collection rewrites when an edit is needed.
5. Read a full JSON file only when the CLI cannot answer the question or when an exact edit location is required.
6. After modifying a collection, query the changed document again to verify the relevant fields.

## Commands

List collections:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py list
```

Summarize one or more collections:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py summary skills
python .codex/skills/collection-query/scripts/collection_query.py fields skills
```

Find matching documents without printing full JSON:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py find bash skills --search-field name --field name --field handlerId --field target
python .codex/skills/collection-query/scripts/collection_query.py find healer mobiles --field vnum --field name --field shortDescription --limit 10
```

Fetch one document by exact `name`, `vnum`, `_id`, `id`, `handlerId`, or `command`:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py get skills axe
python .codex/skills/collection-query/scripts/collection_query.py get items 6600 --field vnum --field name --field itemType --field level
```

Inspect one nested field path:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py path skills axe payload.toChar.msgOff
python .codex/skills/collection-query/scripts/collection_query.py path skills axe levelByClass
```

Count distinct values:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py values skills target
python .codex/skills/collection-query/scripts/collection_query.py values skills levelByClass.warrior
```

Print full JSON only for a single matched document when needed:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py get skills axe --json
```

## Editing Guidance

Use CLI queries to identify the document and field values first. Then use `$collection-modify` for validated dry-run edits and safe rewrites. Do not paste or inspect entire large collection files unless the task requires exact surrounding JSON context.

If running outside the repository root, pass the collection directory explicitly:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py --collections-dir C:\Users\scott\PycharmProjects\springs-of-mud-server\resources\collections list
```
