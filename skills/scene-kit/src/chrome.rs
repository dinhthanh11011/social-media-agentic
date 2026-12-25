//! Series frame drawn around the scenes: aurora background + particles, header (logo, name, chapter chip),
//! progress bar, wipe at every cut, bottom shade for the karaoke, watermark. Mirrors base.css / fx.js.
use crate::brand::{B, rgba};
use crate::kit::{INTER, MONO, clamp01, hash, out3, tw};
use crate::stage::stage;
use fframes::Svgr;

/// Shared `<defs>` (gradients, filters) referenced by kit helpers and scenes.
pub fn defs<'a>() -> Svgr<'a> {
    let (acc, acc_l, acc2, crit, crit_d) = (B.acc.to_string(), B.acc_l.to_string(), B.acc2.to_string(), B.crit.to_string(), B.crit_d.to_string());
    let (acc_b, acc2_b) = (acc.clone(), acc.clone());
    fframes::svgr!(
        <defs>
            <linearGradient id="g-acc" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color={acc} /><stop offset="1" stop-color={acc_l} /></linearGradient>
            <linearGradient id="g-acc2" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color={acc_b} /><stop offset="1" stop-color={acc2} /></linearGradient>
            <linearGradient id="g-crit" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color={crit_d} /><stop offset="1" stop-color={crit} /></linearGradient>
            <linearGradient id="g-grey" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#4a5870" /><stop offset="1" stop-color="#5a6a86" /></linearGradient>
            <linearGradient id="g-glass" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0" stop-color="rgb(30,36,46)" stop-opacity="0.78" /><stop offset="1" stop-color="rgb(16,20,28)" stop-opacity="0.72" />
            </linearGradient>
            <linearGradient id="g-logo" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color={acc2_b} /><stop offset="1" stop-color={B.acc2.to_string()} /></linearGradient>
            <filter id="f-shadow" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="22" /></filter>
            <filter id="f-soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="8" /></filter>
            <filter id="f-wipe" x="-20%" y="-5%" width="140%" height="110%"><feGaussianBlur stdDeviation="6" /></filter>
        </defs>
    )
}

fn blob<'a>(id: &'static str, cx: f32, cy: f32, size: f32, color: &str, k: f32) -> Svgr<'a> {
    // HTML: radial-gradient(circle, c .5*k 0%, .22*k 32%, .06*k 55%, transparent 70%) on a square of `size`,
    // farthest-corner radius = size/2*sqrt2; layer opacity .55
    let r = size * 0.5 * std::f32::consts::SQRT_2;
    let url = format!("url(#{id})");
    let c = color.to_string();
    let (c1, c2, c3) = (c.clone(), c.clone(), c.clone());
    fframes::svgr!(
        <g>
            <defs>
                <radialGradient id={id} cx="0.5" cy="0.5" r="0.5">
                    <stop offset="0" stop-color={c} stop-opacity={0.5 * k} />
                    <stop offset="0.32" stop-color={c1} stop-opacity={0.22 * k} />
                    <stop offset="0.55" stop-color={c2} stop-opacity={0.06 * k} />
                    <stop offset="0.7" stop-color={c3} stop-opacity="0" />
                </radialGradient>
            </defs>
            <circle cx={cx} cy={cy} r={r} fill={url} opacity="0.55" />
        </g>
    )
}

/// Background at global time t.
pub fn background<'a>(t: f32) -> Svgr<'a> {
    let (kx, ky) = (stage().w / 900.0, stage().h / 1600.0);
    let b1 = blob("bg-b1", (560.0 + (t * 0.23).sin() * 140.0 + 180.0) * kx, (80.0 + (t * 0.19).cos() * 120.0 + 180.0) * ky, 900.0, B.blobs[0], 1.0);
    let b2 = blob("bg-b2", (-120.0 + (t * 0.17).cos() * 150.0 + 210.0) * kx, (1000.0 + (t * 0.21).sin() * 160.0 + 210.0) * ky, 960.0, B.blobs[1], 0.84);
    let b3 = blob("bg-b3", (300.0 + (t * 0.13 + 2.0).sin() * 220.0 + 100.0) * kx, (560.0 + (t * 0.15 + 1.0).cos() * 200.0 + 100.0) * ky, 740.0, B.blobs[2], 0.6);
    let parts: Vec<Svgr<'a>> = (0..46)
        .map(|i| {
            let fi = i as f32;
            let sp = 14.0 + hash(fi, 3.0) * 30.0;
            let y = ((hash(fi, 2.0) * 1700.0 - t * sp) % 1700.0 + 1700.0) % 1700.0 - 50.0;
            let x = hash(fi, 1.0) * stage().w + (t * 0.4 + fi).sin() * 18.0;
            let r = 1.2 + hash(fi, 4.0) * 2.6;
            let c = if i % 3 != 0 { B.particle.to_string() } else { "#b4c3e1".to_string() };
            let o = 0.12 + hash(fi, 5.0) * 0.35;
            fframes::svgr!(<circle cx={x} cy={y} r={r} fill={c} opacity={o} />)
        })
        .collect();
    let bg = B.bg.to_string();
    fframes::svgr!(
        <g>
            <rect x="0" y="0" width={stage().w} height={stage().h} fill={bg} />
            {b1}{b2}{b3}
            {grid()}
            <g>{parts}</g>
        </g>
    )
}

fn grid<'a>() -> Svgr<'a> {
    // 56 px grid, faded out towards the edges (radial mask)
    fframes::svgr!(
        <g>
            <defs>
                <pattern id="bg-grid" width="56" height="56" patternUnits="userSpaceOnUse">
                    <path d="M56 0 L0 0 L0 56" fill="none" stroke="#ffffff" stroke-opacity="0.035" stroke-width="1" />
                </pattern>
                <radialGradient id="bg-gridm" cx="0.5" cy="0.45" r="0.6">
                    <stop offset="0.35" stop-color="#ffffff" stop-opacity="1" /><stop offset="1" stop-color="#ffffff" stop-opacity="0" />
                </radialGradient>
                <mask id="bg-gridk"><rect x="0" y="0" width={stage().w} height={stage().h} fill="url(#bg-gridm)" /></mask>
            </defs>
            <rect x="0" y="0" width={stage().w} height={stage().h} fill="url(#bg-grid)" mask="url(#bg-gridk)" opacity="0.5" />
        </g>
    )
}

/// Full-screen picture with a slow zoom. `leads`: the picture is the point of the scene; otherwise it stays dim
/// enough for text on top. `k` is the progress through the scene, `o` the scene's fade.
pub fn picture<'m>(img: &'m fframes::media::ImageData<'m>, leads: bool, k: f32, o: f32) -> Svgr<'m> {
    let z = 1.06 + 0.12 * k;
    let tf = format!("translate({:.2} {:.2}) scale({z:.4})", stage().w / 2.0 * (1.0 - z), stage().h * 0.44 * (1.0 - z));
    let dim = if leads { 0.10 } else { 0.66 };
    let bg = B.bg.to_string();
    let (b1, b2, b3, b4, b5) = (bg.clone(), bg.clone(), bg.clone(), bg.clone(), bg.clone());
    fframes::svgr!(
        <g opacity={o}>
            <defs>
                <linearGradient id="pic-shade" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stop-color={b1} stop-opacity="0.85" /><stop offset="0.2" stop-color={b2} stop-opacity="0.05" />
                    <stop offset="0.45" stop-color={b3} stop-opacity="0.05" /><stop offset="0.68" stop-color={b4} stop-opacity="0.86" />
                    <stop offset="1" stop-color={b5} stop-opacity="0.97" />
                </linearGradient>
            </defs>
            <rect x="0" y="0" width={stage().w} height={stage().h} fill={bg.clone()} />
            <g transform={tf}><image href={img.href()} x="0" y="0" width={stage().w} height={stage().h} preserveAspectRatio="xMidYMid slice" /></g>
            <rect x="0" y="0" width={stage().w} height={stage().h} fill={bg} opacity={dim} />
            <rect x="0" y="0" width={stage().w} height={stage().h} fill="url(#pic-shade)" />
        </g>
    )
}

/// Vignette + bottom shade under the karaoke (static).
pub fn overlays<'a>() -> Svgr<'a> {
    fframes::svgr!(
        <g>
            <defs>
                <radialGradient id="ov-vig" cx="0.5" cy="0.45" r="0.75">
                    <stop offset="0.55" stop-color="#000" stop-opacity="0" /><stop offset="1" stop-color="#000" stop-opacity="0.55" />
                </radialGradient>
                <linearGradient id="ov-shade" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stop-color="rgb(3,5,8)" stop-opacity="0" /><stop offset="0.55" stop-color="rgb(3,5,8)" stop-opacity="0.82" />
                    <stop offset="1" stop-color="rgb(3,5,8)" stop-opacity="0.82" />
                </linearGradient>
            </defs>
            <rect x="0" y="0" width={stage().w} height={stage().h} fill="url(#ov-vig)" />
            <rect x="0" y={stage().h * 0.6} width={stage().w} height={stage().h * 0.4} fill="url(#ov-shade)" />
        </g>
    )
}

/// The channel logo in a `size` square at (x, y).
pub fn logo<'a>(x: f32, y: f32, size: f32) -> Svgr<'a> {
    let tf = format!("translate({x} {y}) scale({})", size / 100.0);
    let s = B.logo.to_string();
    let size = (76.0 * 45.0 / tw(&s, INTER, 45.0, 900).max(1.0)).min(56.0);
    fframes::svgr!(
        <g transform={tf}>
            <rect x="0" y="0" width="100" height="100" rx="27" fill="url(#g-logo)" />
            <text x="50" y={50.0 + size * 0.36} font-family="Inter" font-size={size} font-weight="900" fill="#05070b" text-anchor="middle">{s}</text>
        </g>
    )
}

/// Header + progress. `chap` = (badge, label) of the current scene, `co` its opacity, `cx` its slide-in offset.
pub fn header<'a>(
    t: f32,
    total: f32,
    chap: Option<(&'static str, &'static str)>,
    crit: bool,
    co: f32,
) -> Svgr<'a> {
    let name = B.name.to_string();
    let glow = rgba(B.acc, 0.45);
    let st = stage();
    let pw = (st.head_w * clamp01(t / total)).max(0.5);
    let chip = chap.filter(|_| co > 0.001).map(|(b, l)| {
        let label = l.to_uppercase();
        let bw = tw(b, MONO, 16.0, 800) + 20.0;
        let lw = tw(&label, INTER, 19.0, 700) + 1.5 * label.chars().count() as f32;
        let w = 8.0 + bw + 12.0 + lw + 18.0;
        let x0 = st.head_x + st.head_w - w + (1.0 - out3(co)) * 30.0;
        let col = if crit { B.crit } else { B.acc }.to_string();
        let b = b.to_string();
        fframes::svgr!(
            <g opacity={co}>
                <rect x={x0} y="64" width={w} height="40" rx="20" fill="rgba(14,19,27,0.88)" stroke="rgba(255,255,255,0.09)" stroke-width="1" />
                <rect x={x0 + 8.0} y="72" width={bw} height="24" rx="12" fill={col} />
                <text x={x0 + 8.0 + bw / 2.0} y="89.5" font-family="JetBrains Mono" font-size="16" font-weight="700" fill="#05070b" text-anchor="middle">{b}</text>
                <text x={x0 + 8.0 + bw + 12.0} y="91" font-family="Inter" font-size="19" font-weight="700" letter-spacing="1.5" fill="#dfe6ee">{label}</text>
            </g>
        )
    });
    // TikTok, Reels and Shorts draw their own bar over the top ~110 units
    fframes::svgr!(
        <g transform={format!("translate(0 {})", st.head_dy)}>
            <circle cx={st.head_x + 20.0} cy="84" r="26" fill={glow} filter="url(#f-soft)" />
            {logo(st.head_x, 64.0, 40.0)}
            <text x={st.head_x + 53.0} y="93" font-family="Inter" font-size="25" font-weight="800" letter-spacing="1.5" fill="#eef2f6">{name}</text>
            {chip}
            <rect x={st.head_x} y="126" width={st.head_w} height="4" rx="2" fill="rgba(255,255,255,0.08)" />
            <rect x={st.head_x} y="126" width={pw} height="4" rx="2" fill="url(#g-acc2)" />
        </g>
    )
}

/// Watermark under the karaoke (Vì sao).
pub fn watermark<'a>() -> Svgr<'a> {
    // only the tall frame has room for it below the karaoke
    if !B.watermark || stage().h < 1600.0 {
        return Svgr::empty();
    }
    let name = B.name.to_string();
    let w = 36.0 + 10.0 + tw(B.name, INTER, 24.0, 900);
    let x = 450.0 - w / 2.0;
    fframes::svgr!(
        <g opacity="0.5">
            {logo(x, 1414.0, 36.0)}
            <text x={x + 46.0} y="1441" font-family="Inter" font-size="24" font-weight="900" letter-spacing="1.5" fill="#ffffff">{name}</text>
        </g>
    )
}

/// Light band that sweeps across at a cut; `w` in 0..1 over the 0.6 s around the cut.
pub fn wipe<'a>(w: f32) -> Svgr<'a> {
    let e = crate::kit::inout(w);
    let x = crate::kit::lerp(-700.0, stage().w + 200.0, e);
    let o = (w * std::f32::consts::PI).sin();
    let tf = format!("translate({x:.1} 0) skewX(-16)");
    let (a, b, l) = (B.acc.to_string(), B.acc2.to_string(), B.acc_l.to_string());
    fframes::svgr!(
        <g>
            <rect x="0" y="0" width={stage().w} height={stage().h} fill={l} opacity={o * 0.1} />
            <g opacity={o} transform={tf}>
                <defs>
                    <linearGradient id="wp-g" x1="0" y1="0" x2="1" y2="0">
                        <stop offset="0" stop-color={a.clone()} stop-opacity="0" />
                        <stop offset="0.35" stop-color={a} stop-opacity="0.85" />
                        <stop offset="0.65" stop-color={b.clone()} stop-opacity="0.9" />
                        <stop offset="1" stop-color={b} stop-opacity="0" />
                    </linearGradient>
                </defs>
                <rect x="0" y="-200" width="520" height="2000" fill="url(#wp-g)" filter="url(#f-wipe)" />
            </g>
        </g>
    )
}
