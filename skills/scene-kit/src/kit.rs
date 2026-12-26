//! Helpers for scenes, the Rust twin of the HTML kit's fx.js / base.css.
//! Stage = 900 x 1600 units (the HTML stage), output 1080 x 1920. Content lives in y 200..1150, x 44..856.
//! Everything is a pure function of the scene time `t` (seconds from the scene start).
//!
//! Colours: `B.acc`, `B.acc2`, `B.crit` … (brand.rs), `rgba(B.acc, .3)`. Shared gradients defined once in the root
//! `<defs>` (use them as `fill="url(#g-acc)"`): `g-acc` (acc → acc_l, horizontal), `g-acc2` (acc → acc2),
//! `g-crit` (crit_d → crit), `g-grey` (flat grey bar), `g-glass` (card fill, vertical).
use crate::brand::{B, Lang, rgba};
use fframes::Svgr;
use std::sync::OnceLock;

// ---------------------------------------------------------------- time / easing
pub fn clamp01(x: f32) -> f32 {
    x.clamp(0.0, 1.0)
}
pub fn lerp(a: f32, b: f32, p: f32) -> f32 {
    a + (b - a) * p
}
/// ease-out cubic, clamped
pub fn out3(x: f32) -> f32 {
    1.0 - (1.0 - clamp01(x)).powi(3)
}
/// ease-in-out cubic, clamped
pub fn inout(x: f32) -> f32 {
    let x = clamp01(x);
    if x < 0.5 { 4.0 * x * x * x } else { 1.0 - (-2.0 * x + 2.0).powi(3) / 2.0 }
}
/// overshooting ease-out ("back"), clamped input: 0 → 1 with a ~10 % overshoot
pub fn back(x: f32) -> f32 {
    let x = clamp01(x);
    let (c1, c3) = (1.9, 2.9);
    1.0 + c3 * (x - 1.0).powi(3) + c1 * (x - 1.0).powi(2)
}
/// 0 → 1 between a and a + d (ease-out)
pub fn prog(t: f32, a: f32, d: f32) -> f32 {
    out3((t - a) / d)
}
/// deterministic pseudo random in [0, 1)
pub fn hash(a: f32, b: f32) -> f32 {
    let x = (a * 12.9898 + b * 78.233).sin() * 43758.547;
    x - x.floor()
}
/// 1 when t is inside [a, b), with a short fade at both ends (like the HTML `c.vis`)
pub fn vis(t: f32, a: f32, b: f32, f: f32) -> f32 {
    clamp01((t - a) / f).min(clamp01((b - t) / f))
}

// ---------------------------------------------------------------- caption timing
/// One chunk of caps.json (align_caps.py): seconds from the scene start.
#[derive(serde::Deserialize, Clone, Debug)]
pub struct Cap {
    pub sub: String,
    pub a: f64,
    pub b: f64,
    pub w: Vec<f64>,
}
pub static CAPS: OnceLock<Vec<Option<Vec<Cap>>>> = OnceLock::new();

/// Scene-local time of word `j` of chunk `k` of scene `i` (word indexes as in timeline.txt, from 0).
/// `at(i, k, None)` = start of the chunk. Unknown scene / chunk → 0 (no voice yet).
pub fn at(i: usize, k: usize, j: Option<usize>) -> f32 {
    let Some(c) = CAPS.get().and_then(|c| c.get(i)).and_then(|c| c.as_ref()).and_then(|c| c.get(k)) else {
        return 0.0;
    };
    match j {
        None => c.a as f32,
        Some(j) => c.w.get(j.min(c.w.len().saturating_sub(1))).copied().unwrap_or(c.a) as f32,
    }
}
/// Number of caption chunks of scene `i` (0 = no captions).
pub fn chunk_count(i: usize) -> usize {
    CAPS.get().and_then(|c| c.get(i)).and_then(|c| c.as_ref()).map_or(0, Vec::len)
}
/// `at(i, k, Some(j))`
pub fn w(i: usize, k: usize, j: usize) -> f32 {
    at(i, k, Some(j))
}

// ---------------------------------------------------------------- numbers
/// 1,048,576 and 39.7 in English, 1.048.576 and 39,7 in Vietnamese
pub fn num(v: f32, dec: usize) -> String {
    let s = format!("{:.*}", dec, v.abs());
    let (int, frac) = s.split_once('.').map_or((s.as_str(), ""), |(a, b)| (a, b));
    let (group, point) = if B.lang == Lang::Vi { ('.', ',') } else { (',', '.') };
    let mut out = String::new();
    for (k, ch) in int.chars().enumerate() {
        if k > 0 && (int.len() - k) % 3 == 0 {
            out.push(group);
        }
        out.push(ch);
    }
    if !frac.is_empty() {
        out.push(point);
        out.push_str(frac);
    }
    if v < 0.0 { format!("−{out}") } else { out }
}
/// counter: 0 → `to` from a over d s (ease-out), formatted
pub fn count(t: f32, a: f32, d: f32, to: f32, dec: usize) -> String {
    num(to * prog(t, a, d), dec)
}

// ---------------------------------------------------------------- motion
/// Pop-in with a spring (HTML `pop`): returns (opacity, transform) for a `<g>` whose visual centre is (cx, cy).
/// dy = start offset (46), d = duration (.6), s0 = start scale (.92). Before `a`: opacity 0.
pub fn pop_tf(t: f32, a: f32, cx: f32, cy: f32, dy: f32, d: f32, s0: f32) -> (f32, String) {
    let p = clamp01((t - a) / d);
    let e = back(p);
    let o = out3(p * 1.6);
    let s = lerp(s0, 1.0, e);
    let y = (1.0 - e) * dy;
    (o, format!("translate({:.2} {:.2}) scale({:.4})", cx * (1.0 - s), cy * (1.0 - s) + y, s))
}
/// Wrap `child` in a pop-in with the default spring.
pub fn pop<'a>(t: f32, a: f32, cx: f32, cy: f32, child: Svgr<'a>) -> Svgr<'a> {
    pop_with(t, a, cx, cy, 46.0, 0.6, 0.92, child)
}
pub fn pop_with<'a>(t: f32, a: f32, cx: f32, cy: f32, dy: f32, d: f32, s0: f32, child: Svgr<'a>) -> Svgr<'a> {
    if t < a {
        return Svgr::empty();
    }
    let (o, tf) = pop_tf(t, a, cx, cy, dy, d, s0);
    fframes::svgr!(<g opacity={o} transform={tf}>{child}</g>)
}
/// Plain fade-in from a over d s.
pub fn fade<'a>(t: f32, a: f32, d: f32, child: Svgr<'a>) -> Svgr<'a> {
    if t < a {
        return Svgr::empty();
    }
    fframes::svgr!(<g opacity={out3((t - a) / d)}>{child}</g>)
}
/// Opacity wrapper (skips the subtree at 0).
pub fn op<'a>(o: f32, child: Svgr<'a>) -> Svgr<'a> {
    if o <= 0.001 {
        return Svgr::empty();
    }
    fframes::svgr!(<g opacity={o.min(1.0)}>{child}</g>)
}
/// Translate wrapper.
pub fn mv<'a>(x: f32, y: f32, child: Svgr<'a>) -> Svgr<'a> {
    fframes::svgr!(<g transform={format!("translate({x:.2} {y:.2})")}>{child}</g>)
}

// ---------------------------------------------------------------- text
pub const INTER: &str = "Inter";
pub const MONO: &str = "JetBrains Mono";

/// Text width in stage units, measured from the embedded font files (advance widths, no kerning).
/// Letter-spacing is not included: add `ls * chars`.
pub fn tw(s: &str, family: &str, size: f32, weight: u16) -> f32 {
    static FACES: OnceLock<Vec<(&'static str, u16, ttf_parser::Face<'static>)>> = OnceLock::new();
    let faces = FACES.get_or_init(|| {
        let files: [(&'static str, u16, &'static [u8]); 9] = [
            (INTER, 400, include_bytes!("../media/Inter-400.ttf")),
            (INTER, 500, include_bytes!("../media/Inter-500.ttf")),
            (INTER, 600, include_bytes!("../media/Inter-600.ttf")),
            (INTER, 700, include_bytes!("../media/Inter-700.ttf")),
            (INTER, 800, include_bytes!("../media/Inter-800.ttf")),
            (INTER, 900, include_bytes!("../media/Inter-900.ttf")),
            (MONO, 400, include_bytes!("../media/JetBrainsMono-400.ttf")),
            (MONO, 500, include_bytes!("../media/JetBrainsMono-500.ttf")),
            (MONO, 700, include_bytes!("../media/JetBrainsMono-700.ttf")),
        ];
        files.into_iter().filter_map(|(f, w, b)| ttf_parser::Face::parse(b, 0).ok().map(|face| (f, w, face))).collect()
    });
    let fam = if family == MONO { MONO } else { INTER };
    let face = faces
        .iter()
        .filter(|(f, _, _)| *f == fam)
        .min_by_key(|(_, w, _)| (*w as i32 - weight as i32).abs())
        .map(|(_, _, face)| face);
    let Some(face) = face else { return s.chars().count() as f32 * size * 0.55 };
    let upm = face.units_per_em() as f32;
    let adv: f32 = s
        .chars()
        .map(|ch| face.glyph_index(ch).and_then(|g| face.glyph_hor_advance(g)).unwrap_or((upm * 0.55) as u16) as f32)
        .sum();
    adv * size / upm
}

/// Text anchor: "start" | "middle" | "end".
pub fn text<'a>(x: f32, y: f32, size: f32, weight: u16, fill: &str, anchor: &'static str, s: impl Into<String>) -> Svgr<'a> {
    let s: String = s.into();
    let fill = fill.to_string();
    fframes::svgr!(<text x={x} y={y} font-family="Inter" font-size={size} font-weight={weight} fill={fill} text-anchor={anchor}>{s}</text>)
}
pub fn mono<'a>(x: f32, y: f32, size: f32, weight: u16, fill: &str, anchor: &'static str, s: impl Into<String>) -> Svgr<'a> {
    let s: String = s.into();
    let fill = fill.to_string();
    fframes::svgr!(<text x={x} y={y} font-family="JetBrains Mono" font-size={size} font-weight={weight} fill={fill} text-anchor={anchor}>{s}</text>)
}
/// Small caps label (HTML `.k`): 700 19px, letter-spacing 3, uppercase.
pub fn kicker<'a>(x: f32, y: f32, fill: &str, anchor: &'static str, s: &str) -> Svgr<'a> {
    let s = s.to_uppercase();
    let fill = fill.to_string();
    fframes::svgr!(<text x={x} y={y} font-family="Inter" font-size="19" font-weight="700" letter-spacing="3" fill={fill} text-anchor={anchor}>{s}</text>)
}

/// One line of coloured runs: `rich(450., 240., 60., 900, "middle", &[("Không còn ", "#eef2f6"), ("mở", B.crit)])`.
/// The runs are `<tspan>`s of one `<text>`, so anchors work on the whole line.
pub fn rich<'a>(x: f32, y: f32, size: f32, weight: u16, anchor: &'static str, runs: &[(&str, &str)]) -> Svgr<'a> {
    let spans: Vec<Svgr<'a>> = runs
        .iter()
        .map(|(s, c)| {
            let s = s.to_string();
            let c = c.to_string();
            fframes::svgr!(<tspan fill={c}>{s}</tspan>)
        })
        .collect();
    fframes::svgr!(<text x={x} y={y} font-family="Inter" font-size={size} font-weight={weight} text-anchor={anchor} letter-spacing={-size * 0.025}>{spans}</text>)
}

/// Scene title (HTML `.h`: 900 60px, centred). `runs` as in `rich`.
pub fn title<'a>(y: f32, runs: &[(&str, &str)]) -> Svgr<'a> {
    rich(450.0, y, 60.0, 900, "middle", runs)
}

/// Word-by-word reveal (HTML `reveal`): each word springs up 36 px and fades in, `step` s apart.
/// `lines` = lines of coloured runs; words are laid out with measured widths, each line aligned by `anchor`
/// around x. Line height = 1.2 * size. Words inside a run keep the run colour.
pub fn reveal<'a>(
    x: f32,
    y: f32,
    size: f32,
    weight: u16,
    anchor: &'static str,
    lines: &[&[(&str, &str)]],
    t: f32,
    a: f32,
    step: f32,
) -> Svgr<'a> {
    if t < a {
        return Svgr::empty();
    }
    let space = tw("a a", INTER, size, weight) - 2.0 * tw("a", INTER, size, weight);
    let ls = -size * 0.025;
    let mut out: Vec<Svgr<'a>> = Vec::new();
    let mut k = 0usize;
    for (li, runs) in lines.iter().enumerate() {
        let words: Vec<(String, String)> = runs
            .iter()
            .flat_map(|(s, c)| s.split_whitespace().map(move |w| (w.to_string(), c.to_string())))
            .collect();
        let ws: Vec<f32> = words.iter().map(|(s, _)| tw(s, INTER, size, weight) + ls * s.chars().count() as f32).collect();
        let total: f32 = ws.iter().sum::<f32>() + space * (ws.len().saturating_sub(1)) as f32;
        let mut cx = match anchor {
            "middle" => x - total / 2.0,
            "end" => x - total,
            _ => x,
        };
        let ly = y + li as f32 * size * 1.2;
        for ((s, c), wd) in words.into_iter().zip(ws) {
            let p = clamp01((t - a - k as f32 * step) / 0.5);
            let o = out3(p * 1.5);
            if o > 0.001 {
                let dy = (1.0 - back(p)) * 36.0;
                let tx = format!("translate(0 {dy:.2})");
                out.push(fframes::svgr!(
                    <g opacity={o} transform={tx}>
                        <text x={cx} y={ly} font-family="Inter" font-size={size} font-weight={weight} letter-spacing={ls} fill={c}>{s}</text>
                    </g>
                ));
            }
            cx += wd + space;
            k += 1;
        }
    }
    fframes::svgr!(<g>{out}</g>)
}

// ---------------------------------------------------------------- shapes
/// Glass card (HTML `.glass`): dark vertical gradient, hairline border, soft drop shadow.
pub fn glass<'a>(x: f32, y: f32, w: f32, h: f32, r: f32) -> Svgr<'a> {
    fframes::svgr!(
        <g>
            <rect x={x} y={y + 18.0} width={w} height={h} rx={r} fill="#000" opacity="0.28" filter="url(#f-shadow)" />
            <rect x={x} y={y} width={w} height={h} rx={r} fill="url(#g-glass)" stroke="rgba(255,255,255,0.09)" stroke-width="1" />
            <rect x={x + r * 0.6} y={y + 0.5} width={(w - r * 1.2).max(1.0)} height="1" fill="rgba(255,255,255,0.08)" />
        </g>
    )
}
/// Animated gradient rim around a card (HTML `.glow` / `.glow.c`): a light that runs around the border.
/// `id` must be unique in the frame (e.g. "s5-g1"). `crit` = critique colours.
pub fn glow<'a>(id: &str, x: f32, y: f32, w: f32, h: f32, r: f32, t: f32, crit: bool) -> Svgr<'a> {
    let (c1, c2, c3) = if crit { (B.crit, B.crit_l, B.warn) } else { (B.acc, B.acc_l, B.acc2) };
    let ang = (t * 140.0) % 360.0;
    let gid = format!("glow-{id}");
    let url = format!("url(#{gid})");
    let rot = format!("rotate({ang:.1} 0.5 0.5)");
    let (c1, c2, c3) = (c1.to_string(), c2.to_string(), c3.to_string());
    fframes::svgr!(
        <g>
            <defs>
                <linearGradient id={gid} x1="0" y1="0" x2="1" y2="0" gradientTransform={rot}>
                    <stop offset="0" stop-color={c1.clone()} stop-opacity="0" />
                    <stop offset="0.45" stop-color={c1} stop-opacity="0.9" />
                    <stop offset="0.6" stop-color={c2} stop-opacity="1" />
                    <stop offset="0.78" stop-color={c3} stop-opacity="0.9" />
                    <stop offset="1" stop-color="#ffffff" stop-opacity="0" />
                </linearGradient>
            </defs>
            <rect x={x} y={y} width={w} height={h} rx={r} fill="none" stroke={url} stroke-width="2" />
        </g>
    )
}
/// Card = glass + optional glow.
pub fn card<'a>(id: &str, x: f32, y: f32, w: f32, h: f32, t: f32, glow_kind: Option<bool>) -> Svgr<'a> {
    let g = glow_kind.map(|crit| glow(id, x, y, w, h, 28.0, t, crit));
    fframes::svgr!(<g>{glass(x, y, w, h, 28.0)}{g}</g>)
}
/// Horizontal bar: grey track + fill of `frac` (0..1) with `fill` ("url(#g-acc)", "url(#g-crit)", "#4a5870" …).
pub fn bar<'a>(x: f32, y: f32, w: f32, h: f32, frac: f32, fill: &str) -> Svgr<'a> {
    let fw = (w * clamp01(frac)).max(0.5);
    let r = (h * 0.3).min(12.0);
    let fill = fill.to_string();
    fframes::svgr!(
        <g>
            <rect x={x} y={y} width={w} height={h} rx={r} fill="rgba(255,255,255,0.06)" />
            <rect x={x} y={y} width={fw} height={h} rx={r} fill={fill} />
        </g>
    )
}
/// Solid badge with dark text (HTML `.badge`), centred on (cx, cy). Width from the measured text.
pub fn badge<'a>(cx: f32, cy: f32, s: &str, size: f32, crit: bool) -> Svgr<'a> {
    let wd = tw(s, INTER, size, 900) + size * 0.95;
    let h = size * 1.6;
    let fill = if crit { B.crit } else { B.acc }.to_string();
    let sh = rgba(if crit { B.crit } else { B.acc }, 0.35);
    let s = s.to_string();
    fframes::svgr!(
        <g>
            <rect x={cx - wd / 2.0} y={cy - h / 2.0 + 14.0} width={wd} height={h} rx={size * 0.43} fill={sh} filter="url(#f-shadow)" />
            <rect x={cx - wd / 2.0} y={cy - h / 2.0} width={wd} height={h} rx={size * 0.43} fill={fill} />
            <text x={cx} y={cy + size * 0.36} font-family="Inter" font-size={size} font-weight="900" fill="#05070b" text-anchor="middle">{s}</text>
        </g>
    )
}
/// Outlined pill with text (chips), centred on (cx, cy). `tone`: 0 neutral, 1 accent, 2 critique.
pub fn pill<'a>(cx: f32, cy: f32, s: &str, size: f32, tone: u8) -> Svgr<'a> {
    let wd = tw(s, INTER, size, 700) + size * 1.8;
    let h = size * 2.0;
    let (bg, st) = match tone {
        1 => (rgba(B.acc, 0.09), rgba(B.acc, 0.6)),
        2 => (rgba(B.crit, 0.1), rgba(B.crit, 0.6)),
        _ => ("rgba(255,255,255,0.05)".to_string(), "rgba(255,255,255,0.09)".to_string()),
    };
    let s = s.to_string();
    fframes::svgr!(
        <g>
            <rect x={cx - wd / 2.0} y={cy - h / 2.0} width={wd} height={h} rx={h / 2.0} fill={bg} stroke={st} stroke-width="1.2" />
            <text x={cx} y={cy + size * 0.36} font-family="Inter" font-size={size} font-weight="700" fill="#eef2f6" text-anchor="middle">{s}</text>
        </g>
    )
}
/// Check / cross mark in a small rounded square, centred on (cx, cy).
pub fn tick<'a>(cx: f32, cy: f32, size: f32, ok: bool) -> Svgr<'a> {
    let (bg, d) = if ok {
        (B.acc2.to_string(), format!("M{} {} l{} {} l{} {}", cx - size * 0.24, cy, size * 0.17, size * 0.17, size * 0.32, -size * 0.34))
    } else {
        (B.crit.to_string(), format!("M{} {} l{} {} M{} {} l{} {}", cx - size * 0.2, cy - size * 0.2, size * 0.4, size * 0.4, cx + size * 0.2, cy - size * 0.2, -size * 0.4, size * 0.4))
    };
    let h = size / 2.0;
    fframes::svgr!(
        <g>
            <rect x={cx - h} y={cy - h} width={size} height={size} rx={size * 0.28} fill={bg} />
            <path d={d} fill="none" stroke="#05070b" stroke-width={size * 0.12} stroke-linecap="round" stroke-linejoin="round" />
        </g>
    )
}
