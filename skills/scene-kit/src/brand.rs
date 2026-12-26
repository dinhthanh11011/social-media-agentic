//! Channel identity, read from `brand.json` at startup. Only `name`, `acc` and `acc2` matter to most channels: every
//! colour that is left out is derived from them.
use serde::Deserialize;
use std::ops::Deref;
use std::sync::OnceLock;

#[derive(Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Logo {
    /// One to three characters drawn in the brand square.
    pub text: String,
}

#[derive(Deserialize, Clone, Copy, Debug, PartialEq, Default)]
#[serde(rename_all = "lowercase")]
pub enum Lang {
    #[default]
    En,
    Vi,
}

#[derive(Deserialize, Default)]
#[serde(deny_unknown_fields, default)]
struct Raw {
    name: Option<String>,
    lang: Lang,
    logo: Option<Logo>,
    watermark: bool,
    mascot: bool,
    acc: Option<String>,
    acc_l: Option<String>,
    acc2: Option<String>,
    crit: Option<String>,
    crit_l: Option<String>,
    crit_d: Option<String>,
    warn: Option<String>,
    bg: Option<String>,
    blobs: Option<[String; 3]>,
    particle: Option<String>,
}

#[derive(Debug, PartialEq)]
pub struct Brand {
    /// Header text next to the logo.
    pub name: &'static str,
    /// Number format and the few fixed words the templates draw themselves.
    pub lang: Lang,
    pub logo: &'static str,
    /// Logo + name, half transparent, under the karaoke.
    pub watermark: bool,
    /// The channel has a recurring character (`mascot.rs`): scenes that name a mood show it.
    pub mascot: bool,
    /// Main accent, its light tint, the second accent.
    pub acc: &'static str,
    pub acc_l: &'static str,
    pub acc2: &'static str,
    /// Highlight / warning colour, its light tint, a darker shade for bar gradients.
    pub crit: &'static str,
    pub crit_l: &'static str,
    pub crit_d: &'static str,
    pub warn: &'static str,
    /// Page background and the three aurora blobs (top-right, bottom-left, middle).
    pub bg: &'static str,
    pub blobs: [&'static str; 3],
    /// Colour of two thirds of the particles (the others are a cool grey).
    pub particle: &'static str,
}

fn leak(s: String) -> &'static str {
    Box::leak(s.into_boxed_str())
}

fn channels(hex: &str) -> Option<[u8; 3]> {
    let h = hex.strip_prefix('#')?;
    if h.len() != 6 || !h.is_ascii() {
        return None;
    }
    let p = |i: usize| u8::from_str_radix(&h[i..i + 2], 16).ok();
    Some([p(0)?, p(2)?, p(4)?])
}

/// `a` moved by `k` (0..1) towards `b`.
fn mix(a: &str, b: &str, k: f32) -> String {
    let (a, b) = (channels(a).unwrap_or([255; 3]), channels(b).unwrap_or([255; 3]));
    let m = |i: usize| (a[i] as f32 + (b[i] as f32 - a[i] as f32) * k).round() as u8;
    format!("#{:02x}{:02x}{:02x}", m(0), m(1), m(2))
}

impl Brand {
    pub fn from_json(s: &str) -> Result<Brand, String> {
        let r: Raw = serde_json::from_str(s).map_err(|e| format!("brand: {e}"))?;
        let color = |name: &str, v: Option<String>, default: String| -> Result<&'static str, String> {
            let v = v.unwrap_or(default);
            channels(&v).map(|_| ()).ok_or_else(|| format!("brand: {name} must look like #1a2b3c, got {v}"))?;
            Ok(leak(v))
        };
        let acc = color("acc", r.acc, "#3ec5ff".into())?;
        let acc2 = color("acc2", r.acc2, "#4f7cff".into())?;
        let crit = color("crit", r.crit, "#ffbf47".into())?;
        let acc_l = color("acc_l", r.acc_l, mix(acc, "#ffffff", 0.7))?;
        let blobs = match r.blobs {
            Some([a, b, c]) => [color("blobs", Some(a), String::new())?, color("blobs", Some(b), String::new())?, color("blobs", Some(c), String::new())?],
            None => [acc, acc2, crit],
        };
        let name = r.name.unwrap_or_else(|| "Why?".into());
        let logo = r.logo.map(|l| l.text).filter(|t| !t.is_empty()).unwrap_or_else(|| name.chars().take(1).collect());
        Ok(Brand {
            name: leak(name),
            lang: r.lang,
            logo: leak(logo.chars().take(3).collect()),
            watermark: r.watermark,
            mascot: r.mascot,
            acc,
            acc_l,
            acc2,
            crit,
            crit_l: color("crit_l", r.crit_l, mix(crit, "#ffffff", 0.6))?,
            crit_d: color("crit_d", r.crit_d, mix(crit, "#000000", 0.25))?,
            warn: color("warn", r.warn, mix(crit, "#ffffff", 0.3))?,
            bg: color("bg", r.bg, "#030a14".into())?,
            blobs,
            particle: color("particle", r.particle, acc_l.into())?,
        })
    }
}

static BRAND: OnceLock<Brand> = OnceLock::new();

/// Sets the brand; call once, before anything is drawn.
pub fn set(b: Brand) {
    let _ = BRAND.set(b);
}

/// The brand of this video: `B.acc`, `B.name`, …
pub struct Current;
pub static B: Current = Current;

impl Deref for Current {
    type Target = Brand;
    fn deref(&self) -> &Brand {
        BRAND.get_or_init(|| Brand::from_json("{}").expect("default brand"))
    }
}

/// `rgba(r,g,b,a)` of a `#rrggbb` colour.
pub fn rgba(hex: &str, a: f32) -> String {
    let [r, g, b] = channels(hex).unwrap_or([255; 3]);
    format!("rgba({r},{g},{b},{a:.3})")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn brand_mascot_defaults_off() {
        assert!(!Brand::from_json("{}").unwrap().mascot);
        assert!(Brand::from_json(r#"{"mascot": true}"#).unwrap().mascot);
    }

    #[test]
    fn brand_from_json_roundtrip() {
        let b = Brand::from_json(r##"{"name": "Why?", "lang": "vi", "logo": {"text": "?"}, "acc": "#102030", "acc2": "#ffffff",
            "watermark": true, "blobs": ["#000001", "#000002", "#000003"]}"##).unwrap();
        assert_eq!((b.name, b.logo, b.acc, b.lang, b.watermark), ("Why?", "?", "#102030", Lang::Vi, true));
        assert_eq!(b.blobs, ["#000001", "#000002", "#000003"]);
        assert_eq!(b.acc_l, "#b7bcc1");
    }

    #[test]
    fn bad_colour_is_named() {
        assert!(Brand::from_json(r##"{"acc": "red"}"##).unwrap_err().contains("acc must look like"));
        assert!(Brand::from_json(r##"{"accent": "#ffffff"}"##).unwrap_err().contains("accent"));
    }
}
