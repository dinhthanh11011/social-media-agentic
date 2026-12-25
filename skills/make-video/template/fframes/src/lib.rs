//! make-video, fframes engine. You edit `scenes.rs` (one function per scene) and maybe the frame
//! (`Show::render_frame`); the rest wires the shared make-video pipeline in:
//!   out/vo/vo.json  (split_contig.py)  -> scene lengths + one voice track per scene
//!   out/caps.json   (align_caps.py ... out/caps.json) -> karaoke captions per scene
//!   out/music/*.mp3 (music.py / Mixkit) -> music bed, ducked under the voice
//! Scene time is local: inside a scene `frame.seconds()` starts at 0, so `timeline!` and captions use it directly.
pub mod scenes;

use fframes::captions::{CaptionMode, CaptionRect, Captions};
use fframes::media::{CaptionCue, CaptionTrack, CaptionWord};
use fframes::{
    AudioMap, AudioTimestamp::*, AudioTrack, Duration, FFramesContext, Frame, Scene, Scenes, Svgr, Video,
    include_media_dir,
};
use serde::Deserialize;
use std::fmt;

include_media_dir!(pub struct StaticMedia, "media");

// 9:16 short. For 16:9 use 1920 x 1080 and move CAPTION_RECT.
pub const WIDTH: usize = 1080;
pub const HEIGHT: usize = 1920;
pub const FPS: usize = 30;
/// Where karaoke captions sit (x, y, width, height); lines are anchored to the bottom edge.
const CAPTION_RECT: (f64, f64, f64, f64) = (70.0, 1290.0, 940.0, 330.0);

/// One line of `vo.json` (split_contig.py / narrate.py).
#[derive(Deserialize, Clone)]
pub struct VoLine {
    pub i: usize,
    pub dur: f32,
    pub wav: String,
}

/// One caption chunk of `caps.json` (align_caps.py): times in seconds from the start of the scene's voice.
#[derive(Deserialize, Clone)]
pub struct Cap {
    pub sub: String,
    pub a: f64,
    pub b: f64,
    pub w: Vec<f64>,
}

pub struct Shot {
    pub idx: usize,
    pub dur: f32,
    wav: Option<String>,
    captions: Option<Captions>,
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
        match &self.wav {
            Some(wav) => AudioMap::from([AudioTrack::new(wav, Second(0.)..Eof).voice()]),
            None => AudioMap::none(),
        }
    }
    fn render_frame<'a>(&'a self, mut frame: Frame, ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
        let body = scenes::draw(self.idx, &frame, ctx, self.dur);
        let caps = self.captions.as_ref().map(|c| c.render(&mut frame, ctx));
        fframes::svgr!(<g>{body}{caps}</g>)
    }
}

/// Karaoke track of one scene. A phrase stays up until the next one starts (no blank gaps between chunks).
fn caption_track(caps: &[Cap], scene_dur: f64) -> Option<CaptionTrack> {
    let cues = caps.iter().enumerate().map(|(k, c)| {
        let end = caps.get(k + 1).map_or(scene_dur, |n| n.a).max(c.b.min(scene_dur)).max(c.a + 0.05);
        let words: Vec<&str> = c.sub.split_whitespace().collect();
        let mut t: Vec<f64> = c.w.iter().map(|x| x.max(c.a)).collect();
        for j in 1..t.len() {
            t[j] = t[j].max(t[j - 1] + 0.01); // strictly increasing, the track validator rejects ties
        }
        let words = words.iter().enumerate().map(|(j, w)| {
            let s = t.get(j).copied().unwrap_or(c.a);
            let e = t.get(j + 1).copied().unwrap_or(c.b.max(s + 0.05)).min(end);
            CaptionWord::new(*w, s, e.max(s + 0.01))
        });
        CaptionCue::words(c.a, end, words.collect::<Vec<_>>())
    });
    match CaptionTrack::new(cues.collect::<Vec<_>>()) {
        Ok(t) => Some(t),
        Err(e) => {
            eprintln!("captions skipped: {e}");
            None
        }
    }
}

fn captions(track: CaptionTrack) -> Captions {
    let (x, y, w, h) = CAPTION_RECT;
    Captions::new(track, CaptionRect::new(x, y, w, h))
        .font("Inter", 66)
        .font_weight(800)
        .line_height(1.22)
        .mode(CaptionMode::Karaoke)
        .active_fill("#ffd166")
        .upcoming_fill("#ffffff")
        .spoken_fill("#ffffff")
        .outline("#05070b", 7.0)
}

pub struct Show {
    pub shots: Vec<Shot>,
    pub music: Option<String>,
    pub music_db: f32,
    total: f32,
}

impl Show {
    /// `vo` and `caps` may be empty (no voice yet): scenes then use `scenes::MIN_LEN`.
    pub fn new(vo: &[VoLine], caps: &[Option<Vec<Cap>>], music: Option<String>, music_db: f32) -> Self {
        let shots: Vec<Shot> = (0..scenes::COUNT)
            .map(|idx| {
                let line = vo.iter().find(|v| v.i == idx);
                let dur = line.map_or(scenes::MIN_LEN[idx], |v| v.dur.max(0.2));
                let captions = caps
                    .get(idx)
                    .and_then(|c| c.as_deref())
                    .and_then(|c| caption_track(c, dur as f64))
                    .map(captions);
                let wav = line.map(|v| std::path::Path::new(&v.wav).file_name().unwrap().to_string_lossy().into_owned());
                Shot { idx, dur, wav, captions, name: Box::leak(format!("S{idx}").into_boxed_str()) }
            })
            .collect();
        let total = shots.iter().map(|s| s.dur).sum();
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
        let progress = WIDTH as f32 * (frame.seconds() / self.total).min(1.0);
        fframes::svgr!(
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920" width={ctx.current_video_size.width} height={ctx.current_video_size.height}>
                {scenes::background(&frame)}
                {ctx.render_scenes(&frame)}
                <rect x="0" y="1908" width={progress} height="12" fill="#2fe0c4" />
            </svg>
        )
    }
}
