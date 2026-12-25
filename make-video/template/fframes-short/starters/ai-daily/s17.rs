//! Scene 17: end card (series). Logo, name, tagline, subscribe button clicked by a cursor, sources.
use crate::brand::{B, rgba};
use crate::kit::*;
use crate::scenes::Def;
use fframes::Svgr;

/// Click on the subscribe button (scene seconds).
const CLICK: f32 = 1.7;

pub fn def() -> Def {
    Def { min: 5.0, push: 0.0, fx: vec![(CLICK, "click", 0.7)], ..Default::default() }
}

/// macOS-style arrow cursor with its tip at (x, y).
fn cursor(x: f32, y: f32) -> Svgr<'static> {
    let tf = format!("translate({x:.1} {y:.1}) scale(1.6)");
    fframes::svgr!(
        <g transform={tf}>
            <path d="M0 0 L0 17 L4.2 13.2 L7 19.6 L9.8 18.4 L7.1 12.2 L12.6 12.2 Z" fill="#000" stroke="#fff" stroke-width="1.4" stroke-linejoin="round" />
        </g>
    )
}

pub fn draw(t: f32, _dur: f32) -> Svgr<'static> {
    // logo: pops from .6 with a small rotation
    let (lo, ltf) = pop_tf(t, 0.05, 450.0, 395.0, 0.0, 0.6, 0.6);
    let rot = format!("{ltf} rotate({:.2} 450 395)", (1.0 - out3(t / 0.8)) * -12.0);
    let logo = fframes::svgr!(
        <g opacity={lo} transform={rot}>
            <rect x="370" y="330" width="160" height="130" rx="52" fill={rgba(B.acc, 0.4)} filter="url(#f-shadow)" />
            <rect x="355" y="300" width="190" height="190" rx="52" fill="url(#g-logo)" />
            <rect x="375" y="302" width="150" height="2" rx="1" fill="rgba(255,255,255,0.4)" />
            <text x="450" y="428" font-family="Inter" font-size="92" font-weight="900" letter-spacing="-3" fill="#05070b" text-anchor="middle">"AI"</text>
        </g>
    );
    let name = pop_with(t, 0.25, 450.0, 576.0, 30.0, 0.6, 0.92, rich(450.0, 609.0, 92.0, 900, "middle", &[("AI ", "#eef2f6"), ("Daily", B.acc)]));
    let tag = pop_with(
        t,
        0.45,
        450.0,
        667.0,
        24.0,
        0.6,
        0.92,
        fframes::svgr!(
            <text x="450" y="679" font-family="Inter" font-size="32" font-weight="700" fill="#d6dde6" text-anchor="middle">
                "Model AI mới — "<tspan fill={B.acc.to_string()}>"nói thật, có số đo"</tspan>
            </text>
        ),
    );
    // button: red → pressed → grey "✓ Đã đăng ký"
    let on = t >= CLICK;
    let press = if t >= CLICK - 0.08 && t < CLICK + 0.2 { (clamp01((t - CLICK + 0.08) / 0.28) * std::f32::consts::PI).sin() } else { 0.0 };
    let s = 1.0 - press * 0.06;
    let btf = format!("translate({:.2} {:.2}) scale({s:.4})", 450.0 * (1.0 - s), 804.0 * (1.0 - s));
    let face = if on {
        let (o, tf) = pop_tf(t, CLICK, 450.0, 804.0, 0.0, 0.4, 0.7);
        fframes::svgr!(
            <g>
                <rect x="215" y="752" width="470" height="104" rx="52" fill="#2a313d" stroke="rgba(255,255,255,0.14)" stroke-width="2" />
                <g opacity={o} transform={tf}>
                    <text x="450" y="818" font-family="Inter" font-size="38" font-weight="900" fill="#dfe6ee" text-anchor="middle">"✓ Đã đăng ký"</text>
                </g>
            </g>
        )
    } else {
        fframes::svgr!(
            <g>
                <rect x="225" y="772" width="450" height="100" rx="50" fill="rgba(255,59,59,0.35)" filter="url(#f-shadow)" />
                <rect x="215" y="752" width="470" height="104" rx="52" fill="#ff3b3b" />
                <text x="450" y="818" font-family="Inter" font-size="38" font-weight="900" fill="#ffffff" text-anchor="middle">"Đăng ký kênh"</text>
            </g>
        )
    };
    let button = pop_with(t, 0.7, 450.0, 804.0, 30.0, 0.6, 0.92, fframes::svgr!(<g transform={btf}>{face}</g>));
    let handle = pop_with(t, 0.9, 450.0, 895.0, 16.0, 0.6, 0.92, mono(450.0, 905.0, 26.0, 700, "#8d99ab", "middle", "@aidailyvietnam"));
    let src = pop_with(
        t,
        1.1,
        450.0,
        1095.0,
        16.0,
        0.6,
        0.92,
        fframes::svgr!(
            <g>
                {text(450.0, 1080.0, 19.0, 500, "#8d99ab", "middle", "Nguồn: Z.ai docs · VentureBeat · Artificial Analysis · Vals.ai · tbench.ai · BenchLM ·")}
                {text(450.0, 1108.0, 19.0, 500, "#8d99ab", "middle", "OpenRouter · Hugging Face · arena.ai · Federal Register")}
            </g>
        ),
    );
    // cursor: waits at (760, 1420), moves to the button, clicks
    let m = inout((t - 0.6) / 0.9);
    let (cx, cy) = (lerp(760.0, 600.0, m), lerp(1420.0, 824.0, m));
    let rip = if t >= CLICK && t < CLICK + 0.45 {
        let p = (t - CLICK) / 0.45;
        Some(fframes::svgr!(<circle cx={cx} cy={cy} r={(0.4 + p) * 34.0} fill="none" stroke="#ffffff" stroke-width="3" opacity={1.0 - p} />))
    } else {
        None
    };
    fframes::svgr!(<g>{logo}{name}{tag}{button}{handle}{src}{rip}{cursor(cx, cy)}</g>)
}
