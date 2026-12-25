//! The workhorse: one idea with an icon, a bold statement and a short explanation.
use super::icons::{Icon, medallion};
use super::*;
use crate::brand::B;
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct FactCard {
    #[serde(default)]
    pub kicker: String,
    pub title: String,
    pub body: String,
    #[serde(default)]
    pub icon: Icon,
}

pub fn draw<'a>(d: &FactCard, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let title = Block::new(&d.title, W, 250.0, 72.0, 900);
    let body = Block::new(&d.body, W - 104.0, 230.0, 42.0, 600);
    let icon_h = if d.icon == Icon::None { 0.0 } else { 280.0 };
    let kick_h = if d.kicker.is_empty() { 0.0 } else { 54.0 };
    let card_h = body.height() + 84.0;
    let mut y = center(200.0, icon_h + kick_h + title.height() + 44.0 + card_h);
    let mut out: Vec<Svgr<'a>> = Vec::new();
    if icon_h > 0.0 {
        out.push(pop(t, 0.0, 450.0, y + 120.0, medallion(d.icon, 450.0, y + 120.0, 98.0, t)));
        y += icon_h;
    }
    if kick_h > 0.0 {
        let s = d.kicker.to_uppercase();
        let k = (560.0 / (tw(&s, INTER, 24.0, 700) + 3.0 * s.chars().count() as f32)).min(1.0);
        out.push(fade(t, 0.05, 0.4, fframes::svgr!(
            <text x="451.5" y={y + 26.0} font-family="Inter" font-size={24.0 * k} font-weight="700" letter-spacing={3.0 * k} fill={B.acc.to_string()} text-anchor="middle">{s}</text>
        )));
        y += kick_h;
    }
    out.push(title.draw(450.0, y, FG, "middle", t, 0.1));
    y += title.height() + 44.0;
    let a = at.cue(1, 2).max(0.5);
    out.push(pop(t, a, 450.0, y + card_h / 2.0, fframes::svgr!(
        <g>{card("fact", X, y, W, card_h, t, Some(false))}{body.draw(450.0, y + 42.0, SOFT, "middle", t, a + 0.1)}</g>
    )));
    fframes::svgr!(<g>{out}</g>)
}

fn wide<'a>(d: &FactCard, at: &At) -> Svgr<'a> {
    let t = at.t;
    let has = d.icon != Icon::None;
    let (x, w) = if has { (560.0, 920.0) } else { (220.0, 1160.0) };
    let title = Block::new(&d.title, w, 210.0, 84.0, 900);
    let body = Block::new(&d.body, w - 88.0, 170.0, 44.0, 600);
    let kick_h = if d.kicker.is_empty() { 0.0 } else { 54.0 };
    let card_h = body.height() + 72.0;
    let mut y = wide_center(WTOP, kick_h + title.height() + 36.0 + card_h);
    let kicker = (!d.kicker.is_empty()).then(|| {
        let s = d.kicker.to_uppercase();
        fade(t, 0.05, 0.4, fframes::svgr!(<text x={x} y={y + 26.0} font-family="Inter" font-size="25" font-weight="700" letter-spacing="3" fill={B.acc.to_string()}>{s}</text>))
    });
    y += kick_h;
    let cy = y + title.height() + 36.0;
    let a = at.cue(1, 2).max(0.5);
    fframes::svgr!(
        <g>
            {has.then(|| pop(t, 0.0, 320.0, 415.0, medallion(d.icon, 320.0, 415.0, 140.0, t)))}
            {kicker}
            {title.draw(x, y, FG, "start", t, 0.1)}
            {pop(t, a, x + w / 2.0, cy + card_h / 2.0, fframes::svgr!(<g>{card("fact", x, cy, w, card_h, t, Some(false))}{body.draw(x + 44.0, cy + 36.0, SOFT, "start", t, a + 0.1)}</g>))}
        </g>
    )
}
