//! The opening: question, huge keyword, a teaser line and up to two number chips. Complete at t = 0: frame 0 is the cover.
use super::drawing::{COVER_H, CW, canvas};
use super::icons::{Icon, medallion};
use super::*;
use crate::brand::{B, rgba};
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct HookTitle {
    #[serde(default)]
    pub pill: String,
    pub line1: String,
    pub keyword: String,
    /// Teaser as coloured runs: [text, "acc" | "crit" | "fg"].
    #[serde(default)]
    pub sub_runs: Vec<(String, Tone)>,
    /// Up to two [big, small] facts.
    #[serde(default)]
    pub chips: Vec<(String, String)>,
    #[serde(default)]
    pub icon: Icon,
    /// The picture of the cover, on a 1000 x 560 canvas (see drawing.rs). It takes the place of the icon.
    #[serde(default)]
    pub shapes: Vec<super::drawing::Shape>,
}

#[derive(Deserialize, Debug, Clone, Copy)]
#[serde(rename_all = "lowercase")]
pub enum Tone {
    Acc,
    Crit,
    Fg,
}

impl Tone {
    fn color(self) -> &'static str {
        match self {
            Tone::Acc => B.acc,
            Tone::Crit => B.crit,
            Tone::Fg => "#dbe7f3",
        }
    }
}

fn chip<'a>(x: f32, cy: f32, main: &str, small: &str, first: bool, k: f32) -> (Svgr<'a>, f32) {
    let (a, b) = (30.0 * k, 21.0 * k);
    let mw = tw(main, INTER, a, 800);
    let w = mw + tw(small, INTER, b, 600) + (if small.is_empty() { 48.0 } else { 58.0 }) * k;
    let (st, fill) = if first { (rgba(B.crit, 0.5), B.crit) } else { (rgba(B.acc, 0.35), "#ffffff") };
    let svg = fframes::svgr!(
        <g>
            <rect x={x} y={cy - 32.0 * k} width={w} height={64.0 * k} rx={18.0 * k} fill="rgba(8,20,36,0.85)" stroke={st} stroke-width="1.2" />
            {text(x + 24.0 * k, cy + 11.0 * k, a, 800, fill, "start", main)}
            {text(x + 34.0 * k + mw, cy + 11.0 * k, b, 600, SOFT, "start", small)}
        </g>
    );
    (svg, w)
}

/// Rings and orbiting sparks: what the eye rests on under the title.
fn orbit<'a>(cx: f32, cy: f32, t: f32) -> Svgr<'a> {
    let rings: Vec<Svgr<'a>> = (0..3)
        .map(|i| {
            let p = ((t * 0.16 + i as f32 / 3.0) % 1.0).abs();
            fframes::svgr!(<circle cx={cx} cy={cy} r={110.0 + p * 190.0} fill="none" stroke={rgba(B.acc, 0.38 * (1.0 - p))} stroke-width="2" />)
        })
        .collect();
    let sparks: Vec<Svgr<'a>> = (0..14)
        .map(|i| {
            let f = i as f32;
            let r = 140.0 + hash(f, 1.0) * 190.0;
            let a = hash(f, 2.0) * 6.28 + t * (0.25 + hash(f, 3.0) * 0.4) * if i % 2 == 0 { 1.0 } else { -1.0 };
            let c = if i % 3 == 0 { B.crit } else { B.acc_l }.to_string();
            fframes::svgr!(<circle cx={cx + a.cos() * r} cy={cy + a.sin() * r * 0.42} r={2.5 + hash(f, 4.0) * 4.0} fill={c} opacity={0.35 + 0.5 * hash(f, 5.0)} />)
        })
        .collect();
    fframes::svgr!(<g>{rings}{sparks}</g>)
}

pub fn draw<'a>(d: &HookTitle, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let mut y = 200.0;
    let mut out: Vec<Svgr<'a>> = Vec::new();
    if !d.pill.is_empty() {
        let s = d.pill.to_uppercase();
        let size = fit(&s, 600.0, 22.0, 700);
        let pw = tw(&s, INTER, size, 700) + 3.0 * s.chars().count() as f32 + 48.0;
        out.push(fframes::svgr!(
            <g>
                <rect x={450.0 - pw / 2.0} y={y} width={pw} height="47" rx="23.5" fill={rgba(B.acc, 0.12)} stroke={rgba(B.acc, 0.35)} stroke-width="1.2" />
                <text x="451.5" y={y + 31.0} font-family="Inter" font-size={size} font-weight="700" letter-spacing="3" fill={B.acc_l.to_string()} text-anchor="middle">{s}</text>
            </g>
        ));
    }
    y += 75.0;
    let pictured = !d.shapes.is_empty(); // then the picture gets the room: tighter title, no teaser line
    let l1 = Block::new(&d.line1, W, if pictured { 172.0 } else { 200.0 }, if pictured { 76.0 } else { 88.0 }, 900);
    out.push(l1.draw(450.0, y, "#ffffff", "middle", 9.0, 0.0));
    y += l1.height() + 8.0;
    let kw = Block::new(&d.keyword, W, if pictured { 190.0 } else { 260.0 }, 168.0, 900);
    let s = 1.0 + 0.025 * (t * 3.0).sin();
    let mid = y + kw.height() / 2.0;
    let tf = format!("translate({:.2} {:.2}) scale({s:.4})", 450.0 * (1.0 - s), mid * (1.0 - s));
    out.push(fframes::svgr!(
        <g transform={tf}>
            <g filter="url(#f-shadow)" opacity="0.4">{kw.draw(450.0, y, B.crit, "middle", 9.0, 0.0)}</g>
            {kw.draw(450.0, y, B.crit, "middle", 9.0, 0.0)}
        </g>
    ));
    y += kw.height() + 24.0;
    if !d.sub_runs.is_empty() && !pictured {
        let whole: String = d.sub_runs.iter().map(|r| r.0.as_str()).collect();
        let size = fit(&whole, W, 36.0, 600);
        let runs: Vec<(&str, &str)> = d.sub_runs.iter().map(|(s, c)| (s.as_str(), c.color())).collect();
        out.push(op(0.6 + 0.4 * prog(t, at.cue(1, 2), 0.5), rich(450.0, y + size, size, 600, "middle", &runs)));
        y += size + 30.0;
    }
    if !d.shapes.is_empty() {
        let bottom = if d.chips.is_empty() { 1100.0 } else { 1015.0 };
        let k = ((bottom - y) / COVER_H).min(0.9);
        let top = y + (bottom - y - COVER_H * k) / 2.0;
        out.push(canvas(&d.shapes, at, 450.0 - CW * k / 2.0, top, k, COVER_H, false));
    }
    let art = (y + 1000.0) / 2.0;
    let k = ((1000.0 - y) / 330.0).clamp(0.45, 1.0);
    let shrink = format!("translate({:.2} {:.2}) scale({k:.3})", 450.0 * (1.0 - k), art * (1.0 - k));
    let center = if d.icon == Icon::None {
        fframes::svgr!(<g>{crate::chrome::logo(380.0, art - 70.0, 140.0)}</g>)
    } else {
        medallion(d.icon, 450.0, art, 92.0, t)
    };
    if d.shapes.is_empty() {
        out.push(fframes::svgr!(<g transform={shrink}>{orbit(450.0, art, t)}{center}</g>));
    }
    if !d.chips.is_empty() {
        let width = |k: f32| d.chips.iter().take(2).map(|(a, b)| chip(0.0, 0.0, a, b, true, k).1).sum::<f32>() + 18.0 * (d.chips.len().min(2) - 1) as f32;
        let k = (W / width(1.0)).min(1.4);
        let mut x = 450.0 - width(k) / 2.0;
        for (i, (a, b)) in d.chips.iter().take(2).enumerate() {
            let (c, w) = chip(x, 1062.0, a, b, i == 0, k);
            out.push(c);
            x += w + 18.0;
        }
    }
    fframes::svgr!(<g>{out}</g>)
}

fn wide<'a>(d: &HookTitle, at: &At) -> Svgr<'a> {
    let t = at.t;
    let w = if d.shapes.is_empty() { 900.0 } else { 690.0 };
    let l1 = Block::new(&d.line1, w, 190.0, 92.0, 900);
    let kw = Block::new(&d.keyword, w, 230.0, 190.0, 900);
    let whole: String = d.sub_runs.iter().map(|r| r.0.as_str()).collect();
    let size = fit(&whole, w, 42.0, 600);
    let sub_h = if whole.is_empty() { 0.0 } else { size + 34.0 };
    let pill_h = if d.pill.is_empty() { 0.0 } else { 78.0 };
    let mut y = wide_center(WTOP, pill_h + l1.height() + kw.height() + 12.0 + sub_h);
    let pill = (!d.pill.is_empty()).then(|| {
        let s = d.pill.to_uppercase();
        let pw = tw(&s, INTER, 22.0, 700) + 3.0 * s.chars().count() as f32 + 48.0;
        fframes::svgr!(
            <g>
                <rect x={WX} y={y} width={pw} height="47" rx="23.5" fill={rgba(B.acc, 0.12)} stroke={rgba(B.acc, 0.35)} stroke-width="1.2" />
                <text x={WX + 24.0} y={y + 31.0} font-family="Inter" font-size="22" font-weight="700" letter-spacing="3" fill={B.acc_l.to_string()}>{s}</text>
            </g>
        )
    });
    y += pill_h;
    let ky = y + l1.height() + 6.0;
    let sy = ky + kw.height() + 6.0 + size;
    let runs: Vec<(&str, &str)> = d.sub_runs.iter().map(|(s, c)| (s.as_str(), c.color())).collect();
    let (ax, ay) = (1255.0, if d.chips.is_empty() { 415.0 } else { 370.0 });
    let art = if !d.shapes.is_empty() {
        let k = 0.68;
        canvas(&d.shapes, at, 1500.0 - CW * k, 415.0 - COVER_H * k / 2.0 - if d.chips.is_empty() { 0.0 } else { 45.0 }, k, COVER_H, false)
    } else if d.icon == Icon::None { crate::chrome::logo(ax - 95.0, ay - 95.0, 190.0) } else { medallion(d.icon, ax, ay, 118.0, t) };
    let n = d.chips.len().min(2);
    let width: f32 = d.chips.iter().take(2).map(|(a, b)| chip(0.0, 0.0, a, b, true, 1.0).1).sum::<f32>() + 18.0 * n.saturating_sub(1) as f32;
    let k = (440.0 / width.max(1.0)).min(1.0);
    let mut x = ax - width * k / 2.0;
    let chips: Vec<Svgr<'a>> = d
        .chips
        .iter()
        .take(2)
        .enumerate()
        .map(|(i, (a, b))| {
            let (c, cw) = chip(x, 625.0, a, b, i == 0, k);
            x += cw + 18.0 * k;
            c
        })
        .collect();
    fframes::svgr!(
        <g>
            {pill}
            {l1.draw(WX, y, "#ffffff", "start", 9.0, 0.0)}
            <g filter="url(#f-shadow)" opacity="0.4">{kw.draw(WX - 6.0, ky, B.crit, "start", 9.0, 0.0)}</g>
            {kw.draw(WX - 6.0, ky, B.crit, "start", 9.0, 0.0)}
            {op(0.6 + 0.4 * prog(t, at.cue(1, 2), 0.5), rich(WX, sy, size, 600, "start", &runs))}
            {d.shapes.is_empty().then(|| orbit(ax, ay, t))}{art}{chips}
        </g>
    )
}
