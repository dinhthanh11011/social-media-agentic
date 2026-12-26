//! The last seconds: logo, channel, one thing to do, and what comes next.
use super::*;
use crate::brand::{B, rgba};
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct EndCard {
    pub cta: String,
    #[serde(default)]
    pub handle: String,
    #[serde(default)]
    pub next_hint: String,
}

/// The logo, or the channel's character waving goodbye when it has one.
fn face<'a>(x: f32, y: f32, size: f32, t: f32) -> Svgr<'a> {
    if B.mascot { crate::mascot::mascot(crate::mascot::Mood::Wave, t + 1.0, x, y, size) } else { crate::chrome::logo(x, y, size) }
}

pub fn draw<'a>(d: &EndCard, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let name = B.name;
    let ns = fit(name, W, 100.0, 900);
    let cta = Block::new(&d.cta, 640.0, 130.0, 54.0, 900);
    let hint = Block::new(&d.next_hint, W - 40.0, 130.0, 46.0, 700);
    let hs = fit(&d.handle, W, 42.0, 700);
    let beat = 1.0 + 0.025 * (t * 4.0).sin() * prog(t, 1.2, 0.5);
    let rot = format!("rotate({:.2} 450 390)", (1.0 - out3(t / 0.8)) * -12.0);
    let bw = cta.lines.iter().map(|l| tw(l, INTER, cta.size, 900)).fold(0.0, f32::max) + 110.0;
    let bh = cta.height() + 56.0;
    let (by, cy) = (690.0, 690.0 + bh / 2.0);
    let btf = format!("translate({:.2} {:.2}) scale({beat:.4})", 450.0 * (1.0 - beat), cy * (1.0 - beat));
    fframes::svgr!(
        <g>
            <circle cx="450" cy="390" r="150" fill={rgba(B.acc, 0.30)} filter="url(#f-shadow)" />
            {pop_with(t, 0.0, 450.0, 390.0, 0.0, 0.6, 0.6, fframes::svgr!(<g transform={rot}>{face(350.0, 290.0, 200.0, t)}</g>))}
            {pop(t, 0.15, 450.0, 580.0, text(450.0, 580.0 + ns * 0.36, ns, 900, FG, "middle", name))}
            {pop(t, 0.35, 450.0, cy, fframes::svgr!(<g transform={btf}>
                <rect x={450.0 - bw / 2.0} y={by + 18.0} width={bw} height={bh} rx={bh / 2.0} fill={rgba(B.acc, 0.35)} filter="url(#f-shadow)" />
                <rect x={450.0 - bw / 2.0} y={by} width={bw} height={bh} rx={(bh / 2.0).min(56.0)} fill="url(#g-acc2)" />
                {cta.draw(450.0, by + 28.0, "#05070b", "middle", 9.0, 0.0)}
            </g>))}
            {fade(t, 0.6, 0.4, text(450.0, by + bh + 60.0, hs, 700, SOFT, "middle", d.handle.clone()))}
            {hint.draw(450.0, (by + bh + 110.0).max(930.0), B.crit_l, "middle", t, at.cue(1, 2).max(0.8))}
        </g>
    )
}

fn wide<'a>(d: &EndCard, at: &At) -> Svgr<'a> {
    let t = at.t;
    let ns = fit(B.name, 640.0, 130.0, 900);
    let cta = Block::new(&d.cta, 760.0, 70.0, 52.0, 900);
    let hint = Block::new(&d.next_hint, 1100.0, 96.0, 38.0, 600);
    let bw = cta.lines.iter().map(|l| tw(l, INTER, cta.size, 900)).fold(0.0, f32::max) + 120.0;
    let bh = cta.height() + 56.0;
    let row = 180.0 + 44.0 + tw(B.name, INTER, ns, 900);
    let x = 800.0 - row / 2.0;
    let by = 390.0;
    let cy = by + bh / 2.0;
    let beat = 1.0 + 0.025 * (t * 4.0).sin() * prog(t, 1.2, 0.5);
    let btf = format!("translate({:.2} {:.2}) scale({beat:.4})", 800.0 * (1.0 - beat), cy * (1.0 - beat));
    fframes::svgr!(
        <g>
            <circle cx={x + 90.0} cy="250" r="130" fill={rgba(B.acc, 0.30)} filter="url(#f-shadow)" />
            {pop_with(t, 0.0, x + 90.0, 250.0, 0.0, 0.6, 0.6, face(x, 160.0, 180.0, t))}
            {pop(t, 0.15, x + 224.0, 250.0, text(x + 224.0, 250.0 + ns * 0.36, ns, 900, FG, "start", B.name))}
            {pop(t, 0.35, 800.0, cy, fframes::svgr!(<g transform={btf}>
                <rect x={800.0 - bw / 2.0} y={by + 18.0} width={bw} height={bh} rx={bh / 2.0} fill={rgba(B.acc, 0.35)} filter="url(#f-shadow)" />
                <rect x={800.0 - bw / 2.0} y={by} width={bw} height={bh} rx={bh / 2.0} fill="url(#g-acc2)" />
                {cta.draw(800.0, by + 28.0, "#05070b", "middle", 9.0, 0.0)}
            </g>))}
            {fade(t, 0.6, 0.4, text(800.0, by + bh + 52.0, 32.0, 600, DIM, "middle", d.handle.clone()))}
            {hint.draw(800.0, by + bh + 82.0, B.crit_l, "middle", t, at.cue(1, 2).max(0.8))}
        </g>
    )
}
