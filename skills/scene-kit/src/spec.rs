//! `scenes.json`: which template draws each scene and with what text.
use crate::templates::{
    big_number::BigNumber, compare_2::Compare2, drawing::Drawing, end_card::EndCard, fact_card::FactCard, hook_title::HookTitle, image_caption::ImageCaption,
    list_3::List3, myth_fact::MythFact, quote::Quote, timeline::Timeline,
};
use serde::Deserialize;
use serde::de::DeserializeOwned;
use serde_json::Value;

#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Fx {
    Pop,
    Click,
    Typing,
    Whoosh,
}

#[derive(Debug)]
pub enum Data {
    HookTitle(HookTitle),
    BigNumber(BigNumber),
    FactCard(FactCard),
    Compare2(Compare2),
    List3(List3),
    ImageCaption(ImageCaption),
    Timeline(Timeline),
    Quote(Quote),
    MythFact(MythFact),
    EndCard(EndCard),
    Drawing(Drawing),
    /// Drawn by `templates/custom.rs`, which a bespoke run rewrites.
    Custom(HookTitle),
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Raw {
    template: String,
    #[serde(default)]
    chap: Option<(String, String)>,
    #[serde(default)]
    crit: bool,
    #[serde(default = "push")]
    push: f32,
    #[serde(default = "focus")]
    focus: (f32, f32),
    #[serde(default)]
    fx: Vec<(f32, Fx, f32)>,
    #[serde(default = "min")]
    min: f32,
    #[serde(default)]
    cues: Vec<usize>,
    #[serde(default)]
    bg: Option<String>,
    #[serde(default)]
    mascot: Option<crate::mascot::Mood>,
    data: Value,
}
fn push() -> f32 {
    0.045
}
fn focus() -> (f32, f32) {
    (800.0, 760.0)
}
fn min() -> f32 {
    4.0
}

/// One scene, checked and ready to draw.
#[derive(Debug)]
pub struct Def {
    /// Length in seconds when the scene has no voice.
    pub min: f32,
    /// Chapter chip: (badge, label), e.g. ("03", "The cause"); None hides it.
    pub chap: Option<(&'static str, &'static str)>,
    /// Chip and active karaoke word in the highlight colour.
    pub crit: bool,
    /// Sound cues: (scene second, sound, volume 0..1). Pops closer than 20 s to the previous one are dropped.
    pub fx: Vec<(f32, Fx, f32)>,
    /// Camera push over the scene and its focus y (start, end).
    pub push: f32,
    pub focus: (f32, f32),
    /// Caption chunk on which each element of the template appears; empty = spread evenly.
    pub cues: Vec<usize>,
    /// Full-screen picture behind the scene, and whether the picture itself is the point (then it is barely dimmed).
    pub image: Option<&'static str>,
    pub image_leads: bool,
    /// The channel's character beside the captions, in this mood; drawn only when the brand has `mascot`.
    pub mascot: Option<crate::mascot::Mood>,
    pub data: Data,
}

impl Def {
    pub fn chap_key(&self) -> String {
        format!("{}{}", self.chap.map_or("", |c| c.0), if self.crit { "!" } else { "" })
    }
}

fn leak(s: String) -> &'static str {
    Box::leak(s.into_boxed_str())
}

fn data(template: &str, v: Value) -> Result<Data, String> {
    fn get<T: DeserializeOwned>(v: Value) -> Result<T, String> {
        serde_json::from_value(v).map_err(|e| e.to_string())
    }
    Ok(match template {
        "hook_title" => Data::HookTitle(get(v)?),
        "big_number" => Data::BigNumber(get(v)?),
        "fact_card" => Data::FactCard(get(v)?),
        "compare_2" => Data::Compare2(get(v)?),
        "list_3" => Data::List3(get(v)?),
        "image_caption" => Data::ImageCaption(get(v)?),
        "timeline" => Data::Timeline(get(v)?),
        "quote" => Data::Quote(get(v)?),
        "myth_fact" => Data::MythFact(get(v)?),
        "end_card" => Data::EndCard(get(v)?),
        "drawing" => Data::Drawing(get(v)?),
        "custom" => Data::Custom(get(v)?),
        _ => return Err("unknown template".into()),
    })
}

pub fn parse(json: &str) -> Result<Vec<Def>, String> {
    let raw: Vec<Value> = serde_json::from_str(json).map_err(|e| format!("scenes: {e}"))?;
    if raw.is_empty() {
        return Err("scenes: the list is empty".into());
    }
    raw.into_iter()
        .enumerate()
        .map(|(i, v)| {
            let r: Raw = serde_json::from_value(v).map_err(|e| format!("scene {i}: {e}"))?;
            let d = data(&r.template, r.data).map_err(|e| format!("scene {i} ({}): {e}", r.template))?;
            let image = match &d {
                Data::ImageCaption(c) => Some(leak(c.image.clone())),
                _ => r.bg.filter(|b| !b.is_empty()).map(leak),
            };
            Ok(Def {
                min: r.min.max(0.5),
                chap: r.chap.map(|(a, b)| (leak(a), leak(b))),
                crit: r.crit,
                fx: r.fx,
                push: r.push,
                focus: r.focus,
                cues: r.cues,
                image,
                image_leads: matches!(d, Data::ImageCaption(_)),
                mascot: r.mascot,
                data: d,
            })
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_fixture_scenes() {
        for lang in ["en", "vi"] {
            let p = format!("{}/fixtures/{lang}/scenes.json", env!("CARGO_MANIFEST_DIR"));
            let defs = parse(&std::fs::read_to_string(p).unwrap()).unwrap();
            assert_eq!(defs.len(), 11);
            assert!(matches!(defs[0].data, Data::HookTitle(_)));
            assert!(defs.iter().any(|d| d.image.is_some()));
        }
    }

    #[test]
    fn scene_mascot_parses_and_defaults_to_none() {
        let d = parse(r#"[{"template": "quote", "data": {"text": "a", "author": "b"}}, {"template": "quote", "mascot": "wow", "data": {"text": "a", "author": "b"}}]"#).unwrap();
        assert_eq!(d[0].mascot, None);
        assert_eq!(d[1].mascot, Some(crate::mascot::Mood::Wow));
        assert!(parse(r#"[{"template": "quote", "mascot": "angry", "data": {"text": "a", "author": "b"}}]"#).is_err());
    }

    #[test]
    fn rejects_unknown_template() {
        let e = parse(r#"[{"template": "pie_chart", "data": {}}]"#).unwrap_err();
        assert!(e.contains("pie_chart") && e.contains("scene 0"), "{e}");
    }

    #[test]
    fn rejects_unknown_and_missing_fields() {
        let e = parse(r#"[{"template": "quote", "data": {"text": "a", "author": "b", "year": "c"}}]"#).unwrap_err();
        assert!(e.contains("year"), "{e}");
        let e = parse(r#"[{"template": "quote", "data": {"text": "a"}}]"#).unwrap_err();
        assert!(e.contains("author"), "{e}");
    }
}
