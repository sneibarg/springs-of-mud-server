from tests.support.runtime.bash_parity import (
    BashParityFixture,
    Mock,
    Module,
    REPO_ROOT,
    json,
    patch,
    unittest,
)


class TestBashParity(BashParityFixture, unittest.TestCase):
    def test_formula_weight_size_armor_and_level(self):
        self.actor.carry_weight = lambda: 750
        self.victim.carry_weight = lambda: 400
        self.actor.size, self.victim.size = 4, 2
        self.actor.level = 23
        self.victim.armor_class.bashing = -49
        # 80 + 3 - 2 + 20 + 18 - 20 - (-1) + 3 = 103.
        self.assertEqual(103, self.commands._bash_chance(self.actor, self.victim, self.skill))
        self.actor.size = 1
        self.assertEqual(68, self.commands._bash_chance(self.actor, self.victim, self.skill))

    def test_speed_flags_and_haste_do_not_stack_and_slow_has_no_direct_term(self):
        self.commands.fight_handler._mob_has_off.return_value = True
        with patch.object(Module.CharacterApi, "is_affected_by_name", return_value=True):
            self.assertEqual(58, self.commands._bash_chance(self.actor, self.victim, self.skill))

    def test_player_dodge_correction_is_uncapped_and_not_applied_to_npcs(self):
        self.commands.skill_api.get_rating.side_effect = lambda actor, skill: 80 if skill.name == "bash" else 90
        self.assertEqual(42, self.commands._bash_chance(self.actor, self.victim, self.skill))
        self.victim.is_npc = True
        self.assertEqual(78, self.commands._bash_chance(self.actor, self.victim, self.skill))

    def test_success_damage_range_daze_wait_and_hidden_normal_damage(self):
        self.commands._check_improve = Mock()
        with patch.object(Module.random, "randint", side_effect=[77, 9]) as roll:
            payload = self.commands.do_bash(self.actor, self.context)
        self.assertEqual([(1, 100), (2, 9)], [c.args for c in roll.call_args_list])
        self.assertEqual(30, self.victim.status_flags.pulse_daze)
        self.assertEqual(13, self.actor.status_flags.pulse_wait)
        self.assertEqual("POS_RESTING", self.victim.character_attributes.position)
        self.commands.fight_handler.damage.assert_called_once_with(self.actor, self.victim, 9,
            dt="bash", dam_type="DAM_BASH", show=False)
        self.commands._check_improve.assert_called_once_with(self.actor, self.skill, True, 1)
        self.assertEqual("success", payload["payloads"][0]["message_key"])

    def test_failure_at_exact_chance_rests_attacker_and_uses_one_and_half_beats(self):
        self.commands._check_improve = Mock()
        with patch.object(Module.random, "randint", return_value=78):
            payload = self.commands.do_bash(self.actor, self.context)
        self.assertEqual("POS_RESTING", self.actor.character_attributes.position)
        self.assertEqual(19, self.actor.status_flags.pulse_wait)
        self.commands.fight_handler.damage.assert_called_once_with(self.actor, self.victim, 0,
            dt="bash", dam_type="DAM_BASH", show=False)
        self.commands._check_improve.assert_called_once_with(self.actor, self.skill, False, 1)
        keys = [p.get("message_key") for p in payload["payloads"][1:]]
        self.assertEqual(["fallFlatFace", "fallsFlatFace", "evadeSBashCausing"], keys)
        documents = json.loads((REPO_ROOT / "resources/collections/SOMDB.Commands.json").read_text())
        command = next(d for d in documents if d["name"] == "bash")
        for channel, key in zip(("toChar", "toRoom", "toVictim"), keys):
            self.assertTrue(command["payload"][channel][key])

    def test_guard_failure_has_no_wait_roll_or_damage(self):
        self.commands.fight_api.evaluate_guards_only_view.return_value = {"blocked": True}
        with patch.object(Module.random, "randint") as roll:
            self.assertEqual({"blocked": True}, self.commands.do_bash(self.actor, self.context))
            roll.assert_not_called()
        self.commands.fight_handler.damage.assert_not_called()
        self.assertEqual(0, self.actor.status_flags.pulse_wait)
