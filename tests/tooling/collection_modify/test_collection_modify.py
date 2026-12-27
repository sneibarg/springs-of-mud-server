import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path


from tests.support.skill_tools import load_skill_tool


collection_modify = load_skill_tool("collection-modify")


class TestCollectionModify(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.collections_dir = Path(self.tmp.name)
        self.path = self.collections_dir / "SOMDB.Skills.json"
        self.documents = [
            {
                "_id": {"$oid": "skill-1"},
                "name": "axe",
                "kind": "skill",
                "handlerId": "skill.none",
                "target": "IGNORE",
                "slot": 0,
                "levelByClass": {"mage": 1, "cleric": 1, "thief": 1, "warrior": 1},
                "payload": {"toChar": {"msgObj": "", "msgOff": "!Axe!"}},
            },
            {
                "_id": {"$oid": "skill-2"},
                "name": "bash",
                "kind": "skill",
                "handlerId": "skill.bash",
                "target": "CHARACTER_DEFENSIVE",
                "slot": 0,
                "levelByClass": {"mage": 99, "cleric": 99, "thief": 8, "warrior": 6},
                "payload": {"toChar": {"msgObj": "", "msgOff": "!Bash!"}},
            },
        ]
        self._write(self.documents)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, payload):
        with self.path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

    def _read(self):
        with self.path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _run(self, *argv):
        output = StringIO()
        args = ["--collections-dir", str(self.collections_dir), *argv]
        with redirect_stdout(output):
            status = collection_modify.main(args)
        self.assertEqual(0, status)
        return output.getvalue()

    def test_set_is_dry_run_by_default(self):
        output = self._run("set", "skills", "axe", "target", "CHAR_OFFENSIVE")

        self.assertIn("Dry run only", output)
        self.assertEqual("IGNORE", self._read()[0]["target"])

    def test_add_document_dry_run_shows_document_without_writing(self):
        before = self.path.read_bytes()
        document = {**self.documents[0], "_id": {"$oid": "skill-3"}, "name": "kick"}
        output = self._run("add-document", "skills", "--value", json.dumps(document))
        self.assertIn('"name": "kick"', output)
        self.assertIn("Dry run only", output)
        self.assertEqual(before, self.path.read_bytes())

    def test_add_document_from_file_preserves_existing_documents(self):
        document = {**self.documents[0], "_id": {"$oid": "skill-3"}, "payload": {"toChar": {"success": "Café"}}}
        source = self.collections_dir / "new-document.json"
        source.write_text(json.dumps(document), encoding="utf-8-sig")
        self._run("add-document", "skills", "--value-file", str(source), "--write")
        self.assertEqual([*self.documents, document], self._read())

    def test_add_document_rejects_duplicates_and_invalid_values_without_writing(self):
        for value in [[], {}, "text", {"name": "kick"}, {"id": True},
                      self.documents[0], {**self.documents[1], "name": "kick"}]:
            with self.subTest(value=value):
                before = self.path.read_bytes()
                with self.assertRaises(SystemExit):
                    self._run("add-document", "skills", "--value", json.dumps(value), "--write")
                self.assertEqual(before, self.path.read_bytes())

    def test_add_document_custom_identifier(self):
        self._write([{"name": "axe"}])
        self._run("add-document", "skills", "--value", '{"name":"kick"}', "--lookup-field", "name", "--write")
        with self.assertRaises(SystemExit):
            self._run("add-document", "skills", "--value", '{"name":"kick"}', "--lookup-field", "name", "--write")
        self.assertEqual(2, len(self._read()))

    def test_add_document_to_empty_collection_requires_an_example(self):
        self._write([])
        args = ("add-document", "skills", "--value", '{"vnum":0}', "--write")
        with self.assertRaisesRegex(SystemExit, "--example-file"):
            self._run(*args)
        self.assertEqual([], self._read())
        example = self.collections_dir / "example.json"
        example.write_text('{"vnum":1}', encoding="utf-8")
        self._run(*args, "--example-file", str(example))
        self.assertEqual([{"vnum": 0}], self._read())

    def test_add_document_checks_each_existing_field_and_preserves_the_file_on_failure(self):
        self._write([{"id": "axe", "slot": 0, "guards": [{"enabled": True}]}, {"id": "bash", "slot": 0}])
        before = self.path.read_bytes()
        for document, error in [
            ({"id": "kick"}, "Missing document fields: slot"),
            ({"id": "kick", "slot": 0, "gaurds": []}, "Unknown document field 'gaurds'"),
            ({"id": "kick", "slot": "0"}, "has type str; expected int"),
            ({"id": "kick", "slot": 0, "guards": [{"enabled": 1}]}, r"guards\[0\]\.enabled.*expected bool"),
        ]:
            with self.subTest(document=document), self.assertRaisesRegex(SystemExit, error):
                self._run("add-document", "skills", "--value", json.dumps(document), "--write")
            self.assertEqual(before, self.path.read_bytes())

    def test_add_document_accepts_optional_fields_and_observed_type_variants(self):
        self._write([{"id": "axe", "slot": None}, {"id": "bash", "slot": 0, "guards": []}])
        self._run("add-document", "skills", "--value", '{"id":"kick","slot":0}', "--write")
        self._run("add-document", "skills", "--value", '{"id":"trip","slot":null,"guards":[]}', "--write")
        self.assertEqual({"id": "trip", "slot": None, "guards": []}, self._read()[-1])

    def test_add_document_does_not_convert_a_single_object_snapshot_to_an_array(self):
        self._write(self.documents[0])
        before = self.path.read_bytes()
        with self.assertRaisesRegex(SystemExit, "must be a JSON array of objects"):
            self._run("add-document", "skills", "--value", '{"id":"kick"}', "--write")
        self.assertEqual(before, self.path.read_bytes())

    def test_add_document_rejects_malformed_json_and_missing_file(self):
        for source in [("--value", "{"), ("--value-file", str(self.collections_dir / "missing.json"))]:
            with self.subTest(source=source), self.assertRaises(SystemExit):
                self._run("add-document", "skills", *source, "--write")
        self.assertEqual(self.documents, self._read())

    def test_set_write_rewrites_existing_field(self):
        self._run("set", "skills", "axe", "target", "CHAR_OFFENSIVE", "--write")

        self.assertEqual("CHAR_OFFENSIVE", self._read()[0]["target"])

    def test_set_validates_existing_type_convention(self):
        with self.assertRaises(SystemExit):
            self._run("set", "skills", "axe", "slot", "not-an-int", "--write")

        self.assertEqual(0, self._read()[0]["slot"])

    def test_set_missing_key_requires_explicit_add_section(self):
        with self.assertRaises(SystemExit):
            self._run("set", "skills", "axe", "payload.toChar.success", "Done.", "--write")

        self.assertNotIn("success", self._read()[0]["payload"]["toChar"])

    def test_set_can_create_key_with_add_section_when_sibling_type_matches(self):
        self._run("set", "skills", "axe", "payload.toChar.success", "Done.", "--add-section", "--write")

        self.assertEqual("Done.", self._read()[0]["payload"]["toChar"]["success"])

    def test_add_section_requires_explicit_command(self):
        self._run("add-section", "skills", "axe", "payload.toRoom", "--write")

        self.assertEqual({}, self._read()[0]["payload"]["toRoom"])

    def test_rename_section_requires_explicit_command(self):
        self._run("rename-section", "skills", "axe", "payload", "toChar", "toRoom", "--write")

        payload = self._read()[0]["payload"]
        self.assertNotIn("toChar", payload)
        self.assertEqual({"msgObj": "", "msgOff": "!Axe!"}, payload["toRoom"])


if __name__ == "__main__":
    unittest.main()
