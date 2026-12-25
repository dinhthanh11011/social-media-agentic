//! The bespoke scene. In this repo it draws the normal hook; a bespoke run replaces `draw` in its own copy of the kit.
use super::At;
use super::hook_title::{self, HookTitle};
use fframes::Svgr;

pub fn draw<'a>(d: &HookTitle, at: &At) -> Svgr<'a> {
    hook_title::draw(d, at)
}
