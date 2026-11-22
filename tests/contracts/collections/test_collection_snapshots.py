import json
import tempfile
import unittest
from pathlib import Path

from tests.support.collections import load_collections


class CollectionSnapshotTests(unittest.TestCase):
    def test_selected_array_and_object_snapshots_preserve_document_shapes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skills = [{"name": "axe", "payload": {"toChar": {"success": "Ready."}}}]
            game = {"enums": {"positions": {"POS_STANDING": 8}}}
            (root / "SOMDB.Skills.json").write_text(json.dumps(skills), encoding="utf-8")
            (root / "SOMDB.GameData.json").write_text(json.dumps(game), encoding="utf-8")
            # Unselected files must not be parsed or become fixture dependencies.
            (root / "SOMDB.Items.json").write_text("invalid JSON", encoding="utf-8")
            snapshots = load_collections(root, ["Skills", "gamedata"])
            self.assertEqual({"skills", "gamedata"}, set(snapshots))
            self.assertEqual(skills, snapshots["skills"].documents)
            self.assertEqual([game], snapshots["gamedata"].documents)

    def test_missing_snapshot_fails_instead_of_silently_returning_empty_fixtures(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "Missing collection snapshot.*spells"):
                load_collections(Path(directory), ["spells"])
