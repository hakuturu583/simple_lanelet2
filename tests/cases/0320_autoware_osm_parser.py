"""A map in its own frame, read by the parser that understands one.

Autoware's format extension lets a map state its geometry in a local frame -- a
vehicle's or a simulator's -- as `local_x` / `local_y` tags on every node, and says
that `lat` and `lon` then only have to be *present*, not meaningful. The parser
`autoware_lanelet2_extension` registers for `.osm` replaces the projected coordinates
with those tags; the stock parser projects the latitude and longitude it is given.

Which parser reads the file therefore decides whether the map means anything at all.
Autoware's own tooling names it -- `lanelet::load(filename, "autoware_osm_handler",
projector, &errors)` -- and upstream's Python bindings bind only the overloads without
a parser name, so there it cannot be reached at all. `parser=` is that overload, and
is the one addition here: omit it and the reference's behaviour is reproduced exactly,
which is what the `stock_` stream below checks. The reference raises on the argument,
so its `autoware_` stream is null and `tests/divergence.toml` says why.

The map is the shape that makes the difference visible: two lanes of one carriageway,
split in the middle so the second half follows the first, written with `lat="0.0"
lon="0.0"` throughout. It also pins the re-orientation. The stock parser decides which
boundary is the left one from the projected geometry, which is degenerate here, so the
Autoware parser orients every lanelet again after replacing the coordinates -- without
that the bounds come back reversed and the lanelets follow each other backwards, which
is exactly what the `stock_` stream shows.
"""

from canon import emit, run

from lanelet2.io import Origin, load
from lanelet2.projection import LocalCartesianProjector

OSM = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6" generator="case0320">
  <node id="1" lat="0.0" lon="0.0"><tag k="local_x" v="0"/><tag k="local_y" v="-1.75"/><tag k="ele" v="0"/></node>
  <node id="2" lat="0.0" lon="0.0"><tag k="local_x" v="100"/><tag k="local_y" v="-1.75"/><tag k="ele" v="0"/></node>
  <node id="3" lat="0.0" lon="0.0"><tag k="local_x" v="200"/><tag k="local_y" v="-1.75"/><tag k="ele" v="0"/></node>
  <node id="4" lat="0.0" lon="0.0"><tag k="local_x" v="0"/><tag k="local_y" v="1.75"/><tag k="ele" v="0"/></node>
  <node id="5" lat="0.0" lon="0.0"><tag k="local_x" v="100"/><tag k="local_y" v="1.75"/><tag k="ele" v="0"/></node>
  <node id="6" lat="0.0" lon="0.0"><tag k="local_x" v="200"/><tag k="local_y" v="1.75"/><tag k="ele" v="0"/></node>
  <node id="7" lat="0.0" lon="0.0"><tag k="local_x" v="0"/><tag k="local_y" v="5.25"/><tag k="ele" v="0"/></node>
  <node id="8" lat="0.0" lon="0.0"><tag k="local_x" v="100"/><tag k="local_y" v="5.25"/><tag k="ele" v="0"/></node>
  <node id="9" lat="0.0" lon="0.0"><tag k="local_x" v="200"/><tag k="local_y" v="5.25"/><tag k="ele" v="0"/></node>
  <way id="10"><nd ref="1"/><nd ref="2"/><tag k="type" v="line_thin"/><tag k="subtype" v="solid"/></way>
  <way id="11"><nd ref="4"/><nd ref="5"/><tag k="type" v="line_thin"/><tag k="subtype" v="dashed"/></way>
  <way id="12"><nd ref="7"/><nd ref="8"/><tag k="type" v="line_thin"/><tag k="subtype" v="solid"/></way>
  <way id="13"><nd ref="2"/><nd ref="3"/><tag k="type" v="line_thin"/><tag k="subtype" v="solid"/></way>
  <way id="14"><nd ref="5"/><nd ref="6"/><tag k="type" v="line_thin"/><tag k="subtype" v="dashed"/></way>
  <way id="15"><nd ref="8"/><nd ref="9"/><tag k="type" v="line_thin"/><tag k="subtype" v="solid"/></way>
  <relation id="20">
    <member type="way" role="left" ref="11"/><member type="way" role="right" ref="10"/>
    <tag k="type" v="lanelet"/><tag k="subtype" v="road"/><tag k="location" v="urban"/><tag k="one_way" v="yes"/>
  </relation>
  <relation id="21">
    <member type="way" role="left" ref="12"/><member type="way" role="right" ref="11"/>
    <tag k="type" v="lanelet"/><tag k="subtype" v="road"/><tag k="location" v="urban"/><tag k="one_way" v="yes"/>
  </relation>
  <relation id="22">
    <member type="way" role="left" ref="14"/><member type="way" role="right" ref="13"/>
    <tag k="type" v="lanelet"/><tag k="subtype" v="road"/><tag k="location" v="urban"/><tag k="one_way" v="yes"/>
  </relation>
  <relation id="23">
    <member type="way" role="left" ref="15"/><member type="way" role="right" ref="14"/>
    <tag k="type" v="lanelet"/><tag k="subtype" v="road"/><tag k="location" v="urban"/><tag k="one_way" v="yes"/>
  </relation>
</osm>
"""

IDS = (20, 21, 22, 23)


def write_map(name):
    with open(name, "w") as handle:
        handle.write(OSM)
    return name


def bound(linestring):
    return [[round(point.x, 6), round(point.y, 6)] for point in linestring]


def describe(prefix, lanelet_map):
    if lanelet_map is None:
        for identifier in IDS:
            for what in ("left", "right", "centerline", "following", "graph_left"):
                emit(f"{prefix}_{identifier}_{what}", None)
        return
    import lanelet2.routing
    import lanelet2.traffic_rules

    rules = lanelet2.traffic_rules.create(
        lanelet2.traffic_rules.Locations.Germany,
        lanelet2.traffic_rules.Participants.Vehicle,
    )
    graph = lanelet2.routing.RoutingGraph(lanelet_map, rules)
    for identifier in IDS:
        lanelet = lanelet_map.laneletLayer[identifier]
        emit(f"{prefix}_{identifier}_left", bound(lanelet.leftBound))
        emit(f"{prefix}_{identifier}_right", bound(lanelet.rightBound))
        emit(f"{prefix}_{identifier}_centerline", bound(lanelet.centerline))
        emit(f"{prefix}_{identifier}_following", sorted(x.id for x in graph.following(lanelet)))
        emit(f"{prefix}_{identifier}_graph_left", getattr(graph.left(lanelet), "id", None))


def named(path, projector, parser):
    """The reference binds no parser argument, and raises rather than ignoring it."""
    try:
        return load(path, projector, parser=parser)
    except TypeError:
        return None


def main():
    path = write_map("local_frame.osm")
    projector = LocalCartesianProjector(Origin(0.0, 0.0, 0.0))

    # Every node on the origin, and the lanelets following each other backwards,
    # because that is what this map's latitude and longitude say. Both
    # implementations do this, and must agree on it.
    stock = load(path, projector)
    describe("stock", stock)

    # Naming the stock parser is the same as not naming one. One key rather than a
    # second stream of them: the reference has no argument to name it with.
    by_name = named(path, projector, "osm_handler")
    emit(
        "named_osm_handler_equals_default",
        None if by_name is None else bound(by_name.laneletLayer[20].leftBound)
        == bound(stock.laneletLayer[20].leftBound),
    )

    describe("autoware", named(path, projector, "autoware_osm_handler"))

    # A name no handler is registered under. Both implementations raise `TypeError`,
    # for different reasons -- the reference for the `parser=` argument it does not
    # have, we for the name it carries -- so only the kind is compared.
    try:
        load(path, projector, parser="no_such_handler")
        emit("unknown_parser", "no error")
    except Exception as error:  # noqa: BLE001
        emit("unknown_parser", type(error).__name__)


run(main)
