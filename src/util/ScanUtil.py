from api.CharacterApi import CharacterApi
from util.DisplayUtil import DisplayUtil, RecipientText
from util.InterpUtil import InterpUtil


class ScanUtil:
    # Older command service responses can omit optional rules. Keep the engine
    # primitive usable with ROM24 defaults while accepting content overrides.
    DEFAULT_DIRECTIONS = ("north", "east", "south", "west", "up", "down")
    DEFAULT_DISTANCES = ("right here.", "nearby to the {direction}.",
                         "not far {direction}.", "off in the distance {direction}.")

    @staticmethod
    def scan(actor, room, argument, registry, rules, message):
        """Build scan.c payloads for commands and spells without moving the viewer.

        ROM checks visibility in the viewer's room and follows closed exits.
        Directional scans omit the unused 'Looking <direction>' header in scan.c.
        """
        word, _ = InterpUtil.one_argument(str(argument or ""))
        word = word.lower()
        rules = rules or {}
        directions = rules.get("directions") or ScanUtil.DEFAULT_DIRECTIONS
        distances = rules.get("distances") or ScanUtil.DEFAULT_DISTANCES
        direction = next((i for i, name in enumerate(directions)
                          if word in (name, name[0])), None) if word else None
        if word and direction is None:
            return [{"to_char": message("to_char", "invalid")}], False
        if room is None:
            return [], False

        payloads = []

        def report(scan_room, depth, door):
            entities = list(scan_room.characters.values()) + list(scan_room.mobiles.values())
            for entity in entities:
                if entity is actor or not CharacterApi.can_see(actor, entity, room):
                    continue
                distance = distances[depth].format(
                    direction=directions[door] if door is not None else "")
                # scan_char uses PERS after scan_list's visibility check. This
                # second check matters when sneak visibility rolls differ.
                name = DisplayUtil.visible_tokens({"victim": entity}, actor, room)["victim"]
                payloads.append({"to_char": message("to_char", "seen", victim=name, distance=distance)})

        def adjacent(origin, door):
            exit_obj = origin.get_exit(door)
            if exit_obj is None:
                return None
            return (registry.get_or_none(id=exit_obj.to_room_id) if exit_obj.to_room_id
                    else registry.get_or_none(vnum=str(exit_obj.to_room_vnum)))

        key = "peer" if word else "around"
        tokens = {"direction": directions[direction] if word else ""}
        payloads.append({"to_char": message("to_char", key, **tokens)})
        listeners = DisplayUtil.room_listeners(actor, room)
        if listeners:
            def render(observer):
                name = DisplayUtil.visible_tokens({"actor": actor}, observer, room)["actor"]
                text = message("to_room", key, **tokens, actor=name, c=name)
                return text[:1].upper() + text[1:]

            fallback = render(None)
            notice = RecipientText(fallback, {str(listener.id): render(listener) for listener in listeners}, fallback)
            if notice:
                payloads.insert(1 if word else 0, {"to_room": notice, "targets": listeners})

        if not word:
            report(room, 0, None)
            for door in range(len(directions)):
                neighbor = adjacent(room, door)
                if neighbor is not None:
                    report(neighbor, 1, door)
        else:
            current = room
            for depth in range(1, len(distances)):
                neighbor = adjacent(current, direction)
                if neighbor is not None:
                    current = neighbor
                    report(current, depth, direction)
        return payloads, True
