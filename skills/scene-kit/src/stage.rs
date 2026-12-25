//! The frame shapes. One scene list renders in all of them: 9:16, 4:5 and 1:1 share the tall layouts (scaled to fit),
//! 16:9 has its own.
use std::sync::OnceLock;

#[derive(Clone, Copy, Debug, PartialEq, clap::ValueEnum)]
pub enum Format {
    /// 1080 x 1920: TikTok, Reels, Shorts
    #[value(name = "9x16")]
    Tall,
    /// 1920 x 1080: YouTube
    #[value(name = "16x9")]
    Wide,
    /// 1080 x 1080: feeds
    #[value(name = "1x1")]
    Square,
    /// 1080 x 1350: Instagram and Facebook feeds
    #[value(name = "4x5")]
    Portrait,
}

#[derive(Debug, Clone, Copy)]
pub struct Stage {
    pub wide: bool,
    /// Stage size in units.
    pub w: f32,
    pub h: f32,
    /// Templates draw in their own coordinates; `scale` and `dx`, `dy` put them on the stage. (cx, cy) is their middle.
    pub scale: f32,
    pub dx: f32,
    pub dy: f32,
    pub cx: f32,
    pub cy: f32,
    /// Header: left edge, width, vertical shift.
    pub head_x: f32,
    pub head_w: f32,
    pub head_dy: f32,
    /// Karaoke: top, height, width, text size.
    pub kara_y: f32,
    pub kara_h: f32,
    pub kara_w: f32,
    pub kara_size: f32,
}

pub const fn stage_of(f: Format) -> Stage {
    // Tall: TikTok, Reels and Shorts cover the top ~110 units, the bottom ~300 and the right ~100, and wide phones
    // crop the sides; the scene is drawn at .84 and the karaoke sits above the bottom bar.
    let tall = Stage {
        wide: false, w: 900.0, h: 1600.0, scale: 0.84, dx: 72.0, dy: 112.0, cx: 450.0, cy: 700.0, head_x: 96.0, head_w: 708.0,
        head_dy: 50.0, kara_y: 1126.0, kara_h: 160.0, kara_w: 700.0, kara_size: 56.0,
    };
    match f {
        Format::Tall => tall,
        Format::Portrait => Stage {
            h: 1125.0, scale: 0.77, dx: 103.5, dy: -8.0, cy: 655.0, head_x: 56.0, head_w: 788.0, head_dy: -20.0, kara_y: 890.0,
            kara_h: 160.0, kara_w: 760.0, kara_size: 54.0, ..tall
        },
        Format::Square => Stage {
            h: 900.0, scale: 0.61, dx: 175.5, dy: -4.0, cy: 655.0, head_x: 56.0, head_w: 788.0, head_dy: -34.0, kara_y: 716.0,
            kara_h: 140.0, kara_w: 780.0, kara_size: 48.0, ..tall
        },
        Format::Wide => Stage {
            wide: true, w: 1600.0, h: 900.0, scale: 1.0, dx: 0.0, dy: 0.0, cx: 800.0, cy: 410.0, head_x: 80.0, head_w: 1440.0,
            head_dy: -32.0, kara_y: 716.0, kara_h: 130.0, kara_w: 1180.0, kara_size: 52.0,
        },
    }
}

static STAGE: OnceLock<Stage> = OnceLock::new();

/// Sets the frame shape; call once, before anything is drawn.
pub fn set(f: Format) {
    let _ = STAGE.set(stage_of(f));
}
pub fn stage() -> &'static Stage {
    STAGE.get_or_init(|| stage_of(Format::Tall))
}
