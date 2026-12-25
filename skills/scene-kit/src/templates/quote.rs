//! A short sentence worth reading twice, with who said it.
use super::*;
use crate::brand::{B, rgba};
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Quote {
    pub text: String,
    pub author: String,
}

pub fn draw<'a>(d: &Quote, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let q = Block::new(&d.text, W - 120.0, 520.0, 66.0, 800);
    let card_h = q.height() + 250.0;
    let y = center(240.0, card_h);
    let size = fit(&d.author, W - 220.0, 34.0, 600);
    let aw = tw(&d.author, INTER, size, 600);
    let a = at.cue(1, 2).max(0.6);
    let ay = y + 120.0 + q.height() + 70.0;
    // two filled commas: a quotation mark that needs no font glyph
    let mark = |x: f32| format!("M{x} {} c0 -34 18 -58 46 -66 l6 14 c-16 7 -25 19 -26 33 l22 0 l0 44 l-48 0 Z", y + 48.0);
    fframes::svgr!(
        <g>
            {pop(t, 0.0, 450.0, y + card_h / 2.0, fframes::svgr!(<g>
                {card("quote", X, y, W, card_h, t, Some(false))}
                <circle cx={X + 120.0} cy={y + 30.0} r="80" fill={rgba(B.acc, 0.22)} filter="url(#f-shadow)" />
                <path d={mark(X + 60.0)} fill={B.acc.to_string()} />
                <path d={mark(X + 122.0)} fill={B.acc.to_string()} />
            </g>))}
            {q.draw(X + 60.0, y + 120.0, FG, "start", t, 0.15)}
            {fade(t, a, 0.5, fframes::svgr!(<g>
                <rect x={X + 60.0} y={ay - size * 0.36 - 2.0} width="44" height="4" rx="2" fill={B.crit.to_string()} />
                {text(X + 122.0, ay, size, 600, B.crit_l, "start", d.author.clone())}
                <rect x={X + 122.0} y={ay + 14.0} width={(aw * prog(t, a + 0.2, 0.6)).max(0.5)} height="2" fill={rgba(B.crit, 0.35)} />
            </g>))}
        </g>
    )
}

fn wide<'a>(d: &Quote, at: &At) -> Svgr<'a> {
    let t = at.t;
    let q = Block::new(&d.text, 1040.0, 300.0, 72.0, 800);
    let h = q.height() + 190.0;
    let (x, y, w) = (180.0, wide_center(WTOP + 30.0, h), 1240.0);
    let a = at.cue(1, 2).max(0.6);
    let ay = y + 74.0 + q.height() + 62.0;
    let size = fit(&d.author, 900.0, 38.0, 600);
    let mark = |mx: f32| format!("M{mx} {} c0 -34 18 -58 46 -66 l6 14 c-16 7 -25 19 -26 33 l22 0 l0 44 l-48 0 Z", y + 42.0);
    fframes::svgr!(
        <g>
            {pop(t, 0.0, 800.0, y + h / 2.0, fframes::svgr!(<g>
                {card("quote", x, y, w, h, t, Some(false))}
                <circle cx={x + 120.0} cy={y + 24.0} r="80" fill={rgba(B.acc, 0.22)} filter="url(#f-shadow)" />
                <path d={mark(x + 60.0)} fill={B.acc.to_string()} />
                <path d={mark(x + 122.0)} fill={B.acc.to_string()} />
            </g>))}
            {q.draw(x + 100.0, y + 74.0, FG, "start", t, 0.15)}
            {fade(t, a, 0.5, fframes::svgr!(<g>
                <rect x={x + 100.0} y={ay - size * 0.36 - 2.0} width="44" height="4" rx="2" fill={B.crit.to_string()} />
                {text(x + 162.0, ay, size, 600, B.crit_l, "start", d.author.clone())}
            </g>))}
        </g>
    )
}
