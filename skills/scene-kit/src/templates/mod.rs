//! One file per template: its data and how it is drawn. Content lives in y 200..1110, x 60..840 of the 900 x 1600 stage;
//! the karaoke starts at y 1134. The 16:9 frame has its own layouts (`wide` in each file): x 120..1480, y 140..690 of
//! 1600 x 900.
pub mod big_number;
pub mod compare_2;
pub mod custom;
pub mod drawing;
pub mod end_card;
pub mod fact_card;
pub mod hook_title;
pub mod icons;
pub mod image_caption;
pub mod list_3;
pub mod myth_fact;
pub mod quote;
pub mod timeline;

use crate::kit::*;
use crate::spec::Data;
use crate::stage::stage;
use fframes::Svgr;

pub const FG: &str = "#eef2f6";
pub const SOFT: &str = "#c3ccd8";
pub const DIM: &str = "#8d99ab";
/// Left edge and width of the content column.
pub const X: f32 = 60.0;
pub const W: f32 = 780.0;

/// The same for the 16:9 layouts.
pub const WX: f32 = 120.0;
pub const WW: f32 = 1360.0;
pub const WTOP: f32 = 140.0;
pub const WBOTTOM: f32 = 690.0;

/// Top edge that centres something `h` tall in the 16:9 content area below `top`.
pub fn wide_center(top: f32, h: f32) -> f32 {
    top + ((WBOTTOM - top - h) / 2.0).max(0.0)
}

/// Title of a 16:9 scene; returns the drawing and the y where the content below may start.
pub fn wide_heading<'a>(s: &str, t: f32) -> (Svgr<'a>, f32) {
    let b = Block::new(s, WW, 84.0, 66.0, 900);
    (b.draw(800.0, WTOP, FG, "middle", t, 0.0), WTOP + b.height() + 36.0)
}

/// Where in the video a frame is drawn.
pub struct At<'c> {
    /// Seconds from the scene start, and the scene's length.
    pub t: f32,
    pub dur: f32,
    pub scene: usize,
    pub cues: &'c [usize],
}

impl At<'_> {
    /// When element `k` of `n` appears: on its caption chunk, or spread over the scene when there are no captions.
    /// The first element comes at once, so a scene never starts empty.
    pub fn cue(&self, k: usize, n: usize) -> f32 {
        let chunks = chunk_count(self.scene);
        if k == 0 {
            return 0.15;
        }
        if chunks == 0 {
            return 0.15 + k as f32 * (self.dur * 0.6 / n.max(1) as f32).min(1.2);
        }
        let c = self.cues.get(k).copied().unwrap_or(k * chunks / n.max(1)).min(chunks - 1);
        let t = at(self.scene, c, None) - 0.1;
        // chunks can be fewer than elements: keep a visible order
        let shared = (0..k).filter(|j| self.cues.get(*j).copied().unwrap_or(j * chunks / n.max(1)).min(chunks - 1) == c).count();
        (t + shared as f32 * 0.35).clamp(0.15, (self.dur - 0.8).max(0.15))
    }
}

/// The empty place of something that comes at second `a`: the scene keeps its balance, and the viewer wonders what it is.
pub fn ghost<'a>(t: f32, a: f32, x: f32, y: f32, w: f32, h: f32, mark: &str) -> Svgr<'a> {
    let o = prog(t, 0.1, 0.4) * (1.0 - prog(t, a - 0.05, 0.3));
    let size = (h * 0.42).min(150.0);
    op(o, fframes::svgr!(
        <g>
            <rect x={x + 1.5} y={y + 1.5} width={w - 3.0} height={h - 3.0} rx="28" fill="rgba(255,255,255,0.025)" stroke="rgba(255,255,255,0.22)" stroke-width="2.5" stroke-dasharray="14 12" />
            {text(x + w / 2.0, y + h / 2.0 + size * 0.36, size, 900, "rgba(255,255,255,0.28)", "middle", mark.to_string())}
        </g>
    ))
}

/// The largest size up to `size` at which `s` is no wider than `max_w`.
pub fn fit(s: &str, max_w: f32, size: f32, weight: u16) -> f32 {
    let w = tw(s, INTER, size, weight);
    if w <= max_w { size } else { size * max_w / w }
}

fn wrap(s: &str, max_w: f32, size: f32, weight: u16) -> Vec<String> {
    let mut lines: Vec<String> = Vec::new();
    for word in s.split_whitespace() {
        match lines.last_mut() {
            Some(l) if tw(&format!("{l} {word}"), INTER, size, weight) <= max_w => {
                l.push(' ');
                l.push_str(word);
            }
            _ => lines.push(word.to_string()),
        }
    }
    lines
}

/// Text broken into lines at the largest size up to `size` that fits a `max_w` x `max_h` box.
pub struct Block {
    pub lines: Vec<String>,
    pub size: f32,
    pub weight: u16,
    pub lead: f32,
}

impl Block {
    pub fn new(s: &str, max_w: f32, max_h: f32, size: f32, weight: u16) -> Block {
        let lead = if size >= 48.0 { 1.12 } else { 1.34 };
        let longest = s.split_whitespace().map(|w| fit(w, max_w, size, weight)).fold(size, f32::min);
        let mut sz = longest;
        loop {
            let lines = wrap(s, max_w, sz, weight);
            if lines.len() as f32 * sz * lead <= max_h || sz <= 14.0 {
                return Block { lines: balance(lines, s, max_w, sz, weight), size: sz, weight, lead };
            }
            sz *= 0.95;
        }
    }
    /// Blocks for texts that belong together: all get the size the longest one needs.
    pub fn same_size<'s>(texts: impl Iterator<Item = &'s str> + Clone, max_w: f32, max_h: f32, size: f32, weight: u16) -> Vec<Block> {
        let size = texts.clone().map(|s| Block::new(s, max_w, max_h, size, weight).size).fold(size, f32::min);
        texts.map(|s| Block::new(s, max_w, max_h, size, weight)).collect()
    }
    pub fn height(&self) -> f32 {
        self.lines.len() as f32 * self.size * self.lead
    }
    /// Draws the block with its top edge at `y`; lines slide in one after another from second `a`.
    pub fn draw<'a>(&self, x: f32, y: f32, fill: &str, anchor: &'static str, t: f32, a: f32) -> Svgr<'a> {
        let lines: Vec<Svgr<'a>> = self
            .lines
            .iter()
            .enumerate()
            .map(|(i, l)| {
                let p = prog(t, a + i as f32 * 0.09, 0.45);
                let by = y + self.size * (0.5 + 0.36 + (self.lead - 1.0) / 2.0) + i as f32 * self.size * self.lead;
                op(p, mv(0.0, (1.0 - p) * 22.0, text(x, by, self.size, self.weight, fill, anchor, l.clone())))
            })
            .collect();
        fframes::svgr!(<g>{lines}</g>)
    }
}

/// Avoids a lonely last word: narrows the column as long as the number of lines stays the same.
fn balance(lines: Vec<String>, s: &str, max_w: f32, size: f32, weight: u16) -> Vec<String> {
    let mut best = lines;
    let mut w = max_w;
    while best.len() > 1 && w > max_w * 0.55 {
        w -= max_w * 0.04;
        let l = wrap(s, w, size, weight);
        if l.len() != best.len() || l.iter().any(|l| tw(l, INTER, size, weight) > max_w) {
            break;
        }
        best = l;
    }
    best
}

/// Scene title at the top of the column; returns the drawing and the y where the content below may start.
pub fn heading<'a>(s: &str, t: f32) -> (Svgr<'a>, f32) {
    let b = Block::new(s, W, 150.0, 62.0, 900);
    let y = 205.0;
    (b.draw(450.0, y, FG, "middle", t, 0.0), y + b.height() + 40.0)
}

/// Top edge that centres something `h` tall between `top` and the karaoke.
pub fn center(top: f32, h: f32) -> f32 {
    top + ((1100.0 - top - h) / 2.0).max(0.0)
}

pub fn draw<'a>(d: &Data, at: &At) -> Svgr<'a> {
    match d {
        Data::HookTitle(d) => hook_title::draw(d, at),
        Data::BigNumber(d) => big_number::draw(d, at),
        Data::FactCard(d) => fact_card::draw(d, at),
        Data::Compare2(d) => compare_2::draw(d, at),
        Data::List3(d) => list_3::draw(d, at),
        Data::ImageCaption(d) => image_caption::draw(d, at),
        Data::Timeline(d) => timeline::draw(d, at),
        Data::Quote(d) => quote::draw(d, at),
        Data::MythFact(d) => myth_fact::draw(d, at),
        Data::EndCard(d) => end_card::draw(d, at),
        Data::Drawing(d) => drawing::draw(d, at),
        Data::Custom(d) => custom::draw(d, at),
    }
}
