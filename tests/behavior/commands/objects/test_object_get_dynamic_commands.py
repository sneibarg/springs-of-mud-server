from tests.support.runtime.object_get_dynamic_commands import (
    COMMANDS_PATH,
    Equipped,
    ObjectGetDynamicCommandsFixture,
    SimpleNamespace,
    _CharacterApi,
    _Container,
    _Item,
    _ItemApi,
    _Room,
    json,
    patch,
    sys,
    unittest,
)


class TestObjectGetDynamicCommands(ObjectGetDynamicCommandsFixture, unittest.TestCase):
    def test_get_single_room_item_returns_pickup_payload(self):
        apple = _Item(id="obj-1", name="apple red", short_description="a red apple", takeable=True, weight=1)
        room = _Room(id="room-1", contents={apple.id: apple})
        character = self._build_character()

        payload = self._commands(room).do_get(character, self._build_context("apple", room, character))

        self.assertEqual("You get a red apple.\r\n", payload["to_char"])
        self.assertEqual("Tester gets a red apple.\r\n", payload["to_room"])
        self.assertIn(apple, character.loot)
        self.assertNotIn(apple.id, room.contents)

    def test_get_from_container_uses_container_payload(self):
        gem = _Item(id="obj-2", name="gem ruby", short_description="a ruby", takeable=True, weight=1)
        bag = _Container(
            id="obj-3",
            name="bag sack",
            short_description="a leather bag",
            item_type="container",
            contains=[gem],
            closed=False,
        )
        room = _Room(id="room-1", contents={bag.id: bag})
        character = self._build_character()

        payload = self._commands(room).do_get(character, self._build_context("gem from bag", room, character))

        self.assertEqual("You get a ruby from a leather bag.\r\n", payload["to_char"])
        self.assertEqual("Tester gets a ruby from a leather bag.\r\n", payload["to_room"])
        self.assertIn(gem, character.loot)
        self.assertNotIn(gem, bag.contains)

    def test_get_missing_container_uses_guard_payload_token(self):
        room = _Room(id="room-1", contents={})
        character = self._build_character()

        payload = self._commands(room).do_get(character, self._build_context("gem from chest", room, character))

        self.assertEqual("I see no chest here.\r\n", payload["to_char"])
        self.assertEqual("target_not_visible", payload["blocked_key"])

    def test_get_all_from_newbie_pit_uses_guard_payload(self):
        coin = _Item(id="obj-4", name="coin gold", short_description="a gold coin", takeable=True, weight=1)
        pit = _Container(
            id="obj-5",
            vnum="999",
            name="pit donation",
            short_description="a donation pit",
            item_type="container",
            contains=[coin],
            closed=False,
        )
        room = _Room(id="room-1", contents={pit.id: pit})
        character = self._build_character()

        payload = self._commands(room).do_get(character, self._build_context("all from pit", room, character))

        self.assertEqual("Don't be so greedy!\r\n", payload["to_char"])
        self.assertEqual("is_newbie_pit", payload["blocked_key"])
        self.assertNotIn(coin, character.loot)
        self.assertIn(coin, pit.contains)

    def test_put_into_container_uses_payload_templates(self):
        gem = _Item(id="obj-6", name="gem ruby", short_description="a ruby", takeable=True, weight=1)
        bag = _Container(
            id="obj-7",
            name="bag sack",
            short_description="a leather bag",
            item_type="container",
            value0="10",
            value3="10",
            contains=[],
            closed=False,
            add_contained_item=lambda item: bag.contains.append(item),
        )
        room = _Room(id="room-1", contents={bag.id: bag})
        character = self._build_character(gem)

        payload = self._commands(room).do_put(character, self._build_context("gem in bag", room, character, "put"))

        self.assertEqual("You put a ruby in a leather bag.\r\n", payload["to_char"])
        self.assertEqual("Tester puts a ruby in a leather bag.\r\n", payload["to_room"])
        self.assertNotIn(gem, character.loot)
        self.assertIn(gem, bag.contains)

    def test_put_missing_container_uses_guard_payload_token(self):
        gem = _Item(id="obj-8", name="gem ruby", short_description="a ruby", takeable=True, weight=1)
        room = _Room(id="room-1", contents={})
        character = self._build_character(gem)

        payload = self._commands(room).do_put(character, self._build_context("gem in chest", room, character, "put"))

        self.assertEqual("I see no chest here.\r\n", payload["to_char"])
        self.assertEqual("null_container", payload["blocked_key"])

    def test_drop_single_item_uses_payload_templates(self):
        gem = _Item(id="obj-9", name="gem ruby", short_description="a ruby", takeable=True, weight=1)
        room = _Room(id="room-1", contents={})
        character = self._build_character(gem)
        witness = self._build_character(name="Witness")
        room.characters = {character.id: character, witness.id: witness}

        payload = self._commands(room).do_drop(character, self._build_context("gem", room, character, "drop"))

        self.assertEqual("You drop a ruby.\r\n", payload["to_char"])
        self.assertEqual("Tester drops a ruby.\r\n", payload["to_room"])
        self.assertEqual([witness], payload["targets"])
        self.assertNotIn(gem, character.loot)
        self.assertIn(gem.id, room.contents)

    def test_drop_notice_masks_actor_and_item_for_each_witness(self):
        gem = _Item(id="obj-9", name="gem ruby", short_description="a ruby", takeable=True, weight=1)
        actor = self._build_character(gem)
        witness = self._build_character(name="Witness")
        sleeper = self._build_character(name="Sleeper")
        sleeper.character_attributes.position = 4
        room = _Room(id="room-1", contents={}, characters={person.id: person for person in (actor, witness, sleeper)})
        with patch.object(_CharacterApi, "can_see", side_effect=lambda observer, *_: observer is not witness), patch.object(
                _ItemApi, "can_see_object", side_effect=lambda _room, observer, _item: observer is not witness):
            payload = self._commands(room).do_drop(actor, self._build_context("gem", room, actor, "drop"))

        self.assertEqual([witness], payload["targets"])
        self.assertEqual("Someone drops something.\r\n", payload["to_room"].for_recipient(witness.id))

    def test_drop_all_with_no_matching_items_uses_payload_token(self):
        sword = _Item(id="obj-10", name="sword steel", short_description="a steel sword", takeable=True, weight=1, nodrop=True)
        room = _Room(id="room-1", contents={})
        character = self._build_character(sword)

        payload = self._commands(room).do_drop(character, self._build_context("all.gem", room, character, "drop"))

        self.assertEqual("You are not carrying any gem.\r\n", payload["to_char"])

    def test_buy_single_item_uses_payload_templates(self):
        sword = _Item(id="obj-11", vnum="201", name="sword steel", short_description="a steel sword", level=5, cost=80, weight=1, extra_flags=0, timer=0)
        keeper = SimpleNamespace(id="mob-1", vnum="100", inventory=[sword], short_description="the shopkeeper", gold=0, silver=0)
        room = _Room(id="room-1", contents={}, mobiles={"keeper": keeper})
        shop = self._build_shop()
        shop_registry = SimpleNamespace(find_by_keeper_vnum=lambda keeper_vnum: shop if str(keeper_vnum) == "100" else None)
        character = self._build_character()
        character.gold = 1
        character.level = 10

        payload = self._commands(room, shop_registry=shop_registry, weather_handler=SimpleNamespace(time_info=SimpleNamespace(hour=12))).do_buy(
            character,
            self._build_context("sword", room, character, "buy"),
        )

        self.assertEqual("You buy a steel sword for 96 silver.\r\n", payload["to_char"])
        self.assertEqual("Tester buys a steel sword.\r\n", payload["to_room"])
        self.assertEqual([], keeper.inventory)
        self.assertEqual(0, character.gold)
        self.assertEqual(4, character.silver)

    def test_buy_missing_item_uses_guard_payload(self):
        keeper = SimpleNamespace(id="mob-2", vnum="100", inventory=[], short_description="the shopkeeper", gold=0, silver=0)
        room = _Room(id="room-1", contents={}, mobiles={"keeper": keeper})
        shop = self._build_shop()
        shop_registry = SimpleNamespace(find_by_keeper_vnum=lambda keeper_vnum: shop if str(keeper_vnum) == "100" else None)
        character = self._build_character()
        character.context = {"reply_to": "previous"}

        payload = self._commands(room, shop_registry=shop_registry, weather_handler=SimpleNamespace(time_info=SimpleNamespace(hour=12))).do_buy(
            character,
            self._build_context("shield", room, character, "buy"),
        )

        self.assertEqual("I don't sell that -- try 'list'.\r\n", payload["to_char"])
        self.assertEqual("no_such_item", payload["blocked_key"])
        self.assertEqual(keeper.id, character.context["reply_to"])

    def test_sell_item_uses_payload_templates(self):
        blade = _Item(id="obj-12", vnum="202", name="blade iron", short_description="an iron blade", item_type="ITEM_WEAPON", level=5, cost=100, weight=1, extra_flags=0, timer=0)
        keeper = SimpleNamespace(id="mob-3", vnum="100", inventory=[], short_description="the shopkeeper", gold=1, silver=0)
        room = _Room(id="room-1", contents={}, mobiles={"keeper": keeper})
        shop = self._build_shop()
        shop_registry = SimpleNamespace(find_by_keeper_vnum=lambda keeper_vnum: shop if str(keeper_vnum) == "100" else None)
        character = self._build_character(blade)

        payload = self._commands(room, shop_registry=shop_registry, weather_handler=SimpleNamespace(time_info=SimpleNamespace(hour=12))).do_sell(
            character,
            self._build_context("blade", room, character, "sell"),
        )

        self.assertEqual("You sell an iron blade for 50 silver and 0 gold pieces.\r\n", payload["to_char"])
        self.assertEqual("Tester sells an iron blade.\r\n", payload["to_room"])
        self.assertEqual([], character.loot)
        self.assertEqual([blade], keeper.inventory)

    def test_sell_uninterested_uses_guard_payload(self):
        junk = _Item(id="obj-13", vnum="203", name="junk brass", short_description="a brass trinket", level=1, cost=10, weight=1, extra_flags=0, timer=0)
        keeper = SimpleNamespace(id="mob-4", vnum="100", inventory=[], short_description="the shopkeeper", gold=1, silver=0)
        room = _Room(id="room-1", contents={}, mobiles={"keeper": keeper})
        shop = self._build_shop()
        shop_registry = SimpleNamespace(find_by_keeper_vnum=lambda keeper_vnum: shop if str(keeper_vnum) == "100" else None)
        character = self._build_character(junk)

        payload = self._commands(room, shop_registry=shop_registry, weather_handler=SimpleNamespace(time_info=SimpleNamespace(hour=12))).do_sell(
            character,
            self._build_context("junk", room, character, "sell"),
        )

        self.assertEqual("the shopkeeper looks uninterested in a brass trinket.\r\n", payload["to_char"])
        self.assertEqual("looks_uninterested", payload["blocked_key"])

    def test_wear_item_uses_payload_templates(self):
        vest = _Item(
            id="obj-wear-1",
            name="vest leather",
            short_description="a leather vest",
            item_type="armor",
            wear_flags=1 << 0,
            level=5,
            weight=2,
            extra_flags=0,
            weapon_too_heavy=lambda _character: False,
            is_two_handed_weapon=lambda: False,
            weapon_skill_feedback_key=lambda _character: "",
            can_remove=lambda _item_flags: True,
        )
        room = _Room(id="room-1", contents={}, mobiles={})
        character = self._build_character(vest)
        character.level = 10

        payload = self._commands(room).do_wear(character, self._build_context("vest", room, character, "wear"))

        self.assertEqual("You wear a leather vest on your torso.\r\n", payload["to_char"])
        self.assertEqual("Tester wears a leather vest on their torso.\r\n", payload["to_room"])
        self.assertIs(character.equipped.torso, vest)
        self.assertNotIn(vest, character.loot)

    def test_wear_invalid_forced_slot_uses_guard_payload(self):
        vest = _Item(
            id="obj-wear-2",
            name="vest leather",
            short_description="a leather vest",
            item_type="armor",
            wear_flags=1 << 0,
            level=5,
            weight=2,
            extra_flags=0,
            weapon_too_heavy=lambda _character: False,
            is_two_handed_weapon=lambda: False,
            weapon_skill_feedback_key=lambda _character: "",
            can_remove=lambda _item_flags: True,
        )
        room = _Room(id="room-1", contents={}, mobiles={})
        character = self._build_character(vest)
        character.level = 10

        payload = self._commands(room).do_wear(character, self._build_context("vest head", room, character, "wear"))

        self.assertEqual("You can't wear that there.\r\n", payload["to_char"])
        self.assertEqual("invalid_target_there", payload["blocked_key"])
        self.assertIsNone(character.equipped.torso)
        self.assertIn(vest, character.loot)

    def test_wear_item_with_insufficient_level_uses_guard_payload(self):
        vest = _Item(
            id="obj-wear-3",
            name="vest leather",
            short_description="a leather vest",
            item_type="armor",
            wear_flags=1 << 0,
            level=15,
            weight=2,
            extra_flags=0,
            weapon_too_heavy=lambda _character: False,
            is_two_handed_weapon=lambda: False,
            weapon_skill_feedback_key=lambda _character: "",
            can_remove=lambda _item_flags: True,
        )
        room = _Room(id="room-1", contents={}, mobiles={})
        character = self._build_character(vest)
        character.level = 10

        payload = self._commands(room).do_wear(character, self._build_context("vest", room, character, "wear"))

        self.assertEqual("You must be level 15 to use this object.\r\n", payload["to_char"])
        self.assertEqual("Tester tries to use a leather vest, but is too inexperienced.\r\n", payload["to_room"])
        self.assertEqual("insufficient_level", payload["blocked_key"])
        self.assertIsNone(character.equipped.torso)

    def test_value_item_uses_payload_templates(self):
        blade = _Item(id="obj-value-1", vnum="301", name="blade iron", short_description="an iron blade", item_type="ITEM_WEAPON", level=5, cost=100, weight=1, extra_flags=0, timer=0)
        keeper = SimpleNamespace(id="mob-value-1", vnum="100", inventory=[], short_description="the shopkeeper", gold=1, silver=0)
        room = _Room(id="room-1", contents={}, mobiles={"keeper": keeper})
        shop = self._build_shop()
        shop_registry = SimpleNamespace(find_by_keeper_vnum=lambda keeper_vnum: shop if str(keeper_vnum) == "100" else None)
        character = self._build_character(blade)

        payload = self._commands(room, shop_registry=shop_registry, weather_handler=SimpleNamespace(time_info=SimpleNamespace(hour=12))).do_value(
            character,
            self._build_context("blade", room, character, "value"),
        )

        self.assertEqual("I'll give you 50 silver and 0 gold coins for an iron blade.\r\n", payload["to_char"])
        self.assertEqual(keeper.id, character.context["reply_to"])
        for name in ("value", "sell"):
            with self.subTest(command=name):
                character.context["reply_to"] = "previous"
                commands = self._commands(room, shop_registry=shop_registry,
                                          weather_handler=SimpleNamespace(time_info=SimpleNamespace(hour=12)))
                blocked = getattr(commands, "do_" + name)(
                    character, self._build_context("missing", room, character, name))
                self.assertEqual("target_missing", blocked["blocked_key"])
                self.assertEqual(keeper.id, character.context["reply_to"])

    def test_value_uninterested_uses_guard_payload(self):
        junk = _Item(id="obj-value-2", vnum="302", name="junk brass", short_description="a brass trinket", item_type="ITEM_TRASH", level=1, cost=10, weight=1, extra_flags=0, timer=0)
        keeper = SimpleNamespace(id="mob-value-2", vnum="100", inventory=[], short_description="the shopkeeper", gold=1, silver=0)
        room = _Room(id="room-1", contents={}, mobiles={"keeper": keeper})
        shop = self._build_shop()
        shop_registry = SimpleNamespace(find_by_keeper_vnum=lambda keeper_vnum: shop if str(keeper_vnum) == "100" else None)
        character = self._build_character(junk)

        payload = self._commands(room, shop_registry=shop_registry, weather_handler=SimpleNamespace(time_info=SimpleNamespace(hour=12))).do_value(
            character,
            self._build_context("junk", room, character, "value"),
        )

        self.assertEqual("the shopkeeper looks uninterested in a brass trinket.\r\n", payload["to_char"])
        self.assertEqual("looks_uninterested", payload["blocked_key"])

    def test_list_shop_inventory_uses_existing_stock_format(self):
        sword = _Item(id="obj-list-1", vnum="301", name="sword iron", short_description="an iron sword", item_type="ITEM_WEAPON", level=5, cost=100, weight=1, extra_flags=1)
        shield = _Item(id="obj-list-2", vnum="302", name="shield oak", short_description="an oak shield", item_type="ITEM_ARMOR", level=3, cost=80, weight=1, extra_flags=0)
        shield2 = _Item(id="obj-list-3", vnum="302", name="shield oak", short_description="an oak shield", item_type="ITEM_ARMOR", level=3, cost=80, weight=1, extra_flags=0)
        keeper = SimpleNamespace(id="mob-list-1", vnum="100", inventory=[sword, shield, shield2], short_description="the shopkeeper", gold=0, silver=0)
        room = _Room(id="room-1", contents={}, mobiles={"keeper": keeper})
        shop = self._build_shop()
        shop_registry = SimpleNamespace(find_by_keeper_vnum=lambda keeper_vnum: shop if str(keeper_vnum) == "100" else None)
        character = self._build_character()

        payload = self._commands(room, shop_registry=shop_registry, weather_handler=SimpleNamespace(time_info=SimpleNamespace(hour=12))).do_list(
            character,
            self._build_context("shield", room, character, "list"),
        )

        self.assertEqual("[Lv Price Qty] Item\r\n[ 3    96  2 ] an oak shield\r\n", payload["to_char"])

    def test_list_without_keeper_uses_guard_payload(self):
        room = _Room(id="room-1", contents={}, mobiles={})
        character = self._build_character()

        payload = self._commands(room).do_list(character, self._build_context("", room, character, "list"))

        self.assertEqual("You can't do that here.\r\n", payload["to_char"])
        self.assertEqual("shop_unavailable", payload["blocked_key"])

    def test_remove_item_uses_payload_templates(self):
        vest = _Item(
            id="obj-remove-1",
            name="vest leather",
            short_description="a leather vest",
            can_remove=lambda _item_flags: True,
        )
        room = _Room(id="room-1", contents={}, mobiles={})
        character = self._build_character()
        character.add_item(vest)
        Equipped.equip_item(character, vest, "torso")

        payload = self._commands(room).do_remove(character, self._build_context("vest", room, character, "remove"))

        self.assertEqual("You stop using a leather vest.\r\n", payload["to_char"])
        self.assertEqual("Tester stops using a leather vest.\r\n", payload["to_room"])
        self.assertIsNone(character.equipped.torso)
        self.assertIn(vest, character.loot)

    def test_remove_no_remove_uses_guard_payload(self):
        ring = _Item(
            id="obj-remove-2",
            name="ring cursed",
            short_description="a cursed ring",
            can_remove=lambda _item_flags: False,
        )
        room = _Room(id="room-1", contents={}, mobiles={})
        character = self._build_character()
        character.add_item(ring)
        Equipped.equip_item(character, ring, "finger1")

        payload = self._commands(room).do_remove(character, self._build_context("ring", room, character, "remove"))

        self.assertEqual("You can't remove a cursed ring.\r\n", payload["to_char"])
        self.assertEqual("no_remove", payload["blocked_key"])
        self.assertIs(character.equipped.finger1, ring)
        self.assertNotIn(ring, character.loot)

    def test_fill_uses_payload_templates(self):
        bottle = _Item(id="obj-fill-1", name="bottle glass", short_description="a glass bottle", item_type="drink container", value0="10", value1="0", value2="")
        fountain = _Item(id="obj-fill-2", name="fountain stone", short_description="a stone fountain", item_type="fountain", value0="100", value1="100", value2="water")
        room = _Room(id="room-1", contents={fountain.id: fountain}, mobiles={})
        character = self._build_character(bottle)

        payload = self._commands(room).do_fill(character, self._build_context("bottle fountain", room, character, "fill"))

        self.assertEqual("You fill a glass bottle with water from a stone fountain.\r\n", payload["to_char"])
        self.assertEqual("Tester fills a glass bottle with water from a stone fountain.\r\n", payload["to_room"])
        self.assertEqual("10", bottle.value1)
        self.assertEqual("water", bottle.value2)

    def test_fill_empty_source_uses_guard_payload(self):
        bottle = _Item(id="obj-fill-3", name="bottle glass", short_description="a glass bottle", item_type="drink container", value0="10", value1="0", value2="")
        skin = _Item(id="obj-fill-4", name="skin leather", short_description="a leather skin", item_type="drink container", value0="10", value1="0", value2="water")
        room = _Room(id="room-1", contents={}, mobiles={})
        character = self._build_character(bottle, skin)

        payload = self._commands(room).do_fill(character, self._build_context("bottle skin", room, character, "fill"))

        self.assertEqual("It is empty.\r\n", payload["to_char"])
        self.assertEqual("source_empty", payload["blocked_key"])
        self.assertEqual("0", bottle.value1)

    def test_pour_out_uses_payload_templates_and_clears_container(self):
        waterskin = _Item(
            id="obj-pour-1",
            name="waterskin leather",
            short_description="a leather waterskin",
            item_type="drink container",
            value0="10",
            value1="7",
            value2="water",
            value3="1",
        )
        room = _Room(id="room-1", contents={}, mobiles={})
        character = self._build_character(waterskin)

        payload = self._commands(room).do_pour(character, self._build_context("waterskin out", room, character, "pour"))

        self.assertEqual("You invert a leather waterskin, spilling water all over the ground.\r\n", payload["to_char"])
        self.assertEqual("Tester inverts a leather waterskin, spilling water all over the ground.\r\n", payload["to_room"])
        self.assertEqual("0", waterskin.value1)
        self.assertEqual("0", waterskin.value3)

    def test_pour_into_container_transfers_amount(self):
        source = _Item(
            id="obj-pour-2",
            name="waterskin leather",
            short_description="a leather waterskin",
            item_type="drink container",
            value0="10",
            value1="8",
            value2="water",
            value3="0",
        )
        target = _Item(
            id="obj-pour-3",
            name="bottle glass",
            short_description="a glass bottle",
            item_type="drink container",
            value0="5",
            value1="1",
            value2="water",
            value3="0",
        )
        room = _Room(id="room-1", contents={target.id: target}, mobiles={})
        character = self._build_character(source)

        payload = self._commands(room).do_pour(character, self._build_context("waterskin bottle", room, character, "pour"))

        self.assertEqual("You pour water from a leather waterskin into a glass bottle.\r\n", payload["to_char"])
        self.assertEqual("Tester pours water from a leather waterskin into a glass bottle.\r\n", payload["to_room"])
        self.assertEqual("4", source.value1)
        self.assertEqual("5", target.value1)

    def test_pour_for_victim_uses_held_container_messages(self):
        source = _Item(
            id="obj-pour-4",
            name="waterskin leather",
            short_description="a leather waterskin",
            item_type="drink container",
            value0="10",
            value1="8",
            value2="water",
            value3="0",
        )
        cup = _Item(
            id="obj-pour-5",
            name="cup tin",
            short_description="a tin cup",
            item_type="drink container",
            value0="4",
            value1="0",
            value2="",
            value3="0",
        )
        victim = self._build_character(name="Receiver")
        victim.add_item(cup)
        Equipped.equip_item(victim, cup, "held")
        room = _Room(id="room-1", contents={}, mobiles={}, characters={victim.id: victim})
        character = self._build_character(source)

        payload = self._commands(room).do_pour(character, self._build_context("waterskin receiver", room, character, "pour"))

        self.assertEqual("You pour some water for Receiver.\r\n", payload["to_char"])
        self.assertEqual("Tester pours you some water.\r\n", payload["to_victim"])
        self.assertEqual("Tester pours some water for Receiver.\r\n", payload["to_room"])
        self.assertIs(payload["victim"], victim)
        self.assertEqual("4", cup.value1)
        self.assertEqual("4", source.value1)

    def test_pour_missing_victim_container_uses_guard_payload(self):
        source = _Item(
            id="obj-pour-6",
            name="waterskin leather",
            short_description="a leather waterskin",
            item_type="drink container",
            value0="10",
            value1="8",
            value2="water",
            value3="0",
        )
        victim = self._build_character(name="Receiver")
        room = _Room(id="room-1", contents={}, mobiles={}, characters={victim.id: victim})
        character = self._build_character(source)

        payload = self._commands(room).do_pour(character, self._build_context("waterskin receiver", room, character, "pour"))

        self.assertEqual("They aren't holding anything.\r\n", payload["to_char"])
        self.assertEqual("target_container_missing", payload["blocked_key"])

    def test_give_item_uses_payload_templates(self):
        gem = _Item(id="obj-14", name="gem ruby", short_description="a ruby", weight=1)
        victim = self._build_character(name="Receiver")
        room = _Room(id="room-1", contents={}, mobiles={}, characters={victim.id: victim})
        character = self._build_character(gem)
        room.characters[character.id] = character

        payload = self._commands(room).do_give(character, self._build_context("gem receiver", room, character, "give"))

        self.assertEqual("You give a ruby to Receiver.\r\n", payload["to_char"])
        self.assertEqual("Tester gives a ruby to Receiver.\r\n", payload["to_room"])
        self.assertEqual("Tester gives you a ruby.\r\n", payload["to_victim"])
        self.assertEqual([], payload["targets"])
        self.assertIn(gem, victim.loot)
        self.assertNotIn(gem, character.loot)

    def test_give_to_keeper_uses_guard_payload(self):
        gem = _Item(id="obj-15", name="gem ruby", short_description="a ruby", weight=1)
        keeper = self._build_character(is_npc=True, name="Keeper")
        keeper.vnum = "100"
        room = _Room(id="room-1", contents={}, mobiles={"keeper": keeper}, characters={})
        shop = SimpleNamespace(keeper="100")
        shop_registry = SimpleNamespace(find_by_keeper_vnum=lambda keeper_vnum: shop if str(keeper_vnum) == "100" else None)
        character = self._build_character(gem)

        payload = self._commands(room, shop_registry=shop_registry).do_give(
            character,
            self._build_context("gem keeper", room, character, "give"),
        )

        self.assertEqual("Keeper tells you 'Sorry, you'll have to sell that.'\r\n", payload["to_char"])
        self.assertEqual("target_keeper", payload["blocked_key"])
        self.assertIn(gem, character.loot)

    def test_give_funds_uses_payload_templates(self):
        victim = self._build_character(name="Receiver")
        room = _Room(id="room-1", contents={}, mobiles={}, characters={victim.id: victim})
        character = self._build_character()
        character.silver = 75

        payload = self._commands(room).do_give(character, self._build_context("25 silver receiver", room, character, "give"))

        self.assertEqual("You give 25 silver to Receiver.\r\n", payload["to_char"])
        self.assertEqual("Tester gives Receiver some coins.\r\n", payload["to_room"])
        self.assertEqual("Tester gives you 25 silver.\r\n", payload["to_victim"])
        self.assertEqual([], payload["targets"])
        self.assertEqual(50, character.silver)
        self.assertEqual(25, victim.silver)

    def test_sacrifice_uses_payload_templates_for_room_message(self):
        watcher = self._build_character(name="Watcher")
        idol = _Item(
            id="obj-16",
            name="idol stone",
            short_description="a stone idol",
            item_type="treasure",
            level=4,
            cost=30,
        )
        room = _Room(id="room-1", contents={idol.id: idol}, mobiles={}, characters={watcher.id: watcher})
        character = self._build_character()

        payload = self._commands(room).do_sacrifice(character, self._build_context("idol", room, character, "sacrifice"))

        self.assertEqual("Mota gives you 12 silver coins for your sacrifice.\r\n", payload["to_char"])
        self.assertEqual("Tester sacrifices a stone idol to Mota.\r\n", payload["to_room"])
        self.assertEqual("Tester sends up a stone idol as a burnt offering.\r\n", payload["to_wiznet"])
        self.assertEqual([watcher], payload["targets"])
        self.assertNotIn(idol.id, room.contents)
        self.assertEqual(12, character.silver)

    def test_give_funds_insufficient_uses_guard_payload(self):
        victim = self._build_character(name="Receiver")
        room = _Room(id="room-1", contents={}, mobiles={}, characters={victim.id: victim})
        character = self._build_character()
        character.gold = 1

        payload = self._commands(room).do_give(character, self._build_context("2 gold receiver", room, character, "give"))

        self.assertEqual("You haven't got that much.\r\n", payload["to_char"])
        self.assertEqual("insufficient_funds", payload["blocked_key"])

    def test_give_silver_to_money_changer_returns_changed_funds(self):
        changer = self._build_character(is_npc=True, name="Changer", act=1)
        room = _Room(id="room-1", contents={}, mobiles={"changer": changer}, characters={})
        character = self._build_character()
        character.silver = 200

        payload = self._commands(room).do_give(character, self._build_context("200 silver changer", room, character, "give"))

        self.assertEqual(
            "You give 200 silver to Changer.\r\nChanger gives you 1 gold.\r\nChanger gives you 90 silver.\r\nChanger tells you 'Thank you, come again.'\r\n",
            payload["to_char"],
        )
        self.assertEqual(1, character.gold)
        self.assertEqual(90, character.silver)
        self.assertEqual(0, changer.gold)
        self.assertEqual(110, changer.silver)

    def test_unseen_giver_funds_changer_reserve_without_receiving_payout(self):
        actor = self._build_character(name="Giver")
        actor.gold = 2
        changer = self._build_character(is_npc=True, name="Changer", act=1)
        witness = self._build_character(name="Witness")
        room = _Room(id="room-1", contents={}, mobiles={"changer": changer}, characters={witness.id: witness})
        with patch.object(_CharacterApi, "can_see", side_effect=lambda observer, target, _room: (
                target is not actor or observer is actor)):
            payload = self._commands(room).do_give(actor, self._build_context("2 gold changer", room, actor, "give"))

        self.assertEqual((2, 190), (changer.gold, changer.silver))
        self.assertEqual((0, 0), (actor.gold, actor.silver))
        self.assertEqual("Someone gives Changer some coins.\r\n", payload["to_room"].for_recipient(witness.id))

    def test_give_preserves_large_silver_balances(self):
        receiver = self._build_character(name="Receiver")
        room = _Room(id="room-1", contents={}, characters={receiver.id: receiver})
        character = self._build_character()
        character.silver = 350
        self._commands(room).do_give(character, self._build_context("200 silver receiver", room, character, "give"))
        self.assertEqual((0, 150), (character.gold, character.silver))
        self.assertEqual((0, 200), (receiver.gold, receiver.silver))

    def test_money_changer_refunds_sub_gold_silver_and_pays_gold_in_silver(self):
        changer = self._build_character(is_npc=True, name="Changer", act=1)
        room = _Room(id="room-1", contents={}, mobiles={"changer": changer}, characters={})
        character = self._build_character()
        character.gold, character.silver = 2, 100
        commands = self._commands(room)

        refund = commands.do_give(character, self._build_context("100 silver changer", room, character, "give"))
        self.assertIn("Changer gives you 100 silver.", refund["to_char"])
        self.assertEqual((2, 100), (character.gold, character.silver))
        self.assertEqual(changer.id, character.context["reply_to"])

        exchange = commands.do_give(character, self._build_context("2 gold changer", room, character, "give"))
        self.assertIn("Changer gives you 190 silver.", exchange["to_char"])
        self.assertEqual((0, 290), (character.gold, character.silver))
        self.assertEqual((2, 0), (changer.gold, changer.silver))

    def test_give_silver_to_money_changer_with_too_little_returns_original_amount(self):
        changer = self._build_character(is_npc=True, name="Changer", act=1)
        room = _Room(id="room-1", contents={}, mobiles={"changer": changer}, characters={})
        character = self._build_character()
        character.silver = 50

        payload = self._commands(room).do_give(character, self._build_context("1 silver changer", room, character, "give"))

        self.assertEqual(
            "You give 1 silver to Changer.\r\nChanger tells you 'I'm sorry, you did not give me enough to change.'\r\nChanger gives you 1 silver.\r\n",
            payload["to_char"],
        )
        self.assertEqual(0, character.gold)
        self.assertEqual(50, character.silver)
        self.assertEqual(0, changer.gold)
        self.assertEqual(0, changer.silver)

    def test_quaff_uses_guards_and_casts_item_spells(self):
        class _SpellApiDouble:
            def __init__(self):
                self.calls = []

            def execute_lambdas(self, ctx):
                self.calls.append((ctx.spell.name, ctx.level, ctx.target))
                ctx.queue_payload({"to_char": f"{ctx.spell.name} fires.\r\n"})
                ctx.mark_performed()

            def start_offensive_combat(self, _ctx):
                return None

        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        potion = _Item(
            id="obj-potion",
            name="potion bubbling",
            short_description="a bubbling potion",
            item_type="potion",
            value0="17",
            value1=SimpleNamespace(name="heal", handler_id="spell.heal", target="CHAR_DEFENSIVE"),
            value2="",
            value3="",
            level=10,
            weight=1,
        )
        character = self._build_character(potion, level=20)
        spell_api = _SpellApiDouble()

        payload = self._commands(room, spell_api=spell_api).do_quaff(character, self._build_context("potion", room, character, "quaff"))

        self.assertEqual("You quaff a bubbling potion.\r\n", payload["payloads"][0]["to_char"])
        self.assertEqual(("heal", 17, character), spell_api.calls[0])
        self.assertEqual("heal fires.\r\n", payload["payloads"][1]["to_char"])
        self.assertNotIn(potion, character.loot)

    def test_recite_missing_target_uses_command_guard(self):
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        scroll = _Item(
            id="obj-scroll",
            name="scroll vellum",
            short_description="a vellum scroll",
            item_type="scroll",
            value0="15",
            value1=SimpleNamespace(name="heal", handler_id="spell.heal", target="CHAR_DEFENSIVE"),
            value2="",
            value3="",
            level=5,
            weight=1,
        )
        character = self._build_character(scroll, level=20)

        payload = self._commands(room).do_recite(character, self._build_context("scroll goblin", room, character, "recite"))

        self.assertEqual("You can't find it.\r\n", payload["to_char"])
        self.assertEqual("target_missing", payload["blocked_key"])
        self.assertIn(scroll, character.loot)

    def test_brandish_filters_targets_by_spell_target_and_breaks_staff(self):
        class _SpellApiDouble:
            def __init__(self):
                self.targets = []

            def execute_lambdas(self, ctx):
                self.targets.append(getattr(ctx.target, "name", ""))
                ctx.queue_payload({"to_char": f"spell hits {getattr(ctx.target, 'name', '')}.\r\n"})
                ctx.mark_performed()

            def start_offensive_combat(self, _ctx):
                return None

        actor = self._build_character(
            level=30,
            skills=[{"name": "staves", "level": 100}],
        )
        ally = self._build_character(name="Ally", level=30)
        enemy = self._build_character(name="Goblin", is_npc=True, level=20)
        room = _Room(id="room-1", contents={}, mobiles={enemy.id: enemy}, characters={ally.id: ally})
        staff = _Item(
            id="obj-staff",
            name="staff oak",
            short_description="an oak staff",
            item_type="staff",
            value0="20",
            value2="1",
            value3=SimpleNamespace(name="fireball", handler_id="spell.fireball", target="CHAR_OFFENSIVE"),
            level=10,
            weight=1,
        )
        actor.add_item(staff)
        Equipped.equip_item(actor, staff, "held")
        spell_api = _SpellApiDouble()
        skill_registry = SimpleNamespace(get_or_none=lambda **kwargs: SimpleNamespace(id=f"skill-{kwargs.get('name')}", name=kwargs.get("name")))

        with patch.object(sys.modules["interp.commands.Object"].random, "randint", return_value=1):
            payload = self._commands(room, skill_registry=skill_registry, spell_api=spell_api).do_brandish(
                actor,
                self._build_context("", room, actor, "brandish"),
            )

        self.assertEqual(["Goblin"], spell_api.targets)
        self.assertEqual(24, actor.wait)
        self.assertEqual("You brandish an oak staff.\r\n", payload["payloads"][0]["to_char"])
        self.assertEqual("Your an oak staff blazes bright and is gone.\r\n", payload["payloads"][-1]["to_char"])
        self.assertIsNone(actor.equipped.held)
        self.assertNotIn(staff, actor.loot)

    def test_zap_without_target_uses_no_argument_guard_before_item_checks(self):
        actor = self._build_character(level=20)
        wand = _Item(
            id="obj-wand",
            name="wand crystal",
            short_description="a crystal wand",
            item_type="wand",
            value0="20",
            value2="1",
            value3=SimpleNamespace(name="magic missile", handler_id="spell.magic_missile", target="CHAR_OFFENSIVE"),
            level=10,
            weight=1,
        )
        actor.add_item(wand)
        Equipped.equip_item(actor, wand, "held")
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})

        payload = self._commands(room).do_zap(actor, self._build_context("", room, actor, "zap"))

        self.assertEqual("Zap whom or what?\r\n", payload["to_char"])
        self.assertEqual("no_argument", payload["blocked_key"])

    def test_zap_casts_on_victim_and_breaks_wand(self):
        class _SpellApiDouble:
            def __init__(self):
                self.targets = []
                self.started = []

            def execute_lambdas(self, ctx):
                self.targets.append(getattr(ctx.target, "name", ""))
                ctx.queue_payload({"to_char": f"spell zaps {getattr(ctx.target, 'name', '')}.\r\n"})
                ctx.mark_performed()

            def start_offensive_combat(self, ctx):
                self.started.append(getattr(ctx.target, "name", ""))

        victim = self._build_character(name="Receiver", level=20)
        room = _Room(id="room-1", contents={}, mobiles={}, characters={victim.id: victim})
        actor = self._build_character(level=30, skills=[{"name": "wands", "level": 100}])
        wand = _Item(
            id="obj-wand-2",
            name="wand crystal",
            short_description="a crystal wand",
            item_type="wand",
            value0="22",
            value2="1",
            value3=SimpleNamespace(name="magic missile", handler_id="spell.magic_missile", target="CHAR_OFFENSIVE"),
            level=10,
            weight=1,
        )
        actor.add_item(wand)
        Equipped.equip_item(actor, wand, "held")
        spell_api = _SpellApiDouble()
        skill_registry = SimpleNamespace(get_or_none=lambda **kwargs: SimpleNamespace(id=f"skill-{kwargs.get('name')}", name=kwargs.get("name")))

        with patch.object(sys.modules["interp.commands.Object"].random, "randint", return_value=1):
            payload = self._commands(room, skill_registry=skill_registry, spell_api=spell_api).do_zap(
                actor,
                self._build_context("receiver", room, actor, "zap"),
            )

        self.assertEqual(["Receiver"], spell_api.targets)
        self.assertEqual([], spell_api.started)  # item spells use immediate retaliation, not the cast starter
        self.assertEqual("You zap Receiver with a crystal wand.\r\n", payload["payloads"][0]["to_char"])
        self.assertEqual("Tester zaps you with a crystal wand.\r\n", payload["payloads"][0]["to_victim"])
        self.assertEqual("Your a crystal wand explodes into fragments.\r\n", payload["payloads"][-1]["to_char"])
        self.assertIsNone(actor.equipped.held)
        self.assertNotIn(wand, actor.loot)

    def test_heal_without_argument_lists_healer_services(self):
        healer = self._build_character(is_npc=True, name="Healer", level=20, act=2)
        healer.short_description = "the healer"
        room = _Room(id="room-1", contents={}, mobiles={"healer": healer}, characters={})
        character = self._build_character()

        payload = self._commands(room).do_heal(character, self._build_context("", room, character, "heal"))

        self.assertIn("The healer says 'I offer the following spells:'", payload["to_char"])
        self.assertIn("light: cure light wounds", payload["to_char"])
        self.assertIn("Type heal <type> to be healed.", payload["to_char"])

    def test_heal_buys_spell_service_and_pays_healer(self):
        class _SpellApiDouble:
            def __init__(self):
                self.calls = []

            def execute_lambdas(self, ctx):
                self.calls.append((ctx.spell.name, ctx.level, getattr(ctx.target, "name", "")))
                ctx.mark_performed()

        healer = self._build_character(is_npc=True, name="Healer", level=30, act=2)
        healer.short_description = "the healer"
        room = _Room(id="room-1", contents={}, mobiles={"healer": healer}, characters={})
        character = self._build_character()
        character.gold = 10
        spell = SimpleNamespace(name="cure light", handler_id="spell.cure_light", target="CHAR_DEFENSIVE")
        spell_registry = SimpleNamespace(all_spells=lambda: [spell], get_or_none=lambda **_kwargs: None)
        spell_api = _SpellApiDouble()

        payload = self._commands(room, spell_registry=spell_registry, spell_api=spell_api).do_heal(
            character,
            self._build_context("light", room, character, "heal"),
        )

        self.assertEqual([("cure light", 30, "Tester")], spell_api.calls)
        self.assertEqual(0, character.gold)
        self.assertEqual(0, character.silver)
        self.assertEqual(10, healer.gold)
        self.assertEqual(0, healer.silver)
        self.assertEqual(12, character.status_flags.pulse_wait)
        self.assertEqual("The healer utters the words 'judicandus dies'.\r\n", payload["payloads"][0]["to_room"])

    def test_heal_mana_service_restores_mana_without_spell(self):
        healer = self._build_character(is_npc=True, name="Healer", level=30, act=2)
        healer.short_description = "the healer"
        room = _Room(id="room-1", contents={}, mobiles={"healer": healer}, characters={})
        character = self._build_character()
        character.gold = 10
        character.mana = 5
        character.max_mana = 50

        with patch.object(sys.modules["interp.commands.Object"].random, "randint", return_value=4):
            payload = self._commands(room).do_heal(character, self._build_context("mana", room, character, "heal"))

        self.assertEqual(23, character.mana)
        self.assertEqual(0, character.gold)
        self.assertEqual(10, healer.gold)
        self.assertEqual("A warm glow passes through you.\r\n", payload["payloads"][0]["to_char"])

    def test_heal_without_healer_uses_guard_payload(self):
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        character = self._build_character()

        payload = self._commands(room).do_heal(character, self._build_context("", room, character, "heal"))

        self.assertEqual("You can't do that here.\r\n", payload["to_char"])
        self.assertEqual("no_healer", payload["blocked_key"])

    def test_outfit_metadata_routes_to_object_handler(self):
        with open(COMMANDS_PATH, "r", encoding="utf-8") as handle:
            command = next(entry for entry in json.load(handle) if entry.get("name") == "outfit")

        self.assertEqual(["lambda ctx: ctx.player_handler().do_object_command(ctx.character, ctx)"], command["lambdas"])

    def test_outfit_rejects_graduates(self):
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        character = self._build_character(level=6)

        payload = self._commands(room).do_outfit(character, self._build_context("", room, character, "outfit"))

        self.assertEqual("Find it yourself!\r\n", payload["to_char"])
        self.assertIsNone(character.equipped.wielded)

    def test_outfit_equips_school_gear_without_replacing_occupied_slots(self):
        existing_vest = self._outfit_proto("existing", "9001", "vest old", "an old vest", "armor", 1 << 0)
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        character = self._build_character(level=5)
        character.equipped.torso = existing_vest
        prototypes = {
            "3716": self._outfit_proto("banner", "3716", "banner war", "a war banner", "light", 1 << 0),
            "3701": self._outfit_proto("dagger", "3701", "dagger sub", "a sub issue dagger", "weapon", 1 << 1),
            "3706": self._outfit_proto("helmet", "3706", "helmet sub", "a sub issue helmet", "armor", 1 << 4),
            "3704": self._outfit_proto("shield", "3704", "shield sub", "a sub issue shield", "armor", 1 << 3),
            "3703": self._outfit_proto("vest", "3703", "vest sub", "a sub issue vest", "armor", 1 << 0),
        }
        item_registry = SimpleNamespace(get_or_none=lambda **kwargs: prototypes.get(str(kwargs.get("vnum"))), all_items=lambda: prototypes.values())

        payload = self._commands(room, item_registry=item_registry).do_outfit(character, self._build_context("", room, character, "outfit"))

        self.assertEqual("You have been equipped by Mota.\r\n", payload["to_char"])
        self.assertEqual("banner war", character.equipped.light.name)
        self.assertEqual("dagger sub", character.equipped.wielded.name)
        self.assertEqual("helmet sub", character.equipped.head.name)
        self.assertEqual("shield sub", character.equipped.shield.name)
        self.assertIs(character.equipped.torso, existing_vest)
        self.assertFalse(any(getattr(item, "name", "") == "vest sub" for item in character.loot))

    def test_steal_metadata_routes_to_object_handler(self):
        with open(COMMANDS_PATH, "r", encoding="utf-8") as handle:
            command = next(entry for entry in json.load(handle) if entry.get("name") == "steal")

        self.assertEqual(["lambda ctx: ctx.player_handler().do_object_command(ctx.character, ctx)"], command["lambdas"])

    def test_steal_item_success_moves_item_from_victim(self):
        ring = _Item(id="obj-steal-1", name="ring silver", short_description="a silver ring", level=1, weight=1, extra_flags=0)
        victim = self._build_character(ring, name="Victim", level=10)
        room = _Room(id="room-1", contents={}, mobiles={}, characters={"victim": victim})
        character = self._build_character(name="Tester", level=10, skills=[{"name": "steal", "level": 100}])
        character.guild = "loner"
        skill_registry = SimpleNamespace(get_or_none=lambda **kwargs: SimpleNamespace(id="skill-steal", beats=24) if kwargs.get("name") == "steal" else None)

        with patch.object(sys.modules["interp.commands.Object"].random, "randint", return_value=1):
            payload = self._commands(room, skill_registry=skill_registry).do_steal(
                character,
                self._build_context("ring Victim", room, character, "steal"),
            )

        self.assertEqual("You pocket a silver ring.\r\n", payload["to_char"])
        self.assertIn(ring, character.loot)
        self.assertNotIn(ring, victim.loot)
        self.assertEqual(24, character.status_flags.pulse_wait)

    def test_steal_coins_success_transfers_money(self):
        victim = self._build_character(name="Victim", level=10)
        victim.gold = 60
        victim.silver = 120
        room = _Room(id="room-1", contents={}, mobiles={}, characters={"victim": victim})
        character = self._build_character(name="Tester", level=10, skills=[{"name": "steal", "level": 100}])
        character.guild = "loner"

        with patch.object(sys.modules["interp.commands.Object"].random, "randint", return_value=10):
            payload = self._commands(room).do_steal(
                character,
                self._build_context("coins Victim", room, character, "steal"),
            )

        self.assertEqual("Bingo!  You got 20 silver and 10 gold coins.\r\n", payload["to_char"])
        self.assertEqual(10, character.gold)
        self.assertEqual(20, character.silver)
        self.assertEqual(50, victim.gold)
        self.assertEqual(100, victim.silver)

    def test_failed_player_steal_marks_character_thief(self):
        victim = self._build_character(name="Victim", level=10)
        room = _Room(id="room-1", contents={}, mobiles={}, characters={"victim": victim})
        character = self._build_character(name="Tester", level=10, skills=[{"name": "steal", "level": 1}])

        with patch.object(sys.modules["interp.commands.Object"].random, "randint", side_effect=[100, 0]):
            payload = self._commands(room).do_steal(
                character,
                self._build_context("coins Victim", room, character, "steal"),
            )

        self.assertIn("Oops.\r\n", payload["payloads"][0]["to_char"])
        self.assertIn("*** You are now a THIEF!! ***\r\n", payload["payloads"][-1]["to_char"])
        self.assertEqual(1 << 25, character.status_flags.act)
        self.assertEqual("Tester tried to steal from you.\r\n", payload["payloads"][0]["to_victim"])

    def test_envenom_metadata_routes_to_object_handler(self):
        with open(COMMANDS_PATH, "r", encoding="utf-8") as handle:
            command = next(entry for entry in json.load(handle) if entry.get("name") == "envenom")

        self.assertEqual(["lambda ctx: ctx.player_handler().do_object_command(ctx.character, ctx)"], command["lambdas"])

    def test_envenom_food_success_marks_food_poisoned(self):
        bread = _Item(
            id="obj-envenom-food",
            name="bread loaf",
            short_description="a loaf of bread",
            item_type="ITEM_FOOD",
            value3="0",
            value4="0",
            level=1,
            weight=1,
            extra_flags=0,
        )
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        character = self._build_character(bread, level=10, skills=[{"name": "envenom", "level": 100}])

        with patch.object(sys.modules["interp.commands.Object"].random, "randint", return_value=1):
            payload = self._commands(room).do_envenom(
                character,
                self._build_context("bread", room, character, "envenom"),
            )

        self.assertEqual("You treat a loaf of bread with deadly poison.\r\n", payload["to_char"])
        self.assertEqual("1", bread.value3)
        self.assertEqual(24, character.status_flags.pulse_wait)

    def test_envenom_weapon_success_marks_weapon_poisoned(self):
        dagger = _Item(
            id="obj-envenom-weapon",
            name="dagger steel",
            short_description="a steel dagger",
            item_type="ITEM_WEAPON",
            damage_type="pierce",
            value3="pierce",
            value4="0",
            level=1,
            weight=1,
            extra_flags=0,
        )
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        character = self._build_character(dagger, level=10, skills=[{"name": "envenom", "level": 100}])

        with patch.object(sys.modules["interp.commands.Object"].random, "randint", return_value=1):
            payload = self._commands(room).do_envenom(
                character,
                self._build_context("dagger", room, character, "envenom"),
            )

        self.assertEqual("You coat a steel dagger with venom.\r\n", payload["to_char"])
        self.assertEqual("128", dagger.value4)
        self.assertEqual(24, character.status_flags.pulse_wait)

    def test_envenom_blunt_weapon_is_rejected(self):
        mace = _Item(
            id="obj-envenom-blunt",
            name="mace iron",
            short_description="an iron mace",
            item_type="ITEM_WEAPON",
            damage_type="bash",
            value3="bash",
            value4="0",
            level=1,
            weight=1,
            extra_flags=0,
        )
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        character = self._build_character(mace, level=10, skills=[{"name": "envenom", "level": 100}])

        payload = self._commands(room).do_envenom(character, self._build_context("mace", room, character, "envenom"))

        self.assertEqual("You can only envenom edged weapons.\r\n", payload["to_char"])
        self.assertEqual("0", mace.value4)

    def test_envenom_without_skill_is_rejected(self):
        bread = _Item(
            id="obj-envenom-no-skill",
            name="bread loaf",
            short_description="a loaf of bread",
            item_type="ITEM_FOOD",
            value3="0",
            value4="0",
            level=1,
            weight=1,
            extra_flags=0,
        )
        room = _Room(id="room-1", contents={}, mobiles={}, characters={})
        character = self._build_character(bread, level=10, skills=[{"name": "envenom", "level": 0}])

        payload = self._commands(room).do_envenom(character, self._build_context("bread", room, character, "envenom"))

        self.assertEqual("Are you crazy? You'd poison yourself!\r\n", payload["to_char"])
        self.assertEqual("0", bread.value3)
