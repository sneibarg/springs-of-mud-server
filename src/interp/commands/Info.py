import re

from api.MobileApi import MobileApi
from api.MovementApi import MovementApi
from datetime import datetime
from itertools import zip_longest
from typing import Any
from injector import inject

from game.EnumProvider import EnumProvider
from game.RegistryService import RegistryService
from api.ItemApi import ItemApi
from util.EffectUtil import EffectUtil
from util.GenericUtil import GenericUtil
from game.WeatherHandler import WeatherHandler
from api.InterpApi import InterpApi
from util.InfoUtil import InfoUtil
from util.ScanUtil import ScanUtil
from util.DisplayUtil import DisplayUtil, RecipientText
from interp.Context import Context
from interp.HelpEntry import HelpEntry
from item.Item import Item
from util.InterpUtil import InterpUtil
from player.Character import Character
from player.CharacterAdvancement import CharacterAdvancement
from skill.GroupOwnership import GroupOwnership
from api.CharacterApi import CharacterApi
from skill.Ability import Ability
from util.PlayerUtil import PlayerUtil
from util.LookupUtil import LookupUtil
from util.FightUtil import FightUtil
from util.SkillUtil import SkillUtil
from game.RandomNumberGenerator import RandomNumberGenerator
from server.LoggerFactory import LoggerFactory
from server.session.SessionHandler import SessionHandler

DAY_NAME = [
    "the Moon", "the Bull", "Deception", "Thunder", "Freedom",
    "the Great Gods", "the Sun"
]
MONTH_NAME = [
    "Winter", "the Winter Wolf", "the Frost Giant", "the Old Forces",
    "the Grand Struggle", "the Spring", "Nature", "Futility", "the Dragon",
    "the Sun", "the Heat", "the Battle", "the Dark Shades", "the Shadows",
    "the Long Shadows", "the Ancient Darkness", "the Great Evil"
]
SKY_LOOK = [
    "cloudless",
    "cloudy",
    "rainy",
    "lit by flashes of lightning",
]
EQUIP_SLOT_LABELS = [
    ("light", "<used as light>      "),
    ("finger1", "<worn on finger>    "),
    ("finger2", "<worn on finger>    "),
    ("neck1", "<worn around neck>   "),
    ("neck2", "<worn around neck>   "),
    ("torso", "<worn on torso>      "),
    ("head", "<worn on head>       "),
    ("legs", "<worn on legs>       "),
    ("feet", "<worn on feet>       "),
    ("hands", "<worn on hands>      "),
    ("arms", "<worn on arms>       "),
    ("shield", "<worn as shield>     "),
    ("body", "<worn about body>     "),
    ("waist", "<worn about waist>    "),
    ("wrist1", "<worn around wrist>  "),
    ("wrist2", "<worn around wrist>  "),
    ("wielded", "<wielded>            "),
    ("held", "<held>               "),
    ("floating_nearby", "<floating nearby>    "),
]


class Info:
    @inject
    def __init__(self,
                 registry_service: RegistryService,
                 session_handler: SessionHandler,
                 weather_handler: WeatherHandler,
                 enum_provider: EnumProvider,
                 interp_api: InterpApi):
        self.__name__ = "Info"
        self.logger = LoggerFactory.get_logger(self.__name__)
        self.interp_registry = registry_service.interp_registry
        self.help_registry = registry_service.help_registry
        self.area_registry = registry_service.area_registry
        self.room_registry = registry_service.room_registry
        self.group_registry = registry_service.group_registry
        self.skill_registry = registry_service.skill_registry
        self.spell_registry = registry_service.spell_registry
        self.session_handler = session_handler
        self.weather_handler = weather_handler
        self.interp_api = interp_api
        self.server_boot_time = datetime.now().ctime()
        self._peak_visible_count = 0
        self.PlayerActBits = enum_provider.get("playerActBits")
        self.rng = RandomNumberGenerator()

    def do_quit(self, context: Context):
        return self.interp_api.run_action(context, context.command.name)

    def do_who(self, character: Character) -> str:
        who_list = self._roster_players(character)
        lines = [
            f"{InfoUtil.who_line(character, c)}\r\n"
            for c in who_list
        ]
        lines.append(f"Players found: {len(who_list)}\r\n")
        return "".join(lines)

    def do_help(self, argument: str = "") -> str:
        query = HelpEntry.normalize_topic(argument) or 'summary'
        entry = self.help_registry.find_topic(query)
        if entry is None:
            commands = self.interp_registry.all_commands()
            command = next((value for value in commands if value.name == query), None)
            if command is None:
                command = next((value for value in commands if query in InterpUtil.shortcut_tokens(value.shortcuts)), None)
            if command is not None:
                entry = self.help_registry.find_topic(command.name)
        if entry is None:
            return "No help on that word.\n\r"
        heading = f'{entry.keyword}\n\r' if entry.level >= 0 and query != 'imotd' else ''
        return heading + entry.text.removeprefix('.')

    def look_target(self, character: Any, context: Context) -> str | None:
        room = context.room if context.room is not None else self.room_registry.get(id=character.room_id)
        if room is None:
            return None

        arg1 = (context.parameters[0] if context.parameters and len(context.parameters) > 0 else "").strip().lower()
        if arg1 in ("", "auto", "i", "in", "on"):
            return None

        target = PlayerUtil.get_target(character, arg1, room)
        if target is None:
            context.jump_to(4)
            return None

        desc = (target.description or "").strip()
        if not desc:
            desc = "You see nothing special."

        lines = [desc, InfoUtil.target_condition_line(target)]
        equip_lines = InfoUtil.target_equipment_lines(target, EQUIP_SLOT_LABELS, observer=character, room=room)
        if equip_lines:
            lines.append("")
            lines.append(f"{(target.name or 'They')} is using:")
            lines.extend(equip_lines)

        if target is not character and not CharacterApi.is_npc(character):
            skill = self.skill_registry.get_or_none(name='peek')
            rating = (character.skill_level('peek') if skill is not None
                      and character.level >= FightUtil.level_for_class(skill, character) else 0)
            if self.rng.number_percent() < SkillUtil.adjusted_percent(character, rating):
                Ability.check_improve(character, skill.id, True, 4)
                lines.extend(['', skill.message('to_char', 'inventory'),
                              *InfoUtil.visible_inventory_lines(target, character, room)])

        context.finish()
        return "\r\n".join(lines) + "\r\n"

    async def do_look(self, character: Character, context: Context) -> dict[str, Any] | None:
        room = context.room if context.room is not None else self.room_registry.get(id=character.room_id)
        if room is None:
            context.finish()
            return None

        payload = self.interp_api.evaluate_guards_only(context, context.command.name)
        if payload is not None:
            return payload

        look_mode = str(getattr(context, "look_mode", "room") or "room")
        if look_mode == "room":
            visible = await context.room_handler().print_room(
                character.id, room, automatic=bool(context.parameters))
            if visible and CharacterApi.has_player_flag(character, "PLR_AUTOEXIT"):
                await context.room_handler().print_exits(character, automatic=True)
            context.jump_to(1)  # players + mobiles
            return None

        if look_mode == "in":
            context.jump_to(2)
            return None

        if look_mode == "target":
            context.jump_to(3)
            return None

        if look_mode == "item_or_extra":
            context.jump_to(4)
            return None

        if look_mode == "direction":
            context.jump_to(5)
            return None

        context.finish()
        return None

    def do_scan(self, character: Character, context: Context) -> dict:
        room = context.room or self.room_registry.get_or_none(id=character.room_id)
        payloads, _ = ScanUtil.scan(character, room, context.argument, self.room_registry,
                                   context.command.rules, context.command.render_message)
        context.finish()
        return {"payloads": payloads}

    def do_scroll(self, character: Character, context: Context) -> str:
        arg, _ = InterpUtil.one_argument(self._argument_text(context))
        current_lines = CharacterApi.scroll_line_limit(character)
        context.scroll_argument = arg
        overflow_value = -1 if arg.startswith("-") else 101
        context.scroll_lines = GenericUtil.to_int(arg, overflow_value)
        context.scroll_is_numeric = re.fullmatch(r"[+-]?[0-9]*", arg) is not None
        if arg in ("+", "-"):
            context.scroll_lines = 0

        if arg == "":
            context.finish()
            return self.interp_api.render_message_key(
                context, "default" if current_lines else "disabled", channel="to_char", n=current_lines + 2
            ).get("to_char", "")

        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        lines = context.scroll_lines
        character.scroll_lines = lines - 2 if lines else 0
        Context.for_character(character).pop("scroll_lines", None)
        return self.interp_api.render_message_key(
            context, "set" if lines else "disable", channel="to_char", n=lines
        ).get("to_char", "")

    def do_wimpy(self, character: Character, context: Context) -> str:
        attributes = character.character_attributes
        if attributes is None:
            context.finish()
            return ""

        argument, _ = InterpUtil.one_argument(self._argument_text(context))
        if not argument:
            wimpy = int(character.max_hit / 5)
        else:
            # ROM uses atoi on the first argument, with zero for a nonnumeric prefix.
            prefix = re.match(r"\s*([+-]?)0*([0-9]+)", argument)
            wimpy = 0
            if prefix is not None:
                sign, digits = prefix.groups()
                overflow_value = -1 if sign == "-" else int(character.max_hit / 2) + 1
                wimpy = GenericUtil.to_int(sign + digits, overflow_value)

        # Supply the parsed argument to the authored range guards.
        context.wimpy_argument = str(wimpy)
        context.wimpy_is_numeric = True
        context.wimpy_value = wimpy
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        attributes.wimpy = wimpy
        return self.interp_api.render_message_key(context, "set", channel="to_char", d=str(wimpy)).get("to_char", "")

    def do_score(self, character: Character, context: Context) -> str:
        attributes = character.character_attributes
        if attributes is None:
            context.finish()
            return ""

        is_npc = CharacterApi.is_npc(character)
        display_name = character.name if is_npc else f"{character.name}{CharacterApi.title_suffix(character.title)}"
        class_name = "mobile" if is_npc else character.character_class.name
        status_flags = character.status_flags
        played = GenericUtil.to_int((status_flags.played if status_flags is not None else 0), 0)
        logon = GenericUtil.to_int((status_flags.logon if status_flags is not None else 0), 0)
        elapsed = int(datetime.now().timestamp()) - logon if logon > 0 else 0
        total_seconds = max(played + elapsed, 0)
        total_hours = total_seconds // 3600
        age_years = 17 + (total_seconds // 72000)

        trust = CharacterApi.get_trust(character)
        sex_text = str(character.sex or "sexless").lower()
        if is_npc:
            sex_text = {"0": "sexless", "1": "male", "2": "female"}.get(sex_text, sex_text)
        if sex_text not in ("male", "female", "sexless"):
            sex_text = "sexless"

        carry_number = character.carry_count()
        carry_weight = character.carry_weight()
        max_items = character.max_items()
        max_weight = character.max_weight()

        lines = [
            f"You are {display_name}, level {character.level}, {age_years} years old ({total_hours} hours).",
        ]
        if trust != character.level:
            lines.append(f"You are trusted at level {trust}.")

        lines.extend([
            f"Race: {character.race}  Sex: {sex_text}  Class: {class_name}",
            f"You have {character.hit}/{character.max_hit} hit, {character.mana}/{character.max_mana} mana, {character.movement}/{character.max_movement} movement.",
            f"You have {attributes.practices} practices and {attributes.trains} training sessions.",
            f"You are carrying {carry_number}/{max_items} items with weight {carry_weight // 10}/{max_weight // 10} pounds.",
            self._score_stats(character, is_npc),
            f"You have scored {attributes.accumulated_experience} exp, and have {character.gold} gold and {character.silver} silver coins.",
        ])

        if not is_npc:
            lines.append(f"You need {attributes.experience_per_level - attributes.experience} exp to level.")
        lines.append(f"Wimpy set to {attributes.wimpy} hit points.")
        if not is_npc:
            char_context = character.context if isinstance(character.context, dict) else {}
            drunk = GenericUtil.to_int(getattr(status_flags, "drunk", getattr(character, "drunk", char_context.get("drunk", 0))), 0)
            thirst = GenericUtil.to_int(getattr(status_flags, "thirst", getattr(character, "thirst", char_context.get("thirst", 1))), 1)
            hunger = GenericUtil.to_int(getattr(status_flags, "hunger", getattr(character, "hunger", char_context.get("hunger", 1))), 1)
            if drunk > 10:
                lines.append("You are drunk.")
            if thirst == 0:
                lines.append("You are thirsty.")
            if hunger == 0:
                lines.append("You are hungry.")

        position_line = InfoUtil.score_position_line(attributes)
        lines.append(position_line)

        armor = character.armor_class
        ac_pierce, ac_bash, ac_slash, ac_magic = (
            armor.get_ac(character, category) if armor is not None else 0 for category in range(4)
        )

        if character.level >= 25:
            lines.append(f"Armor: pierce: {ac_pierce}  bash: {ac_bash}  slash: {ac_slash}  magic: {ac_magic}")

        lines.append(f"You are {InfoUtil.score_ac_phrase(ac_pierce, 'piercing')}.")
        lines.append(f"You are {InfoUtil.score_ac_phrase(ac_bash, 'bashing')}.")
        lines.append(f"You are {InfoUtil.score_ac_phrase(ac_slash, 'slashing')}.")
        lines.append(f"You are {InfoUtil.score_ac_phrase(ac_magic, 'magic')}.")

        if CharacterApi.is_immortal(character):
            holy = "on" if CharacterApi.has_holy_light(character) else "off"
            imm_text = f"Holy Light: {holy}"
            if GenericUtil.to_int(character.status_flags.invis_level, 0) > 0:
                imm_text += f"  Invisible: level {character.status_flags.invis_level}"
            if GenericUtil.to_int(character.status_flags.incog_level, 0) > 0:
                imm_text += f"  Incognito: level {character.status_flags.incog_level}"
            lines.append(imm_text)

        if character.level >= 15:
            lines.append(f"Hitroll: {CharacterApi.get_hitroll(character)}  Damroll: {CharacterApi.get_damroll(character)}.")

        alignment = GenericUtil.to_int(attributes.alignment, 0)
        if character.level >= 10:
            lines.append(f"Alignment: {alignment}. You are {InfoUtil.score_alignment_word(alignment)}.")
        else:
            lines.append(f"You are {InfoUtil.score_alignment_word(alignment)}.")
        if CharacterApi.is_comm_enabled(character, "COMM_SHOW_AFFECTS"):
            lines.append(EffectUtil.format_affects(character).rstrip("\r\n"))
        context.finish()
        return "\r\n".join(lines) + "\r\n"

    @staticmethod
    def _score_stats(character, is_npc: bool) -> str:
        stats = (("Str", "strength"), ("Int", "intelligence"), ("Wis", "wisdom"),
                 ("Dex", "dexterity"), ("Con", "constitution"))
        if is_npc:
            return "  ".join(f"{label}: {CharacterApi.permanent_stat(character, name)}"
                             f"({CharacterApi.current_stat(character, name)})" for label, name in stats)
        attributes, race = character.character_attributes, character.character_race
        return "  ".join(f"{label}: {getattr(attributes, name)}({getattr(race, 'max_' + name)})"
                         for label, name in stats)

    def do_time(self, context: Context) -> str:
        time_info = self.weather_handler.time_info
        if time_info is None:
            context.finish()
            return "Time is unavailable.\r\n"

        day = int(time_info.day) + 1
        if 4 < day < 20:
            suf = "th"
        elif day % 10 == 1:
            suf = "st"
        elif day % 10 == 2:
            suf = "nd"
        elif day % 10 == 3:
            suf = "rd"
        else:
            suf = "th"

        hour = int(time_info.hour)
        month = int(time_info.month)
        text = (
            f"It is {12 if hour % 12 == 0 else hour % 12} o'clock "
            f"{'pm' if hour >= 12 else 'am'}, "
            f"Day of {DAY_NAME[day % 7]}, {day}{suf} the Month of {MONTH_NAME[month]}.\r\n"
            f"ROM started up at {self.server_boot_time}\r\n"
            f"The system time is {datetime.now().ctime()}.\r\n"
        )
        context.finish()
        return text

    def do_weather(self, character: Character, context: Context) -> str:
        context.weather_outside = CharacterApi.is_outside(character)
        weather_info = self.weather_handler.weather_info
        context.weather_available = weather_info is not None
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        sky = (weather_info.sky if weather_info is not None else 0)
        if hasattr(sky, "value"):
            sky_index = int(sky.value)
        else:
            sky_index = int(sky)
        if sky_index < 0 or sky_index >= len(SKY_LOOK):
            sky_index = 0

        breeze = "a warm southerly breeze blows" if int((weather_info.change if weather_info is not None else 0)) >= 0 else "a cold northern gust blows"
        context.finish()
        return f"The sky is {SKY_LOOK[sky_index]} and {breeze}.\r\n"

    def do_where(self, character: Character, context: Context) -> str:
        arg = (context.result if isinstance(context.result, str) else "").strip().lower()
        my_room = self.room_registry.get_or_none(id=character.room_id)
        if my_room is None:
            context.finish()
            return "None\r\n"

        room_flags = CharacterApi.get_enum("roomFlags")
        nowhere_bit = room_flags.ROOM_NOWHERE.value if room_flags is not None else None

        if not arg:
            lines = ["Players near you:\r\n"]
            found = False
            for session in self.session_handler.get_playing_sessions():
                victim = session.character
                if victim is None or CharacterApi.is_npc(victim):
                    continue
                room = self.room_registry.get_or_none(id=victim.room_id)
                if room is None:
                    continue
                if room.area_id != my_room.area_id:
                    continue
                if nowhere_bit is not None and CharacterApi.is_set(int(room.room_flags), nowhere_bit):
                    continue
                if room.is_private(room_flags) and not MovementApi.is_room_owner(character, room):
                    continue
                if not CharacterApi.can_see(character, victim, my_room):
                    continue
                lines.append(f"{victim.name:<28} {room.name}\r\n")
                found = True

            if not found:
                lines.append("None\r\n")
            context.finish()
            return "".join(lines)

        wanted = arg
        affected_bits = CharacterApi.get_enum("affectedBy")
        for room in self.room_registry.all_rooms():
            if room.area_id != my_room.area_id:
                continue
            for victim in room.people():
                if victim is None or getattr(victim, "world_retired", False):
                    continue
                if (CharacterApi.is_affected_by_name(victim, affected_bits, "AFF_HIDE")
                        or CharacterApi.is_affected_by_name(victim, affected_bits, "AFF_SNEAK")):
                    continue
                if not CharacterApi.can_see(character, victim, my_room):
                    continue
                if LookupUtil.matches(wanted, victim.name):
                    display_name = ((getattr(victim, "short_description", None) or victim.name)
                                    if CharacterApi.is_npc(victim) else victim.name)
                    context.finish()
                    return f"{display_name:<28} {room.name}\r\n"

        context.finish()
        return f"You didn't find any {wanted}.\r\n"

    def do_consider(self, character: Character, context: Context) -> str:
        arg, _ = InterpUtil.one_argument(context.result if isinstance(context.result, str) else "")
        room = self.room_registry.get_or_none(id=character.room_id)
        victim = PlayerUtil.get_target(character, arg, room) if room is not None else None
        context.consider_argument = arg
        context.consider_victim = victim
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        safe, reason = context.player_handler().fight_handler.is_safe(character, victim, room=room)
        if safe:
            refusal = self.interp_api.render_message_key(context, "is_safe", channel="to_char").get("to_char", "")
            context.finish()
            return (reason or "") + refusal

        diff = GenericUtil.to_int(victim.level, 0) - GenericUtil.to_int(character.level, 0)
        name = DisplayUtil.entity_name(victim, is_npc=CharacterApi.is_npc)
        if diff <= -10:
            msg = f"You can kill {name} naked and weaponless."
        elif diff <= -5:
            msg = f"{name} is no match for you."
        elif diff <= -2:
            msg = f"{name} looks like an easy kill."
        elif diff <= 1:
            msg = "The perfect match!"
        elif diff <= 4:
            msg = f"{name} says 'Do you feel lucky, punk?'."
        elif diff <= 9:
            msg = f"{name} laughs at you mercilessly."
        else:
            msg = "Death will thank you for your gift."

        context.finish()
        return msg[:1].upper() + msg[1:] + "\r\n"

    def do_title(self, character: Character, context: Context) -> str:
        if CharacterApi.is_npc(character):
            context.finish()
            return ""

        argument = (context.result if isinstance(context.result, str) else "").strip()
        context.title_argument = argument
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        character.title = CharacterApi.title_suffix(argument[:45].replace("~", "-"))

        return self.interp_api.render_message_key(context, "default", channel="to_char").get("to_char", "")

    def do_description(self, character: Character, context: Context) -> str:
        argument = (context.result if isinstance(context.result, str) else "").strip()
        description = character.description or ""

        if argument:
            arg = argument.replace("~", "")
            if arg.startswith("-"):
                lines = description.splitlines(keepends=True)
                if not lines:
                    context.finish()
                    return "No lines left to remove.\r\n"
                lines = lines[:-1]
                character.description = "".join(lines)
                if lines:
                    context.finish()
                    return "Your description is:\r\n" + character.description
                context.finish()
                return "Description cleared.\r\n"

            if arg.startswith("+"):
                append_text = arg[1:].lstrip()
                new_desc = description.replace("~", "") + append_text + "\r\n"
            else:
                new_desc = arg + "\r\n"

            if len(new_desc) >= 1024:
                context.finish()
                return "Description too long.\r\n"
            character.description = new_desc

        final_desc = character.description
        context.finish()
        if final_desc:
            return "Your description is:\r\n" + final_desc
        return "Your description is:\r\n(None).\r\n"

    def do_report(self, character: Character):
        room = self.room_registry.get_or_none(id=character.room_id)
        in_room = DisplayUtil.room_listeners(character, room)
        say_text = (
            f"I have {character.hit}/{character.max_hit} hp "
            f"{character.mana}/{character.max_mana} mana "
            f"{character.movement}/{character.max_movement} mv "
            f"{CharacterAdvancement.total_experience(character)} xp."
        )
        def render(observer):
            name = DisplayUtil.visible_tokens({'actor': character}, observer, room)['actor']
            text = f"{name} says '{say_text}'\r\n"
            return text[:1].upper() + text[1:]

        return {
            "people": in_room,
            "to_char": f"You say '{say_text}'\r\n",
            "to_room": RecipientText(f"{character.name} says '{say_text}'\r\n",
                {str(listener.id): render(listener) for listener in in_room}, render(None)),
        }

    def do_worth(self, character: Character, context: Context) -> str:
        if CharacterApi.is_npc(character):
            context.finish()
            return f"You have {character.gold} gold and {character.silver} silver.\r\n"

        exp_to_level = CharacterAdvancement.experience_to_level(character)
        context.finish()
        return (
            f"You have {character.gold} gold, {character.silver} silver, and "
            f"{CharacterAdvancement.total_experience(character)} experience ({exp_to_level} exp to level).\r\n"
        )

    def do_affects(self, character: Character, context: Context) -> str:
        context.finish()
        return EffectUtil.format_affects(character)

    def do_areas(self, character: Character, context: Context) -> str:
        argument = self._argument_text(context)
        if argument:
            context.finish()
            return self.interp_api.render_message_key(context, "no_argument_used_with", channel="to_char").get("to_char", "")

        credits = [self._area_credit_line(area) for area in self.area_registry.areas_in_load_order()]
        column_height = (len(credits) + 1) // 2
        rows = zip_longest(credits[:column_height], credits[column_height:], fillvalue="")
        context.finish()
        return "".join(f"{left:<39}{right:<39}\r\n" for left, right in rows)

    def do_commands(self, character: Character, context: Context) -> str:
        trust = self._character_trust(character)
        is_immortal = CharacterApi.is_immortal(character)
        names: set[str] = set()
        for command in list(self.interp_registry.all_commands() or []):
            name = str(command.name or "").strip()
            if not name:
                continue
            if not bool(command.enabled):
                continue
            level = GenericUtil.to_int(command.level, 0)
            if level > trust:
                continue
            role = str(command.role or "").strip().lower()
            if role == "immortal" and not is_immortal:
                continue
            names.add(name)

        context.finish()
        return self._column_lines(sorted(names), width=12, columns=6)

    def do_credits(self, _character: Character, context: Context) -> str:
        context.finish()
        return (
            "ROM Version 2.4 beta\r\n"
            "\r\n"
            "Original DikuMUD by Hans Staerfeldt, Katja Nyboe,\r\n"
            "Tom Madsen, Michael Seifert, and Sebastian Hammer\r\n"
            "Based on MERC 2.1 code by Hatchet, Furey, and Kahn\r\n"
            "ROM 2.4 copyright (c) 1993-1998 Russ Taylor\r\n"
        )

    def do_skills(self, character: Character, context: Context) -> str:
        return self._do_learned_list(character, context, collection_name="skills")

    def do_spells(self, character: Character, context: Context) -> str:
        return self._do_learned_list(character, context, collection_name="spells")

    def do_groups(self, character: Character, context: Context) -> str:
        if CharacterApi.is_npc(character):
            context.finish()
            return ""

        argument = self._argument_text(context).lower()
        groups = self._all_groups()
        if not argument:
            known = self._known_group_names(character, groups)
            lines = self._column_lines(known, width=20, columns=3)
            points = GenericUtil.to_int(getattr(character.character_attributes, "points", getattr(character, "points", 0)), 0)
            context.finish()
            return f"{lines}Creation points: {points}\r\n"

        if argument == "all":
            context.finish()
            return self._column_lines([self._group_name(group) for group in groups], width=20, columns=3)

        group = self._find_group(argument, groups)
        if group is None:
            context.finish()
            return (
                self.interp_api.render_message_key(context, "no_group_name_exist", channel="to_char").get("to_char", "")
                + self.interp_api.render_message_key(context, "type_groups_all_info", channel="to_char").get("to_char", "")
            )

        members = [str(name) for name in list(getattr(group, "spells", []) or []) + list(getattr(group, "skills", []) or []) if str(name or "").strip()]
        context.finish()
        return self._column_lines(members, width=20, columns=3)

    def do_wizlist(self, character: Character, context: Context) -> str:
        room = context.room if context.room is not None else self.room_registry.get_or_none(id=character.room_id)
        seen: set[str] = set()
        immortals = []
        for candidate in [character] + list(PlayerUtil.visible(character, self.session_handler) or []):
            if candidate is None:
                continue
            key = str(candidate.id or candidate.name or "")
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            if not CharacterApi.is_immortal(candidate):
                continue
            if candidate is not character and not self._can_see_character(character, candidate, room):
                continue
            immortals.append(candidate)

        context.finish()
        if not immortals:
            return "No immortals are visible.\r\n"

        lines = ["Immortals online:\r\n"]
        for immortal in sorted(immortals, key=lambda item: (-self._character_trust(item), str(item.name or "").lower())):
            name = str(immortal.name or "Someone").strip()
            title = str(immortal.title or "").strip()
            suffix = f" {title}" if title else ""
            lines.append(f"[{self._character_trust(immortal):2d}] {name}{suffix}\r\n")
        return "".join(lines)

    def do_autolist(self, character: Character, context: Context) -> str:
        if CharacterApi.is_npc(character):
            context.finish()
            return ""

        act_bits = self.PlayerActBits
        comm_bits = CharacterApi.get_enum("commFlags")
        act = character.status_flags.act
        comm = character.status_flags.comm

        def on_off(value: bool) -> str:
            return "ON" if value else "OFF"

        def act_enabled(name: str) -> bool:
            if act_bits is None or name not in act_bits.__members__:
                return False
            return CharacterApi.is_set(act, act_bits[name].value)

        lines = [
            "   action     status\r\n",
            "---------------------\r\n",
            f"autoassist     {on_off(act_enabled('PLR_AUTOASSIST'))}\r\n",
            f"autoexit       {on_off(act_enabled('PLR_AUTOEXIT'))}\r\n",
            f"autogold       {on_off(act_enabled('PLR_AUTOGOLD'))}\r\n",
            f"autoloot       {on_off(act_enabled('PLR_AUTOLOOT'))}\r\n",
            f"autosac        {on_off(act_enabled('PLR_AUTOSAC'))}\r\n",
            f"autosplit      {on_off(act_enabled('PLR_AUTOSPLIT'))}\r\n",
        ]
        if comm_bits is not None:
            def comm_enabled(name: str) -> bool:
                if name not in comm_bits.__members__:
                    return False
                return CharacterApi.is_set(comm, comm_bits[name].value)
            lines.extend([
                f"compact mode   {on_off(comm_enabled('COMM_COMPACT'))}\r\n",
                f"prompt         {on_off(comm_enabled('COMM_PROMPT'))}\r\n",
                f"combine items  {on_off(comm_enabled('COMM_COMBINE'))}\r\n",
            ])
        if "PLR_CANLOOT" in act_bits.__members__:
            if not CharacterApi.is_set(act, act_bits.PLR_CANLOOT.value):
                lines.append("Your corpse is safe from thieves.\r\n")
            else:
                lines.append("Your corpse may be looted.\r\n")
        if "PLR_NOSUMMON" in act_bits.__members__:
            if CharacterApi.is_set(act, act_bits.PLR_NOSUMMON.value):
                lines.append("You cannot be summoned.\r\n")
            else:
                lines.append("You can be summoned.\r\n")
        if "PLR_NOFOLLOW" in act_bits.__members__:
            if CharacterApi.is_set(act, act_bits.PLR_NOFOLLOW.value):
                lines.append("You do not welcome followers.\r\n")
            else:
                lines.append("You accept followers.\r\n")

        context.finish()
        return "".join(lines)

    def do_autoassist(self, character: Character, context: Context) -> str:
        return self._toggle_automatic_setting(character, context, "PLR_AUTOASSIST")

    def do_autoexit(self, character: Character, context: Context) -> str:
        return self._toggle_automatic_setting(character, context, "PLR_AUTOEXIT")

    def do_autogold(self, character: Character, context: Context) -> str:
        return self._toggle_automatic_setting(character, context, "PLR_AUTOGOLD")

    def do_autoloot(self, character: Character, context: Context) -> str:
        return self._toggle_automatic_setting(character, context, "PLR_AUTOLOOT")

    def do_autosac(self, character: Character, context: Context) -> str:
        return self._toggle_automatic_setting(character, context, "PLR_AUTOSAC")

    def do_autosplit(self, character: Character, context: Context) -> str:
        return self._toggle_automatic_setting(character, context, "PLR_AUTOSPLIT")

    def _toggle_automatic_setting(self, character: Character, context: Context, bit: str) -> str:
        message_key = CharacterApi.toggle_player_act(character, bit, "disable", "enable")
        context.finish()
        if not message_key:
            return ""
        return self.interp_api.render_message_key(context, message_key, channel="to_char").get("to_char", "")

    def do_brief(self, character: Character, context: Context) -> str:
        CharacterApi.toggle_comm(character, "COMM_BRIEF", "Full descriptions activated.\r\n", "Short descriptions activated.\r\n")
        context.finish()
        return self.interp_api.render_message_key(context, "enable" if self._comm_enabled(character, "COMM_BRIEF") else "disable", channel="to_char").get("to_char", "")

    def do_compact(self, character: Character, context: Context) -> str:
        CharacterApi.toggle_comm(character, "COMM_COMPACT", "Compact mode removed.\r\n", "Compact mode set.\r\n")
        comm_bits = CharacterApi.get_enum("commFlags")
        comm = character.status_flags.comm
        is_compact = (
                comm_bits is not None
                and CharacterApi.is_set(comm, comm_bits.COMM_COMPACT.value)
        )
        character.carriage_return = not is_compact
        if getattr(character, "prompt_format", None) is not None:
            character.prompt_format.carriage_return = not is_compact
        context.finish()
        return self.interp_api.render_message_key(context, "enable" if is_compact else "disable", channel="to_char").get("to_char", "")

    def do_combine(self, character: Character, context: Context) -> str:
        CharacterApi.toggle_comm(character, "COMM_COMBINE", "Long inventory selected.\r\n", "Combined inventory selected.\r\n")
        context.finish()
        return self.interp_api.render_message_key(context, "enable" if self._comm_enabled(character, "COMM_COMBINE") else "disable", channel="to_char").get("to_char", "")

    def do_noloot(self, character: Character, context: Context) -> str:
        CharacterApi.toggle_player_act(
            character,
            "PLR_CANLOOT",
            "Your corpse is now safe from thieves.\r\n",
            "Your corpse may now be looted.\r\n",
        )
        context.finish()
        return self.interp_api.render_message_key(context, "disable" if self._player_act_enabled(character, "PLR_CANLOOT") else "enable", channel="to_char").get("to_char", "")

    def do_nofollow(self, character: Character, context: Context) -> str:
        CharacterApi.toggle_player_act(
            character,
            "PLR_NOFOLLOW",
            "You now accept followers.\r\n",
            "You no longer accept followers.\r\n",
        )
        context.finish()
        return self.interp_api.render_message_key(context, "enable" if self._player_act_enabled(character, "PLR_NOFOLLOW") else "disable", channel="to_char").get("to_char", "")

    def do_nosummon(self, character: Character, context: Context) -> str:
        CharacterApi.toggle_player_act(
            character,
            "PLR_NOSUMMON",
            "You are now summonable.\r\n",
            "You are no longer summonable.\r\n",
        )
        context.finish()
        return self.interp_api.render_message_key(context, "enable" if self._player_act_enabled(character, "PLR_NOSUMMON") else "disable", channel="to_char").get("to_char", "")

    def do_read(self, character: Character, context: Context) -> dict:
        arg = (context.result if isinstance(context.result, str) else "").strip()
        if not arg and context.parameters:
            arg = " ".join(context.parameters).strip()
        if not arg:
            return {"look": True}
        return {"argument": arg}

    def do_examine(self, character: Character, context: Context) -> dict:
        arg = (context.result if isinstance(context.result, str) else "").strip()
        if not arg and context.parameters:
            arg = " ".join(context.parameters).strip()
        context.examine_argument = arg
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return {"error": payload.get("to_char", "")}
        context.done = False

        room = self.room_registry.get_or_none(id=character.room_id)
        obj = LookupUtil.here(character, room, arg,
                              visible=lambda item: ItemApi.can_see_object(room, character, item))
        look_in = bool(obj is not None and (Item.is_container_like(obj) or Item.is_drink_container(obj)))
        return {"argument": arg, "look_in": look_in}

    def do_whois(self, character: Character, context: Context) -> str:
        arg = (context.result if isinstance(context.result, str) else "").strip().lower()
        if not arg:
            context.finish()
            return self.do_who(character)

        matches = []
        for c in self._roster_players(character):
            name = (c.name or "").lower()
            if name == arg or name.startswith(arg):
                matches.append(c)

        context.whois_matches = matches
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        lines = [
            f"{InfoUtil.who_line(character, c)}\r\n"
            for c in matches
        ]
        return "".join(lines)

    def _visible_sessions(self, character: Character, room):
        for session in self.session_handler.get_playing_sessions():
            body = session.character
            if body is not None and CharacterApi.can_see(character, body, room):
                yield session

    def _roster_players(self, character: Character) -> list[Character]:
        room = self.room_registry.get_or_none(id=character.room_id)
        players = []
        for session in self._visible_sessions(character, room):
            body = session.character
            player = session.metadata.get("switched_original") or body
            if CharacterApi.is_npc(player):
                continue
            if body is not character and player.cloaked and getattr(character, "role", "") == "player":
                continue
            if player is not body and not CharacterApi.can_see(character, player, room):
                continue
            players.append(player)
        return players

    def do_count(self, context: Context) -> str:
        count = sum(1 for _ in self._visible_sessions(context.character, context.room))
        self._peak_visible_count = max(self._peak_visible_count, count)
        context.finish()
        if count == self._peak_visible_count:
            return self.interp_api.render_message_key(
                context, "characters_most_so_far", channel="to_char", q=str(count)
            ).get("to_char", "")
        return self.interp_api.render_message_key(
            context, "characters_below_peak", channel="to_char", q=str(count), peak=self._peak_visible_count,
            fallback="There are %q characters on, the most on today was {peak}.",
        ).get("to_char", "")

    def do_show(self, character: Character, context: Context) -> str:
        CharacterApi.toggle_comm(
            character,
            "COMM_SHOW_AFFECTS",
            "Affects will no longer be shown in score.\r\n",
            "Affects will now be shown in score.\r\n",
        )
        context.finish()
        return self.interp_api.render_message_key(context, "enable" if self._comm_enabled(character, "COMM_SHOW_AFFECTS") else "disable", channel="to_char").get("to_char", "")

    def do_practice(self, character: Character, context: Context) -> str | dict:
        if CharacterApi.is_npc(character):
            context.finish()
            return ""

        raw = (context.result if isinstance(context.result, str) else "").strip().lower()
        if not raw and context.parameters:
            raw = " ".join(context.parameters).strip().lower()

        attributes = character.character_attributes
        practices = GenericUtil.to_int(attributes.practices, 0) if attributes is not None else 0

        if not raw:
            lines = []
            known_skills = []
            for skill in Character.visible_learned_entries(character, Ability.practice_visible):
                name = Character.learned_entry_name(skill)
                level = Character.learned_entry_level(skill)
                known_skills.append((name, level))

            for i, (name, level) in enumerate(known_skills):
                lines.append(f"{name:<18}   {level:>3}%  ")
                if (i + 1) % 3 == 0:
                    lines.append("\r\n")
            if len(known_skills) % 3 != 0:
                lines.append("\r\n")
            lines.append(f"You have {practices} practice sessions left.\r\n")
            context.finish()
            return "".join(lines)

        context.practice_argument = raw
        context.practice_is_awake = CharacterApi.is_awake(character)
        context.practice_sessions = practices

        room = self.room_registry.get_or_none(id=character.room_id)
        act_bits = CharacterApi.get_enum("actBits")
        trainer = None
        if room is not None:
            practice_bit = act_bits.ACT_PRACTICE.value if act_bits is not None else 0
            for mob in room.mobiles.values():
                if MobileApi.is_practice_trainer(mob, practice_bit):
                    trainer = mob
                    break

        context.practice_trainer = trainer

        practiced_skill = Character.get_learned(character, raw, prefix=True, visible_only=True, visible_fn=Ability.practice_visible)
        practice_name = Character.learned_entry_name(practiced_skill) or raw
        practice_meta = Ability.practice_meta(practice_name)
        learned = Character.learned_entry_level(practiced_skill)
        context.practice_skill = practiced_skill
        context.practice_skill_name = practice_name
        context.practice_learned = learned
        context.practice_visible = practiced_skill is not None

        rating = Ability.practice_rating(character, practice_meta)
        context.practice_rating = rating

        adept = Ability.practice_adept(character)
        context.practice_adept = adept
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        attributes.practices = max(0, practices - 1)
        gain = Ability.practice_gain(character, rating)
        new_level = learned + gain
        room = self.room_registry.get_or_none(id=character.room_id)
        targets = room.player_targets(character)
        skill_name = context.practice_skill_name

        if new_level < adept:
            Character.set_learned(character, skill_name, new_level)
            context.finish()
            return {
                **self.interp_api.render_message_key(context, "practice", s=skill_name),
                "to_room": self.interp_api.render_message_key(context, "default", channel="to_room", s=skill_name).get("to_room", ""),
                "targets": targets,
            }

        practiced_skill["level"] = adept
        context.finish()
        return {
            **self.interp_api.render_message_key(context, "now_adept", s=skill_name),
            "to_room": self.interp_api.render_message_key(context, "learned", channel="to_room", s=skill_name).get("to_room", ""),
            "targets": targets,
        }

    def do_prompt(self, character: Character, context: Context) -> str:
        raw = (context.result if isinstance(context.result, str) else "").strip()
        if not raw and context.parameters:
            raw = " ".join(context.parameters).strip()

        if raw == "":
            CharacterApi.toggle_comm(character, "COMM_PROMPT", "You will no longer see prompts.\r\n", "You will now see prompts.\r\n")
            context.finish()
            return self.interp_api.render_message_key(context, "enable" if self._comm_enabled(character, "COMM_PROMPT") else "disable", channel="to_char").get("to_char", "")

        context.prompt_argument = raw
        context.prompt_format_available = getattr(character, "prompt_format", None) is not None
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        if raw.lower() == "all":
            for attr, value in vars(character.prompt_format).items():
                if isinstance(value, bool) and attr == "health" or attr == "mana" or attr == "movement":
                    setattr(character.prompt_format, attr, True)
                else:
                    setattr(character.prompt_format, attr, False)
            context.finish()
            return self.interp_api.render_message_key(context, "set", channel="to_char", s="<%hhp %mm %vmv> ").get("to_char", "")

        template = raw.replace("~", "")[:50]
        tokens = set()
        for i in range(len(template) - 1):
            if template[i] == "%":
                tokens.add("%" + template[i + 1])

        character.prompt_format.health = "%h" in tokens
        character.prompt_format.max_health = "%H" in tokens
        character.prompt_format.mana = "%m" in tokens
        character.prompt_format.max_mana = "%M" in tokens
        character.prompt_format.movement = "%v" in tokens
        character.prompt_format.max_movement = "%V" in tokens
        character.prompt_format.experience = "%x" in tokens
        character.prompt_format.accumulated_experience = "%X" in tokens
        character.prompt_format.gold = "%g" in tokens
        character.prompt_format.silver = "%s" in tokens
        character.prompt_format.alignment = "%a" in tokens
        character.prompt_format.room_name = "%r" in tokens
        character.prompt_format.exits = "%e" in tokens
        character.prompt_format.room_vnum = "%R" in tokens
        character.prompt_format.area_name = "%z" in tokens
        character.prompt_format.carriage_return = "%c" in tokens

        shown = template if "%c" in template else (template + " ")
        context.finish()
        return self.interp_api.render_message_key(context, "set", channel="to_char", s=shown).get("to_char", "")

    def do_equipment(self, character: Character, context: Context) -> str:
        lines = InfoUtil.target_equipment_lines(character, EQUIP_SLOT_LABELS)
        context.finish()
        if not lines:
            return "You are using:\r\nNothing.\r\n"
        return "You are using:\r\n" + "\r\n".join(lines) + "\r\n"

    def do_compare(self, character: Character, context: Context) -> str:
        raw = (context.result if isinstance(context.result, str) else "").strip()
        if raw:
            arg1, rest = InterpUtil.one_argument(raw)
            arg2, _ = InterpUtil.one_argument(rest)
        else:
            arg1 = (context.parameters[0] if context.parameters and len(context.parameters) > 0 else "").strip().lower()
            arg2 = (context.parameters[1] if context.parameters and len(context.parameters) > 1 else "").strip().lower()
        room = self.room_registry.get_or_none(id=character.room_id)
        visible = lambda item: ItemApi.can_see_object(room, character, item)
        obj1 = LookupUtil.inventory(character, arg1, visible=visible) if arg1 else None
        obj2 = (LookupUtil.inventory(character, arg2, visible=visible) if arg2 else
                ItemApi.find_comparable_equipped_item(character, obj1, room=room) if obj1 is not None else None)
        t1 = str(obj1.item_type or "").strip().lower() if obj1 is not None else ""
        t2 = str(obj2.item_type or "").strip().lower() if obj2 is not None else ""
        v1 = ItemApi.compare_value(obj1) if obj1 is not None else None
        v2 = ItemApi.compare_value(obj2) if obj2 is not None else None
        context.compare_arg1 = arg1
        context.compare_arg2 = arg2
        context.compare_obj1 = obj1
        context.compare_obj2 = obj2
        context.compare_same_type = bool(obj1 is not None and obj2 is not None and t1 == t2)
        context.compare_values_available = v1 is not None and v2 is not None
        payload = self.interp_api.run_action(context, context.command.name)
        if payload.get("blocked"):
            return payload.get("to_char", "")

        item_flags = CharacterApi.get_enum("itemFlags")
        n1 = Item.format_obj_to_char(obj1, item_flags_enum=item_flags, f_short=True)
        n2 = Item.format_obj_to_char(obj2, item_flags_enum=item_flags, f_short=True)

        context.finish()
        if v1 == v2:
            return f"{n1} looks about the same as {n2}.\r\n"
        if v1 > v2:
            return f"{n1} looks better than {n2}.\r\n"
        return f"{n1} looks worse than {n2}.\r\n"

    def _do_learned_list(self, character: Character, context: Context, *, collection_name: str) -> str:
        if CharacterApi.is_npc(character):
            context.finish()
            return ""

        parsed = self._learned_level_filter(context)
        if parsed.get("error_key"):
            context.finish()
            return self.interp_api.render_message_key(
                context,
                parsed["error_key"],
                channel="to_char",
                max_level=parsed.get("max_level", self._hero_level()),
            ).get("to_char", "")

        metadata = self._ability_metadata(collection_name)
        rows: list[dict[str, Any]] = []
        for entry in Character.visible_learned_entries(character, collection_name=collection_name):
            name = Character.learned_entry_name(entry)
            if not name:
                continue
            meta = metadata.get(name.lower())
            # Unknown class requirements must not masquerade as level-one spells.
            required_level = self._ability_level(character, meta, default=self._hero_level() + 1)
            if required_level > self._hero_level():
                continue
            if not parsed["show_all"] and required_level > GenericUtil.to_int(character.level, 0):
                continue
            if required_level < parsed["min_level"] or required_level > parsed["max_level"]:
                continue
            rows.append(
                {
                    "name": name,
                    "level": required_level,
                    "learned": Character.learned_entry_level(entry),
                    "meta": meta,
                }
            )

        if not rows:
            context.finish()
            return self.interp_api.render_message_key(context, "none_found", channel="to_char").get("to_char", "")

        rows.sort(key=lambda row: (row["level"], row["name"].lower()))
        grouped: dict[int, list[str]] = {}
        for row in rows:
            if collection_name == "spells":
                chunk = self._spell_list_chunk(character, row)
            else:
                chunk = self._skill_list_chunk(character, row)
            grouped.setdefault(row["level"], []).append(chunk)

        lines = []
        for level in sorted(grouped):
            chunks = grouped[level]
            for index, chunk in enumerate(chunks):
                if index == 0:
                    lines.append(f"\r\nLevel {level:2d}: {chunk}")
                elif index % 2 == 0:
                    lines.append(f"\r\n          {chunk}")
                else:
                    lines.append(chunk)
        lines.append("\r\n")
        context.finish()
        return "".join(lines)

    def _learned_level_filter(self, context: Context) -> dict[str, Any]:
        hero_level = self._hero_level()
        argument = self._argument_text(context).lower()
        result = {"show_all": False, "min_level": 1, "max_level": hero_level, "max_level_value": hero_level}
        if not argument:
            return result

        result["show_all"] = True
        if argument == "all":
            return result

        parts = argument.split()
        if not parts or not parts[0].lstrip("-").isdigit():
            return {"error_key": "arguments_numeric_or_all", "max_level": hero_level}

        max_level = GenericUtil.to_int(parts[0], 0)
        if max_level < 1 or max_level > hero_level:
            return {"error_key": "levels_range", "max_level": hero_level}

        if len(parts) > 1:
            if not parts[1].lstrip("-").isdigit():
                return {"error_key": "arguments_numeric_or_all", "max_level": hero_level}
            min_level = max_level
            max_level = GenericUtil.to_int(parts[1], 0)
            if max_level < 1 or max_level > hero_level:
                return {"error_key": "levels_range", "max_level": hero_level}
            if min_level > max_level:
                return {"error_key": "silly", "max_level": hero_level}
            result["min_level"] = min_level

        result["max_level"] = max_level
        return result

    def _ability_metadata(self, collection_name: str) -> dict[str, Any]:
        values = self.spell_registry.all_spells() if collection_name == "spells" else self.skill_registry.all_skills()
        return {
            str(ability.name or "").strip().lower(): ability
            for ability in values
            if str(ability.name or "").strip()
        }

    def _ability_level(self, character: Character, ability, default: int = 1) -> int:
        if ability is None:
            return default
        values = ability.level_by_class or {}
        return self._class_value(character, values, default=default)

    def _ability_rating(self, character: Character, ability, default: int = 0) -> int:
        if ability is None:
            return default
        values = ability.rating_by_class or {}
        return self._class_value(character, values, default=default)

    def _class_value(self, character: Character, values: dict, default: int = 0) -> int:
        class_name = str(getattr(getattr(character, "character_class", None), "name", "") or "").strip().lower()
        if not isinstance(values, dict):
            return default
        try:
            return CharacterApi.skill_value_for_class(values, class_name, default)
        except AttributeError:
            if class_name in values:
                return GenericUtil.to_int(values.get(class_name), default)
            for key, value in values.items():
                if str(key).strip().lower() == class_name:
                    return GenericUtil.to_int(value, default)
            return default

    def _skill_list_chunk(self, character: Character, row: dict[str, Any]) -> str:
        if GenericUtil.to_int(character.level, 0) < row["level"]:
            return f"{row['name']:<18} n/a      "
        return f"{row['name']:<18} {row['learned']:>3}%      "

    def _spell_list_chunk(self, character: Character, row: dict[str, Any]) -> str:
        if GenericUtil.to_int(character.level, 0) < row["level"]:
            return f"{row['name']:<18} n/a      "
        meta = row.get("meta")
        min_mana = GenericUtil.to_int((meta.min_mana if meta is not None else 0), 0)
        learned_level = max(1, GenericUtil.to_int(row.get("level", 1), 1))
        mana = max(min_mana, int(100 / max(1, 2 + GenericUtil.to_int(character.level, 0) - learned_level)))
        return f"{row['name']:<18}  {mana:>3} mana  "

    def _hero_level(self) -> int:
        try:
            params = CharacterApi.get_enum("gameParameters")
            return GenericUtil.to_int(getattr(getattr(params, "LEVEL_HERO", None), "value", 51), 51)
        except Exception:
            return 51

    def _area_credit_line(self, area) -> str:
        name = str(area.name or "").strip()
        author = str(area.author or "").strip()
        level_range = str(area.suggested_level_range or "").strip()
        if author:
            name = f"{author:<7} {name}"
        if not level_range:
            return name
        if level_range == "All":
            return f"{{ All }} {name}"
        if level_range == "None":
            return f"{{None }} {name}"
        return f"{{{level_range:>5}}} {name}"

    @staticmethod
    def _character_trust(character: Character) -> int:
        try:
            return GenericUtil.to_int(CharacterApi.get_trust(character), 0)
        except Exception:
            return GenericUtil.to_int(getattr(character, "trust", character.level), 0)

    @staticmethod
    def _can_see_character(character: Character, target: Character, room=None) -> bool:
        try:
            return bool(CharacterApi.can_see(character, target, room))
        except TypeError:
            return bool(CharacterApi.can_see(character, target))
        except AttributeError:
            return True

    def _all_groups(self) -> list[Any]:
        return sorted(self.group_registry.all_groups(), key=lambda group: self._group_name(group).lower())

    def _group_name(self, group) -> str:
        if isinstance(group, dict):
            return str(group.get("name", "") or "").strip()
        return str(getattr(group, "name", "") or "").strip()

    def _find_group(self, argument: str, groups: list[Any]):
        exact = None
        prefix = None
        for group in groups:
            name = self._group_name(group).lower()
            if name == argument:
                exact = group
                break
            if prefix is None and name.startswith(argument):
                prefix = group
        return exact if exact is not None else prefix

    def _known_group_names(self, character: Character, groups: list[Any]) -> list[str]:
        return sorted(GroupOwnership.names(character))

    @staticmethod
    def _column_lines(values: list[str], *, width: int, columns: int) -> str:
        lines = []
        for index, value in enumerate(values):
            lines.append(f"{str(value or '')[:width]:<{width}}")
            if (index + 1) % columns == 0:
                lines.append("\r\n")
        if values and len(values) % columns != 0:
            lines.append("\r\n")
        return "".join(lines)

    @staticmethod
    def _argument_text(context: Context) -> str:
        result = context.result
        if isinstance(result, str) and result.strip():
            return result.strip()
        return " ".join(context.parameters or []).strip()

    @staticmethod
    def _player_act_enabled(character: Character, bit_name: str) -> bool:
        player_act_bits = CharacterApi.get_enum("playerActBits")
        if player_act_bits is None:
            return False
        try:
            bits = player_act_bits.__members__
        except AttributeError:
            bits = player_act_bits.__dict__
        if bit_name not in bits:
            return False
        return CharacterApi.is_set(character.status_flags.act, bits[bit_name].value)

    @staticmethod
    def _comm_enabled(character: Character, bit_name: str) -> bool:
        comm_bits = CharacterApi.get_enum("commFlags")
        if comm_bits is None:
            return False
        try:
            bits = comm_bits.__members__
        except AttributeError:
            bits = comm_bits.__dict__
        if bit_name not in bits:
            return False
        return CharacterApi.is_set(character.status_flags.comm, bits[bit_name].value)
