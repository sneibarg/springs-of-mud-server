from tests.support.runtime.character_api_immortal import (
    CharacterApi,
    CharacterApiImmortalFixture,
    SimpleNamespace,
    unittest,
)


class TestCharacterApiImmortal(CharacterApiImmortalFixture, unittest.TestCase):
    def test_is_clan_uses_guild_membership_including_independents(self):
        for guild in (None, "", "0", " none ", "NO", "clanless"):
            with self.subTest(guild=guild):
                self.assertFalse(CharacterApi.is_clan(SimpleNamespace(guild=guild)))
        for guild in ("rom", "loner", "independent", "Designer Guild"):
            with self.subTest(guild=guild):
                self.assertTrue(CharacterApi.is_clan(SimpleNamespace(guild=guild)))

    def test_is_immortal_accepts_session(self):
        session = SimpleNamespace(character=SimpleNamespace(level=55, trust=0))

        self.assertTrue(CharacterApi.is_immortal(session))

    def test_is_immortal_returns_false_for_empty_session(self):
        session = SimpleNamespace(character=None)

        self.assertFalse(CharacterApi.is_immortal(session))
