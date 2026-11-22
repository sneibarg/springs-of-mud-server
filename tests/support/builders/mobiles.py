"""Build mobile entities without importing runtime packages at module load."""


def mobile_entity(name, status):
    from copy import deepcopy
    from mobile.Mobile import Mobile

    return Mobile(
        id=name, area_id="area", room_id="room", name=name, sex="1", level=1,
        gold=0, silver=0, vnum="1", short_description=name, long_description=name,
        description=name, race="human", flags="", alignment="0", group="",
        dam_type="punch", size="medium", material="flesh", hit_roll=0,
        status_flags=deepcopy(status),
    )
