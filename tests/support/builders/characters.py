"""Pure character documents and enums; no runtime imports or module stubs."""

from enum import IntEnum


def build_character_data(character_id: str = "char_001") -> dict:
    return {
        "id": character_id,
        "accountId": "acct_001",
        "title": "the Tester",
        "description": "A test character.",
        "cloaked": False,
        "guild": "",
        "characterRace": {
            "whoName": "Human",
            "points": 0,
            "classMult": 100,
            "skills": [""],
            "strength": 13,
            "maxStrength": 18,
            "intelligence": 13,
            "maxIntelligence": 18,
            "wisdom": 13,
            "maxWisdom": 18,
            "dexterity": 13,
            "maxDexterity": 18,
            "constitution": 13,
            "maxConstitution": 18,
            "size": "SIZE_MEDIUM",
        },
        "name": "Tester",
        "areaId": "area_001",
        "roomId": "room_001",
        "role": "player",
        "sex": "male",
        "level": 5,
        "hit": 25,
        "maxHit": 30,
        "mana": 15,
        "maxMana": 20,
        "movement": 18,
        "maxMovement": 20,
        "gold": 10,
        "silver": 5,
        "trust": 0,
        "inventory": [],
        "effects": [],
        "skills": [],
        "spells": [],
        "statusFlags": {
            "act": 0,
            "comm": 0,
            "affectedBy": 0,
            "off": 0,
            "imm": 0,
            "res": 0,
            "vuln": 0,
            "form": 0,
            "parts": 0,
            "hunger": 48,
            "thirst": 48,
            "drunk": 0,
            "invisLevel": 0,
            "incogLevel": 0,
            "played": 0,
            "logon": 0,
            "pulseWait": 0,
            "pulseDaze": 0,
        },
        "characterAttributes": {
            "strength": 13,
            "intelligence": 12,
            "wisdom": 11,
            "dexterity": 10,
            "constitution": 9,
            "alignment": 0,
            "maxWeight": 100,
            "maxItems": 10,
            "position": 8,
            "wimpy": 0,
            "trains": 0,
            "practices": 0,
            "points": 0,
            "experience": 100,
            "accumulatedExperience": 100,
            "experiencePerLevel": 1000,
        },
        "armorClass": {
            "piercing": 100,
            "bashing": 100,
            "slashing": 100,
            "magic": 100,
        },
        "characterClass": {
            "name": "Mage",
            "attrPrime": 0,
            "weapon": 0,
            "guild": 0,
            "skillAdept": 75,
            "thac000": 20,
            "thac032": -4,
            "hpMin": 8,
            "hpMax": 12,
            "manaGain": True,
            "baseGroup": "mage basics",
            "defaultGroup": "mage default",
        },
        "promptFormat": {
            "hp": True,
            "max_hp": True,
            "mana": True,
            "max_mana": False,
            "movement": True,
            "max_movement": False,
            "xp": False,
            "max_xp": False,
            "gold": False,
            "silver": False,
            "alignment": False,
            "room_name": False,
            "exits": False,
            "room_vnum": False,
            "area_name": False,
            "carriage_return": False,
        },
        "equipped": {},
    }


class Positions(IntEnum):
    POS_DEAD = 0
    POS_MORTAL = 1
    POS_INCAP = 2
    POS_STUNNED = 3
    POS_SLEEPING = 4
    POS_RESTING = 5
    POS_SITTING = 6
    POS_FIGHTING = 7
    POS_STANDING = 8


class AffectedBy(IntEnum):
    AFF_POISON = 4096
    AFF_PLAGUE = 8388608
    AFF_HASTE = 2097152
    AFF_SLOW = 536870912
    AFF_REGENERATION = 268435456
