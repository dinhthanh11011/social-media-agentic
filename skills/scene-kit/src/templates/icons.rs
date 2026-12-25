//! Line icons on a 100 x 100 grid, drawn as paths (no emoji, no image files).
use fframes::Svgr;
use serde::Deserialize;

#[derive(Deserialize, Clone, Copy, Debug, PartialEq, Default)]
#[serde(rename_all = "lowercase")]
pub enum Icon {
    #[default]
    None,
    Bolt,
    Atom,
    Leaf,
    Globe,
    Brain,
    Clock,
    Heart,
    Drop,
    Eye,
    Moon,
    Sun,
    Flame,
    Snow,
    Thermometer,
    Flask,
    House,
    Paw,
    Cup,
    Ear,
    Wave,
    Tree,
    Phone,
    Star,
}

/// `icon` centred on (cx, cy), `size` wide, in `color`.
pub fn icon<'a>(i: Icon, cx: f32, cy: f32, size: f32, color: &str) -> Svgr<'a> {
    let d = match i {
        Icon::None => return Svgr::empty(),
        Icon::Bolt => "M56 8 L22 56 H48 L42 92 L78 42 H52 Z",
        Icon::Atom => {
            "M50 44 A6 6 0 1 1 49.9 44 Z M50 32 C80 32 94 42 94 50 S80 68 50 68 S6 58 6 50 S20 32 50 32 Z \
             M65.6 41 C80.6 67 79 84 72 88 S49.4 85 34.4 59 S21 16 28 12 S50.6 15 65.6 41 Z \
             M34.4 41 C49.4 15 65 8 72 12 S80.6 33 65.6 59 S35 92 28 88 S19.4 67 34.4 41 Z"
        }
        Icon::Leaf => "M16 84 C20 40 44 14 88 12 C90 58 66 84 30 76 M16 88 C28 62 44 46 64 34",
        Icon::Globe => "M50 8 A42 42 0 1 1 49.9 8 Z M8 50 H92 M50 8 C74 30 74 70 50 92 C26 70 26 30 50 8 M16 28 C36 38 64 38 84 28 M16 72 C36 62 64 62 84 72",
        Icon::Brain => {
            "M50 20 C46 8 28 8 26 22 C12 22 8 38 18 46 C6 54 12 72 26 72 C28 90 48 92 50 78 Z \
             M50 20 C54 8 72 8 74 22 C88 22 92 38 82 46 C94 54 88 72 74 72 C72 90 52 92 50 78 Z \
             M26 22 C28 32 34 34 40 32 M18 46 C26 50 34 48 38 44 M74 22 C72 32 66 34 60 32 M82 46 C74 50 66 48 62 44 M26 72 C28 64 34 62 40 64 M74 72 C72 64 66 62 60 64"
        }
        Icon::Clock => "M50 8 A42 42 0 1 1 49.9 8 Z M50 24 V52 L68 64",
        Icon::Heart => "M50 86 C10 58 6 38 12 26 C20 10 42 12 50 30 C58 12 80 10 88 26 C94 38 90 58 50 86 Z",
        Icon::Drop => "M50 8 C66 32 80 46 80 62 A30 30 0 0 1 20 62 C20 46 34 32 50 8 Z M34 64 A16 16 0 0 0 48 78",
        Icon::Eye => "M6 50 C24 22 76 22 94 50 C76 78 24 78 6 50 Z M50 35 A15 15 0 1 1 49.9 35 Z",
        Icon::Moon => "M62 10 A42 42 0 1 0 90 62 A34 34 0 0 1 62 10 Z",
        Icon::Sun => "M50 30 A20 20 0 1 1 49.9 30 Z M50 6 V16 M50 84 V94 M6 50 H16 M84 50 H94 M19 19 L26 26 M74 74 L81 81 M19 81 L26 74 M74 26 L81 19",
        Icon::Flame => "M50 8 C56 28 80 38 80 62 A30 30 0 0 1 20 62 C20 50 28 42 32 34 C36 42 40 44 44 44 C48 32 44 20 50 8 Z M50 90 A14 14 0 0 1 38 68 C42 62 48 60 50 52 C58 60 64 66 62 76 A13 13 0 0 1 50 90",
        Icon::Snow => "M50 8 V92 M13.6 29 L86.4 71 M13.6 71 L86.4 29 M38 14 L50 25 L62 14 M38 86 L50 75 L62 86 M12 45 L27.5 42 L22.5 27 M88 55 L72.5 58 L77.5 73 M12 55 L27.5 58 L22.5 73 M88 45 L72.5 42 L77.5 27",
        Icon::Thermometer => "M40 58 V18 A10 10 0 0 1 60 18 V58 A19 19 0 1 1 40 58 Z M50 74 V36 M70 20 H80 M70 34 H80 M70 48 H80",
        Icon::Flask => "M38 8 H62 M42 8 V38 L16 82 A7 7 0 0 0 22 92 H78 A7 7 0 0 0 84 82 L58 38 V8 M28 64 H72",
        Icon::House => "M8 48 L50 12 L92 48 M20 40 V88 H80 V40 M42 88 V62 H58 V88",
        Icon::Paw => "M50 50 C66 50 76 66 74 78 C72 90 58 84 50 84 S28 90 26 78 C24 66 34 50 50 50 Z M34 14 A8 12 0 1 1 33.9 14 Z M66 14 A8 12 0 1 1 65.9 14 Z M14 36 A7 10 0 1 1 13.9 36 Z M86 36 A7 10 0 1 1 85.9 36 Z",
        Icon::Cup => "M18 36 H72 V68 A20 20 0 0 1 52 88 H38 A20 20 0 0 1 18 68 Z M72 44 H80 A12 12 0 0 1 80 68 H72 M34 10 C28 18 40 20 34 28 M54 10 C48 18 60 20 54 28",
        Icon::Ear => "M28 40 A24 24 0 1 1 76 40 C76 58 60 60 58 76 A14 14 0 0 1 31 80 M40 42 A12 12 0 1 1 62 46 C56 52 50 52 50 62",
        Icon::Wave => "M6 34 C20 18 34 18 50 34 S80 50 94 34 M6 56 C20 40 34 40 50 56 S80 72 94 56 M6 78 C20 62 34 62 50 78 S80 94 94 78",
        Icon::Tree => "M50 92 V48 M50 70 L66 56 M50 62 L36 50 M50 8 C70 8 78 22 74 32 C90 38 86 60 70 60 H30 C14 60 10 38 26 32 C22 22 30 8 50 8 Z",
        Icon::Phone => "M30 8 H70 A8 8 0 0 1 78 16 V84 A8 8 0 0 1 70 92 H30 A8 8 0 0 1 22 84 V16 A8 8 0 0 1 30 8 Z M42 80 H58 M22 70 H78",
        Icon::Star => "M50 8 L62 38 L94 40 L69 60 L78 92 L50 74 L22 92 L31 60 L6 40 L38 38 Z",
    };
    let k = size / 100.0;
    let tf = format!("translate({:.2} {:.2}) scale({k:.4})", cx - size / 2.0, cy - size / 2.0);
    let c = color.to_string();
    fframes::svgr!(<g transform={tf}><path d={d} fill="none" stroke={c} stroke-width="5" stroke-linecap="round" stroke-linejoin="round" /></g>)
}

/// Icon in a glowing disc; the ring around it turns slowly.
pub fn medallion<'a>(i: Icon, cx: f32, cy: f32, r: f32, t: f32) -> Svgr<'a> {
    use crate::brand::{B, rgba};
    let rot = format!("rotate({:.2} {cx} {cy})", t * 14.0);
    let s = 1.0 + 0.02 * (t * 2.2).sin();
    let beat = format!("translate({:.2} {:.2}) scale({s:.4})", cx * (1.0 - s), cy * (1.0 - s));
    let dash = format!("{:.1} {:.1}", r * 0.5, r * 0.28);
    fframes::svgr!(
        <g>
            <circle cx={cx} cy={cy} r={r * 1.25} fill={rgba(B.acc, 0.22)} filter="url(#f-shadow)" />
            <circle cx={cx} cy={cy} r={r} fill={rgba(B.acc, 0.10)} stroke={rgba(B.acc, 0.35)} stroke-width="2" />
            <circle cx={cx} cy={cy} r={r * 1.16} fill="none" stroke={rgba(B.acc2, 0.7)} stroke-width="3" stroke-linecap="round" stroke-dasharray={dash} transform={rot} />
            <g transform={beat}>{icon(i, cx, cy, r * 1.06, B.acc_l)}</g>
        </g>
    )
}
