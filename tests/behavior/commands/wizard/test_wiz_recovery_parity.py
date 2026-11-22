from tests.support.runtime.wiz_recovery_parity import (
    ImmortalRecoveryFixture,
    NS,
    unittest,
)


class TestImmortalRecovery(ImmortalRecoveryFixture, unittest.TestCase):
    def test_restore_strips_only_rom_ailments_and_recovers_position(self):
        for position in (0, 1, 2, 3, 4, 5):
            with self.subTest(position=position):
                v = self.entity('patient', position=position, hit=-8)
                v.effects = [prefix + name for prefix in ('', 'spell.') for name in
                             ('plague', 'poison', 'blindness', 'sleep', 'curse')] + ['spell.armor']
                self.WizApi.restore_character(v, self.fight)
                self.assertEqual(v.effects, ['spell.armor'])
                self.assertEqual((v.hit, v.mana, v.movement), (100, 80, 60))
                self.assertEqual(v.character_attributes.position, 6 if position <= 3 else position)

    def test_every_restore_mode_recovers_target(self):
        for argument in ('room', 'all', 'target'):
            with self.subTest(argument=argument):
                self.target.effects = ['spell.poison']
                self.target.hit = -8
                self.target.character_attributes.position = 2
                self.wiz.do_restore(self.actor, self.context(argument))
                self.assertEqual(self.target.effects, [])
                self.assertEqual(self.target.character_attributes.position, 6)

    def test_bulk_restore_notifies_each_recipient_before_acknowledgment(self):
        for argument in ('', 'room', 'all'):
            payloads = self.wiz.do_restore(self.actor, self.context(argument))['payloads']
            messages = [p for p in payloads if p.get('channel') == 'to_victim']
            self.assertEqual([p['victim'].id for p in messages], ['admin', 'target'])
            self.assertTrue(all(p['message_key'] == 'default' for p in messages))
            self.assertEqual(payloads[len(messages)]['message_key'], 'active_players' if argument == 'all' else 'room')

    def test_global_restore_skips_npc_and_roomless_notification(self):
        self.target.room_id = ''
        npc = self.entity('mobile', npc=True)
        self.wiz.wiz_handler.session_handler.get_playing_sessions = lambda: [NS(character=v) for v in [self.target, npc]]
        payloads = self.wiz.do_restore(self.actor, self.context('all'))['payloads']
        self.assertEqual(len(payloads), 1)
        self.assertEqual(self.target.hit, 100)
        self.assertEqual(npc.hit, 10)

    def test_peace_preserves_bystanders_and_recovers_combatants(self):
        sleeper = self.entity('sleeper', position=4)
        wounded = self.entity('wounded', position=1, hit=-8)
        mobile = self.entity('mobile', npc=True)
        self.target.hit = -8
        self.target.fighting = mobile
        mobile.fighting = self.target
        self.room.characters.update(s=sleeper, w=wounded)
        self.room.mobiles['m'] = mobile
        self.wiz.do_peace(self.actor, self.context(''))
        self.assertEqual(sleeper.character_attributes.position, 4)
        self.assertEqual(wounded.character_attributes.position, 1)
        self.assertEqual(self.target.character_attributes.position, 1)
        self.assertEqual(mobile.character_attributes.position, 5)
        self.assertIsNone(self.target.fighting)
        self.assertIsNone(mobile.fighting)
        self.assertFalse(mobile.aggressive)
