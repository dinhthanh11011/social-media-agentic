//! The channel's recurring character: the logo square with a face. Drawn here, so it is the same in every video.
use fframes::Svgr;
use serde::Deserialize;

#[derive(Deserialize, Clone, Copy, Debug, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Mood {
    Curious,
    Surprised,
    Thinking,
    Happy,
    Wow,
    Skeptical,
    Wave,
}

pub const ALL: [Mood; 7] = [Mood::Curious, Mood::Surprised, Mood::Thinking, Mood::Happy, Mood::Wow, Mood::Skeptical, Mood::Wave];

const INK: &str = "#05070b";

/// Where the character stands: left of the captions (on tall frames the captions move over for it; TikTok's buttons
/// cover the right edge and the bottom), or left of the wide caption band. (x, y, size) in stage units.
pub fn spot() -> (f32, f32, f32) {
    let s = crate::stage::stage();
    let size = s.kara_h * 0.8;
    let left = (s.w - s.kara_w) / 2.0;
    let y = s.kara_y + (s.kara_h - size) / 2.0;
    if s.wide { (left - size - 24.0, y, size) } else { (left, y, size) }
}

/// Width the captions leave free for the character on this frame shape.
pub fn caption_room() -> f32 {
    if crate::stage::stage().wide { 0.0 } else { spot().2 + 18.0 }
}

fn eye<'a>(id: &str, cx: f32, cy: f32, rx: f32, ry: f32, look: (f32, f32), pupil: f32) -> Svgr<'a> {
    fframes::svgr!(
        <g id={id.to_string()}>
            <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="#ffffff" />
            <ellipse cx={cx + look.0} cy={cy + look.1 * (ry / 13.0)} rx={pupil} ry={pupil * (ry / 13.0).min(1.0)} fill={INK} />
        </g>
    )
}

fn arc_eye<'a>(id: &str, cx: f32, cy: f32) -> Svgr<'a> {
    let d = format!("M{} {} Q{cx} {} {} {}", cx - 9.0, cy + 3.0, cy - 9.0, cx + 9.0, cy + 3.0);
    fframes::svgr!(<g id={id.to_string()}><path d={d} fill="none" stroke={INK} stroke-width="5" stroke-linecap="round" /></g>)
}

fn line<'a>(d: &str) -> Svgr<'a> {
    fframes::svgr!(<path d={d.to_string()} fill="none" stroke={INK} stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round" />)
}

/// The character in a `size` square with its top-left corner at (x, y), `t` seconds into its scene:
/// it pops in, bobs gently and blinks every 3.5 s.
pub fn mascot<'a>(mood: Mood, t: f32, x: f32, y: f32, size: f32) -> Svgr<'a> {
    use Mood::*;
    let shut = t % 3.5 >= 3.3 && t % 3.5 < 3.42;
    let lid = if shut { 0.12 } else { 1.0 };
    let (rx, ry, pupil, look) = match mood {
        Surprised | Wow => (12.5, 15.0, 4.5, (0.0, 0.0)),
        Curious => (11.0, 13.0, 5.5, (3.0, -3.0)),
        Thinking => (11.0, 13.0, 5.5, (-4.0, -5.0)),
        Skeptical => (11.0, 8.0, 5.5, (2.0, 0.0)),
        Happy | Wave => (11.0, 13.0, 5.5, (0.0, 0.0)),
    };
    let eyes = if matches!(mood, Happy | Wave) {
        fframes::svgr!(<g>{arc_eye("eye-l", 34.0, 50.0)}{arc_eye("eye-r", 66.0, 50.0)}</g>)
    } else {
        fframes::svgr!(<g>{eye("eye-l", 34.0, 50.0, rx, ry * lid, look, pupil)}{eye("eye-r", 66.0, 50.0, rx, ry * lid, look, pupil)}</g>)
    };
    let brows = match mood {
        Skeptical => fframes::svgr!(<g>{line("M23 36 L44 40")}{line("M56 33 Q66 27 77 31")}</g>),
        Thinking => line("M56 32 Q66 26 77 30"),
        Surprised | Wow => fframes::svgr!(<g>{line("M24 30 Q34 25 44 29")}{line("M56 29 Q66 25 76 30")}</g>),
        _ => Svgr::empty(),
    };
    let mouth = match mood {
        Curious => fframes::svgr!(<g id="mouth">{line("M43 75 Q50 80 57 75")}</g>),
        Surprised => fframes::svgr!(<g id="mouth"><ellipse cx="50" cy="77" rx="6" ry="8" fill={INK} /></g>),
        Thinking => fframes::svgr!(<g id="mouth">{line("M42 77 L58 74")}</g>),
        Skeptical => fframes::svgr!(<g id="mouth">{line("M40 77 Q46 73 52 77 T64 75")}</g>),
        Happy | Wave => fframes::svgr!(<g id="mouth"><path d="M36 70 Q50 87 64 70 Z" fill={INK} stroke={INK} stroke-width="3" stroke-linejoin="round" /></g>),
        Wow => fframes::svgr!(<g id="mouth"><path d="M38 69 Q50 93 62 69 Z" fill={INK} stroke={INK} stroke-width="3" stroke-linejoin="round" /></g>),
    };
    let hand = if mood == Wave {
        let tf = format!("rotate({:.2} 96 72)", 22.0 * (t * 7.0).sin());
        let fill = crate::brand::B.acc_l.to_string();
        fframes::svgr!(
            <g id="hand" transform={tf}>
                <path d="M94 74 L111 56" fill="none" stroke={INK} stroke-width="5" stroke-linecap="round" />
                <circle cx="114" cy="52" r="9" fill={fill} stroke={INK} stroke-width="4" />
            </g>
        )
    } else {
        Svgr::empty()
    };
    let tilt = match mood { Curious => -6.0, Skeptical => 4.0, Thinking => -3.0, _ => 0.0 };
    let pop = crate::kit::clamp01(t / 0.3);
    let k = 0.6 + 0.4 * crate::kit::back(pop);
    let bob = 3.0 * (t * std::f32::consts::PI).sin();
    let tf = format!("translate({x:.2} {:.2}) scale({:.4}) translate({:.2} {:.2}) scale({k:.4}) rotate({tilt} 50 60)",
                     y + bob * size / 100.0, size / 100.0, 50.0 * (1.0 - k), 60.0 * (1.0 - k));
    let o = crate::kit::clamp01(t / 0.15);
    fframes::svgr!(
        <g transform={tf} opacity={o}>
            <ellipse cx="50" cy="104" rx="34" ry="5" fill="#000000" opacity="0.35" />
            {hand}
            <rect x="0" y="12" width="100" height="90" rx="27" fill="url(#g-logo)" />
            <path d="M41 16 C40 1 63 -2 63 9 C63 16 53 15 53 23" fill="none" stroke={INK} stroke-width="6" stroke-linecap="round" />
            {eyes}{brows}{mouth}
        </g>
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    /// fframes prints the node tree (`Attribute { name: id, value: … }`), not SVG text.
    fn svg(m: Mood, t: f32) -> String {
        mascot(m, t, 0.0, 0.0, 100.0).to_string()
    }

    #[test]
    fn mood_parses_lowercase() {
        assert_eq!(serde_json::from_str::<Mood>("\"skeptical\"").unwrap(), Mood::Skeptical);
        assert!(serde_json::from_str::<Mood>("\"Skeptical\"").is_err());
    }

    #[test]
    fn every_mood_has_two_eyes_and_a_mouth() {
        for m in ALL {
            let s = svg(m, 1.0);
            assert_eq!(s.matches("name: id, value: eye-").count(), 2, "{m:?}: {s}");
            assert_eq!(s.matches("name: id, value: mouth ").count(), 1, "{m:?}");
        }
    }

    #[test]
    fn only_wave_has_a_hand() {
        for m in ALL {
            assert_eq!(svg(m, 1.0).contains("name: id, value: hand "), m == Mood::Wave, "{m:?}");
        }
    }

    #[test]
    fn it_blinks() {
        assert_ne!(svg(Mood::Curious, 1.0), svg(Mood::Curious, 3.36));
    }
}
