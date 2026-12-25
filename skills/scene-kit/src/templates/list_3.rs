//! Two to four points that arrive one by one.
use super::*;
use crate::brand::{B, rgba};
use serde::Deserialize;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct List3 {
    pub title: String,
    pub items: Vec<String>,
}

pub fn draw<'a>(d: &List3, at: &At) -> Svgr<'a> {
    if stage().wide {
        return wide(d, at);
    }
    let t = at.t;
    let (head, top) = heading(&d.title, t);
    let n = d.items.len().clamp(1, 4);
    let gap = 24.0;
    let h = ((1100.0 - top - gap * (n as f32 - 1.0)) / n as f32).min(230.0);
    let y0 = center(top, h * n as f32 + gap * (n as f32 - 1.0));
    let starts: Vec<f32> = (0..n).map(|k| at.cue(k, n).max(0.3)).collect();
    let texts = Block::same_size(d.items.iter().map(String::as_str), W - 170.0, h - 36.0, 52.0, 700);
    let rows: Vec<Svgr<'a>> = d
        .items
        .iter()
        .take(n)
        .enumerate()
        .map(|(k, _)| {
            let (y, a) = (y0 + k as f32 * (h + gap), starts[k]);
            // the newest point is lit, earlier ones step back
            let next = starts.get(k + 1).copied().unwrap_or(f32::MAX);
            let on = 1.0 - prog(t, next, 0.4);
            let b = &texts[k];
            let cy = y + h / 2.0;
            let number = (k + 1).to_string();
            let place = ghost(t, a, X, y, W, h, &number);
            let row = pop(t, a, 450.0, cy, fframes::svgr!(
                <g opacity={0.72 + 0.28 * on}>
                    {glass(X, y, W, h, 28.0)}
                    <rect x={X} y={y} width={W} height={h} rx="28" fill={rgba(B.acc, 0.07 * on)} stroke={rgba(B.acc, 0.6 * on)} stroke-width="2" />
                    <circle cx={X + 70.0} cy={cy} r="38" fill="url(#g-acc2)" />
                    {text(X + 70.0, cy + 14.5, 40.0, 900, "#05070b", "middle", number)}
                    {b.draw(X + 134.0, cy - b.height() / 2.0, FG, "start", t, a + 0.1)}
                </g>
            ));
            fframes::svgr!(<g>{place}{row}</g>)
        })
        .collect();
    fframes::svgr!(<g>{head}{rows}</g>)
}

fn wide<'a>(d: &List3, at: &At) -> Svgr<'a> {
    let t = at.t;
    let (head, top) = wide_heading(&d.title, t);
    let n = d.items.len().clamp(1, 4);
    let gap = 28.0;
    let w = ((WW - gap * (n as f32 - 1.0)) / n as f32).min(560.0);
    let x0 = 800.0 - (w * n as f32 + gap * (n as f32 - 1.0)) / 2.0;
    let texts = Block::same_size(d.items.iter().map(String::as_str), w - 64.0, 230.0, 44.0, 700);
    let h = 200.0 + texts.iter().map(Block::height).fold(0.0, f32::max);
    let y = wide_center(top, h);
    let starts: Vec<f32> = (0..n).map(|k| at.cue(k, n).max(0.3)).collect();
    let cards: Vec<Svgr<'a>> = (0..n)
        .map(|k| {
            let (x, a) = (x0 + k as f32 * (w + gap), starts[k]);
            let on = 1.0 - prog(t, starts.get(k + 1).copied().unwrap_or(f32::MAX), 0.4);
            let cx = x + w / 2.0;
            let place = ghost(t, a, x, y, w, h, &(k + 1).to_string());
            let one = pop(t, a, cx, y + h / 2.0, fframes::svgr!(
                <g opacity={0.62 + 0.38 * on}>
                    {glass(x, y, w, h, 30.0)}
                    <rect x={x} y={y} width={w} height={h} rx="30" fill={rgba(B.acc, 0.07 * on)} stroke={rgba(B.acc, 0.6 * on)} stroke-width="2" />
                    <circle cx={cx} cy={y + 82.0} r="44" fill="url(#g-acc2)" />
                    {text(cx, y + 98.0, 46.0, 900, "#05070b", "middle", (k + 1).to_string())}
                    {texts[k].draw(cx, y + 156.0, FG, "middle", t, a + 0.1)}
                </g>
            ));
            fframes::svgr!(<g>{place}{one}</g>)
        })
        .collect();
    fframes::svgr!(<g>{head}{cards}</g>)
}
