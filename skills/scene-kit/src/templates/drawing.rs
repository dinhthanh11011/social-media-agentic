//! An illustration made for one scene: plain shapes described in data, with simple motions. The picture shows the idea;
//! the voice explains it. Shapes live on a 1000 x 860 canvas that every frame shape scales to its own room.
use super::*;
use crate::brand::B;
use serde::Deserialize;

pub const CW: f32 = 1000.0;
pub const CH: f32 = 860.0;
/// Height of the free-standing picture on the cover.
pub const COVER_H: f32 = 560.0;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Drawing {
    pub title: String,
    pub shapes: Vec<Shape>,
}

#[derive(Deserialize, Debug, Clone, Copy, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Path,
    Circle,
    Ellipse,
    Rect,
    Label,
    Group,
}

#[derive(Deserialize, Debug, Clone, Copy, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Motion {
    /// Sways by (dx, dy) and back.
    Float,
    /// Moves by (dx, dy) once and stays there.
    Slide,
    /// Travels by (dx, dy) again and again, fading in and out: particles, rain, heat, traffic.
    Travel,
    /// Turns around (cx, cy): degrees = dx, once per `seconds`; 360 keeps turning.
    Spin,
    /// Swells and shrinks around (cx, cy).
    Pulse,
    /// Dashes run along the line.
    Flow,
}

#[derive(Deserialize, Debug, Clone)]
#[serde(deny_unknown_fields)]
pub struct Move {
    pub kind: Motion,
    #[serde(default)]
    pub dx: f32,
    #[serde(default)]
    pub dy: f32,
    /// Middle of a turn or a pulse; left out = the middle of the shape.
    #[serde(default)]
    pub cx: Option<f32>,
    #[serde(default)]
    pub cy: Option<f32>,
    #[serde(default = "three")]
    pub seconds: f32,
    /// Shifts the motion in time, so that several shapes do not move as one.
    #[serde(default)]
    pub delay: f32,
}
fn three() -> f32 {
    3.0
}
fn one() -> f32 {
    1.0
}
fn five() -> f32 {
    5.0
}
fn text_size() -> f32 {
    44.0
}

#[derive(Deserialize, Debug, Clone)]
#[serde(deny_unknown_fields)]
pub struct Shape {
    pub kind: Kind,
    #[serde(default)]
    pub d: String,
    #[serde(default)]
    pub x: f32,
    #[serde(default)]
    pub y: f32,
    #[serde(default)]
    pub w: f32,
    #[serde(default)]
    pub h: f32,
    #[serde(default)]
    pub r: f32,
    #[serde(default)]
    pub text: String,
    #[serde(default = "text_size")]
    pub size: f32,
    #[serde(default)]
    pub fill: String,
    /// A second colour: the fill runs from `fill` (top) to this (bottom).
    #[serde(default)]
    pub fill2: String,
    #[serde(default)]
    pub stroke: String,
    #[serde(default = "five")]
    pub width: f32,
    #[serde(default = "one")]
    pub opacity: f32,
    #[serde(default)]
    pub glow: bool,
    /// Caption line on which it appears; 0 = there from the start.
    #[serde(default)]
    pub at: usize,
    #[serde(default, rename = "move")]
    pub motion: Option<Move>,
    #[serde(default)]
    pub shapes: Vec<Shape>,
}

fn color(c: &str) -> String {
    match c {
        "" => "none",
        "acc" => B.acc,
        "acc_l" => B.acc_l,
        "acc2" => B.acc2,
        "crit" => B.crit,
        "crit_l" => B.crit_l,
        "bg" => B.bg,
        "white" => "#ffffff",
        "soft" => SOFT,
        "dim" => DIM,
        other => other,
    }
    .to_string()
}

fn fade_id(a: &str, b: &str) -> String {
    format!("dr-{}-{}", a.trim_start_matches('#'), b.trim_start_matches('#'))
}

fn collect_fades(shapes: &[Shape], out: &mut Vec<(String, String)>) {
    for s in shapes {
        let pair = (s.fill.clone(), s.fill2.clone());
        if !s.fill.is_empty() && !s.fill2.is_empty() && !out.contains(&pair) {
            out.push(pair);
        }
        collect_fades(&s.shapes, out);
    }
}

fn around(cx: f32, cy: f32, inner: String) -> String {
    format!("translate({cx:.2} {cy:.2}) {inner} translate({:.2} {:.2})", -cx, -cy)
}

/// The point a shape turns around, in the coordinates its motion is applied in: a group moves in its own.
pub fn pivot(s: &Shape, m: &Move) -> (f32, f32) {
    let own = match s.kind {
        Kind::Rect => (s.x + s.w / 2.0, s.y + s.h / 2.0),
        Kind::Circle | Kind::Ellipse | Kind::Label => (s.x, s.y),
        Kind::Group | Kind::Path => (0.0, 0.0),
    };
    let (cx, cy) = (m.cx.unwrap_or(own.0), m.cy.unwrap_or(own.1));
    // "Around itself", written in canvas coordinates.
    if s.kind == Kind::Group && (cx, cy) == (s.x, s.y) { (0.0, 0.0) } else { (cx, cy) }
}

/// Transform and opacity of a motion around `c`, `t` seconds after its shape appeared.
pub fn pose(m: &Move, c: (f32, f32), t: f32) -> (String, f32) {
    let s = m.seconds.max(0.2);
    let t = (t - m.delay).max(0.0);
    match m.kind {
        Motion::Float => {
            let k = (t / s * std::f32::consts::TAU).sin();
            (format!("translate({:.2} {:.2})", m.dx * k, m.dy * k), 1.0)
        }
        Motion::Slide => {
            let k = inout(clamp01(t / s));
            (format!("translate({:.2} {:.2})", m.dx * k, m.dy * k), 1.0)
        }
        Motion::Travel => {
            let k = (t / s).fract();
            (format!("translate({:.2} {:.2})", m.dx * k, m.dy * k), clamp01(k / 0.15).min(clamp01((1.0 - k) / 0.2)))
        }
        Motion::Spin => {
            let deg = if m.dx.abs() >= 360.0 { m.dx * t / s } else { m.dx * inout(clamp01(t / s)) };
            (around(c.0, c.1, format!("rotate({deg:.2})")), 1.0)
        }
        Motion::Pulse => {
            let k = 1.0 + 0.06 * (t / s * std::f32::consts::TAU).sin();
            (around(c.0, c.1, format!("scale({k:.4})")), 1.0)
        }
        Motion::Flow => (String::new(), 1.0),
    }
}

/// Soft light around a shape, made of ever wider outlines. A blur filter would vanish inside a turning group and be cut off
/// in a square around small shapes.
fn halo<'a>(s: &Shape, sw: f32) -> Svgr<'a> {
    let c = color(if s.fill.is_empty() { &s.stroke } else { &s.fill });
    let reach = match s.kind {
        Kind::Circle => (s.r * 0.7).clamp(24.0, 90.0),
        _ => 60.0,
    };
    let layers: Vec<Svgr<'a>> = (1..=8)
        .map(|k| {
            let w = sw + reach * 2.0 * (k as f32 / 8.0);
            let c = c.clone();
            match s.kind {
                Kind::Path => fframes::svgr!(<path d={s.d.clone()} fill="none" stroke={c} stroke-width={w} stroke-linecap="round" stroke-linejoin="round" opacity="0.045" />),
                Kind::Circle => fframes::svgr!(<circle cx={s.x} cy={s.y} r={s.r} fill="none" stroke={c} stroke-width={w} opacity="0.055" />),
                Kind::Ellipse => fframes::svgr!(<ellipse cx={s.x} cy={s.y} rx={s.w / 2.0} ry={s.h / 2.0} fill="none" stroke={c} stroke-width={w} opacity="0.055" />),
                Kind::Rect => fframes::svgr!(<rect x={s.x} y={s.y} width={s.w} height={s.h} rx={s.r} fill="none" stroke={c} stroke-width={w} stroke-linejoin="round" opacity="0.055" />),
                Kind::Label | Kind::Group => Svgr::empty(),
            }
        })
        .collect();
    fframes::svgr!(<g>{layers}</g>)
}

fn shape<'a>(s: &Shape, t: f32, appear: &dyn Fn(usize) -> f32, from: f32) -> Svgr<'a> {
    let a = if s.at == 0 { from } else { appear(s.at).max(from) };
    if t < a {
        return Svgr::empty();
    }
    let paint = if s.fill.is_empty() || s.fill2.is_empty() || s.kind == Kind::Label { color(&s.fill) } else { format!("url(#{})", fade_id(&s.fill, &s.fill2)) };
    let (fill, stroke) = (paint, color(&s.stroke));
    let sw = if s.stroke.is_empty() { 0.0 } else { s.width };
    let flow = s.motion.as_ref().filter(|m| m.kind == Motion::Flow);
    let dash = if flow.is_some() { format!("{:.1} {:.1}", sw * 3.2, sw * 2.8) } else { "none".into() };
    let run = flow.map_or(0.0, |m| -(t - a) / m.seconds.max(0.2) * sw * 12.0);
    let light = if s.glow { halo(s, sw) } else { Svgr::empty() };
    let body: Svgr<'a> = match s.kind {
        Kind::Path => fframes::svgr!(<path d={s.d.clone()} fill={fill} stroke={stroke} stroke-width={sw} stroke-linecap="round" stroke-linejoin="round" stroke-dasharray={dash} stroke-dashoffset={run} />),
        Kind::Circle => fframes::svgr!(<circle cx={s.x} cy={s.y} r={s.r} fill={fill} stroke={stroke} stroke-width={sw} stroke-dasharray={dash} stroke-dashoffset={run} />),
        Kind::Ellipse => fframes::svgr!(<ellipse cx={s.x} cy={s.y} rx={s.w / 2.0} ry={s.h / 2.0} fill={fill} stroke={stroke} stroke-width={sw} />),
        Kind::Rect => fframes::svgr!(<rect x={s.x} y={s.y} width={s.w} height={s.h} rx={s.r} fill={fill} stroke={stroke} stroke-width={sw} />),
        Kind::Label => text(s.x, s.y, s.size, 800, if s.fill.is_empty() { FG } else { &fill }, "middle", s.text.clone()),
        Kind::Group => {
            let inner: Vec<Svgr<'a>> = s.shapes.iter().map(|c| shape(c, t, appear, a)).collect();
            fframes::svgr!(<g>{inner}</g>)
        }
    };
    let body = if s.glow { fframes::svgr!(<g>{light}{body}</g>) } else { body };
    let (tf, mo) = s.motion.as_ref().map_or((String::new(), 1.0), |m| pose(m, pivot(s, m), t - a));
    // What is there from the start does not fade in: the scene opens with its picture.
    let o = s.opacity * mo * if a <= 0.0 { 1.0 } else { clamp01((t - a) / 0.35) };
    let body = if tf.is_empty() { body } else { fframes::svgr!(<g transform={tf}>{body}</g>) };
    let body = if s.kind == Kind::Group { mv(s.x, s.y, body) } else { body };
    op(o, body)
}

/// Shapes on a CW-wide canvas, `h` tall, with its top left corner at (x, y) and scaled by `k`.
/// `panel`: rounded corners and a thin frame; without it the picture stands free.
pub fn canvas<'a>(shapes: &[Shape], at: &At, x: f32, y: f32, k: f32, h: f32, panel: bool) -> Svgr<'a> {
    let n = chunk_count(at.scene).max(1);
    let appear = |line: usize| (crate::kit::at(at.scene, line.min(n - 1), None) - 0.1).max(0.0);
    let mut pairs: Vec<(String, String)> = Vec::new();
    collect_fades(shapes, &mut pairs);
    let fades: Vec<Svgr<'a>> = pairs
        .iter()
        .map(|(a, b)| {
            fframes::svgr!(<linearGradient id={fade_id(a, b)} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color={color(a)} /><stop offset="1" stop-color={color(b)} /></linearGradient>)
        })
        .collect();
    let drawn: Vec<Svgr<'a>> = shapes.iter().map(|s| shape(s, at.t, &appear, 0.0)).collect();
    let (ground, frame) = if panel {
        (
            fframes::svgr!(<rect x="0" y="0" width={CW} height={h} rx="44" fill="rgba(255,255,255,0.045)" />),
            fframes::svgr!(<rect x="1.5" y="1.5" width={CW - 3.0} height={h - 3.0} rx="43" fill="none" stroke="rgba(255,255,255,0.16)" stroke-width="3" />),
        )
    } else {
        (Svgr::empty(), Svgr::empty())
    };
    let r = if panel { 44.0 } else { 0.0 };
    fframes::svgr!(
        <g transform={format!("translate({x:.2} {y:.2}) scale({k:.4})")}>
            <defs><clipPath id="canvas"><rect x="0" y="0" width={CW} height={h} rx={r} /></clipPath>{fades}</defs>
            <g clip-path="url(#canvas)">{ground}{drawn}</g>{frame}
        </g>
    )
}

pub fn draw<'a>(d: &Drawing, at: &At) -> Svgr<'a> {
    let t = at.t;
    if stage().wide {
        let b = Block::new(&d.title, 660.0, 360.0, 84.0, 900);
        let k = (WBOTTOM - WTOP) / CH;
        return fframes::svgr!(
            <g>
                {b.draw(WX, wide_center(WTOP, b.height()), FG, "start", t, 0.0)}
                {canvas(&d.shapes, at, WX + WW - CW * k, WTOP, k, CH, true)}
            </g>
        );
    }
    let b = Block::new(&d.title, W, 164.0, 74.0, 900);
    let k = (W / CW).min((1100.0 - 196.0 - b.height() - 30.0) / CH);
    let y = center(196.0, b.height() + 30.0 + CH * k);
    fframes::svgr!(
        <g>
            {b.draw(450.0, y, FG, "middle", t, 0.0)}
            {canvas(&d.shapes, at, 450.0 - CW * k / 2.0, y + b.height() + 30.0, k, CH, true)}
        </g>
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn go(kind: Motion, dx: f32, t: f32) -> (String, f32) {
        pose(&Move { kind, dx, dy: 0.0, cx: None, cy: None, seconds: 2.0, delay: 0.0 }, (0.0, 0.0), t)
    }

    #[test]
    fn shapes_turn_around_themselves() {
        let at = |json: &str| {
            let s: Shape = serde_json::from_str(json).unwrap();
            pivot(&s, s.motion.as_ref().unwrap())
        };
        assert_eq!(at(r#"{"kind":"group","x":500,"y":440,"move":{"kind":"spin","cx":0,"cy":0}}"#), (0.0, 0.0));
        assert_eq!(at(r#"{"kind":"group","x":500,"y":440,"move":{"kind":"spin","cx":500,"cy":440}}"#), (0.0, 0.0));
        assert_eq!(at(r#"{"kind":"rect","x":100,"y":0,"w":50,"h":20,"move":{"kind":"spin"}}"#), (125.0, 10.0));
        assert_eq!(at(r#"{"kind":"circle","x":7,"y":8,"r":5,"move":{"kind":"pulse","cx":1,"cy":2}}"#), (1.0, 2.0));
    }

    #[test]
    fn motions_start_and_end_where_they_should() {
        assert_eq!(go(Motion::Slide, 100.0, 9.0).0, "translate(100.00 0.00)");
        assert_eq!(go(Motion::Float, 100.0, 0.0).0, "translate(0.00 0.00)");
        assert_eq!(go(Motion::Travel, 100.0, 2.0).1, 0.0);
        assert!(go(Motion::Spin, 90.0, 9.0).0.contains("rotate(90.00)"));
        assert!(go(Motion::Spin, 360.0, 4.0).0.contains("rotate(720.00)"));
    }
}
