from tests.support.runtime.world_updates import (
    AffectedBy,
    AsyncMock,
    Character,
    Effect,
    EffectUpdateHandler,
    EntityUpdateHandler,
    FightHandler,
    Item,
    ItemUpdateHandler,
    Mobile,
    Mock,
    Positions,
    Room,
    SimpleNamespace,
    UpdateHandler,
    UpdateHandlerActivePlayersFixture,
    asyncio,
    build_character_data,
    patch,
    unittest,
)


class TestUpdateHandlerActivePlayers(UpdateHandlerActivePlayersFixture, unittest.TestCase):
    def test_condition_notices_are_followed_by_one_prompt_after_all_messages(self):
        async def run_test():
            for hunger, thirst, expected in (
                    (1, 10, ['You are hungry.\r\n']),
                    (10, 1, ['You are thirsty.\r\n']),
                    (1, 1, ['You are thirsty.\r\n', 'You are hungry.\r\n']),
                    (10, 10, [])):
                with self.subTest(hunger=hunger, thirst=thirst):
                    active = Character.from_json(build_character_data('active_char'))
                    active.status_flags.hunger = hunger
                    active.status_flags.thirst = thirst
                    active.status_flags.drunk = 0
                    handler, registries, bus = self._handler([active])
                    room = registries.room_registry.get_or_none.return_value
                    area = registries.area_registry.get_or_none.return_value
                    events = []
                    bus.send_to_character.side_effect = lambda recipient, text: events.append(text)
                    bus.send_prompt.side_effect = lambda *args: events.append('prompt')

                    await handler.char_update()

                    self.assertEqual(expected + (['prompt'] if expected else []), events)
                    if expected:
                        bus.send_prompt.assert_awaited_once_with(active, area, room)
                    else:
                        bus.send_prompt.assert_not_awaited()

        asyncio.run(run_test())

    def test_update_handlers_resolve_shared_dependencies_through_injector(self):
        from injector import Injector, singleton

        injector = Injector()
        handlers = (UpdateHandler, EntityUpdateHandler, ItemUpdateHandler, EffectUpdateHandler)
        for handler_type in handlers:
            for dependency in handler_type.__init__.__annotations__.values():
                if dependency not in handlers:
                    injector.binder.bind(dependency, to=Mock(get=Mock(return_value=None)), scope=singleton)
        for handler_type in handlers:
            injector.binder.bind(handler_type, scope=singleton)

        update = injector.get(UpdateHandler)

        self.assertIs(update.entity_update_handler, injector.get(EntityUpdateHandler))
        self.assertIs(update.item_update_handler, injector.get(ItemUpdateHandler))
        self.assertIs(update.entity_update_handler.effect_update_handler,
                      update.item_update_handler.effect_update_handler)
        self.assertIs(update.fight_handler, update.entity_update_handler.fight_handler)

    def test_model_regeneration_caps_resources_and_requires_a_room(self):
        character = Character.from_json(build_character_data())
        handler, _, _ = self._handler([character])
        handler.entity_update_handler.rng.number_percent = Mock(return_value=100)
        for name, maximum in (("hit", "max_hit"), ("mana", "max_mana"), ("movement", "max_movement")):
            setattr(character, maximum, 100)
            setattr(character, name, 99)
        character.regenerate(None, handler.entity_update_handler.regeneration_context())
        self.assertEqual((99, 99, 99), (character.hit, character.mana, character.movement))
        character.regenerate(Room(), handler.entity_update_handler.regeneration_context())
        self.assertEqual((100, 100, 100), (character.hit, character.mana, character.movement))

    def test_character_condition_rules_and_disabled_conditions(self):
        character = Character.from_json(build_character_data())
        character.status_flags.hunger = 2
        character.status_flags.thirst = -1
        character.status_flags.drunk = 1
        character.character_race.size = "SIZE_LARGE"
        with patch("api.CharacterApi.CharacterApi.is_immortal", return_value=False):
            self.assertEqual(["You are sober.\r\n", "You are hungry.\r\n"], character.tick_conditions())
        self.assertEqual(-1, character.status_flags.thirst)
        character.gain_condition("hunger", 100)
        self.assertEqual(48, character.status_flags.hunger)
        character.level = 52
        self.assertEqual([], character.tick_conditions())
        self.assertEqual(48, character.status_flags.hunger)

    def test_room_item_traversal_preserves_locations_and_handles_cycles(self):
        room = Room()
        bag = SimpleNamespace(id="bag", contains=[])
        child = SimpleNamespace(id="child", contains=[bag])
        bag.contains.append(child)
        room.contents[bag.id] = bag
        room.characters["owner"] = SimpleNamespace(loot=[bag], equipped=None)
        self.assertEqual([bag, child], list(room.world_items()))
        location = room.locate_item(child)
        self.assertEqual("item_contains", location["kind"])
        self.assertIs(bag, location["parent"])
        self.assertIs(bag.contains, location["container"])
        self.assertIsNone(room.locate_item(object()))

    def test_item_timer_and_light_fuel_boundaries(self):
        for timer, expires, remaining in ((None, False, None), (-1, False, -1), (0, False, 0),
                                           (1, True, 0), (2, False, 1)):
            with self.subTest(timer=timer):
                item = SimpleNamespace(timer=timer)
                self.assertEqual(expires, Item.tick_timer(item))
                self.assertEqual(remaining, item.timer)
        for fuel, remaining in (("-1", None), ("0", None), ("1", 0), ("6", 5)):
            with self.subTest(fuel=fuel):
                item = SimpleNamespace(item_type="ITEM_LIGHT", value2=fuel)
                self.assertEqual(remaining, Item.burn_light(item))
                self.assertEqual(fuel if remaining is None else str(remaining), item.value2)

    def test_periodic_damage_uses_shared_damage_and_emits_consequences(self):
        handler, _, _ = self._handler([])
        fight = handler.fight_handler
        victim = Character.from_json(build_character_data())
        room = SimpleNamespace(players_in_room=lambda: [victim])
        fight._find_room_for_entity.return_value = room
        fight.damage.return_value = {"post_damage_actions": [{"to_char": "death notice"}]}
        fight.emit_round_payload = AsyncMock()
        asyncio.run(FightHandler.apply_periodic_damage(fight, victim, 5, dt="spell.poison", dam_type="DAM_POISON"))
        fight.damage.assert_called_once_with(victim, victim, 5, dt="spell.poison", dam_type="DAM_POISON", show=False)
        self.assertEqual({"to_char": "death notice"}, fight.emit_round_payload.await_args.args[1]["payloads"][-1])

    def test_regeneration_clamps_all_resources_without_rolling_for_full_resources(self):
        character = Character.from_json(build_character_data())
        for name in ("hit", "mana", "movement"):
            setattr(character, name, 100)
        character.hit_gain = Mock()
        character.mana_gain = Mock()
        character.move_gain = Mock()
        character.regenerate(None, None)
        self.assertEqual((30, 20, 20), (character.hit, character.mana, character.movement))
        for gain in (character.hit_gain, character.mana_gain, character.move_gain):
            gain.assert_not_called()

    def test_expiration_message_suppression_uses_next_same_type_nonpositive_duration(self):
        from item.EffectHandler import EffectHandler
        for durations, expected in (((0, 0), 1), ((0, 5), 1), ((0, -1), 0), ((0, 0, 0), 1)):
            with self.subTest(durations=durations):
                effects = [Effect(type="spell.bless", duration=duration, level=0) for duration in durations]
                entity = SimpleNamespace(effects=effects)
                handler = EffectHandler.__new__(EffectHandler)
                handler.remove_effect = Mock(side_effect=lambda target, effect: target.effects.remove(effect))
                result = handler.tick_effects(entity)
                self.assertEqual(expected, len(result.expired_effects))
                self.assertEqual(sum(duration == 0 for duration in durations), handler.remove_effect.call_count)

    def test_idle_timeout_uses_seconds_consistently(self):
        from datetime import datetime, timedelta
        from server.session.SessionHandler import SessionHandler
        handler = SessionHandler(max_idle_time=30)
        last_activity = datetime(2026, 10, 25, 12)
        session = SimpleNamespace(last_activity=last_activity)
        with patch("server.session.SessionHandler.datetime") as clock:
            for seconds, expected in ((29, False), (30, False), (31, True)):
                clock.now.return_value = last_activity + timedelta(seconds=seconds)
                self.assertEqual(expected, handler.is_session_idle(session))
        self.assertEqual(int(last_activity.timestamp()) + 30, handler.get_idle_timeout(session))

    def test_update_schedule_calls_extracted_handlers(self):
        handler, _, _ = self._handler([])
        handler.GameParametersEnum = SimpleNamespace(**{
            name: SimpleNamespace(value=10) for name in
            ("PULSE_AREA", "PULSE_TICK", "PULSE_MUSIC", "PULSE_MOBILE", "PULSE_VIOLENCE")})
        handler.area_handler.area_update = AsyncMock()
        handler.weather_handler.update = AsyncMock()
        handler.mobile_handler.mobile_update = AsyncMock()
        handler.fight_handler.violence_update = AsyncMock()
        handler.fight_handler.aggression_update = AsyncMock()
        handler.char_update = AsyncMock()
        handler.item_update_handler.update = AsyncMock()
        asyncio.run(handler.handle_updates())
        handler.item_update_handler.update.assert_awaited_once()
        handler.fight_handler.refresh_combat_registry_from_world.assert_called_once()
        handler.fight_handler.violence_update.assert_awaited_once()
        handler.fight_handler.aggression_update.assert_awaited_once()
        asyncio.run(handler.handle_updates())
        handler.item_update_handler.update.assert_awaited_once()
        handler.fight_handler.violence_update.assert_awaited_once()
        self.assertEqual(2, handler.fight_handler.aggression_update.await_count)

    def test_coincident_pulses_run_combat_before_tick_and_aggression_last(self):
        handler, _, bus = self._handler([])
        events = []
        handler.GameParametersEnum = SimpleNamespace(**{
            name: SimpleNamespace(value=value) for name, value in
            (("PULSE_AREA", 480), ("PULSE_MUSIC", 24), ("PULSE_MOBILE", 16),
             ("PULSE_VIOLENCE", 12), ("PULSE_TICK", 240))})
        handler.area_handler.area_update = AsyncMock(side_effect=lambda: events.append("area"))
        handler.mobile_handler.mobile_update = AsyncMock(side_effect=lambda: events.append("mobile"))
        handler.fight_handler.refresh_combat_registry_from_world.side_effect = lambda: events.append("refresh")
        handler.fight_handler.violence_update = AsyncMock(side_effect=lambda: events.append("violence"))
        handler.weather_handler.update = AsyncMock(side_effect=lambda: events.append("weather"))
        handler.char_update = AsyncMock(side_effect=lambda: events.append("characters"))
        handler.obj_update = AsyncMock(side_effect=lambda: events.append("objects"))
        handler.fight_handler.aggression_update = AsyncMock(side_effect=lambda: events.append("aggression"))
        recipient = SimpleNamespace(id="admin")
        handler.wiz_handler.wiznet_targets.return_value = [recipient]
        handler.wiz_handler.decorate_wiznet_text.return_value = "--> TICK!"
        bus.send_to_character.side_effect = lambda *args: events.append("tick notice")

        asyncio.run(handler.handle_updates())

        self.assertEqual(["area", "mobile", "refresh", "violence", "tick notice",
                          "weather", "characters", "objects", "aggression"], events)
        handler.wiz_handler.wiznet_targets.assert_called_once_with(None, flag_name="WIZ_TICKS")
        handler.wiz_handler.decorate_wiznet_text.assert_called_once_with(recipient, "TICK!")
        bus.send_to_character.assert_awaited_once_with("admin", bus.text_to_message("--> TICK!"))

    def test_pulse_cadence_and_tick_notice_only_on_due_ticks(self):
        handler, _, _ = self._handler([])
        periods = {"area": 480, "music": 24, "mobile": 16, "violence": 12, "point": 240}
        handler.GameParametersEnum = SimpleNamespace(**{
            "PULSE_" + ("TICK" if name == "point" else name.upper()): SimpleNamespace(value=value)
            for name, value in periods.items()})
        handler.area_handler.area_update = AsyncMock()
        handler.weather_handler.update = AsyncMock()
        handler.mobile_handler.mobile_update = AsyncMock()
        handler.fight_handler.violence_update = AsyncMock()
        handler.fight_handler.aggression_update = AsyncMock()
        handler.char_update = AsyncMock()
        handler.obj_update = AsyncMock()

        async def run_pulses():
            for pulse in range(481):
                await handler.handle_updates()
                for name, period in periods.items():
                    self.assertEqual(period - pulse % period, getattr(handler, "pulse_" + name))

        asyncio.run(run_pulses())

        self.assertEqual(2, handler.area_handler.area_update.call_count)
        self.assertEqual(31, handler.mobile_handler.mobile_update.await_count)
        self.assertEqual(41, handler.fight_handler.violence_update.await_count)
        self.assertEqual(3, handler.weather_handler.update.await_count)
        self.assertEqual(3, handler.char_update.await_count)
        self.assertEqual(3, handler.obj_update.await_count)
        self.assertEqual(3, handler.wiz_handler.wiznet_targets.call_count)
        self.assertEqual(481, handler.fight_handler.aggression_update.await_count)

    def test_obj_update_credits_shopkeepers_without_decay_messages(self):
        for equipped in (False, True):
            with self.subTest(equipped=equipped):
                handler, registries, bus, room, item = self._object_update_fixture()
                keeper = SimpleNamespace(vnum="100", silver=7, inventory=[] if equipped else [item],
                                         equipped=SimpleNamespace(floating=item) if equipped else None)
                if equipped:
                    item.wear_loc = 17
                room.mobiles["keeper"] = keeper
                registries.shop_registry.find_by_keeper_vnum.return_value = object()

                asyncio.run(handler.update())

                self.assertEqual(12, keeper.silver)
                self.assertEqual(0, item.timer)
                self.assertEqual([], keeper.inventory)
                if equipped:
                    self.assertIsNone(keeper.equipped.floating)
                registries.shop_registry.find_by_keeper_vnum.assert_called_once_with("100")
                bus.send_to_character.assert_not_awaited()
                bus.send_to_room.assert_not_awaited()
                asyncio.run(handler.update())
                self.assertEqual(12, keeper.silver)

    def test_obj_update_non_shop_npc_decay_is_silent_without_credit(self):
        handler, registries, bus, room, item = self._object_update_fixture()
        mob = SimpleNamespace(vnum="100", silver=7, inventory=[item], equipped=None)
        room.mobiles["mob"] = mob

        asyncio.run(handler.update())

        self.assertEqual(7, mob.silver)
        self.assertEqual([], mob.inventory)
        bus.send_to_room.assert_not_awaited()

    def test_obj_update_suppresses_all_nested_contents(self):
        for vnum, wear_flags in (("999", 0), (999, ""), (999, 1), (999, "A"), (123, 0)):
            with self.subTest(vnum=vnum, wear_flags=wear_flags):
                handler, registries, bus, room, item = self._object_update_fixture()
                pit = SimpleNamespace(id="pit", vnum=vnum, wear_flags=wear_flags, contains=[item], timer=0)
                room.contents[pit.id] = pit

                asyncio.run(handler.update())

                self.assertEqual([], pit.contains)
                self.assertIs(pit, room.contents["pit"])
                bus.send_to_room.assert_not_awaited()
                bus.send_to_character.assert_not_awaited()
                registries.shop_registry.find_by_keeper_vnum.assert_not_called()

    def test_obj_update_checks_immediate_container_inside_pit(self):
        handler, registries, bus, room, item = self._object_update_fixture()
        bag = SimpleNamespace(id="bag", vnum=123, wear_flags=1, contains=[item], timer=0)
        pit = SimpleNamespace(id="pit", vnum=999, wear_flags=0, contains=[bag], timer=0)
        room.contents[pit.id] = pit

        asyncio.run(handler.update())

        self.assertEqual([], bag.contains)
        bus.send_to_room.assert_not_awaited()

    def test_obj_update_player_inventory_and_room_decay_remain_visible(self):
        for carried in (False, True):
            with self.subTest(carried=carried):
                handler, registries, bus, room, item = self._object_update_fixture()
                player = SimpleNamespace(id="player", vnum="100", silver=7, loot=[item], equipped=None, character_attributes=None)
                if carried:
                    room.characters[player.id] = player
                else:
                    room.contents[item.id] = item
                registries.shop_registry.find_by_keeper_vnum.return_value = object()

                asyncio.run(handler.update())

                self.assertEqual(7, player.silver)
                registries.shop_registry.find_by_keeper_vnum.assert_not_called()
                if carried:
                    self.assertEqual([], player.loot)
                    bus.send_to_character.assert_awaited_once_with(
                        "player", "A trinket crumbles into dust.\r\n")
                    bus.send_to_room.assert_not_awaited()
                else:
                    self.assertEqual({}, room.contents)
                    bus.send_to_room.assert_awaited_once()

    def test_decay_messages_accept_collection_and_enum_item_types(self):
        expected = {"food": "$p decomposes.", "portal": "$p fades out of existence.",
                    "potion": "$p has evaporated from disuse.", "fountain": "$p dries up.",
                    "pc_corpse": "$p decays into dust.", "npc_corpse": "$p decays into dust."}
        for item_type, message in expected.items():
            enum_name = {"pc_corpse": "ITEM_CORPSE_PC", "npc_corpse": "ITEM_CORPSE_NPC"}.get(
                item_type, "ITEM_" + item_type.upper())
            for alias in (item_type, enum_name):
                with self.subTest(alias=alias):
                    self.assertEqual(message, Item.decay_message(SimpleNamespace(item_type=alias), None))
        flags = SimpleNamespace(ITEM_WEAR_FLOAT=SimpleNamespace(value=1))
        for contents, message in (([], "$p flickers and vanishes."),
                                  ([object()], "$p flickers and vanishes, spilling its contents on the floor.")):
            item = SimpleNamespace(item_type="container", wear_flags=1, contains=contents)
            self.assertEqual(message, Item.decay_message(item, flags))

    def test_pc_corpse_alias_preserves_contents_at_every_direct_ownership_location(self):
        for kind in ("room", "nested", "char_loot", "char_equipped", "mob_inventory", "mob_equipped"):
            with self.subTest(kind=kind):
                handler, registries, bus, room, corpse = self._object_update_fixture()
                corpse.item_type = "pc_corpse"  # collection vnum 11's actual type
                child = SimpleNamespace(id="treasure", timer=0, contains=[])
                corpse.contains = [child]
                if kind == "room":
                    room.contents[corpse.id] = corpse
                    destination = room.contents
                elif kind == "nested":
                    bag = SimpleNamespace(id="bag", timer=0, contains=[corpse])
                    room.contents[bag.id] = bag
                    destination = bag.contains
                else:
                    is_player = kind.startswith("char")
                    equipped = kind.endswith("equipped")
                    owner = SimpleNamespace(id="owner", vnum="100", loot=[], inventory=[], character_attributes=None,
                                            equipped=SimpleNamespace(held=corpse) if equipped else None)
                    destination = owner.loot if is_player else owner.inventory
                    if not equipped:
                        destination.append(corpse)
                    (room.characters if is_player else room.mobiles)[owner.id] = owner
                asyncio.run(handler.update())
                self.assertEqual([], corpse.contains)
                self.assertIn(child, destination.values() if isinstance(destination, dict) else destination)
                self.assertNotIn(corpse, destination.values() if isinstance(destination, dict) else destination)

    def test_floating_container_spills_to_room_and_excludes_wearer_from_room_notice(self):
        handler, registries, bus, room, item = self._object_update_fixture()
        child = SimpleNamespace(id="treasure", timer=0, contains=[])
        item.item_type, item.wear_loc, item.contains = "container", 17, [child]
        owner = SimpleNamespace(id="owner", loot=[], character_attributes=None, equipped=SimpleNamespace(floating=item, light=None))
        viewer = SimpleNamespace(id="viewer", character_attributes=None)
        room.characters[owner.id] = owner
        room.players_in_room = lambda: [owner, viewer]
        asyncio.run(handler.update())
        self.assertIs(child, room.contents[child.id])
        self.assertEqual([], owner.loot)
        self.assertIsNone(owner.equipped.floating)
        bus.send_to_character.assert_awaited_once()
        self.assertEqual([viewer], bus.send_to_room.await_args.args[1])

    def test_nested_effect_expiration_is_silent_but_still_ticks(self):
        for carried in (False, True):
            with self.subTest(carried=carried):
                handler, registries, bus, room, item = self._object_update_fixture()
                bag = SimpleNamespace(id="bag", timer=0, contains=[item])
                if carried:
                    room.characters["owner"] = SimpleNamespace(id="owner", loot=[bag], equipped=None)
                else:
                    room.contents[bag.id] = bag
                effects = handler.effect_update_handler
                effects.expired_messages = Mock(side_effect=lambda target, field: ["$p loses its glow."] if target is item else [])
                asyncio.run(handler.update())
                self.assertEqual(0, item.timer)
                self.assertEqual([], bag.contains)
                bus.send_to_character.assert_not_awaited()
                bus.send_to_room.assert_not_awaited()

    def test_silent_pit_expiration_still_preserves_pc_corpse_contents(self):
        handler, registries, bus, room, item = self._object_update_fixture()
        child = SimpleNamespace(id="child", timer=0, contains=[])
        item.item_type = "ITEM_CORPSE_PC"
        item.contains = [child]
        pit = SimpleNamespace(id="pit", vnum=999, wear_flags=0, contains=[item], timer=0)
        room.contents[pit.id] = pit

        asyncio.run(handler.update())

        self.assertEqual([child], pit.contains)
        self.assertEqual([], item.contains)
        bus.send_to_room.assert_not_awaited()

    def test_char_update_does_not_tick_offline_registry_characters(self):
        async def run_test():
            offline = Character.from_json(build_character_data("offline_char"))
            offline.status_flags.thirst = 1
            offline.status_flags.hunger = 1

            handler, registry_service, message_bus = self._handler([])
            registry_service.character_registry.all_characters.return_value = [offline]

            with patch("api.CharacterApi.CharacterApi.is_immortal", return_value=False):
                await handler.char_update()

            self.assertEqual(1, offline.status_flags.thirst)
            self.assertEqual(1, offline.status_flags.hunger)
            message_bus.send_to_character.assert_not_awaited()

        asyncio.run(run_test())

    def test_rom_player_regen_uses_stats_skills_conditions_class_and_room_rates(self):
        character = Character.from_json(build_character_data("active_char"))
        character.level = 20
        character.hit = 50
        character.max_hit = 100
        character.mana = 40
        character.max_mana = 100
        character.movement = 30
        character.max_movement = 100
        character.character_attributes.constitution = 16
        character.character_attributes.wisdom = 12
        character.character_attributes.intelligence = 14
        character.character_attributes.dexterity = 10
        character.character_attributes.position = Positions.POS_RESTING.value
        character.character_class.hp_max = 12
        character.character_class.mana_gain = False
        character.status_flags.hunger = 0
        character.status_flags.thirst = 20
        character.skills = [
            {"name": "fast healing", "level": 50},
            {"name": "meditation", "level": 50},
        ]
        room = SimpleNamespace(heal_rate=150, mana_rate=200)
        handler, _, _ = self._handler([character])
        handler.entity_update_handler.rng.number_percent = Mock(side_effect=[25, 25])

        with patch("skill.Ability.Ability.check_improve_by_name") as improve:
            self.assertEqual(10, character.hit_gain(room, handler.entity_update_handler.regeneration_context()))
            self.assertEqual(6, character.mana_gain(room, handler.entity_update_handler.regeneration_context()))
            self.assertEqual(18, character.move_gain(room, handler.entity_update_handler.regeneration_context()))

        self.assertEqual(
            [
                (character, "fast healing", True, 8),
                (character, "meditation", True, 8),
            ],
            [call.args for call in improve.call_args_list],
        )

    def test_rom_npc_regen_uses_level_position_and_affects(self):
        npc = Mobile.__new__(Mobile)
        npc.__dict__.update(
            level=10,
            hit=50,
            max_hit=100,
            mana=50,
            max_mana=100,
            movement=50,
            max_movement=100,
            position=Positions.POS_FIGHTING.value,
            status_flags=SimpleNamespace(
                affected_by=AffectedBy.AFF_REGENERATION.value | AffectedBy.AFF_SLOW.value
            ),
        )
        room = SimpleNamespace(heal_rate=100, mana_rate=100)
        handler, _, _ = self._handler([])

        with patch("api.CharacterApi.CharacterApi.is_npc", return_value=True):
            self.assertEqual(5, npc.hit_gain(room, handler.entity_update_handler.regeneration_context()))
            self.assertEqual(2, npc.mana_gain(room, handler.entity_update_handler.regeneration_context()))
            self.assertEqual(5, npc.move_gain(room, handler.entity_update_handler.regeneration_context()))

    def test_char_update_regenerates_before_condition_decay(self):
        async def run_test():
            active = Character.from_json(build_character_data("active_char"))
            active.hit = 25
            active.max_hit = 30
            active.status_flags.thirst = 1
            active.status_flags.hunger = 1
            handler, _, message_bus = self._handler([active])
            handler.entity_update_handler.rng.number_percent = Mock(return_value=100)

            with patch("api.CharacterApi.CharacterApi.is_immortal", return_value=False):
                await handler.char_update()

            self.assertEqual(27, active.hit)
            self.assertEqual(0, active.status_flags.thirst)
            self.assertEqual(0, active.status_flags.hunger)
            self.assertIn(
                ("active_char", "You are thirsty.\r\n"),
                [call.args for call in message_bus.send_to_character.await_args_list],
            )

        asyncio.run(run_test())

    def test_rom_light_source_burns_out_and_is_removed(self):
        async def run_test():
            active = Character.from_json(build_character_data("active_char"))
            viewer = Character.from_json(build_character_data("viewer_char"))
            lamp = SimpleNamespace(
                item_type="ITEM_LIGHT",
                value2="1",
                name="lamp",
                short_description="a brass lamp",
                display_name=lambda: "a brass lamp",
            )
            active.equipped.light = lamp
            active.loot = [lamp, lamp]
            room = SimpleNamespace(mobiles={},
                light=1,
                characters={"active_char": active, "viewer_char": viewer},
                players_in_room=lambda: [active, viewer],
                player_targets=lambda _: [viewer],
            )
            handler, _, message_bus = self._handler([active, viewer])

            with patch("api.CharacterApi.CharacterApi.positions", Positions, create=True), patch(
                    "util.LookupUtil.LookupUtil.object_visible", return_value=True):
                await handler.entity_update_handler.emit_character_tick(active, room, active.tick_light_source(room))

            self.assertEqual("0", lamp.value2)
            self.assertEqual(0, room.light)
            self.assertIsNone(active.equipped.light)
            self.assertEqual([], active.loot)
            handler.entity_update_handler.effect_update_handler.effect_handler.remove_item_effects.assert_called_once_with(active, lamp)
            self.assertEqual(
                [("viewer_char", "a brass lamp goes out.\r\n"),
                 ("active_char", "a brass lamp flickers and goes out.\r\n")],
                [call.args for call in message_bus.send_to_character.await_args_list],
            )

        asyncio.run(run_test())

    @patch("api.CharacterApi.CharacterApi.positions", Positions, create=True)
    @patch("api.CharacterApi.CharacterApi.can_see", return_value=True)
    def test_rom_poison_tick_sends_messages_and_applies_periodic_damage(self, _can_see):
        async def run_test():
            poisoned = Character.from_json(build_character_data("poisoned_char"))
            poisoned.name = "Tester"
            poisoned.hit = 20
            poisoned.status_flags.assign_bitfield("affected_by", AffectedBy.AFF_POISON.value)
            poisoned.effects = [
                Effect(type="spell.poison", level=20, duration=3, bitvector="AFF_POISON")
            ]
            viewer = Character.from_json(build_character_data("viewer_char"))
            room = SimpleNamespace(
                characters={"poisoned_char": poisoned, "viewer_char": viewer},
                mobiles={},
                player_targets=lambda actor: [ch for ch in (poisoned, viewer) if ch is not actor],
                is_room_dark=lambda: False,
                people=lambda: [poisoned, viewer],
            )
            handler, _, message_bus = self._handler([poisoned, viewer])
            handler.entity_update_handler.effect_update_handler.spell_registry.all_spells.return_value = [
                self._spell_payload(
                    "poison",
                    "spell.poison",
                    {
                        "toVictim": {"tick": "You shiver and suffer.\r\n"},
                        "toRoom": {"tick": "{victim} shivers and suffers.\r\n"},
                    },
                )
            ]

            await handler.entity_update_handler.effect_update_handler.tick_status_effects(poisoned, room)

            handler.fight_handler.apply_periodic_damage.assert_awaited_once_with(
                poisoned, 3, dt="spell.poison", dam_type="DAM_POISON")
            handler.fight_handler.raw_kill.assert_not_called()
            message_bus.send_to_character.assert_any_await("poisoned_char", "You shiver and suffer.\r\n")
            message_bus.send_to_character.assert_any_await("viewer_char", "Tester shivers and suffers.\r\n")

        asyncio.run(run_test())

    @patch("api.CharacterApi.CharacterApi.positions", Positions, create=True)
    @patch("api.CharacterApi.CharacterApi.can_see", return_value=True)
    def test_rom_plague_tick_spreads_and_drains_before_periodic_damage(self, _can_see):
        async def run_test():
            carrier = Character.from_json(build_character_data("carrier_char"))
            carrier.name = "Carrier"
            carrier.level = 30
            carrier.hit = 50
            carrier.mana = 20
            carrier.movement = 20
            carrier.status_flags.assign_bitfield("affected_by", AffectedBy.AFF_PLAGUE.value)
            carrier.effects = [
                Effect(type="spell.plague", level=10, duration=3, bitvector="AFF_PLAGUE")
            ]
            victim = Character.from_json(build_character_data("victim_char"))
            victim.name = "Victim"
            room = SimpleNamespace(
                characters={"carrier_char": carrier, "victim_char": victim},
                mobiles={},
                player_targets=lambda actor: [ch for ch in (carrier, victim) if ch is not actor],
                is_room_dark=lambda: False,
                people=lambda: [carrier, victim],
            )
            handler, _, message_bus = self._handler([carrier, victim])
            handler.entity_update_handler.effect_update_handler.spell_registry.all_spells.return_value = [
                self._spell_payload(
                    "plague",
                    "spell.plague",
                    {
                        "toVictim": {
                            "tick": "You writhe in agony from the plague.\r\n",
                            "spread": "You feel hot and feverish.\r\n",
                        },
                        "toRoom": {
                            "tick": "{victim} writhes in agony as plague sores erupt from {possessive} skin.\r\n",
                            "spread": "{victim} shivers and looks very ill.\r\n",
                        },
                    },
                )
            ]
            handler.entity_update_handler.rng.number_range = Mock(return_value=4)
            handler.entity_update_handler.rng.number_bits = Mock(return_value=0)

            def join_effect(target, effect):
                target.effects.append(effect)
                target.status_flags.assign_bitfield(
                    "affected_by",
                    target.status_flags.affected_by | AffectedBy.AFF_PLAGUE.value,
                )

            handler.entity_update_handler.effect_update_handler.effect_handler.affect_join.side_effect = join_effect

            with patch("api.CharacterApi.CharacterApi.is_immortal", return_value=False), \
                    patch("item.EffectUpdateHandler.EffectUtil.saves_spell", return_value=False) as save:
                await handler.entity_update_handler.effect_update_handler.tick_status_effects(carrier, room)
            self.assertEqual([carrier, victim], [call.args[1] for call in save.call_args_list])

            handler.fight_handler.apply_periodic_damage.assert_awaited_once_with(
                carrier, 3, dt="spell.plague", dam_type="DAM_DISEASE")
            self.assertEqual(17, carrier.mana)
            self.assertEqual(17, carrier.movement)
            self.assertTrue(victim.status_flags.affected_by & AffectedBy.AFF_PLAGUE.value)
            handler.entity_update_handler.effect_update_handler.effect_handler.affect_join.assert_called_once()
            self.assertEqual(
                [
                    ("victim_char", "Carrier writhes in agony as plague sores erupt from his skin.\r\n"),
                    ("carrier_char", "You writhe in agony from the plague.\r\n"),
                    ("carrier_char", "Victim shivers and looks very ill.\r\n"),
                    ("victim_char", "You feel hot and feverish.\r\n"),
                ],
                [call.args for call in message_bus.send_to_character.await_args_list],
            )

        asyncio.run(run_test())

    def test_rom_mortal_tick_applies_quiet_periodic_damage(self):
        async def run_test():
            character = Character.from_json(build_character_data("mortal_char"))
            character.hit = -6
            character.character_attributes.position = Positions.POS_MORTAL.value
            handler, _, message_bus = self._handler([character])

            await handler.entity_update_handler.effect_update_handler.tick_status_effects(character, SimpleNamespace())

            handler.fight_handler.apply_periodic_damage.assert_awaited_once_with(character, 1)
            message_bus.send_to_character.assert_not_awaited()
            message_bus.send_to_room.assert_not_awaited()

        asyncio.run(run_test())

    def test_tick_effects_sends_msg_off_and_ignores_placeholder_messages(self):
        async def run_test():
            active = Character.from_json(build_character_data("active_char"))
            armor = self._spell_payload(
                "armor",
                "spell.armor",
                {"toChar": {"msgOff": "You feel less armored.", "msgObj": ""}},
            )
            teleport = self._spell_payload(
                "teleport",
                "spell.teleport",
                {"toChar": {"msgOff": "!Teleport!", "msgObj": ""}},
            )
            expired = [
                SimpleNamespace(type="spell.armor"),
                SimpleNamespace(type="spell.teleport"),
            ]

            handler, registry_service, message_bus = self._handler([active])
            registry_service.spell_registry.all_spells.return_value = [armor, teleport]
            handler.entity_update_handler.effect_update_handler.effect_handler.tick_effects.return_value = SimpleNamespace(expired_effects=expired)

            await handler.entity_update_handler.effect_update_handler.tick_effects(active)

            message_bus.send_to_character.assert_awaited_once_with("active_char", "You feel less armored.\r\n")

        asyncio.run(run_test())

    def test_tick_item_effects_sends_msg_obj_to_holder(self):
        async def run_test():
            holder = SimpleNamespace(id="char_001")
            item = SimpleNamespace(id="item_001", name="sword", short_description="a bright sword")
            spell = self._spell_payload(
                "bless",
                "spell.bless",
                {"toChar": {"msgOff": "", "msgObj": "$p's holy aura fades."}},
            )

            handler, registry_service, message_bus = self._handler([])
            registry_service.spell_registry.all_spells.return_value = [spell]
            handler.entity_update_handler.effect_update_handler.effect_handler.tick_effects.return_value = SimpleNamespace(expired_effects=[SimpleNamespace(type="spell.bless")])
            handler.item_update_handler._locate_item = Mock(return_value={"kind": "char_loot", "parent": holder, "room": None})

            await handler.item_update_handler.tick_effects(item)

            message_bus.send_to_character.assert_awaited_once_with("char_001", "a bright sword's holy aura fades.\r\n")

        asyncio.run(run_test())

    def test_char_update_ticks_active_session_characters(self):
        async def run_test():
            active = Character.from_json(build_character_data("active_char"))
            active.status_flags.thirst = 1
            active.status_flags.hunger = 1

            handler, _, message_bus = self._handler([active])

            with patch("api.CharacterApi.CharacterApi.is_immortal", return_value=False):
                await handler.char_update()

            self.assertEqual(0, active.status_flags.thirst)
            self.assertEqual(0, active.status_flags.hunger)
            self.assertEqual(
                [
                    ("active_char", "You are thirsty.\r\n"),
                    ("active_char", "You are hungry.\r\n"),
                ],
                [call.args for call in message_bus.send_to_character.await_args_list],
            )

        asyncio.run(run_test())
