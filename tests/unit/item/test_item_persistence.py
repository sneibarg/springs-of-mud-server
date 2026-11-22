from tests.support.runtime.item_persistence import (
    Character,
    CharacterService,
    Context,
    Item,
    ItemFactory,
    ItemPersistenceFixture,
    Mock,
    Movement,
    SimpleNamespace,
    build_character_data,
    json,
    unittest,
)


class TestItemPersistence(ItemPersistenceFixture, unittest.TestCase):
    def test_character_groups_round_trip_independently_from_learned_members(self):
        document = build_character_data()
        document["groups"] = ["mage default", "combat"]
        character = Character.from_json(document)
        character.skills = []
        character.spells = []
        payload = CharacterService._serialize_character(character)
        self.assertEqual(document["groups"], payload["groups"])
        restored = Character.from_json(json.loads(json.dumps(payload)))
        self.assertEqual(character.groups, restored.groups)
        self.assertEqual(payload, CharacterService._serialize_character(restored))

    def test_gain_rejects_repurchase_after_reloading_purchased_group(self):
        document = build_character_data()
        document["groups"] = ["combat"]
        character = Character.from_json(document)
        character.character_attributes.trains = 5
        restored = Character.from_json(CharacterService._serialize_character(character))
        commands = Movement.__new__(Movement)
        commands.group_registry = SimpleNamespace(
            all_groups=lambda: [SimpleNamespace(name="combat", rating=[2, 2, 2, 2])])
        commands._gain_trainer = Mock(return_value=SimpleNamespace(name="Trainer"))
        context = Context(character=restored, registry_service=SimpleNamespace(), room=object(), result="combat")
        payload = commands.do_gain(restored, context)
        self.assertEqual("tells_already_know_group", payload["message_key"])
        self.assertEqual(5, restored.character_attributes.trains)

    def test_legacy_character_groups_default_to_independent_empty_lists(self):
        document = build_character_data()
        document.pop("groups", None)
        first, second = Character.from_json(document), Character.from_json(document)
        first.groups.append("combat")
        self.assertEqual([], second.groups)
        document["groups"] = None
        self.assertEqual([], Character.from_json(document).groups)

    def test_container_contents_display_short_descriptions_and_keep_target_keywords(self):
        document = self._document("sword blade steel")
        document["shortDescription"] = "a gleaming steel sword"
        sword = Item.from_json(document)
        corpse = Item.from_json(self._document("corpse", contains=[sword]))
        self.assertEqual("\ta gleaming steel sword\r\n", corpse.contents())
        self.assertEqual("sword blade steel", sword.name)
        sword.short_description = ""
        self.assertEqual("\tsword blade steel\r\n", corpse.contents())

    def test_loading_nested_item_documents_preserves_contents_and_source(self):
        document = self._nested_document()
        original = json.dumps(document, sort_keys=True)
        for payload in (document, json.dumps(document)):
            with self.subTest(encoded=isinstance(payload, str)):
                self._assert_contents(Item.from_json(payload))
        self.assertEqual(original, json.dumps(document, sort_keys=True))

    def test_loading_preserves_already_hydrated_children(self):
        child = Item.from_json(self._nested_document())
        document = self._document("outer", contains=[child])
        restored = Item.from_json(document)
        self.assertIs(child, restored.contains[0])
        self._assert_contents(restored.contains[0])

    def test_missing_null_and_empty_contents_load_as_independent_empty_lists(self):
        for form in ("missing", "null", "empty"):
            with self.subTest(form=form):
                document = self._document("empty")
                if form == "missing":
                    document.pop("contains")
                elif form == "null":
                    document["contains"] = None
                first = Item.from_json(document)
                second = Item.from_json(document)
                self.assertEqual([], first.contains)
                self.assertIsNot(first.contains, second.contains)

    def test_character_inventory_and_equipment_round_trip_nested_contents(self):
        for equipped in (False, True):
            with self.subTest(equipped=equipped):
                document = build_character_data()
                bag = self._nested_document()
                if equipped:
                    document["equipped"] = {"held": bag}
                else:
                    document["inventory"] = [bag]
                character = Character.from_json(document)
                payload = CharacterService._serialize_character(character)
                restored = Character.from_json(json.loads(json.dumps(payload)))
                loaded_bag = restored.equipped.held if equipped else restored.get_items()[0]
                self._assert_contents(loaded_bag)
                self.assertEqual(payload, CharacterService._serialize_character(restored))

    def test_spawning_a_new_object_still_starts_empty(self):
        prototype = Item.from_json(self._nested_document())
        spawned = ItemFactory.create(prototype)
        self.assertEqual([], spawned.contains)
        self.assertNotEqual(prototype.id, spawned.id)
        self._assert_contents(prototype)

    def test_explicit_instance_cloning_still_copies_nested_contents(self):
        original = Item.from_json(self._nested_document())
        clone = ItemFactory.copy_instance(original)
        self.assertEqual(1, len(clone.contains))
        self.assertEqual(1, len(clone.contains[0].contains))
        self.assertNotEqual(original.id, clone.id)
        self.assertNotEqual(original.contains[0].id, clone.contains[0].id)
        clone.contains[0].contains.clear()
        self._assert_contents(original)
