# Collection Data

Use `$collection-query` before inspecting or editing `resources/collections/*.json`. The collection CLIs live with their skills and run from the repository root:

```powershell
python .codex/skills/collection-query/scripts/collection_query.py list
python .codex/skills/collection-modify/scripts/collection_modify.py set skills axe target IGNORE
```

The modify command is a dry run unless `--write` is supplied. The modify skill loads helpers from the sibling query skill, so keep both skill directories available. Matching `.claude/skills` and `.grok/skills` instructions use these same canonical scripts.

The default collections directory is resolved relative to the scripts, independently of the working directory. When running elsewhere, invoke the script by its full path; use `--collections-dir` before the subcommand to target another snapshot directory.

Read a whole collection only when `$collection-query` cannot answer the question or when exact edit context is required. After editing a collection, use the skill again to verify the changed document.

For a repeatable comparison of room snapshots with the ROM24 area files, see
the [room snapshot audit](../reports/rom24-room-snapshot-audit.md) and
`tools/audit_rom_rooms.py`. The audit is read-only by default and reports
field-level differences and a reviewable correction plan.
