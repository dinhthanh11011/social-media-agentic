//! Two things side by side and what the difference means.
use super::*;
use crate::brand::{B, rgba};
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Side {
    pub title: String,
    pub value: String,
    #[serde(default)]
    pub note: String,
}

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Compare2 {
    pub left: Side,
    pub right: Side,
    #[serde(default)]
    pub verdict: String,
}

fn side<'a>(s: &Side, x: f32, y: f32, w: f32, h: f32, right: bool, t: f32, a: f32) -> Svgr<'a> {
    let (c, light, id) = if right { (B.crit, B.crit_l, "cmp-r") } else { (B.acc, B.acc_l, "cmp-l") };
    let cx = x + w / 2.0;
    let title = Block::new(&s.title, w - 48.0, 120.0, 48.0, 800);
    let value = Block::new(&s.value, w - 40.0, 210.0, 112.0, 900);
    let note = Block::new(&s.note, w - 40.0, 156.0, 38.0, 600);
    let vy = y + 170.0 + (220.0 - value.height()) / 2.0;
    pop(t, a, cx, y + h / 2.0, fframes::svgr!(
        <g>
            {card(id, x, y, w, h, t, Some(right))}
            <rect x={x + w / 2.0 - 34.0} y={y} width="68" height="6" rx="3" fill={c.to_string()} />
            {title.draw(cx, y + 34.0 + (110.0 - title.height()) / 2.0, light, "middle", t, a)}
            <circle cx={cx} cy={y + 280.0} r="105" fill={rgba(c, 0.16)} filter="url(#f-shadow)" />
            {value.draw(cx, vy, c, "middle", t, a + 0.15)}
            {note.draw(cx, y + 410.0, SOFT, "middle", t, a + 0.3)}
        </g>
    ))
}

pub fn draw<'a>(d: &Compare2, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let n = if d.verdict.is_empty() { 2 } else { 3 };
    let (w, h) = (376.0, 580.0);
    let verdict = Block::new(&d.verdict, W - 80.0, 130.0, 46.0, 800);
    let vh = if n == 3 { verdict.height() + 56.0 } else { 0.0 };
    let y = center(200.0, h + if n == 3 { 40.0 + vh } else { 0.0 });
    let (b, vy) = (at.cue(1, n), y + h + 40.0);
    let vs = pop(t, b, 450.0, y + h / 2.0, fframes::svgr!(
        <g>
            <circle cx="450" cy={y + 90.0} r="34" fill="#0b1119" stroke="rgba(255,255,255,0.16)" stroke-width="1.5" />
            {text(450.0, y + 98.0, 23.0, 900, FG, "middle", "VS")}
        </g>
    ));
    let last = (n == 3).then(|| {
        let a = at.cue(2, n);
        pop(t, a, 450.0, vy + vh / 2.0, fframes::svgr!(
            <g>
                <rect x={X} y={vy} width={W} height={vh} rx="26" fill={rgba(B.acc, 0.10)} stroke={rgba(B.acc, 0.45)} stroke-width="1.5" />
                {verdict.draw(450.0, vy + 28.0, FG, "middle", t, a)}
            </g>
        ))
    });
    fframes::svgr!(<g>{side(&d.left, X, y, w, h, false, t, at.cue(0, n))}{ghost(t, b, X + W - w, y, w, h, "?")}{side(&d.right, X + W - w, y, w, h, true, t, b)}{vs}{last}</g>)
}

fn wide<'a>(d: &Compare2, at: &At) -> Svgr<'a> {
    let t = at.t;
    let n = if d.verdict.is_empty() { 2 } else { 3 };
    let verdict = Block::new(&d.verdict, WW - 80.0, 60.0, 46.0, 800);
    let vh = if n == 3 { verdict.height() + 44.0 } else { 0.0 };
    let (w, h) = (650.0, if n == 3 { 400.0 } else { 460.0 });
    let y = wide_center(WTOP, h + if n == 3 { 30.0 + vh } else { 0.0 });
    let half = |s: &Side, x: f32, right: bool, a: f32| -> Svgr<'a> {
        let (c, light, id) = if right { (B.crit, B.crit_l, "cmp-r") } else { (B.acc, B.acc_l, "cmp-l") };
        let cx = x + w / 2.0;
        let title = Block::new(&s.title, w - 60.0, 60.0, 46.0, 800);
        let value = Block::new(&s.value, w - 60.0, 190.0, 150.0, 900);
        let note = Block::new(&s.note, w - 80.0, 84.0, 34.0, 500);
        pop(t, a, cx, y + h / 2.0, fframes::svgr!(
            <g>
                {card(id, x, y, w, h, t, Some(right))}
                <rect x={cx - 40.0} y={y} width="80" height="6" rx="3" fill={c.to_string()} />
                <circle cx={cx} cy={y + 190.0} r="110" fill={rgba(c, 0.16)} filter="url(#f-shadow)" />
                {title.draw(cx, y + 34.0, light, "middle", t, a)}
                {value.draw(cx, y + 96.0 + (h - 210.0 - value.height()) / 2.0, c, "middle", t, a + 0.15)}
                {note.draw(cx, y + h - 34.0 - note.height(), SOFT, "middle", t, a + 0.3)}
            </g>
        ))
    };
    let b = at.cue(1, n);
    let vy = y + h + 30.0;
    let last = (n == 3).then(|| {
        let a = at.cue(2, n);
        pop(t, a, 800.0, vy + vh / 2.0, fframes::svgr!(
            <g>
                <rect x={WX} y={vy} width={WW} height={vh} rx="26" fill={rgba(B.acc, 0.10)} stroke={rgba(B.acc, 0.45)} stroke-width="1.5" />
                {verdict.draw(800.0, vy + 22.0, FG, "middle", t, a)}
            </g>
        ))
    });
    fframes::svgr!(
        <g>
            {half(&d.left, WX, false, at.cue(0, n))}{ghost(t, b, WX + WW - w, y, w, h, "?")}{half(&d.right, WX + WW - w, true, b)}
            {pop(t, b, 800.0, y + h / 2.0, fframes::svgr!(<g>
                <circle cx="800" cy={y + h / 2.0} r="44" fill="#0b1119" stroke="rgba(255,255,255,0.16)" stroke-width="1.5" />
                {text(800.0, y + h / 2.0 + 10.0, 28.0, 900, FG, "middle", "VS")}
            </g>))}
            {last}
        </g>
    )
}
