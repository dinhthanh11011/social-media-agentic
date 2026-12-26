//! Channel identity + per-video colours. The ONLY file to edit for a new video's look
//! (besides the scenes). Two presets: `AI_DAILY` (model reviews) and `VI_SAO` (science explainers).
//! For an AI Daily video change the five accent colours to ones no earlier video used
//! (grep `--acc` / `accent=` across `~/coding/video/*/` and `make-video-pr-pro/scripts/build_thumbs.py`).

#[derive(Clone, Copy)]
pub enum Logo {
    /// Rounded square with the brand gradient and "AI" (AI Daily).
    Text(&'static str),
    /// The Vì sao logo: blue square, white "?", amber dot.
    ViSao,
}

#[derive(Clone, Copy)]
pub struct Brand {
    /// Header text next to the logo.
    pub name: &'static str,
    pub logo: Logo,
    /// Logo + name, half transparent, under the karaoke (Vì sao).
    pub watermark: bool,
    /// Main accent, its light tint, the second accent.
    pub acc: &'static str,
    pub acc_l: &'static str,
    pub acc2: &'static str,
    /// Critique / warning colour (AI Daily: critique scenes; Vì sao: amber highlight), its light tint, a darker shade for bar gradients.
    pub crit: &'static str,
    pub crit_l: &'static str,
    pub crit_d: &'static str,
    pub warn: &'static str,
    /// Page background and the three aurora blobs (b1 top-right, b2 bottom-left, b3 middle).
    pub bg: &'static str,
    pub blobs: [&'static str; 3],
    /// Colour of every second-and-third particle (the others are a cool grey).
    pub particle: &'static str,
}

/// AI Daily, GLM-5.4 colours (magenta + acid lime, orange critique). Change per video.
pub const AI_DAILY: Brand = Brand {
    name: "AI DAILY",
    logo: Logo::Text("AI"),
    watermark: false,
    acc: "#FF3DD0",
    acc_l: "#FFC2EF",
    acc2: "#D4FF3A",
    crit: "#FF7A33",
    crit_l: "#FFD2B8",
    crit_d: "#B84A12",
    warn: "#FFC08A",
    bg: "#05070b",
    blobs: ["#FF3DD0", "#6E8CBE", "#FF7A33"],
    particle: "#FFC2EF",
};

/// Vì sao: fixed channel palette (keep it, the channel is recognised by it).
pub const VI_SAO: Brand = Brand {
    name: "VÌ SAO",
    logo: Logo::ViSao,
    watermark: true,
    acc: "#3ec5ff",
    acc_l: "#c2eeff",
    acc2: "#4f7cff",
    crit: "#ffbf47",
    crit_l: "#ffe3a3",
    crit_d: "#c98a1e",
    warn: "#ffd27a",
    bg: "#030a14",
    blobs: ["#3ec5ff", "#4f7cff", "#ffbf47"],
    particle: "#c2eeff",
};

/// The brand this video uses.
pub const B: Brand = AI_DAILY;

/// `rgba(r,g,b,a)` of a `#rrggbb` colour.
pub fn rgba(hex: &str, a: f32) -> String {
    let h = hex.trim_start_matches('#');
    let p = |i: usize| u8::from_str_radix(h.get(i..i + 2).unwrap_or("ff"), 16).unwrap_or(255);
    format!("rgba({},{},{},{:.3})", p(0), p(2), p(4), a)
}
