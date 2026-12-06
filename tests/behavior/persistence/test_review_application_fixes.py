from tests.support.runtime.runtime import (
    Area,
    AsyncMock,
    AuthenticationService,
    Character,
    CharacterRegistry,
    CharacterService,
    CommandAccess,
    CommandExecutor,
    Communications,
    ConnectionHandler,
    Context,
    DeniedCharacterFixture,
    Effect,
    FrozenInputFixture,
    GroupTellFixture,
    InGameNote,
    Mobile,
    Mock,
    NS,
    NoteCursorAndRoomFixture,
    NoteHandler,
    QuitPersistenceFixture,
    ROOT,
    RegenerationContext,
    Room,
    RoomService,
    SessionStatus,
    asyncio,
    build_character_data,
    deepcopy,
    json,
    load_collections,
    patch,
    requests,
    threading,
    unittest,
)


class QuitPersistenceTests(QuitPersistenceFixture, unittest.IsolatedAsyncioTestCase):
    async def test_departure_notice_is_followed_by_one_observer_prompt(self):
        _, follower = self.add_companions()
        self.service.save_character_async = AsyncMock(return_value=True)
        events = []

        async def send(recipient, text):
            if recipient == follower.id:
                events.append(text)
            return True

        async def prompt(character, area, room):
            self.assertIs(character, follower)
            self.assertIs(room, self.room)
            events.append('prompt')

        self.handler.message_bus.send_to_character.side_effect = send
        self.handler.message_bus.send_prompt.side_effect = prompt
        await self.handler.do_quit(self.actor, self.context('quit'))
        self.assertEqual(2, len(events))
        self.assertIn('has left the game.', events[0])
        self.assertEqual('prompt', events[1])
        self.handler.message_bus.send_prompt.assert_awaited_once()

    async def test_quit_persists_final_currency_and_notes_before_disconnect(self):
        self.actor.gold = 314
        self.actor.mark_note_read(0, 123)
        context = self.context('quit')
        snapshots = []

        def persist(_url, *, json, timeout):
            snapshots.append(deepcopy(json))
            self.assertNotIn(self.actor.id, self.room.characters)
            self.assertFalse(self.sessions.get_playing_sessions())
            return Mock()

        with patch('player.CharacterService.requests.put', side_effect=persist):
            await self.handler.do_quit(self.actor, context)
        restored = Character.from_json(json.loads(json.dumps(snapshots[0])))
        self.assertEqual(314, restored.gold)
        self.assertEqual(123, restored.note_read_stamp(0))
        self.assertNotIn(self.actor.id, self.room.characters)
        self.assertNotIn(self.actor.id, self.registry.playing)
        context.conn.close.assert_awaited_once()

    async def test_failed_final_save_keeps_character_playing_and_renders_content_message(self):
        pet, follower = self.add_companions()
        furniture = NS(id='chair')
        self.room.add_item_to_room(furniture)
        self.actor.on = furniture
        area = Area(author='ROM', name='Test', id=self.room.area_id)
        self.room.bind_area(area)
        self.room.light = 1
        entry = Mock()
        context = self.context('quit')
        with patch('player.CharacterService.requests.put', side_effect=requests.Timeout), \
                patch('game.Equipped.Equipped.light_contribution', return_value=1), \
                patch.object(Room, '_entry_handler', entry):
            await self.handler.do_quit(self.actor, context)
        self.assertIs(self.room.characters[self.actor.id], self.actor)
        self.assertIs(self.actor.on, furniture)
        self.assertEqual(2, area.number_of_players)
        self.assertEqual(1, self.room.light)
        entry.assert_not_called()
        self.assertIs(self.registry.playing[self.actor.id], self.actor)
        self.assertIs(self.actor.pet, pet)
        self.assertIs(self.room.mobiles[pet.id], pet)
        for companion in (pet, follower):
            self.assertIs(companion.master, self.actor)
            self.assertIs(companion.leader, self.actor)
        self.assertTrue(self.session.is_playing())
        self.assertNotIn('quitting', self.session.metadata)
        context.conn.close.assert_not_awaited()
        expected = context.command.render_message('to_char', 'unsaved') + '\r\n'
        self.handler.message_bus.send_to_character.assert_awaited_once_with(self.actor.id, expected)

    async def test_failed_quit_does_not_restore_furniture_removed_during_save(self):
        furniture = NS(id='chair')
        self.room.add_item_to_room(furniture)
        self.actor.on = furniture

        async def save(character):
            self.room.remove_item_from_room(furniture)
            self.room.add_item_to_room(NS(id=furniture.id))
            return False

        self.service.save_character_async = save
        await self.handler.do_quit(self.actor, self.context('quit'))
        self.assertIs(self.room.characters[self.actor.id], self.actor)
        self.assertIsNone(self.actor.on)

    async def test_successful_quit_extracts_pet_and_releases_followers(self):
        pet, follower = self.add_companions()
        resting = self.enums.get('positions').POS_RESTING.value
        self.actor.set_position(resting)
        context = self.context('quit')
        self.service.save_character_async = AsyncMock(return_value=True)
        await self.handler.do_quit(self.actor, context)
        self.assertIsNone(self.actor.pet)
        self.assertNotIn(pet.id, self.room.mobiles)
        self.assertIsNone(self.registry.get_or_none(id=pet.id))
        self.assertIs(self.room.characters[follower.id], follower)
        for companion in (pet, follower):
            self.assertIsNone(companion.master)
            self.assertIsNone(companion.leader)
        self.assertNotIn('reply_to', follower.context)
        self.assertIs(self.registry.get(id=self.actor.id), self.actor)
        self.assertEqual(resting, self.actor.character_attributes.position)
        context.conn.close.assert_awaited_once()

    async def test_paid_pet_survives_quit_and_fresh_authentication(self):
        from tests.support.runtime.runtime_factories import RuntimeFactoryFixture

        pet, _ = self.add_companions(pet_name='Whiskers', cost=25)
        items = RuntimeFactoryFixture()
        bag, gem, ring = (items.item(name) for name in ('pet-bag', 'pet-gem', 'pet-ring'))
        bag.vnum, gem.vnum, ring.vnum = '100', '101', '102'
        bag.area_id, gem.area_id, ring.area_id = 'bag-area', 'gem-area', 'ring-area'
        bag.extra_flags, gem.extra_flags, ring.extra_flags = 'A', 'B', 'C'
        bag.contains.append(gem)
        pet.add_item(bag)
        pet.equip_item(ring, 'finger1')
        pet.hit = 4
        pet.mana = 2
        pet.gold = 2
        pet.status_flags.pulse_wait = 3
        pet.fighting = self.actor
        pet.set_position(self.enums.get('positions').POS_FIGHTING.value)
        self.handler.entity_extractor.fight_handler.effect_handler.affect_to_char(
            pet, Effect(type='spell.bless', where='TO_AFFECTS', location='APPLY_HITROLL', modifier=2, duration=3))
        account = NS(account_name='tester', player_character_list=[self.actor.id])
        records = []

        def persist(_url, *, json, timeout):
            records.append(deepcopy(json))
            return Mock(json=lambda: deepcopy(json))

        with patch('player.CharacterService.requests.put', side_effect=persist):
            await self.handler.do_quit(self.actor, self.context('quit'))

        self.assertIsNone(self.actor.pet)
        self.assertNotIn(pet.id, self.room.mobiles)
        loaded = self.service._build_fetch_item(json.loads(json.dumps(records[0])))
        self.assertEqual(records[0]['pet'], self.actor.saved_pet)
        self.assertEqual(25, 100 * (10 - loaded.gold) + 5 - loaded.silver)
        self.assertNotIn('master', records[0]['pet'])
        self.assertNotIn('fighting', records[0]['pet'])

        legacy_record = deepcopy(records[0])
        legacy_items = [legacy_record['pet']['inventory'][0],
                        legacy_record['pet']['inventory'][0]['contains'][0],
                        legacy_record['pet']['equipped']['finger1']]
        for item in legacy_items:
            item.pop('areaId')
            item.pop('extraFlags')
        legacy = self.service._build_fetch_item(legacy_record)
        prototypes = {
            '100': NS(area_id='prototype-area', extra_flags='D'),
            '102': NS(area_id='prototype-ring', extra_flags='E'),
        }
        for label, source in [('cache', self.actor), ('HTTP', loaded), ('legacy HTTP', legacy)]:
            with self.subTest(source=label):
                registry = CharacterRegistry()
                registry.register(source)
                auth = AuthenticationService(NS(get=lambda **_: account), registry)
                connection = NS(send_message=AsyncMock())
                session = self.sessions.create_session('fresh')
                ok, _, authenticated = await auth.authenticate_with_payload(
                    connection, session, {'accountId': source.account_id, 'characterId': source.id})
                self.assertTrue(ok)
                self.assertIs(authenticated, source)
                handler = ConnectionHandler.__new__(ConnectionHandler)
                handler.registry_service = NS(character_registry=registry, item_registry=NS(
                    get_or_none=lambda *, vnum: prototypes.get(vnum)))
                handler._enter_world(authenticated, self.room)
                restored = authenticated.pet
                self.assertIsNot(restored, pet)
                self.assertIs(restored.master, authenticated)
                self.assertIs(restored.leader, authenticated)
                self.assertIs(self.room.mobiles[pet.id], restored)
                self.assertIs(registry.get(id=pet.id), restored)
                self.assertEqual(('pet Whiskers', 4, 2, 2), (restored.name, restored.hit, restored.mana, restored.gold))
                self.assertEqual(3, restored.effects[0].duration)
                self.assertEqual(2, restored.hit_roll)
                self.assertEqual(self.enums.get('positions').POS_STANDING.value, restored.character_attributes.position)
                self.assertEqual(0, restored.status_flags.pulse_wait)
                self.assertIsNone(restored.fighting)
                self.assertIsNone(authenticated.saved_pet)
                restored_bag, = restored.inventory
                restored_gem, = restored_bag.contains
                restored_ring = restored.equipped.finger1
                self.assertEqual((bag.id, gem.id, ring.id), (restored_bag.id, restored_gem.id, restored_ring.id))
                self.assertIs(restored, restored_ring._effect_wearer)
                expected = [('bag-area', 'A'), ('gem-area', 'B'), ('ring-area', 'C')]
                if source is legacy:
                    expected = [('prototype-area', 'D'), (self.room.area_id, '0'), ('prototype-ring', 'E')]
                self.assertEqual(expected, [(item.area_id, item.extra_flags)
                                            for item in (restored_bag, restored_gem, restored_ring)])
                self.room.remove_mobile_from_room(restored)
                self.room.remove_player_from_room(authenticated)

    async def test_quit_clears_snapshot_for_distant_pet(self):
        pet, _ = self.add_companions()
        distant_room = Room(id='distant', area_id=self.room.area_id)
        self.room.remove_mobile_from_room(pet)
        distant_room.add_mobile_to_room(pet)
        self.rooms.all_rooms = lambda: [self.room, distant_room]
        self.rooms.get_or_none = lambda *, id: next(
            (room for room in self.rooms.all_rooms() if room.id == id), None)

        with patch('player.CharacterService.requests.put') as put:
            await self.handler.do_quit(self.actor, self.context('quit'))

        self.assertIsNone(put.call_args.kwargs['json']['pet'])
        self.assertIsNone(self.actor.saved_pet)
        self.assertNotIn(pet.id, distant_room.mobiles)

    async def test_quit_preserves_live_pet_if_service_drops_snapshot(self):
        pet, _ = self.add_companions()
        context = self.context('quit')
        with patch('player.CharacterService.requests.put', return_value=Mock(json=lambda: {})):
            await self.handler.do_quit(self.actor, context)

        self.assertIs(self.actor.pet, pet)
        self.assertIs(self.room.mobiles[pet.id], pet)
        self.assertIs(self.room.characters[self.actor.id], self.actor)
        self.assertTrue(self.session.is_playing())
        context.conn.close.assert_not_awaited()

    async def test_blocked_quit_never_submits_a_save(self):
        self.actor.character_attributes.position = self.enums.get('positions').POS_FIGHTING.value
        with patch.object(self.service, 'queue_save_character') as save:
            await self.handler.do_quit(self.actor, self.context('quit'))
        save.assert_not_called()
        self.assertIn(self.actor.id, self.room.characters)

    async def test_slow_save_yields_while_character_is_excluded_from_world_updates(self):
        entered, release = threading.Event(), threading.Event()
        context = self.context('quit')

        def persist(*args, **kwargs):
            entered.set()
            if not release.wait(2):
                raise requests.Timeout('test release timed out')
            return Mock()

        with patch('player.CharacterService.requests.put', side_effect=persist):
            task = asyncio.create_task(self.handler.do_quit(self.actor, context))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                self.assertFalse(task.done())
                self.assertNotIn(self.actor.id, self.room.characters)
                self.assertNotIn(self.actor.id, self.registry.playing)
                self.assertFalse(self.sessions.get_playing_sessions())
                self.assertTrue(self.session.metadata['quitting'])
            finally:
                release.set()
            await asyncio.wait_for(task, 2)
        context.conn.close.assert_awaited_once()
        self.assertNotIn(self.actor.id, self.registry.playing)
        self.assertNotIn('quitting', self.session.metadata)

    async def test_cancelling_quit_keeps_world_ownership_and_does_not_cancel_save(self):
        entered, release, completed = threading.Event(), threading.Event(), threading.Event()
        context = self.context('quit')

        def persist(*args, **kwargs):
            entered.set()
            if not release.wait(2):
                raise requests.Timeout('test release timed out')
            completed.set()
            return Mock()

        with patch('player.CharacterService.requests.put', side_effect=persist):
            task = asyncio.create_task(self.handler.do_quit(self.actor, context))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertIn(self.actor.id, self.room.characters)
                self.assertTrue(self.session.is_playing())
                self.assertNotIn('quitting', self.session.metadata)
                context.conn.close.assert_not_awaited()
            finally:
                release.set()
                self.assertTrue(await asyncio.to_thread(completed.wait, 1))

    async def test_closed_connection_does_not_emit_farewells_after_successful_save(self):
        context = self.context('quit')

        async def save(_character):
            context.conn.is_closed = lambda: True
            return True

        self.service.save_character_async = save
        await self.handler.do_quit(self.actor, context)
        self.assertNotIn(self.actor.id, self.room.characters)
        self.assertNotIn(self.actor.id, self.registry.playing)
        self.handler.message_bus.send_to_character.assert_not_awaited()

    async def test_quit_uses_current_room_even_with_a_stale_command_context(self):
        destination = Room(id='destination', area_id=self.room.area_id)
        context = self.context('quit')

        self.room.remove_player_from_room(self.actor)
        self.actor.room_id = destination.id
        destination.add_player_to_room(self.actor)
        self.service.save_character_async = AsyncMock(return_value=True)
        self.rooms.get_or_none = lambda **kw: destination
        self.rooms.all_rooms = lambda: [self.room, destination]
        await self.handler.do_quit(self.actor, context)
        self.assertFalse(destination.characters)
        context.conn.close.assert_awaited_once()

class DeniedCharacterTests(DeniedCharacterFixture, unittest.IsolatedAsyncioTestCase):
    async def test_denial_survives_save_load_and_rejects_offline_admission(self):
        self.room.remove_player_from_room(self.actor)
        self.actor.status_flags.set_flag('act', self.enums.get('playerActBits').PLR_DENY)
        restored = Character.from_json(json.loads(json.dumps(CharacterService._serialize_character(self.actor))))
        connection, session = self.connection('new')
        self.assertIsNone(await self.handler._attach_character(restored, session, connection))
        self.assertIsNone(session.character)
        self.assertNotEqual(SessionStatus.PLAYING, session.status)
        self.assertFalse(self.registry.playing)
        self.assertFalse(self.account.current_characters)
        self.assertIsNone(self.manager.get_connection_by_character(restored.id))
        connection.close.assert_awaited_once()

    async def test_denial_logs_the_rejection_reason_without_authentication_payload(self):
        self.actor.status_flags.set_flag('act', self.enums.get('playerActBits').PLR_DENY)
        self.handler.logger = Mock()
        connection, session = self.connection('rejected')
        await self.handler._attach_character(self.actor, session, connection)
        self.handler.logger.warning.assert_called_once_with(
            'Login rejected for character %s on session %s: %s',
            self.actor.name, session.session_id, 'You are denied access to this character.')

    async def test_rejection_is_terminal_and_printed_once_even_if_admission_is_reentered(self):
        deny = self.enums.get('playerActBits').PLR_DENY
        self.actor.status_flags.set_flag('act', deny)
        connection, session = self.connection('rejected')

        async def send(*args):
            # Simulate another admission path running while transport yields.
            self.actor.status_flags.unset_flag('act', deny)
            self.assertIsNone(await self.handler._nanny(self.actor, session, connection))

        connection.send_text.side_effect = send
        self.assertIsNone(await self.handler._attach_character(self.actor, session, connection))
        self.assertIsNone(await self.handler._attach_character(self.actor, session, connection))
        connection.send_text.assert_awaited_once()
        connection.close.assert_awaited_once()
        self.assertEqual(SessionStatus.DISCONNECTING, session.status)
        self.assertIsNone(session.character)
        self.assertFalse(self.registry.playing)

    async def test_denied_telnet_login_prints_once_closes_and_never_enters_game_loop(self):
        self.room.remove_player_from_room(self.actor)
        self.actor.status_flags.set_flag('act', self.enums.get('playerActBits').PLR_DENY)
        self.registry.register(self.actor)
        self.account.account_name = 'review-account'
        self.account.player_character_list = [self.actor.id]
        self.handler.auth_service = AuthenticationService(
            self.handler.registry_service.player_registry, self.registry)
        self.handler._peer_denied = Mock(return_value=False)
        self.handler._game_loop = AsyncMock()
        reader = Mock(at_eof=Mock(return_value=False), readline=AsyncMock(return_value=(
            'logon ' + json.dumps({'accountId': self.actor.account_id, 'characterId': self.actor.id}) + '\r\n'
        ).encode()))
        writer = Mock(is_closing=Mock(return_value=False), drain=AsyncMock(), wait_closed=AsyncMock(),
                      get_extra_info=Mock(return_value=('local', 1234)))
        writer.close.side_effect = lambda: setattr(writer.is_closing, 'return_value', True)
        await self.handler.handle_new_connection(reader, writer)
        wire = b''.join(call.args[0] for call in writer.write.call_args_list)
        self.assertEqual(1, wire.count(b'You are denied access to this character.'))
        self.handler._game_loop.assert_not_awaited()
        self.handler.room_handler.print_room.assert_not_called()
        self.assertFalse(self.room.characters)
        self.assertFalse(self.registry.playing)
        self.assertFalse(self.account.current_characters)
        self.assertEqual(0, self.sessions.session_count())
        self.assertIsNone(self.manager.get_connection_by_character(self.actor.id))
        writer.close.assert_called_once()
        reader.readline.assert_awaited_once()

    async def test_shipped_janky_snapshot_has_no_denial_bit(self):
        collection = load_collections(ROOT / 'resources/collections', ['characters'])['characters']
        document = next(row for row in collection.documents if row.get('name') == 'Janky')
        self.assertFalse(int(document['statusFlags']['act']) & int(self.enums.get('playerActBits').PLR_DENY))

    async def test_live_denial_overrides_stale_character_and_preserves_existing_binding(self):
        stale = self.character('actor')
        self.actor.status_flags.set_flag('act', self.enums.get('playerActBits').PLR_DENY)
        old, old_session = self.connection('old')
        old_session.character, old_session.status = self.actor, SessionStatus.PLAYING
        self.manager.bind_character(self.actor.id, 'old')
        new, session = self.connection('new')
        self.assertIsNone(await self.handler._attach_character(stale, session, new))
        self.assertIs(old, self.manager.get_connection_by_character(self.actor.id))
        old.close.assert_not_awaited()

    async def test_denial_added_during_takeover_prompt_is_rechecked(self):
        old, old_session = self.connection('old')
        old_session.character, old_session.status = self.actor, SessionStatus.PLAYING
        self.manager.bind_character(self.actor.id, 'old')
        new, session = self.connection('new')

        async def confirm(_connection):
            self.actor.status_flags.set_flag('act', self.enums.get('playerActBits').PLR_DENY)
            return True

        self.handler._confirm_replacement = confirm
        self.assertIsNone(await self.handler._attach_character(self.actor, session, new))
        self.assertIs(old, self.manager.get_connection_by_character(self.actor.id))
        old.close.assert_not_awaited()

    async def test_denial_does_not_ban_allowed_sibling_character(self):
        self.actor.status_flags.set_flag('act', self.enums.get('playerActBits').PLR_DENY)
        sibling = self.character('sibling')
        connection, session = self.connection('sibling-session')
        result = await self.handler._attach_character(sibling, session, connection)
        self.assertIs(result[1], sibling)
        self.assertTrue(session.is_playing())
        self.assertFalse(self.account.banned)

    async def test_reconnect_cannot_reattach_character_while_final_quit_save_is_pending(self):
        self.room.remove_player_from_room(self.actor)
        old, old_session = self.connection('old')
        old_session.character, old_session.status = self.actor, SessionStatus.DISCONNECTING
        old_session.metadata['quitting'] = True
        self.manager.bind_character(self.actor.id, 'old')
        new, session = self.connection('new')
        self.assertIsNone(await self.handler._attach_character(self.actor, session, new))
        self.assertIs(old, self.manager.get_connection_by_character(self.actor.id))
        self.assertIsNone(session.character)
        old.close.assert_not_awaited()

class FrozenInputTests(FrozenInputFixture, unittest.IsolatedAsyncioTestCase):
    async def test_frozen_normal_alias_and_social_input_are_blocked(self):
        self.actor.aliases = {'chat': 'say hello'}
        for text in ['say hello', 'chat', 'smile']:
            await self.interp.handle_command(self.actor, text)
        self.executors.do_communications_command.assert_not_awaited()
        self.social.handle_social.assert_not_awaited()
        self.assertEqual(3, self.bus.send_to_character.await_count)

    async def test_nested_commands_and_socials_cannot_bypass_freeze(self):
        context = Context(character=self.actor, handler_service=self.services, registry_service=self.registries)
        for text in ['say hello', 'smile']:
            await self.nested._interpret_nested_command(self.actor, context, text)
        # Direct executor calls must enforce the same restriction.
        context.command = self.say
        await CommandExecutor.execute(self.say, context, authorization=CommandAccess.check, message_bus=self.bus)
        self.executors.do_communications_command.assert_not_awaited()
        self.social.handle_social.assert_not_awaited()

    async def test_thaw_restores_input_and_command_can_override_denial_text(self):
        self.say.payload.to_char['command_frozen'] = 'Content-owned frozen message.'
        self.assertEqual('Content-owned frozen message.\r\n', CommandAccess.check(self.actor, self.say).render(self.say))
        self.actor.status_flags.unset_flag('act', self.enums.get('playerActBits').PLR_FREEZE)
        await self.interp.handle_command(self.actor, 'say hello')
        self.executors.do_communications_command.assert_awaited_once()

    async def test_controlled_body_uses_frozen_principal_but_npc_act_bits_are_not_player_flags(self):
        body = Mobile.__new__(Mobile)
        body.level, body.name, body.id = 1, 'body', 'body'
        body.context = {'controller_original': self.actor}
        body.character_attributes = NS(position=self.enums.get('positions').POS_STANDING.value)
        body.status_flags = self.actor.status_flags
        self.assertEqual('command_frozen', CommandAccess.check(body, self.say).message_key)
        body.context.clear()
        self.assertIsNone(CommandAccess.check_actor(body))

class GroupTellTests(GroupTellFixture, unittest.TestCase):
    def test_authored_group_tell_routes_local_and_remote_members_without_bystanders_or_npcs(self):
        bystander, local, remote = [self.character(name) for name in ['bystander', 'local', 'remote']]
        local.leader = remote.leader = self.actor
        other_room = Room(id='remote-room', characters={remote.id: remote})
        for character in [bystander, local]:
            self.room.add_player_to_room(character)
        npc = Mobile.__new__(Mobile)
        npc.id, npc.leader = 'pet', self.actor
        self.room.mobiles[npc.id] = npc
        self.registries.room_registry = NS(all_rooms=lambda: [self.room, other_room])
        communications = Communications.__new__(Communications)
        from api.CommunicationsApi import CommunicationsApi
        communications.communications_api = CommunicationsApi
        communications.interp_api = self.api
        context = self.context('gtell', 'secret')
        payload = communications.do_gtell(context)
        self.assertEqual({local.id, remote.id}, {member.id for member in payload['targets']})
        self.assertIn('secret', payload['to_char'])
        self.assertIn('secret', payload['to_room'])

    def test_empty_group_tell_preserves_authored_guard(self):
        communications = Communications.__new__(Communications)
        communications.interp_api = self.api
        payload = communications.do_gtell(self.context('gtell'))
        self.assertTrue(payload['blocked'])
        self.assertNotIn('targets', payload)

class NoteCursorAndRoomTests(NoteCursorAndRoomFixture, unittest.IsolatedAsyncioTestCase):
    async def test_read_and_catchup_survive_save_load_separately_for_each_note_type(self):
        notes = {kind: [InGameNote(id=str(kind), type=kind, to_list='all', date_stamp=100 + kind)]
                 for kind in range(5)}
        service = NS(get_notes_by_type=lambda kind: notes[kind])
        handler = NoteHandler(None, service, None, self.api)
        names = ['note', 'idea', 'penalty', 'news', 'changes']
        for kind, name in enumerate(names):
            await handler.execute(self.actor, self.context(name, 'read 1' if kind % 2 else 'catchup'))
        self.actor.context = {'runtime_only': object()}
        payload = CharacterService._serialize_character(self.actor)
        self.assertNotIn('context', payload)
        restored = Character.from_json(json.loads(json.dumps(payload)))
        self.assertEqual({str(kind): 100 + kind for kind in range(5)}, restored.note_read_stamps)
        for name in names:
            context = self.context(name)
            result = await handler.execute(restored, context)
            self.assertIn('no unread', result['to_char'])

    async def test_legacy_null_and_default_note_cursors_are_independent_and_monotonic(self):
        data = build_character_data()
        for value in ['missing', None, {}]:
            with self.subTest(value=value):
                if value != 'missing':
                    data['noteReadStamps'] = value
                first, second = Character.from_json(data), Character.from_json(data)
                first.mark_note_read(0, 20)
                first.mark_note_read(0, 10)
                self.assertEqual(20, first.note_read_stamp(0))
                self.assertEqual(0, second.note_read_stamp(0))

    async def test_room_service_preserves_regeneration_rates_including_zero(self):
        service = RoomService.__new__(RoomService)
        service.logger = Mock()
        for rates in [{}, {'healRate': 250, 'manaRate': 175}, {'healRate': 0, 'manaRate': 0}]:
            with self.subTest(rates=rates):
                room = service._build_fetch_item(dict(id='r', **rates))
                self.assertEqual(rates.get('healRate', 100), room.heal_rate)
                self.assertEqual(rates.get('manaRate', 100), room.mana_rate)
                self.actor.hit = self.actor.mana = self.actor.movement = 0
                self.actor.max_hit = self.actor.max_mana = self.actor.max_movement = 1000
                context = RegenerationContext(self.enums.get('positions'), self.enums.get('affectedBy'),
                                              Mock(number_percent=Mock(return_value=100)))
                base = Room()
                hit, mana = self.actor.hit_gain(base, context), self.actor.mana_gain(base, context)
                self.actor.regenerate(room, context)
                self.assertEqual(hit * room.heal_rate // 100, self.actor.hit)
                self.assertEqual(mana * room.mana_rate // 100, self.actor.mana)
