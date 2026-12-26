//! A full-screen picture with a slow zoom (drawn by the frame, see `chrome::picture`) and one bold line about it.
use super::*;
use crate::brand::B;
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct ImageCaption {
    /// File name in the images folder.
    pub image: String,
    pub caption: String,
    #[serde(default)]
    pub credit: String,
}

pub fn draw<'a>(d: &ImageCaption, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let cap = Block::new(&d.caption, W, 260.0, 74.0, 900);
    let y = 1060.0 - cap.height();
    let bar = 96.0 * prog(t, 0.1, 0.5);
    let size = fit(&d.credit, W, 21.0, 500);
    fframes::svgr!(
        <g>
            <rect x={450.0 - bar / 2.0} y={y - 34.0} width={bar.max(0.5)} height="7" rx="3.5" fill={B.acc.to_string()} />
            {cap.draw(450.0, y, "#ffffff", "middle", t, 0.15)}
            {fade(t, 0.5, 0.4, text(450.0, 1100.0, size, 500, SOFT, "middle", d.credit.clone()))}
        </g>
    )
}

fn wide<'a>(d: &ImageCaption, at: &At) -> Svgr<'a> {
    let t = at.t;
    let cap = Block::new(&d.caption, 1200.0, 170.0, 76.0, 900);
    let y = 640.0 - cap.height();
    let bar = 110.0 * prog(t, 0.1, 0.5);
    fframes::svgr!(
        <g>
            <rect x={800.0 - bar / 2.0} y={y - 32.0} width={bar.max(0.5)} height="7" rx="3.5" fill={B.acc.to_string()} />
            {cap.draw(800.0, y, "#ffffff", "middle", t, 0.15)}
            {fade(t, 0.5, 0.4, text(800.0, 674.0, fit(&d.credit, WW, 20.0, 500), 500, SOFT, "middle", d.credit.clone()))}
        </g>
    )
}
