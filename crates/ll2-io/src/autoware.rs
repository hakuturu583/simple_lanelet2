//! `AutowareOsmParser`, the parser `autoware_lanelet2_extension` registers for `.osm`.
//!
//! Upstream: `autoware_lanelet2_extension/lib/autoware_osm_parser.cpp`.
//!
//! It is the stock OSM parser plus the local frame: where a node carries `local_x` /
//! `local_y` tags, those replace the projected coordinates. That is how Autoware's
//! format extension writes a map that is not georeferenced -- a map in a vehicle's or
//! a simulator's own frame -- and it says plainly that `lat` and `lon` then only have
//! to be *present*, not meaningful. The Nishi-Shinjuku example map carries 36,936 of
//! those tags, so reading such a file without this gives coordinates that are
//! plausible and wrong.
//!
//! It is reached by name, as Autoware's own tooling reaches it
//! (`lanelet::load(filename, "autoware_osm_handler", projector, &errors)`). Loading
//! the extension does *not* put it in front of the stock parser: the Autoware oracle
//! says a `lanelet2.io.load` after importing the extension still reads lat/lon, so
//! neither does this.

use std::collections::HashMap;

use ll2_core::id::Id;
use ll2_core::point::Point;

use crate::osm::Document;

/// Which parser reads a `.osm`.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Parser {
    /// `osm_handler`: coordinates from latitude and longitude. Lanelet2's own.
    #[default]
    Osm,
    /// `autoware_osm_handler`: coordinates from `local_x` / `local_y` where present.
    AutowareOsm,
}

impl Parser {
    /// The name the C++ factory registers the parser under.
    pub fn name(self) -> &'static str {
        match self {
            Parser::Osm => "osm_handler",
            Parser::AutowareOsm => "autoware_osm_handler",
        }
    }

    /// The parser of a name, or `None` for one no handler is registered under.
    pub fn from_name(name: &str) -> Option<Parser> {
        match name {
            "osm_handler" => Some(Parser::Osm),
            "autoware_osm_handler" => Some(Parser::AutowareOsm),
            _ => None,
        }
    }
}

/// Replaces projected coordinates with the `local_x` / `local_y` a node carries.
///
/// Upstream does this *after* the stock parser has built the map, and then orients
/// every lanelet again -- see the caller. An area's ring, wound when it was built, is
/// not rewound; that is upstream's behaviour too.
///
/// A tag that is not a number is reported and the coordinate left alone; upstream
/// reaches `std::stod` with it, which throws out of the parse.
pub fn apply_local_coordinates(document: &Document, points: &HashMap<Id, Point>) -> Vec<String> {
    let mut errors = Vec::new();
    for node in document.nodes.values() {
        let Some(point) = points.get(&node.id) else {
            continue;
        };
        for (key, axis) in [("local_x", 0usize), ("local_y", 1usize)] {
            let Some(raw) = node.tags.get(key) else {
                continue;
            };
            match raw.trim().parse::<f64>() {
                Ok(value) if axis == 0 => point.set_x(value),
                Ok(value) => point.set_y(value),
                Err(_) => errors.push(format!(
                    "Error reading primitive with id {} from file: {key} is not a number: {raw}",
                    node.id
                )),
            }
        }
    }
    errors
}
