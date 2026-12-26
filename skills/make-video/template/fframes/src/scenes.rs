//! The scenes. One function per scene, `draw` dispatches on the scene index (= index in chunks.json).
//! Inside a scene `frame.seconds()` is local (0 at the scene start), so put `frame.animate(fframes::timeline!(..))`
//! straight into attributes. Fonts in media/: Inter 400/600/800 (Vietnamese OK), JetBrains Mono 400.
use fframes::{Color, FFramesContext, Frame, Svgr, Transform, animation::Easing};

/// Number of scenes (= entries of chunks.json).
pub const COUNT: usize = 3;
/// Length of each scene when it has no voice line (null in chunks.json, or before TTS exists).
pub const MIN_LEN: [f32; COUNT] = [3.0, 4.0, 3.0];

pub fn draw<'a>(idx: usize, frame: &Frame, _ctx: &FFramesContext<'a, '_>, dur: f32) -> Svgr<'a> {
    match idx {
        0 => title(frame),
        1 => bars(frame, dur),
        2 => outro(frame),
        _ => Svgr::empty(),
    }
}

/// Drawn under every scene (global time).
pub fn background<'a>(frame: &Frame) -> Svgr<'a> {
    let t = frame.seconds();
    let b1 = format!("translate({:.1} {:.1})", 120.0 * (t * 0.35).sin(), 160.0 * (t * 0.27).cos());
    let b2 = format!("translate({:.1} {:.1})", 140.0 * (t * 0.3).cos(), 120.0 * (t * 0.41).sin());
    fframes::svgr!(
        <g>
            <defs>
                <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stop-color="#070a12" /><stop offset="1" stop-color="#0d1424" />
                </linearGradient>
                <radialGradient id="a1"><stop offset="0" stop-color="#2fe0c4" stop-opacity="0.35" /><stop offset="1" stop-color="#2fe0c4" stop-opacity="0" /></radialGradient>
                <radialGradient id="a2"><stop offset="0" stop-color="#7c5cff" stop-opacity="0.35" /><stop offset="1" stop-color="#7c5cff" stop-opacity="0" /></radialGradient>
            </defs>
            <rect width="1080" height="1920" fill="url(#bg)" />
            <g transform={b1}><circle cx="250" cy="420" r="560" fill="url(#a1)" /></g>
            <g transform={b2}><circle cx="860" cy="1300" r="620" fill="url(#a2)" /></g>
        </g>
    )
}

fn title<'a>(frame: &Frame) -> Svgr<'a> {
    fframes::svgr!(
        <g>
            <g opacity={frame.animate(fframes::timeline!(at 0.0 => 0.5, animate 0.0 => 1.0, Easing::EaseOut))}
               transform={frame.animate(fframes::timeline!(
                   at 0.0, animate Transform::translate(0, 80) => Transform::translate(0, 0),
                   Easing::Spring { mass: 1.0, stiffness: 170.0, damping: 18.0 }))}>
                <text x="540" y="760" text-anchor="middle" font-family="Inter" font-size="112" font-weight="800" fill="#ffffff">"Vì sao"</text>
                <text x="540" y="890" text-anchor="middle" font-family="Inter" font-size="72" font-weight="600" fill="#2fe0c4">"bầu trời màu xanh?"</text>
            </g>
            <rect x="340" y="950" height="8" rx="4" fill="#2fe0c4"
                width={frame.animate(fframes::timeline!(at 0.4 => 1.2, animate 1.0 => 400.0, Easing::EaseInOut))} />
        </g>
    )
}

fn bars<'a>(frame: &Frame, dur: f32) -> Svgr<'a> {
    // data-dependent stagger: compute per item instead of a cached timeline
    let t = frame.seconds();
    let ease = |x: f32| 1.0 - (1.0 - x.clamp(0.0, 1.0)).powi(3);
    let labels = ["Tím", "Lam", "Lục", "Vàng", "Đỏ"];
    let values = [0.95_f32, 0.8, 0.45, 0.3, 0.18];
    let colors = ["#8b5cf6", "#3b82f6", "#22c55e", "#eab308", "#ef4444"];
    let items: Vec<Svgr> = (0..5)
        .map(|i| {
            let k = ease((t - 0.3 - i as f32 * 0.18) / 0.7);
            let w = 760.0 * values[i] * k;
            let y = 560.0 + i as f32 * 150.0;
            fframes::svgr!(
                <g opacity={k}>
                    <text x="160" y={y - 18.0} font-family="Inter" font-size="40" font-weight="600" fill="#cbd5e1">{labels[i]}</text>
                    <rect x="160" y={y} width={w} height="56" rx="14" fill={colors[i]} />
                </g>
            )
        })
        .collect();
    let out = ease((t - (dur - 0.4)) / 0.4);
    fframes::svgr!(
        <g opacity={1.0 - out}>
            <text x="160" y="430" font-family="Inter" font-size="64" font-weight="800" fill="#ffffff">"Ánh sáng bị tán xạ"</text>
            {items}
        </g>
    )
}

fn outro<'a>(frame: &Frame) -> Svgr<'a> {
    fframes::svgr!(
        <g opacity={frame.animate(fframes::timeline!(at 0.0 => 0.6, animate 0.0 => 1.0, Easing::EaseOut))}>
            <circle cx="540" cy="780" fill="none" stroke="#2fe0c4" stroke-width="10"
                r={frame.animate(fframes::timeline!(at 0.0 => 1.0, animate 40.0 => 180.0,
                    Easing::Spring { mass: 1.0, stiffness: 120.0, damping: 14.0 }))} />
            <text x="540" y="806" text-anchor="middle" font-family="Inter" font-size="80" font-weight="800"
                fill={frame.animate(fframes::timeline!(at 0.3 => 1.0, animate Color::hex("#2fe0c4") => Color::hex("#ffffff"), Easing::Linear))}>"Hết"</text>
        </g>
    )
}
