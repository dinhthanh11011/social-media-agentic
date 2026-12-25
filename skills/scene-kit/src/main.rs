#[cfg(all(
    not(test),
    feature = "dynamic-linking",
    any(target_os = "macos", target_os = "linux"),
    not(target_feature = "crt-static"),
))]
use fframes_dylib as _;
use fframes::cli::clap;
use fframes::{AudioMixOptions, CombinedMediaProvider, DynamicMediaProvider, EncoderOptions, MediaDirectory, MediaProvider, RenderOptions, StaticMediaProvider, cli};
use fframes_skia_renderer::{SkiaFFramesRenderer, SkiaPipelineConcurrencyPolicy, SkiaPipelineConfig, metal::SkiaMetalCtx};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use scene_kit::kit::Cap;
use scene_kit::stage::{self, Format};
use scene_kit::{Framed, Show, StaticMedia, VoLine, brand, spec};

/// make-video inputs, next to the standard fframes commands (render, frame, strip, inspect, timeline, audio, preview).
#[derive(Debug, clap::Args)]
struct VideoArgs {
    /// Scene list: template + data per scene (TEMPLATES.md).
    #[arg(long, default_value = "scenes.json", global = true)]
    scenes: PathBuf,
    /// Shape of the frame.
    #[arg(long, value_enum, default_value = "9x16", global = true)]
    format: Format,
    /// Channel name, logo and colours. Missing = default brand.
    #[arg(long, default_value = "brand.json", global = true)]
    brand: PathBuf,
    /// Folder with the pictures of `image_caption` scenes. Missing = no pictures.
    #[arg(long, default_value = "images", global = true)]
    images: PathBuf,
    /// vo.json: [{i, dur, text, wav}]; its folder holds the wav files. Missing = silent draft.
    #[arg(long, default_value = "vo/vo.json", global = true)]
    vo: PathBuf,
    /// caps.json: per scene, [{sub, a, b, w}] with word times in seconds. Missing = no captions.
    #[arg(long, default_value = "caps.json", global = true)]
    caps: PathBuf,
    /// Music bed; keep it in its own folder (the whole folder is decoded), e.g. music/bed.mp3.
    #[arg(long, global = true)]
    music: Option<PathBuf>,
    /// Music gain under the voice (dB); ducking adds -12 dB while the voice speaks.
    #[arg(long, default_value_t = -20.0, global = true, allow_hyphen_values = true)]
    music_db: f32,
    /// Master gain (dB). fframes does not normalise loudness: run `audio analyze`, then set this to
    /// (-16 - measured integrated LUFS) and render again. The limiter keeps peaks under -1 dBFS.
    #[arg(long, default_value_t = 0.0, global = true, allow_hyphen_values = true)]
    master_db: f32,
    /// Folder with whoosh_s.wav, pop_s.wav, click_s.wav, typing_s.wav. Missing = no SFX.
    #[arg(long, default_value = "sfx", global = true)]
    sfx: PathBuf,
}

fn read_json<T: serde::de::DeserializeOwned + Default>(p: &Path) -> T {
    match std::fs::read_to_string(p) {
        Ok(s) => serde_json::from_str(&s).unwrap_or_else(|e| panic!("{}: {e}", p.display())),
        Err(_) => {
            eprintln!("({} not found: skipped)", p.display());
            T::default()
        }
    }
}

fn dir_media(dir: Option<&Path>) -> Option<MediaDirectory> {
    dir.map(|d| MediaDirectory::read_folder(d).unwrap_or_else(|e| panic!("{}: {e:?}", d.display())))
}

fn load(a: &VideoArgs) -> Result<Vec<spec::Def>, String> {
    if let Ok(s) = std::fs::read_to_string(&a.brand) {
        brand::set(brand::Brand::from_json(&s)?);
    }
    let s = std::fs::read_to_string(&a.scenes).map_err(|e| format!("{}: {e}", a.scenes.display()))?;
    spec::parse(&s)
}

fn main() -> ExitCode {
    let args = cli::parse::<VideoArgs>();
    stage::set(args.app.format);
    match args.app.format {
        Format::Tall => run::<1080, 1920>(args),
        Format::Wide => run::<1920, 1080>(args),
        Format::Square => run::<1080, 1080>(args),
        Format::Portrait => run::<1080, 1350>(args),
    }
}

fn run<const W: usize, const H: usize>(args: cli::Cli<VideoArgs>) -> ExitCode {
    let a = &args.app;
    let defs = match load(a) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("error: {e}");
            return ExitCode::from(2);
        }
    };
    let vo: Vec<VoLine> = read_json(&a.vo);
    let caps: Vec<Option<Vec<Cap>>> = read_json(&a.caps);
    let music_name = a.music.as_ref().map(|m| m.file_name().unwrap().to_string_lossy().into_owned());
    let vo_dir = (!vo.is_empty()).then(|| a.vo.parent().unwrap_or(Path::new(".")).to_path_buf());
    let music_dir = a.music.as_ref().map(|m| m.parent().unwrap_or(Path::new(".")).to_path_buf());

    let stat = StaticMedia::prepare().expect("media");
    let img_dir = a.images.is_dir().then(|| a.images.clone());
    let sfx_dir = a.sfx.is_dir().then(|| a.sfx.clone());
    let (vo_md, music_md, sfx_md) = (dir_media(vo_dir.as_deref()), dir_media(music_dir.as_deref()), dir_media(sfx_dir.as_deref()));
    let img_md = dir_media(img_dir.as_deref());
    let empty = || DynamicMediaProvider::default();
    let vo_media = vo_md.as_ref().map_or_else(|| Ok(empty()), |d| d.process_media_source()).expect("voice files");
    let music_media = music_md.as_ref().map_or_else(|| Ok(empty()), |d| d.process_media_source()).expect("music file");
    let sfx_media = sfx_md.as_ref().map_or_else(|| Ok(empty()), |d| d.process_media_source()).expect("sfx files");
    let img_media = img_md.as_ref().map_or_else(|| Ok(empty()), |d| d.process_media_source()).expect("images");
    let media = CombinedMediaProvider::from([&stat as &dyn MediaProvider, &vo_media, &music_media, &sfx_media, &img_media]);

    let master_db = a.master_db;
    let video = Show::new(defs, &vo, caps, music_name, a.music_db, sfx_dir.is_some());
    eprintln!("{} scenes, {:.1} s", video.shots.len(), video.total());
    let video = Framed::<W, H>(video);
    let gpu = SkiaMetalCtx::new(W, H).expect("GPU context");

    cli::new(
        &video,
        RenderOptions {
            media: Some(&media),
            video_encoder_options: EncoderOptions {
                preferred_encoder: Some("libx264"),
                codec_params: Some(&[("crf", "20"), ("preset", "medium"), ("tune", "animation")]),
                ..Default::default()
            },
            audio_mix: AudioMixOptions { master_gain_db: master_db, ..Default::default() },
            ..Default::default()
        },
    )
    .args(args)
    .backend(
        SkiaFFramesRenderer::new_metal(
            &gpu,
            SkiaPipelineConfig { concurrency_policy: SkiaPipelineConcurrencyPolicy::MaxPerformance, ..Default::default() },
        )
        .expect("skia renderer"),
    )
    .preview(fframes_native_player::cli_preview)
    .run()
}
