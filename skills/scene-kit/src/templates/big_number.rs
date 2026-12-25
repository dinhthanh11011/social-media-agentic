//! One striking number that counts up.
use super::*;
use crate::brand::{B, rgba};
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct BigNumber {
    pub value: f32,
    #[serde(default)]
    pub decimals: usize,
    #[serde(default)]
    pub unit: String,
    pub label: String,
    #[serde(default)]
    pub note: String,
}

impl BigNumber {
    /// "15" + "°F" reads as one figure; "billion tonnes a year" needs its own line.
    fn split(&self) -> (&str, &str) {
        if self.unit.chars().count() <= 3 { (&self.unit, "") } else { ("", &self.unit) }
    }
}

pub fn draw<'a>(d: &BigNumber, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let label = Block::new(&d.label, W, 190.0, 60.0, 800);
    let (tail, unit) = d.split();
    let unit = Block::new(unit, W, 140.0, 70.0, 800);
    let note = Block::new(&d.note, W - 96.0, 150.0, 38.0, 600);
    let dec = d.decimals.min(3);
    let size = fit(&format!("{}{tail}", num(d.value, dec)), W, 290.0, 900);
    let (num_h, bar_h) = (size * 1.04, 54.0);
    let note_h = if d.note.is_empty() { 0.0 } else { note.height() + 60.0 };
    let y = center(200.0, label.height() + 34.0 + num_h + unit.height() + bar_h + note_h);
    let ny = y + label.height() + 34.0;
    let uy = ny + num_h;
    let by = uy + unit.height() + bar_h;
    let p = prog(t, 0.25, 1.5);
    let cy = ny + num_h * 0.5;
    // a last little jump when the count lands
    let hit = clamp01((t - 1.55) / 0.35);
    let s = 1.0 + 0.06 * (hit * std::f32::consts::PI).sin();
    let tf = format!("translate({:.2} {:.2}) scale({s:.4})", 450.0 * (1.0 - s), cy * (1.0 - s));
    let rings: Vec<Svgr<'a>> = (0..3)
        .map(|i| {
            let q = clamp01((t - 1.5 - i as f32 * 0.16) / 1.1);
            let o = if q > 0.0 && q < 1.0 { 0.5 * (1.0 - q) } else { 0.0 };
            op(o, fframes::svgr!(<ellipse cx="450" cy={cy} rx={300.0 + 260.0 * out3(q)} ry={130.0 + 170.0 * out3(q)} fill="none" stroke={B.acc.to_string()} stroke-width="3" />))
        })
        .collect();
    let note_g = (!d.note.is_empty()).then(|| {
        let a = at.cue(1, 2).max(1.0);
        pop(t, a, 450.0, by + note_h / 2.0, fframes::svgr!(<g>{glass(X, by, W, note_h, 26.0)}{note.draw(450.0, by + 30.0, SOFT, "middle", t, a)}</g>))
    });
    fframes::svgr!(
        <g>
            <ellipse cx="450" cy={cy + 20.0} rx={300.0 + 60.0 * p} ry={150.0 + 30.0 * p + 6.0 * (t * 2.0).sin()} fill={rgba(B.acc, 0.24)} filter="url(#f-shadow)" />
            {rings}
            {label.draw(450.0, y, FG, "middle", t, 0.0)}
            <g transform={tf}>{op(prog(t, 0.15, 0.3), text(450.0, ny + size * 0.8, size, 900, B.acc, "middle", format!("{}{tail}", num(d.value * p, dec))))}</g>
            {unit.draw(450.0, uy, B.acc_l, "middle", t, 0.5)}
            {note_g}
        </g>
    )
}

fn wide<'a>(d: &BigNumber, at: &At) -> Svgr<'a> {
    let t = at.t;
    let dec = d.decimals.min(3);
    // number on the left, what it means on the right
    let (tail, unit) = d.split();
    let size = fit(&format!("{}{tail}", num(d.value, dec)), 720.0, 330.0, 900);
    let unit = Block::new(unit, 720.0, 130.0, 66.0, 800);
    let left_h = size * 1.04 + unit.height();
    let y = wide_center(WTOP, left_h);
    let p = prog(t, 0.25, 1.5);
    let s = 1.0 + 0.05 * (clamp01((t - 1.55) / 0.35) * std::f32::consts::PI).sin();
    let (cx, cy) = (WX + 360.0, y + size * 0.52);
    let tf = format!("translate({:.2} {:.2}) scale({s:.4})", cx * (1.0 - s), cy * (1.0 - s));
    let label = Block::new(&d.label, 520.0, 230.0, 66.0, 800);
    let note = Block::new(&d.note, 456.0, 190.0, 38.0, 600);
    let note_h = if d.note.is_empty() { 0.0 } else { note.height() + 60.0 };
    let gap = if d.note.is_empty() { 0.0 } else { 40.0 };
    let ry = wide_center(WTOP, label.height() + gap + note_h);
    let ny = ry + label.height() + gap;
    let note_g = (!d.note.is_empty()).then(|| {
        let a = at.cue(1, 2).max(1.0);
        pop(t, a, 1220.0, ny + note_h / 2.0, fframes::svgr!(<g>{glass(960.0, ny, 520.0, note_h, 26.0)}{note.draw(992.0, ny + 30.0, SOFT, "start", t, a)}</g>))
    });
    fframes::svgr!(
        <g>
            <ellipse cx={cx} cy={cy} rx={300.0 + 60.0 * p} ry={170.0 + 30.0 * p} fill={rgba(B.acc, 0.24)} filter="url(#f-shadow)" />
            <g transform={tf}>{op(prog(t, 0.15, 0.3), text(cx, y + size * 0.8, size, 900, B.acc, "middle", format!("{}{tail}", num(d.value * p, dec))))}</g>
            {unit.draw(cx, y + size * 1.04, B.acc_l, "middle", t, 0.5)}
            <rect x="900" y={y} width="4" height={(left_h * prog(t, 0.2, 0.6)).max(0.5)} rx="2" fill={rgba(B.acc, 0.35)} />
            {label.draw(960.0, ry, FG, "start", t, 0.0)}
            {note_g}
        </g>
    )
}
