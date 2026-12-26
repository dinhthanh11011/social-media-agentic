//! Vì sao: scene 0 INTRO = the cover (frame 0). Fill the constants, then replace `scene_art` with a graphic that fits
//! the topic (the waves + salt crystals fit "nước biển mặn"). Everything but the subline is fully visible at t = 0.
//! Layout = template/parts/s00.html of the HTML kit (pill 250, T1 330, T2 462, subline 625, art 760, chips 1020).
use crate::brand::{B, rgba};
use crate::kit::*;
use crate::scenes::Def;
use fframes::Svgr;

const PILL: &str = "Giải thích khoa học";
/// White line, 92 px.
const T1: &str = "Vì sao nước biển";
/// Keyword + "?" in amber, 150 px (two words → 128 px, else it overflows 900).
const T2: &str = "MẶN?";
const T2_SIZE: f32 = 150.0;
/// Subline runs: the stressed word in the accent.
const SUB: &[(&str, &str)] = &[("…trong khi nước sông thì ", "#dbe7f3"), ("ngọt", B.acc)];
/// Two number chips: (big amber part, small grey part) and (white part, small grey part).
const C1: (&str, &str) = ("35 g", "muối / lít");
const C2: (&str, &str) = ("≈ 6 thìa", "cà phê");

pub fn def() -> Def {
    Def { min: 0.5, push: 0.03, focus: (800.0, 780.0), ..Default::default() }
}

/// Three layers of waves + glinting salt crystals (pure function of t).
fn scene_art(t: f32) -> Svgr<'static> {
    let top = 760.0;
    let layers = [(0.0, rgba("#4f7cff", 0.35), 26.0, 1.1), (18.0, rgba("#3ec5ff", 0.45), 20.0, 1.6), (40.0, "rgba(30,120,200,0.85)".to_string(), 14.0, 2.1)];
    let waves: Vec<Svgr<'static>> = layers
        .into_iter()
        .enumerate()
        .map(|(l, (dy, col, amp, sp))| {
            let mut d = String::from("M0 1000");
            for k in 0..=90 {
                let x = k as f32 * 10.0;
                let y = top + dy + (x * 0.012 + t * sp + l as f32).sin() * amp + (x * 0.031 - t * sp * 0.7).sin() * amp * 0.35;
                d.push_str(&format!(" L{x} {y:.1}"));
            }
            d.push_str(" L900 1000 Z");
            fframes::svgr!(<path d={d} fill={col} />)
        })
        .collect();
    let salt: Vec<Svgr<'static>> = (0..34)
        .map(|i| {
            let fi = i as f32;
            let x = hash(fi, 1.0) * 900.0 + (t * 0.8 + fi).sin() * 12.0;
            let y = 830.0 + hash(fi, 2.0) * 150.0 + (t * 0.9 + fi * 2.0).cos() * 8.0;
            let s = 5.0 + hash(fi, 3.0) * 7.0;
            let o = 0.35 + 0.45 * (0.5 + 0.5 * (t * 3.0 + fi).sin());
            let tf = format!("translate({x:.1} {y:.1}) rotate({:.1})", (t * 0.6 + fi).to_degrees());
            fframes::svgr!(<rect x={-s / 2.0} y={-s / 2.0} width={s} height={s} fill="#f4f1ea" opacity={o} transform={tf} />)
        })
        .collect();
    fframes::svgr!(
        <g>
            <defs>
                <linearGradient id="s0-deep" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stop-color="rgb(10,60,120)" stop-opacity="0" /><stop offset="1" stop-color="rgb(3,10,20)" stop-opacity="1" />
                </linearGradient>
                <linearGradient id="s0-edge" x1="0" y1="0" x2="1" y2="0">
                    <stop offset="0" stop-color="#fff" stop-opacity="0" /><stop offset="0.14" stop-color="#fff" stop-opacity="1" />
                    <stop offset="0.86" stop-color="#fff" stop-opacity="1" /><stop offset="1" stop-color="#fff" stop-opacity="0" />
                </linearGradient>
                <mask id="s0-mask"><rect x="0" y="600" width="900" height="500" fill="url(#s0-edge)" /></mask>
            </defs>
            <g mask="url(#s0-mask)">
                {waves}
                <rect x="0" y="800" width="900" height="200" fill="url(#s0-deep)" />
                {salt}
            </g>
        </g>
    )
}

fn chip(x: f32, cy: f32, main: &str, small: &str, amber: bool) -> (Svgr<'static>, f32) {
    let w = tw(main, INTER, 30.0, 800) + 6.0 + tw(small, INTER, 20.0, 600) + 48.0;
    let st = if amber { rgba(B.crit, 0.5) } else { rgba(B.acc, 0.35) };
    let fill = if amber { B.crit } else { "#ffffff" }.to_string();
    let (m, s) = (main.to_string(), small.to_string());
    let svg = fframes::svgr!(
        <g>
            <rect x={x} y={cy - 32.0} width={w} height="64" rx="18" fill="rgba(8,20,36,0.85)" stroke={st} stroke-width="1.2" />
            <text x={x + 24.0} y={cy + 11.0} font-family="Inter" font-size="30" font-weight="800">
                <tspan fill={fill}>{m}</tspan><tspan font-size="20" font-weight="600" fill="#8d99ab" dx="6">{s}</tspan>
            </text>
        </g>
    );
    (svg, w)
}

pub fn draw(t: f32, _dur: f32) -> Svgr<'static> {
    let pw = tw(&PILL.to_uppercase(), INTER, 22.0, 700) + 3.0 * PILL.chars().count() as f32 + 48.0;
    let pill_txt = PILL.to_uppercase();
    let pill = fframes::svgr!(
        <g>
            <rect x={450.0 - pw / 2.0} y="250" width={pw} height="47" rx="23.5" fill={rgba(B.acc, 0.12)} stroke={rgba(B.acc, 0.35)} stroke-width="1.2" />
            <text x="450" y="281" font-family="Inter" font-size="22" font-weight="700" letter-spacing="3" fill={B.acc_l.to_string()} text-anchor="middle">{pill_txt}</text>
        </g>
    );
    let s2 = 1.0 + 0.025 * (t * 3.0).sin();
    let t2tf = format!("translate({:.2} {:.2}) scale({s2:.4})", 450.0 * (1.0 - s2), 537.0 * (1.0 - s2));
    let crit = B.crit.to_string();
    let (crit2, t1, t2, t2b) = (crit.clone(), T1.to_string(), T2.to_string(), T2.to_string());
    let titles = fframes::svgr!(
        <g>
            <text x="450" y="410" font-family="Inter" font-size="92" font-weight="900" letter-spacing="-3" fill="#ffffff" text-anchor="middle">{t1}</text>
            <g transform={t2tf}>
                <text x="450" y={462.0 + T2_SIZE * 0.86} font-family="Inter" font-size={T2_SIZE} font-weight="900" letter-spacing="-5" fill={crit} text-anchor="middle" filter="url(#f-shadow)" opacity="0.35">{t2b}</text>
                <text x="450" y={462.0 + T2_SIZE * 0.86} font-family="Inter" font-size={T2_SIZE} font-weight="900" letter-spacing="-5" fill={crit2} text-anchor="middle">{t2}</text>
            </g>
        </g>
    );
    let q = at(0, 1, None);
    let sub = op(0.55 + 0.45 * out3((t - q) / 0.5), rich(450.0, 657.0, 32.0, 600, "middle", SUB));
    let (c1, w1) = chip(0.0, 1052.0, C1.0, C1.1, true);
    let (c2, w2) = chip(0.0, 1052.0, C2.0, C2.1, false);
    let x1 = 450.0 - (w1 + 18.0 + w2) / 2.0;
    let chips = fframes::svgr!(<g>{mv(x1, 0.0, c1)}{mv(x1 + w1 + 18.0, 0.0, c2)}</g>);
    fframes::svgr!(<g>{scene_art(t)}{pill}{titles}{sub}{chips}</g>)
}
