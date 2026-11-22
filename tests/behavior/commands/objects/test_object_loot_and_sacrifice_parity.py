from tests.support.runtime.object_loot_and_sacrifice_parity import (
    ObjectLootAndSacrificeParityFixture,
    PlayerFlags,
    unittest,
)


class TestObjectLootAndSacrificeParity(ObjectLootAndSacrificeParityFixture, unittest.TestCase):
    def test_unrelated_player_cannot_get_single_or_all_from_owned_corpse(self):
        for selector in ("gem", "all", "all.gem"):
            with self.subTest(selector=selector):
                corpse, gem = self.corpse()
                payload = self.run_command("get", selector + " corpse")
                self.assertEqual("You can't do that.\r\n", payload["to_char"])
                self.assertEqual([gem], corpse.contains)
                self.assertEqual([], self.actor.loot)
                self.assertNotIn("to_room", payload)

    def test_owned_container_denial_precedes_closed_and_missing_item(self):
        self.corpse(value1="4")
        payload = self.run_command("get", "missing corpse")
        self.assertEqual("You can't do that.\r\n", payload["to_char"])

    def test_take_alias_uses_ownership_guard_and_item_denial_payload(self):
        corpse, gem = self.corpse(value1="4")
        context = self.fixture._build_context("gem corpse", self.room, self.actor, "take")
        payload = self.commands.execute(self.actor, context)
        self.assertEqual("You can't do that.\r\n", payload["to_char"])
        self.assertEqual([gem], corpse.contains)
        gem.owner = "Owner"
        self.room.contents = {gem.id: gem}
        context = self.fixture._build_context("gem", self.room, self.actor, "take")
        payload = self.commands.execute(self.actor, context)
        self.assertEqual("Corpse looting is not permitted.\r\n", payload["to_char"])
        self.assertIn(gem.id, self.room.contents)

    def test_owner_immortal_group_and_permission_can_loot(self):
        for permission in ("owner", "immortal", "group", "canloot"):
            with self.subTest(permission=permission):
                self.actor.name = "Tester"
                self.actor.is_immortal = False
                self.actor.leader = None
                self.owner.status_flags.act = 0
                if permission == "owner":
                    self.actor.name = "oWnEr"
                elif permission == "immortal":
                    self.actor.is_immortal = True
                elif permission == "group":
                    self.actor.leader = self.owner
                else:
                    self.owner.status_flags.act = PlayerFlags.PLR_CANLOOT
                corpse, gem = self.corpse()
                self.run_command("get", "gem corpse")
                self.assertEqual([], corpse.contains)
                self.assertIn(gem, self.actor.loot)
                self.actor.loot.clear()

    def test_absent_owner_allows_loot_even_when_persisted_player_exists(self):
        self.other_room.characters.clear()
        self.commands.registry_service.character_registry.playing.pop(self.owner.id)
        corpse, gem = self.corpse()
        self.run_command("get", "all corpse")
        self.assertEqual([], corpse.contains)
        self.assertIn(gem, self.actor.loot)

    def test_linkdead_owner_in_other_room_remains_protected(self):
        self.commands.registry_service.character_registry.playing.pop(self.owner.id)
        corpse, gem = self.corpse()
        self.run_command("get", "all corpse")
        self.assertEqual([gem], corpse.contains)

    def test_npc_owner_canloot_bit_does_not_grant_permission(self):
        self.other_room.characters.clear()
        self.commands.registry_service.character_registry.playing.pop(self.owner.id)
        self.owner.is_npc = True
        self.owner.status_flags.act = PlayerFlags.PLR_CANLOOT
        self.other_room.mobiles[self.owner.id] = self.owner
        self.assertFalse(self.commands.can_loot(self.actor, self.item(owner="OWNER")))

    def test_item_ownership_checked_for_single_and_bulk_pickup(self):
        for selector in ("gem", "all", "all.gem"):
            with self.subTest(selector=selector):
                gem = self.item(owner="Owner")
                self.room.contents = {gem.id: gem}
                payload = self.run_command("get", selector)
                self.assertEqual("Corpse looting is not permitted.\r\n", payload["to_char"])
                self.assertIn(gem.id, self.room.contents)
                self.assertEqual([], self.actor.loot)

    def test_individual_contents_ownership_and_shared_primitive_are_protected(self):
        gem = self.item(owner="Owner")
        bag = self.item("bag", item_type="container", contains=[gem])
        self.room.contents[bag.id] = bag
        payload = self.run_command("get", "all bag")
        self.assertIn("Corpse looting is not permitted.", payload["to_char"])
        self.assertEqual([gem], bag.contains)
        corpse, gem = self.corpse()
        context = self.fixture._build_context("gem corpse", self.room, self.actor)
        payload = self.commands._get_one(self.actor, self.room, context, gem, corpse)
        self.assertEqual("You can't do that.\r\n", payload["to_char"])
        self.assertEqual([gem], corpse.contains)

    def test_unowned_items_and_npc_corpses_keep_normal_pickup(self):
        for kind in ("npc_corpse", "ITEM_CORPSE_NPC", "container"):
            with self.subTest(kind=kind):
                gem = self.item()
                bag = self.item("bag", item_type=kind, contains=[gem])
                self.room.contents = {bag.id: bag}
                self.run_command("get", "all bag")
                self.assertIn(gem, self.actor.loot)
                self.actor.loot.clear()

    def test_loaded_pc_corpse_cannot_be_sacrificed_but_empty_one_can(self):
        for kind in ("pc_corpse", "ITEM_CORPSE_PC", "corpse_pc"):
            with self.subTest(kind=kind):
                corpse = self.item("corpse", item_type=kind, contains=[self.item()])
                self.room.contents = {corpse.id: corpse}
                silver = self.actor.silver
                payload = self.run_command("sacrifice", "corpse")
                self.assertEqual("Mota wouldn't like that.\r\n", payload["to_char"])
                self.assertIn(corpse.id, self.room.contents)
                self.assertEqual(silver, self.actor.silver)
                corpse.contains.clear()
                self.run_command("sacrifice", "corpse")
                self.assertNotIn(corpse.id, self.room.contents)
                self.assertGreater(self.actor.silver, silver)

    def test_take_and_no_sac_wear_flags_protect_sacrifices(self):
        for flags in ("0", "32769", "A" + "P"):
            with self.subTest(flags=flags):
                item = self.item("idol", wear_flags=flags)
                self.room.contents = {item.id: item}
                payload = self.run_command("sacrifice", "idol")
                self.assertEqual("idol is not an acceptable sacrifice.\r\n", payload["to_char"])
                self.assertIn(item.id, self.room.contents)
                self.assertEqual(0, self.actor.silver)

    def test_occupied_objects_by_player_or_npc_cannot_be_sacrificed(self):
        for npc in (False, True):
            with self.subTest(npc=npc):
                chair = self.item("chair", item_type="furniture")
                occupant = self.character("Sitter", is_npc=npc)
                occupant.on = chair
                collection = self.room.mobiles if npc else self.room.characters
                collection[occupant.id] = occupant
                self.room.contents = {chair.id: chair}
                payload = self.run_command("sacrifice", "chair")
                self.assertEqual("Sitter appears to be using chair.\r\n", payload["to_char"])
                self.assertIn(chair.id, self.room.contents)
                self.assertEqual(0, self.actor.silver)
                collection.pop(occupant.id)

    def test_unoccupied_takeable_object_can_be_sacrificed(self):
        chair = self.item("chair", item_type="furniture")
        self.room.contents[chair.id] = chair
        payload = self.run_command("sacrifice", "chair")
        self.assertNotIn(chair.id, self.room.contents)
        self.assertEqual(12, self.actor.silver)
        self.assertEqual("Tester sacrifices chair to Mota.\r\n", payload["to_room"])
