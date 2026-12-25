//! Three to five moments on a line that grows downwards.
use super::*;
use crate::brand::{B, rgba};
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Point {
    pub year: String,
    pub text: String,
}

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Timeline {
    pub title: String,
    pub points: Vec<Point>,
}

pub fn draw<'a>(d: &Timeline, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let (head, top) = heading(&d.title, t);
    let n = d.points.len().clamp(1, 5);
    let h = ((1100.0 - top) / n as f32).min(215.0);
    let y0 = center(top, h * n as f32);
    let x = X + 42.0;
    let starts: Vec<f32> = (0..n).map(|k| at.cue(k, n).max(0.3)).collect();
    let dot = |k: usize| y0 + k as f32 * h + 40.0;
    // the line reaches each dot as that point is spoken
    let mut end = dot(0);
    for k in 1..n {
        end = lerp(end, dot(k), prog(t, starts[k] - 0.4, 0.5));
    }
    let texts = Block::same_size(d.points.iter().map(|p| p.text.as_str()), W - 110.0, (h - 82.0).max(60.0), 37.0, 600);
    let points: Vec<Svgr<'a>> = d
        .points
        .iter()
        .take(n)
        .enumerate()
        .map(|(k, p)| {
            let (y, a) = (dot(k), starts[k]);
            let on = 1.0 - prog(t, starts.get(k + 1).copied().unwrap_or(f32::MAX), 0.4);
            let ysz = fit(&p.year, W - 110.0, 50.0, 900);
            let b = &texts[k];
            let pulse = 20.0 + on * (10.0 + 5.0 * (t * 4.0).sin());
            pop(t, a, x, y, fframes::svgr!(
                <g>
                    <circle cx={x} cy={y} r={pulse} fill={rgba(B.acc, 0.25)} />
                    <circle cx={x} cy={y} r="14" fill={B.acc.to_string()} />
                    <circle cx={x} cy={y} r="6" fill="#05070b" />
                    <g opacity={0.65 + 0.35 * on}>
                        {text(X + 108.0, y + ysz * 0.36, ysz, 900, if on > 0.5 { B.crit } else { B.acc_l }, "start", p.year.clone())}
                        {b.draw(X + 108.0, y + 34.0, FG, "start", t, a + 0.1)}
                    </g>
                </g>
            ))
        })
        .collect();
    let line_o = prog(t, starts[0], 0.3);
    fframes::svgr!(
        <g>
            {head}
            <line x1={x} y1={dot(0)} x2={x} y2={end + 0.5} stroke={rgba(B.acc, 0.55)} stroke-width="5" stroke-linecap="round" opacity={line_o} />
            {points}
        </g>
    )
}

fn wide<'a>(d: &Timeline, at: &At) -> Svgr<'a> {
    let t = at.t;
    let (head, top) = wide_heading(&d.title, t);
    let n = d.points.len().clamp(1, 5);
    let w = WW / n as f32;
    let y = wide_center(top, 330.0) + 90.0;
    let x = |k: usize| WX + (k as f32 + 0.5) * w;
    let years = Block::same_size(d.points.iter().map(|p| p.year.as_str()), w - 24.0, 58.0, 46.0, 900);
    let texts = Block::same_size(d.points.iter().map(|p| p.text.as_str()), w - 36.0, 190.0, 36.0, 600);
    let starts: Vec<f32> = (0..n).map(|k| at.cue(k, n).max(0.3)).collect();
    let mut end = x(0);
    for k in 1..n {
        end = lerp(end, x(k), prog(t, starts[k] - 0.4, 0.5));
    }
    let points: Vec<Svgr<'a>> = (0..n)
        .map(|k| {
            let a = starts[k];
            let on = 1.0 - prog(t, starts.get(k + 1).copied().unwrap_or(f32::MAX), 0.4);
            let pulse = 22.0 + on * (11.0 + 5.0 * (t * 4.0).sin());
            pop(t, a, x(k), y, fframes::svgr!(
                <g>
                    <circle cx={x(k)} cy={y} r={pulse} fill={rgba(B.acc, 0.25)} />
                    <circle cx={x(k)} cy={y} r="15" fill={B.acc.to_string()} />
                    <circle cx={x(k)} cy={y} r="6.5" fill="#05070b" />
                    <g opacity={0.65 + 0.35 * on}>
                        {years[k].draw(x(k), y - 40.0 - years[k].height(), if on > 0.5 { B.crit } else { B.acc_l }, "middle", 9.0, 0.0)}
                        {texts[k].draw(x(k), y + 48.0, FG, "middle", t, a + 0.1)}
                    </g>
                </g>
            ))
        })
        .collect();
    fframes::svgr!(
        <g>
            {head}
            <line x1={x(0)} y1={y} x2={end + 0.5} y2={y} stroke={rgba(B.acc, 0.55)} stroke-width="5" stroke-linecap="round" opacity={prog(t, starts[0], 0.3)} />
            {points}
        </g>
    )
}
