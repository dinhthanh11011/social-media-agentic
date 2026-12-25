//! Scene 15 placeholder: replace with the real scene. Time `t` is seconds from the scene start.
use crate::brand::B;
use crate::kit::*;
use crate::scenes::Def;
use fframes::Svgr;

pub fn def() -> Def {
    Def { ..Default::default() }
}

pub fn draw(t: f32, _dur: f32) -> Svgr<'static> {
    let _ = B;
    fade(t, 0.0, 0.4, title(700.0, &[("Cảnh 15", "#eef2f6")]))
}
