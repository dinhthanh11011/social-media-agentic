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
use short::kit::Cap;
use short::{HEIGHT, Show, StaticMedia, VoLine, WIDTH};

/// make-video inputs, next to the standard fframes commands (render, frame, strip, inspect, timeline, audio, preview).
#[derive(Debug, clap::Args)]
struct VideoArgs {
    /// vo.json from split_contig.py; its folder holds the vo-<i>.wav files. Missing = silent draft.
    #[arg(long, default_value = "out/vo/vo.json", global = true)]
    vo: PathBuf,
    /// caps.json from `align_caps.py chunks.json out/vo/vo.json out/caps.json`.
    #[arg(long, default_value = "out/caps.json", global = true)]
    caps: PathBuf,
    /// Music bed; keep it in its own folder (the whole folder is decoded), e.g. out/music/bed.mp3.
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

fn main() -> ExitCode {
    let args = cli::parse::<VideoArgs>();
    let a = &args.app;
    let vo: Vec<VoLine> = read_json(&a.vo);
    let caps: Vec<Option<Vec<Cap>>> = read_json(&a.caps);
    let music_name = a.music.as_ref().map(|m| m.file_name().unwrap().to_string_lossy().into_owned());
    let vo_dir = (!vo.is_empty()).then(|| a.vo.parent().unwrap_or(Path::new(".")).to_path_buf());
    let music_dir = a.music.as_ref().map(|m| m.parent().unwrap_or(Path::new(".")).to_path_buf());

    let stat = StaticMedia::prepare().expect("media");
    let sfx_dir = a.sfx.is_dir().then(|| a.sfx.clone());
    let (vo_md, music_md, sfx_md) = (dir_media(vo_dir.as_deref()), dir_media(music_dir.as_deref()), dir_media(sfx_dir.as_deref()));
    let empty = || DynamicMediaProvider::default();
    let vo_media = vo_md.as_ref().map_or_else(|| Ok(empty()), |d| d.process_media_source()).expect("voice files");
    let music_media = music_md.as_ref().map_or_else(|| Ok(empty()), |d| d.process_media_source()).expect("music file");
    let sfx_media = sfx_md.as_ref().map_or_else(|| Ok(empty()), |d| d.process_media_source()).expect("sfx files");
    let media = CombinedMediaProvider::from([&stat as &dyn MediaProvider, &vo_media, &music_media, &sfx_media]);

    let master_db = a.master_db;
    let video = Show::new(&vo, caps, music_name, a.music_db, sfx_dir.is_some());
    eprintln!("{} scenes, {:.1} s", video.shots.len(), video.total());
    let gpu = SkiaMetalCtx::new(WIDTH, HEIGHT).expect("GPU context");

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
