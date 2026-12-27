---
name: collection-modify
description: Use the repository's skill-owned collection modify CLI to safely rewrite resources/collections/SOMDB.*.json with validation and dry-run output. Use when Codex needs to add or edit collection documents, set fields, add or rename nested sections, or verify collection changes.
---

# Collection Modify

The canonical script is maintained under `.codex/skills/`; matching Claude and Grok skill instructions use the same repository-relative command. Keep the sibling `collection-query` skill available: this script loads its collection helpers by file path under the stable module name `som_collection_query`.

Use `python .codex/skills/collection-modify/scripts/collection_modify.py ...` from the repository root for collection JSON edits. The modify CLI is dry-run by default, validates type and key conventions, and only rewrites files when `--write` is explicitly passed.

Before editing, use `$collection-query` to identify the target collection, document key, field path, and current value.

## Workflow

1. Query the target document with `$collection-query`.
2. Run the modify command without `--write` and inspect the printed change.
3. Re-run the same command with `--write` only when the dry-run output is correct.
4. Query the document again with `$collection-query` to verify the changed value.

## Commands

Add a new document to an existing collection:

1. Run `collection-query fields <collection>` and inspect a representative document with `collection-query get <collection> <key> --json`. For collections with several document variants, inspect an example of the variant you are adding.
2. Prepare one JSON object with a new identifier. Use `--lookup-field` for another field that must be unique.
3. Run the command below to validate and preview the document. Repeat with `--write` after reviewing the preview, then verify the new document with `collection-query get`.

```powershell
python .codex/skills/collection-modify/scripts/collection_modify.py add-document skills --value-file new-skill.json
```

Use `--value` to supply inline JSON instead of a file. The command requires fields present in every existing document, checks field names and observed JSON types, and accepts additional keys inside nested objects such as payload maps. For an empty collection, pass `--example-file` with a reference JSON document prepared from the collection's content contract.

Set an existing field:

```powershell
python .codex/skills/collection-modify/scripts/collection_modify.py set skills axe target IGNORE
python .codex/skills/collection-modify/scripts/collection_modify.py set skills axe target IGNORE --expect-current IGNORE
```

Set a non-string value by parsing JSON:

```powershell
python .codex/skills/collection-modify/scripts/collection_modify.py set skills axe slot 0 --json-value
python .codex/skills/collection-modify/scripts/collection_modify.py set commands bash enabled true --json-value
```

Create a missing key or missing object path only with explicit section creation:

```powershell
python .codex/skills/collection-modify/scripts/collection_modify.py set skills axe payload.toChar.success "Done." --add-section
python .codex/skills/collection-modify/scripts/collection_modify.py add-section skills axe payload.toRoom
python .codex/skills/collection-modify/scripts/collection_modify.py add-section skills axe payload.toRoom --value '{"success":"Done."}'
```

Rename an existing subsection only with explicit rename:

```powershell
python .codex/skills/collection-modify/scripts/collection_modify.py rename-section skills axe payload toChar toRoom
```

Pass `--lookup-field` when the document key should match a field other than the default lookup fields:

```powershell
python .codex/skills/collection-modify/scripts/collection_modify.py set commands doSomething enabled false --lookup-field name --json-value
```

Pass `--collections-dir` when running outside the repository root:

```powershell
python .codex/skills/collection-modify/scripts/collection_modify.py --collections-dir C:\Users\scott\PycharmProjects\springs-of-mud-server\resources\collections set skills axe target IGNORE
```

## Safety Rules

- Treat dry-run output as mandatory review. Do not add `--write` until the document id, path, old value, and new value are correct.
- Use `--expect-current` for changes where overwriting an unexpected value would be risky.
- Use `--json-value` for booleans, integers, arrays, objects, and `null`.
- Use `set --add-section` or `add-section` when adding a new nested key or object section.
- Use `rename-section` when renaming an existing subsection. Do not simulate a rename by adding one key and deleting another manually.
- Read or hand-edit a full collection file only when the modify CLI cannot express the required change.
