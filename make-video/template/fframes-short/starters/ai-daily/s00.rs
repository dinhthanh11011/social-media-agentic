//! Scene 0: INTRO card (series rule). Frame 0 is the TikTok / YouTube cover: pill + name + loop graphic are
//! fully visible at t = 0 (no fade). Thesis and chips come in with the voice.
use crate::brand::{B, rgba};
use crate::kit::*;
use crate::scenes::Def;
use fframes::Svgr;

pub fn def() -> Def {
    Def { push: 0.03, focus: (800.0, 700.0), ..Default::default() }
}

/// 7 layer bars inside a ring; they light up bottom → top, pass 1 in the accent, pass 2 in acc2.
fn looper(t: f32) -> Svgr<'static> {
    let (x0, y0) = (130.0, 547.0);
    let period = 2.4;
    let u = (t % period) / period;
    let pass = ((t / (period / 2.0)).floor() as i32) % 2;
    let k = (((u * 2.0) % 1.0) * 8.0).floor() as i32;
    let bars: Vec<Svgr<'static>> = (0..7)
        .map(|i| {
            let on = t < 0.001 || i < k;
            let (fill, stroke) = if !on {
                ("rgba(255,255,255,0.06)".to_string(), "rgba(255,255,255,0.16)".to_string())
            } else if t < 0.001 || pass == 0 {
                (rgba(B.acc, 0.32), B.acc.to_string())
            } else {
                (rgba(B.acc2, 0.28), B.acc2.to_string())
            };
            let y = y0 + 156.0 - i as f32 * 19.0;
            fframes::svgr!(<rect x={x0 + 250.0} y={y} width="140" height="13" rx="4" fill={fill} stroke={stroke} stroke-width="1.5" />)
        })
        .collect();
    let arc_col = if pass == 1 && t >= 0.001 { B.acc2 } else { B.acc }.to_string();
    // ellipse 170 x 86: perimeter ≈ 826 (Ramanujan); `pathLength` is ignored by the renderer, so use real lengths
    let off = format!("{:.1}", -u * 826.0);
    let ring = format!("M{} {} a170 86 0 1 0 340 0 a170 86 0 1 0 -340 0", x0 + 150.0, y0 + 105.0);
    let ring2 = ring.clone();
    let ring_col = rgba(B.acc, 0.22);
    let label = if pass == 1 && t >= 0.001 { "lượt 2 · cùng trọng số" } else { "lượt 1" };
    fframes::svgr!(
        <g>
            <text x={x0 + 20.0} y={y0 + 112.0} font-family="Inter" font-size="18" font-weight="700" letter-spacing="2" fill="#8d99ab">"VÀO"</text>
            <text x={x0 + 574.0} y={y0 + 112.0} font-family="Inter" font-size="18" font-weight="700" letter-spacing="2" fill="#8d99ab">"RA"</text>
            <path d={ring} fill="none" stroke={ring_col} stroke-width="6" />
            <path d={ring2} fill="none" stroke={arc_col} stroke-width="6" stroke-linecap="round" stroke-dasharray="132 694" stroke-dashoffset={off} />
            {bars}
            <text x={x0 + 320.0} y={y0 + 228.0} font-family="JetBrains Mono" font-size="26" font-weight="700" fill="#eef2f6" text-anchor="middle">{label}</text>
        </g>
    )
}

/// Chip centred on (cx, cy): main text + optional small grey tail. `tone`: 0 neutral, 1 accent, 2 critique.
fn chip_w(main: &str, tail: &str) -> f32 {
    tw(main, INTER, 24.0, 700) + if tail.is_empty() { 0.0 } else { tw(tail, INTER, 18.0, 600) + 6.0 } + 44.0
}

fn chip(cx: f32, cy: f32, main: &str, tail: &str, tone: u8) -> Svgr<'static> {
    let w1 = tw(main, INTER, 24.0, 700);
    let w2 = if tail.is_empty() { 0.0 } else { tw(tail, INTER, 18.0, 600) + 6.0 };
    let w = w1 + w2 + 44.0;
    let (bg, st) = match tone {
        1 => (rgba(B.acc, 0.08), rgba(B.acc, 0.6)),
        2 => (rgba(B.crit, 0.1), rgba(B.crit, 0.6)),
        _ => ("rgba(255,255,255,0.05)".to_string(), "rgba(255,255,255,0.09)".to_string()),
    };
    let x = cx - w / 2.0;
    let (main, tail) = (main.to_string(), tail.to_string());
    fframes::svgr!(
        <g>
            <rect x={x} y={cy - 26.5} width={w} height="53" rx="26.5" fill={bg} stroke={st} stroke-width="1.2" />
            <text x={x + 22.0} y={cy + 8.5} font-family="Inter" font-size="24" font-weight="700" fill="#eef2f6">{main}</text>
            <text x={x + 22.0 + w1 + 6.0} y={cy + 8.0} font-family="Inter" font-size="18" font-weight="600" fill="#b4bfcd">{tail}</text>
        </g>
    )
}

pub fn draw(t: f32, _dur: f32) -> Svgr<'static> {
    // pill (always visible: cover)
    let pill_txt = "Z.ai (Zhipu) · 23 · 11 · 2026";
    let pw = tw(pill_txt, INTER, 24.0, 700) + 48.0;
    let pill = fframes::svgr!(
        <g>
            <rect x={450.0 - pw / 2.0} y="270" width={pw} height="49" rx="24.5" fill={rgba(B.acc, 0.1)} stroke={rgba(B.acc, 0.5)} stroke-width="1.2" />
            <text x="450" y="303" font-family="Inter" font-size="24" font-weight="700" letter-spacing="0.5" fill={B.acc_l.to_string()} text-anchor="middle">{pill_txt}</text>
        </g>
    );
    // name, scaling 1.05 → 1 over 1.2 s; "5.4" in the accent with a soft glow behind
    let s = lerp(1.05, 1.0, out3(t / 1.2));
    let ntf = format!("translate({:.2} {:.2}) scale({:.4})", 450.0 * (1.0 - s), 420.0 * (1.0 - s), s);
    let name = fframes::svgr!(
        <g transform={ntf}>
            <text x="450" y="461" font-family="Inter" font-size="132" font-weight="900" letter-spacing="-5" text-anchor="middle" filter="url(#f-soft)" opacity="0.6">
                <tspan fill="none">"GLM-"</tspan><tspan fill={B.acc.to_string()}>"5.4"</tspan>
            </text>
            <text x="450" y="461" font-family="Inter" font-size="132" font-weight="900" letter-spacing="-5" text-anchor="middle">
                <tspan fill="#f6f4fa">"GLM-"</tspan><tspan fill={B.acc.to_string()}>"5.4"</tspan>
            </text>
        </g>
    );
    let ver = fframes::svgr!(
        <text x="450" y="522" text-anchor="middle">
            <tspan font-family="JetBrains Mono" font-size="28" font-weight="700" fill={B.acc2.to_string()} letter-spacing="1">"Loop Transformer"</tspan>
            <tspan font-family="Inter" font-size="21" font-weight="600" fill="#8d99ab" letter-spacing="2" dx="10">"28 TẦNG × 2 LƯỢT"</tspan>
        </text>
    );
    // thesis, word by word from the second sentence of the voice
    let thesis = reveal(
        450.0,
        847.0,
        44.0,
        800,
        "middle",
        &[
            &[("Chạy 28 tầng hai lần để so với model", "#eef2f6")],
            &[("nghìn tỉ, nhưng trọng số ", "#eef2f6"), ("bị giữ kín", B.crit)],
        ],
        t,
        at(0, 1, None),
        0.07,
    );
    let a = w(0, 1, 5);
    let (wa, wb) = (chip_w("28 × 2 tầng", ""), chip_w("1M ngữ cảnh", "· ảnh + video"));
    let xa = 450.0 - (wa + 14.0 + wb) / 2.0 + wa / 2.0;
    let xb = 450.0 + (wa + 14.0 + wb) / 2.0 - wb / 2.0;
    let c1 = pop_with(t, a, xa, 969.0, 18.0, 0.6, 0.92, chip(xa, 969.0, "28 × 2 tầng", "", 1));
    let c2 = pop_with(t, a + 0.25, xb, 969.0, 18.0, 0.6, 0.92, chip(xb, 969.0, "1M ngữ cảnh", "· ảnh + video", 0));
    let c3 = pop_with(t, a + 0.5, 450.0, 1036.0, 18.0, 0.6, 0.92, chip(450.0, 1036.0, "0 trọng số công khai", "", 2));
    fframes::svgr!(<g>{pill}{name}{ver}{looper(t)}{thesis}{c1}{c2}{c3}</g>)
}
