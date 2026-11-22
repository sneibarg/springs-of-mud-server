"""Independent item documents and lazy construction of real runtime items."""


def build_item_data(item_id, *, contains=None, **changes):
    data = dict(
        id=item_id, areaId="area", vnum="100", name=item_id,
        shortDescription=item_id, longDescription=item_id, material="cloth",
        itemType="container", extraFlags="0", wearFlags="1", value0="10",
        value1="0", value2="0", value3="0", value4="0", condition="G",
        level=1, weight=1, cost=10, affectData=[],
        contains=contains if contains is not None else [],
    )
    data.update(changes)
    return data


def item(identifier, **changes):
    from item.Item import Item

    data = build_item_data(identifier, value0="0", cost=1)
    data.update(changes)
    return Item.from_json(data)
