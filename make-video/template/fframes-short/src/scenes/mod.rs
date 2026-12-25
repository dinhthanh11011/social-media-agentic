//! Scene table. One file per scene (`s00.rs` …), each with `def()` and `draw()`.
//! Adding / removing a scene: change COUNT and the `scenes!` list below (both).
use fframes::Svgr;

/// Per-scene settings (the HTML `SCENE_DEFS[N]`).
pub struct Def {
    /// Length when the scene has no voice (the end card): seconds.
    pub min: f32,
    /// Chapter chip: (badge, label), e.g. `Some(("03", "Điểm mạnh"))`; `None` hides it (intro, end card).
    pub chap: Option<(&'static str, &'static str)>,
    /// Critique scene: chip + active karaoke word in the critique colour.
    pub crit: bool,
    /// Sound cues: (scene second, "pop" | "click" | "typing" | "whoosh", volume 0..1). Keep it to ONE pop per scene;
    /// pops closer than 20 s to the previous one are dropped anyway.
    pub fx: Vec<(f32, &'static str, f32)>,
    /// Camera push over the scene (0.045 = the HTML PUSH) and its focus y (start, end).
    pub push: f32,
    pub focus: (f32, f32),
}

impl Default for Def {
    fn default() -> Self {
        Def { min: 4.0, chap: None, crit: false, fx: Vec::new(), push: 0.045, focus: (800.0, 760.0) }
    }
}

impl Def {
    pub fn chap_key(&self) -> String {
        format!("{}{}", self.chap.map_or("", |c| c.0), if self.crit { "!" } else { "" })
    }
}

macro_rules! scenes {
    ($($m:ident),* $(,)?) => {
        $(pub mod $m;)*
        const DEFS: &[fn() -> Def] = &[$($m::def),*];
        type DrawFn = fn(f32, f32) -> Svgr<'static>;
        const DRAWS: &[DrawFn] = &[$($m::draw),*];
    };
}

scenes!(s00, s01, s02, s03, s04, s05, s06, s07, s08, s09, s10, s11, s12, s13, s14, s15, s16, s17);
pub const COUNT: usize = 18;

pub fn def(i: usize) -> Def {
    DEFS.get(i).map_or_else(Def::default, |f| f())
}

pub fn draw(i: usize, t: f32, dur: f32) -> Svgr<'static> {
    match DRAWS.get(i) {
        Some(f) => f(t, dur),
        None => Svgr::empty(),
    }
}
