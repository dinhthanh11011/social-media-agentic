//! make-video, fframes engine, 9:16 short kit (AI Daily / Vì sao). Port of the HTML kit (base.css + fx.js + engine.js).
//!
//!   out/vo/vo.json   (split_contig.py)               -> scene lengths + one voice wav per scene
//!   out/caps.json    (align_caps.py … out/caps.json) -> karaoke + `kit::at(scene, chunk, word)`
//!   out/music/*.mp3  (Mixkit)                        -> music bed, ducked under the voice
//!   sfx/             whoosh_s.wav pop_s.wav click_s.wav typing_s.wav
//!
//! You edit `brand.rs` (colours) and `src/scenes/sNN.rs` (one file per scene). Stage = 900 x 1600 units.
pub mod brand;
pub mod chrome;
pub mod kit;
pub mod scenes;

use brand::B;
use fframes::captions::{CaptionMode, CaptionRect, Captions};
use fframes::media::{CaptionCue, CaptionTrack, CaptionWord};
use fframes::{AudioMap, AudioTimestamp::*, AudioTrack, Duration, FFramesContext, Frame, Scene, Scenes, Svgr, Video, include_media_dir};
use kit::{Cap, clamp01, out3};
use serde::Deserialize;
use std::fmt;

include_media_dir!(pub struct StaticMedia, "media");

pub const WIDTH: usize = 1080;
pub const HEIGHT: usize = 1920;
pub const FPS: usize = 30;
/// Stage units (the HTML stage); scaled to WIDTH x HEIGHT by the root viewBox.
pub const SW: f32 = 900.0;
pub const SH: f32 = 1600.0;
/// YouTube Shorts on 19.5:9 phones crops ~9 % per side: scenes are drawn at .84 around (450, 700).
pub const SAFE: f32 = 0.84;

/// SFX policy (the user found many loud pops annoying): accents at POP_GAIN, at least POP_GAP s apart;
/// a whoosh only when the chapter changes.
pub const POP_GAIN_DB: f32 = -20.0;
pub const POP_GAP: f32 = 20.0;
pub const WHOOSH_DB: f32 = -26.0;

#[derive(Deserialize, Clone)]
pub struct VoLine {
    pub i: usize,
    pub dur: f32,
    pub wav: String,
}

struct Sfx {
    file: &'static str,
    at: f32,
    db: f32,
}

pub struct Shot {
    pub idx: usize,
    pub dur: f32,
    pub start: f32,
    pub def: scenes::Def,
    wav: Option<String>,
    captions: Option<Captions>,
    caps: Vec<Cap>,
    sfx: Vec<Sfx>,
    total: f32,
    name: &'static str,
}

impl fmt::Debug for Shot {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} ({:.2}s)", self.name, self.dur)
    }
}

impl Scene for Shot {
    fn duration(&self) -> Duration<'_> {
        Duration::Seconds(self.dur)
    }
    fn name(&self) -> &'static str {
        self.name
    }
    fn audio(&self) -> AudioMap<'_> {
        let mut v: Vec<AudioTrack> = Vec::new();
        if let Some(w) = &self.wav {
            v.push(AudioTrack::new(w, Second(0.)..Eof).voice());
        }
        for s in &self.sfx {
            v.push(AudioTrack::new(s.file, Second(s.at.max(0.0))..Eof).gain_db(s.db));
        }
        if v.is_empty() { AudioMap::none() } else { AudioMap::from(v) }
    }
    fn render_frame<'a>(&'a self, mut frame: Frame, ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
        let t = frame.seconds();
        let body = scenes::draw(self.idx, t, self.dur);
        // enter / exit (scene 0 does NOT fade in: frame 0 is the TikTok / YouTube cover)
        let en = if self.idx == 0 { 1.0 } else { out3(t / 0.5) };
        let ex = clamp01((self.dur - t) / 0.32);
        let o = en.min(ex);
        let s = 1.0 + (1.0 - en) * 0.05 - (1.0 - ex) * 0.04;
        let blur = (1.0 - en) * 12.0 + (1.0 - ex) * 10.0;
        // camera: gentle push over the scene (HTML PUSH), around (450, fy)
        let p = kit::inout(t / self.dur.max(0.1));
        let k = 1.0 + self.def.push * p;
        let (fy0, fy1) = self.def.focus;
        // engine.js clamps the focus so the stage edges never come into view
        let fy = kit::lerp(fy0, fy1, p).clamp(800.0 / k, 1600.0 - 800.0 / k);
        let cam = format!("translate({:.2} {:.2}) scale({:.4})", 450.0 - 450.0 * k, 800.0 - fy * k, k);
        let safe = format!("translate({:.2} {:.2}) scale({SAFE})", 450.0 * (1.0 - SAFE), 700.0 * (1.0 - SAFE));
        let es = format!("translate({:.2} {:.2}) scale({:.4})", 450.0 * (1.0 - s), 700.0 * (1.0 - s), s);
        let fid = format!("sc-blur-{}", self.idx);
        let inner = if blur > 0.3 {
            let url = format!("url(#{fid})");
            fframes::svgr!(
                <g>
                    <defs><filter id={fid} filterUnits="userSpaceOnUse" x="-100" y="-100" width="1100" height="1800"><feGaussianBlur stdDeviation={blur} /></filter></defs>
                    <g filter={url}>{body}</g>
                </g>
            )
        } else {
            body
        };
        let kara = self.karaoke(t, &mut frame, ctx);
        let scene = fframes::svgr!(<g opacity={o}><g transform={cam}><g transform={safe}><g transform={es}>{inner}</g></g></g></g>);
        // chapter chip follows the scene's enter / exit
        let co = if self.def.chap.is_some() { out3(t / 0.45).min(ex) } else { 0.0 };
        let head = chrome::header(self.start + t, self.total, self.def.chap, self.def.crit, co);
        let wm = chrome::watermark();
        fframes::svgr!(<g>{scene}{chrome::overlays()}{wm}{kara}{head}</g>)
    }
}

impl Shot {
    /// Karaoke: current chunk, words dim (.34) until spoken, the active word in the chapter colour and lifted.
    fn karaoke<'a>(&'a self, t: f32, frame: &mut Frame, ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
        let Some(c) = &self.captions else { return Svgr::empty() };
        let u = t as f64;
        let k = self.caps.iter().rposition(|c| u >= c.a - 0.12);
        let Some(k) = k else { return Svgr::empty() };
        let ch = &self.caps[k];
        if k + 1 == self.caps.len() && u > ch.b + 0.55 {
            return Svgr::empty();
        }
        let p = clamp01(((u - ch.a + 0.12) / 0.22) as f32);
        let e = out3(p);
        let words = c.render_with(frame, ctx, |scope, svg| {
            use fframes::media::WordState as S;
            match scope.word.state {
                S::Upcoming => fframes::svgr!(<g opacity="0.34">{svg}</g>),
                S::Spoken => svg,
                S::Active => {
                    let q = scope.word.progress.clamp(0.0, 1.0) as f32;
                    let lift = format!("translate(0 {:.2})", -4.0 * (clamp01(q * 3.0) * std::f32::consts::PI).sin());
                    fframes::svgr!(<g transform={lift}>{svg}</g>)
                }
            }
        });
        let tf = format!("translate(0 {:.2})", (1.0 - e) * 26.0);
        fframes::svgr!(<g opacity={e} transform={tf}>{words}</g>)
    }
}

/// Karaoke track of one scene. A phrase stays up until the next one starts.
fn caption_track(caps: &[Cap], scene_dur: f64) -> Option<CaptionTrack> {
    let cues = caps.iter().enumerate().map(|(k, c)| {
        let start = (c.a - 0.12).max(0.0);
        let end = caps.get(k + 1).map_or((c.b + 0.55).min(scene_dur), |n| (n.a - 0.12).max(start + 0.05)).max(c.a + 0.05);
        let words: Vec<&str> = c.sub.split_whitespace().collect();
        let mut tt: Vec<f64> = c.w.iter().map(|x| x.max(c.a)).collect();
        for j in 1..tt.len() {
            tt[j] = tt[j].max(tt[j - 1] + 0.01);
        }
        let words = words.iter().enumerate().map(|(j, w)| {
            let s = tt.get(j).copied().unwrap_or(c.a).max(start);
            let e = tt.get(j + 1).copied().unwrap_or(c.b.max(s + 0.05)).min(end);
            CaptionWord::new(*w, (s - 0.03).max(start), (e.max(s + 0.01) - 0.03).max((s - 0.03).max(start) + 0.01))
        });
        CaptionCue::words(start, end, words.collect::<Vec<_>>())
    });
    match CaptionTrack::new(cues.collect::<Vec<_>>()) {
        Ok(t) => Some(t),
        Err(e) => {
            eprintln!("captions skipped: {e}");
            None
        }
    }
}

fn captions(track: CaptionTrack, crit: bool) -> Captions {
    // HTML #kara: left/right 92, bottom 236 of the stage, 800 43px/1.22 Inter
    Captions::new(track, CaptionRect::new(92.0, 1364.0 - 230.0, 716.0, 230.0))
        .font("Inter", 43)
        .font_weight(800)
        .line_height(1.22)
        .mode(CaptionMode::Highlight)
        .active_fill(if crit { B.crit } else { B.acc })
        .upcoming_fill("#eef2f6")
        .spoken_fill("#eef2f6")
}

pub struct Show {
    pub shots: Vec<Shot>,
    pub music: Option<String>,
    pub music_db: f32,
    total: f32,
}

impl Show {
    pub fn new(vo: &[VoLine], caps: Vec<Option<Vec<Cap>>>, music: Option<String>, music_db: f32, sfx: bool) -> Self {
        let _ = kit::CAPS.set(caps.clone());
        let defs: Vec<scenes::Def> = (0..scenes::COUNT).map(scenes::def).collect();
        let raw: Vec<f32> = (0..scenes::COUNT)
            .map(|i| vo.iter().find(|v| v.i == i).map_or(defs[i].min, |v| v.dur.max(0.2)))
            .collect();
        // whole frames, rounded on the running sum: scene starts stay on the original contiguous take
        let fps = FPS as f64;
        let mut acc = 0.0_f64;
        let durs: Vec<f32> = raw
            .iter()
            .map(|d| {
                let a = (acc * fps).round();
                acc += *d as f64;
                (((acc * fps).round() - a) / fps) as f32
            })
            .collect();
        let total: f32 = durs.iter().sum();
        let mut start = 0.0;
        let mut last_pop = -1e9_f32;
        let mut shots: Vec<Shot> = Vec::new();
        for (idx, def) in defs.into_iter().enumerate() {
            let dur = durs[idx];
            let line = vo.iter().find(|v| v.i == idx);
            let scaps = caps.get(idx).cloned().flatten().unwrap_or_default();
            let captions = (!scaps.is_empty()).then(|| caption_track(&scaps, dur as f64)).flatten().map(|t| captions(t, def.crit));
            let wav = line.map(|v| std::path::Path::new(&v.wav).file_name().unwrap().to_string_lossy().into_owned());
            let mut fx: Vec<Sfx> = Vec::new();
            if sfx {
                // whoosh 0.42 s before the NEXT scene when the chapter changes (played from this scene)
                if let Some(next) = (idx + 1 < scenes::COUNT).then(|| scenes::def(idx + 1)) {
                    if next.chap_key() != def.chap_key() {
                        fx.push(Sfx { file: "whoosh_s.wav", at: dur - 0.42, db: WHOOSH_DB });
                    }
                }
                for (at, name, vol) in &def.fx {
                    let accent = *name == "pop" || *name == "click";
                    let g = start + at;
                    if accent {
                        if g - last_pop < POP_GAP {
                            continue;
                        }
                        last_pop = g;
                    }
                    let file: &'static str = match *name {
                        "pop" => "pop_s.wav",
                        "click" => "click_s.wav",
                        "typing" => "typing_s.wav",
                        _ => "whoosh_s.wav",
                    };
                    let db = 20.0 * vol.max(1e-4).log10() + if accent { POP_GAIN_DB } else { 0.0 };
                    fx.push(Sfx { file, at: *at, db });
                }
            }
            shots.push(Shot {
                idx,
                dur,
                start,
                def,
                wav,
                captions,
                caps: scaps,
                sfx: fx,
                total,
                name: Box::leak(format!("S{idx:02}").into_boxed_str()),
            });
            start += dur;
        }
        Show { shots, music, music_db, total }
    }
    pub fn total(&self) -> f32 {
        self.total
    }
}

impl Video for Show {
    const FPS: usize = FPS;
    const WIDTH: usize = WIDTH;
    const HEIGHT: usize = HEIGHT;

    fn duration(&self) -> Duration<'_> {
        Duration::Seconds(self.total)
    }

    fn audio(&self) -> AudioMap<'_> {
        match &self.music {
            Some(m) => AudioMap::from([AudioTrack::new(m, Second(0.)..Second(self.total))
                .gain_db(self.music_db)
                .fade_in(1.5)
                .fade_out(3.5)
                .duck_under_voice()]),
            None => AudioMap::none(),
        }
    }

    fn define_scenes(&self) -> Scenes<'_> {
        Scenes::from(self.shots.iter().map(|s| s as &dyn Scene).collect::<Vec<_>>())
    }

    fn render_frame<'a>(&'a self, frame: Frame, ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
        let t = frame.seconds();
        // wipe ±0.3 s around every cut
        let wipe = self.shots.iter().skip(1).find(|s| (t - s.start).abs() < 0.3).map(|s| chrome::wipe((t - s.start + 0.3) / 0.6));
        fframes::svgr!(
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 1600" width={ctx.current_video_size.width} height={ctx.current_video_size.height}>
                {chrome::defs()}
                {chrome::background(t)}
                {ctx.render_scenes(&frame)}
                {wipe}
            </svg>
        )
    }
}
