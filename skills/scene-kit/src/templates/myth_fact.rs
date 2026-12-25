//! What people believe, crossed out, and what is true.
use super::*;
use crate::brand::{B, Lang, rgba};
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct MythFact {
    pub myth: String,
    pub fact: String,
}

pub fn draw<'a>(d: &MythFact, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let (ml, fl) = if B.lang == Lang::Vi { ("LẦM TƯỞNG", "SỰ THẬT") } else { ("MYTH", "FACT") };
    let myth = Block::new(&d.myth, W - 112.0, 230.0, 48.0, 700);
    let fact = Block::new(&d.fact, W - 112.0, 270.0, 56.0, 800);
    let (mh, fh) = (myth.height() + 150.0, fact.height() + 158.0);
    let y = center(200.0, mh + 44.0 + fh);
    let fy = y + mh + 44.0;
    let a = at.cue(1, 2).max(1.0);
    let done = prog(t, a - 0.5, 0.4);
    let strikes: Vec<Svgr<'a>> = myth
        .lines
        .iter()
        .enumerate()
        .map(|(i, l)| {
            let p = prog(t, a - 0.55 + i as f32 * 0.1, 0.35);
            let ly = y + 112.0 + (i as f32 + 0.52) * myth.size * myth.lead;
            let w = tw(l, INTER, myth.size, 700);
            op(clamp01(p * 6.0), fframes::svgr!(<line x1={X + 50.0} y1={ly} x2={X + 50.0 + (w + 12.0) * p + 0.5} y2={ly} stroke={B.crit.to_string()} stroke-width="6" stroke-linecap="round" />))
        })
        .collect();
    fframes::svgr!(
        <g>
            {pop(t, 0.0, 450.0, y + mh / 2.0, fframes::svgr!(<g opacity={1.0 - 0.35 * done}>
                {glass(X, y, W, mh, 30.0)}
                <rect x={X} y={y} width={W} height={mh} rx="30" fill={rgba(B.crit, 0.05)} stroke={rgba(B.crit, 0.4)} stroke-width="2" />
                {tick(X + 80.0, y + 62.0, 46.0, false)}
                {text(X + 118.0, y + 73.0, 30.0, 900, B.crit, "start", ml)}
                {myth.draw(X + 56.0, y + 112.0, FG, "start", t, 0.1)}
                {strikes}
            </g>))}
            {ghost(t, a, X, fy, W, fh, "?")}
            {pop(t, a, 450.0, fy + fh / 2.0, fframes::svgr!(<g>
                {card("fact", X, fy, W, fh, t, Some(false))}
                <rect x={X} y={fy} width={W} height={fh} rx="28" fill={rgba(B.acc, 0.08)} />
                <rect x={X + 57.0} y={fy + 39.0} width="46" height="46" rx="13" fill={B.acc.to_string()} />
                <path d={format!("M{} {} l8 8 l15 -16", X + 68.5, fy + 63.0)} fill="none" stroke="#05070b" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round" />
                {text(X + 118.0, fy + 73.0, 30.0, 900, B.acc, "start", fl)}
                {fact.draw(X + 56.0, fy + 114.0, "#ffffff", "start", t, a + 0.1)}
            </g>))}
        </g>
    )
}

fn wide<'a>(d: &MythFact, at: &At) -> Svgr<'a> {
    let t = at.t;
    let (ml, fl) = if B.lang == Lang::Vi { ("LẦM TƯỞNG", "SỰ THẬT") } else { ("MYTH", "FACT") };
    let (w, gap) = (660.0, 40.0);
    let myth = Block::new(&d.myth, w - 112.0, 300.0, 56.0, 700);
    let fact = Block::new(&d.fact, w - 112.0, 300.0, 56.0, 800);
    let h = myth.height().max(fact.height()) + 170.0;
    let y = wide_center(WTOP, h);
    let fx = WX + w + gap;
    let a = at.cue(1, 2).max(1.0);
    let done = prog(t, a - 0.5, 0.4);
    let strikes: Vec<Svgr<'a>> = myth
        .lines
        .iter()
        .enumerate()
        .map(|(i, l)| {
            let p = prog(t, a - 0.55 + i as f32 * 0.1, 0.35);
            let ly = y + 118.0 + (i as f32 + 0.52) * myth.size * myth.lead;
            op(clamp01(p * 6.0), fframes::svgr!(<line x1={WX + 50.0} y1={ly} x2={WX + 50.0 + (tw(l, INTER, myth.size, 700) + 12.0) * p + 0.5} y2={ly} stroke={B.crit.to_string()} stroke-width="6" stroke-linecap="round" />))
        })
        .collect();
    fframes::svgr!(
        <g>
            {pop(t, 0.0, WX + w / 2.0, y + h / 2.0, fframes::svgr!(<g opacity={1.0 - 0.35 * done}>
                {glass(WX, y, w, h, 30.0)}
                <rect x={WX} y={y} width={w} height={h} rx="30" fill={rgba(B.crit, 0.05)} stroke={rgba(B.crit, 0.4)} stroke-width="2" />
                {tick(WX + 80.0, y + 66.0, 48.0, false)}
                {text(WX + 120.0, y + 78.0, 33.0, 900, B.crit, "start", ml)}
                {myth.draw(WX + 56.0, y + 118.0, FG, "start", t, 0.1)}
                {strikes}
            </g>))}
            {ghost(t, a, fx, y, w, h, "?")}
            {pop(t, a, fx + w / 2.0, y + h / 2.0, fframes::svgr!(<g>
                {card("fact", fx, y, w, h, t, Some(false))}
                <rect x={fx} y={y} width={w} height={h} rx="28" fill={rgba(B.acc, 0.08)} />
                <rect x={fx + 56.0} y={y + 42.0} width="48" height="48" rx="13" fill={B.acc.to_string()} />
                <path d={format!("M{} {} l8 8 l15 -16", fx + 68.5, y + 67.0)} fill="none" stroke="#05070b" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round" />
                {text(fx + 120.0, y + 78.0, 33.0, 900, B.acc, "start", fl)}
                {fact.draw(fx + 56.0, y + 118.0, "#ffffff", "start", t, a + 0.1)}
            </g>))}
        </g>
    )
}
