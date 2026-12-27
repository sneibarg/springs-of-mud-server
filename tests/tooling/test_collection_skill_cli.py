import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support.paths import REPO_ROOT
from tests.support.skill_tools import load_skill_tool


class CollectionSkillCliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.path = self.directory / "SOMDB.Skills.json"
        self.path.write_text(json.dumps([{"id": "axe", "name": "axe", "slot": 0}]), encoding="utf-8")

    def run_tool(self, skill, *arguments):
        script = REPO_ROOT / ".codex" / "skills" / skill / "scripts" / f"{skill.replace('-', '_')}.py"
        return subprocess.run(
            [sys.executable, str(script), *arguments], cwd=self.directory,
            capture_output=True, text=True, timeout=15,
        )

    def test_query_uses_repository_collections_from_outside_repository(self):
        result = self.run_tool("collection-query", "list")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("gamedata", result.stdout)
        self.assertIn("skills", result.stdout)

    def test_explicit_directory_dry_run_and_write_work_through_script_entry_points(self):
        options = ("--collections-dir", str(self.directory))
        original = self.path.read_bytes()
        arguments = ("set", "skills", "axe", "slot", "1", "--json-value", "--expect-current", "0")
        dry_run = self.run_tool("collection-modify", *options, *arguments)
        self.assertEqual(0, dry_run.returncode, dry_run.stderr)
        self.assertIn("Dry run only", dry_run.stdout)
        self.assertEqual(original, self.path.read_bytes())
        write = self.run_tool("collection-modify", *options, *arguments, "--write")
        self.assertEqual(0, write.returncode, write.stderr)
        query = self.run_tool("collection-query", *options, "path", "skills", "axe", "slot")
        self.assertEqual(0, query.returncode, query.stderr)
        self.assertEqual("1", query.stdout.strip())

    def test_failed_precondition_preserves_file_and_returns_nonzero(self):
        original = self.path.read_bytes()
        result = self.run_tool(
            "collection-modify", "--collections-dir", str(self.directory), "set", "skills",
            "axe", "slot", "1", "--json-value", "--expect-current", "9", "--write",
        )
        self.assertNotEqual(0, result.returncode)
        self.assertEqual(original, self.path.read_bytes())

    def test_add_document_and_verify_through_script_entry_points(self):
        options = ("--collections-dir", str(self.directory))
        document = {"id": "kick", "name": "kick", "slot": 1}
        arguments = (*options, "add-document", "skills", "--value", json.dumps(document))

        original = self.path.read_bytes()
        preview = self.run_tool("collection-modify", *arguments)
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertIn("Dry run only", preview.stdout)
        self.assertEqual(original, self.path.read_bytes())

        write = self.run_tool("collection-modify", *arguments, "--write")
        self.assertEqual(0, write.returncode, write.stderr)
        query = self.run_tool("collection-query", *options, "get", "skills", "kick", "--json")
        self.assertEqual(0, query.returncode, query.stderr)
        self.assertEqual(document, json.loads(query.stdout))

    def test_query_helpers_have_one_module_identity_across_both_tools(self):
        modify = load_skill_tool("collection-modify")
        query = load_skill_tool("collection-query")
        self.assertIs(query, load_skill_tool("collection-query"))
        self.assertIs(modify.Collection, query.Collection)
        self.assertIs(modify.load_collections, query.load_collections)
