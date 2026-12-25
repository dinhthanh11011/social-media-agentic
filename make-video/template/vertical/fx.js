// Hiệu ứng dùng chung cho short dọc: pop có lò xo, chữ hiện từng từ, nền động, karaoke theo caps.js, chuyển cảnh wipe.
// Mọi thứ là hàm thuần của thời gian t (render.mjs chụp từng frame).
const { op, esc, blink, clamp, ease, $ } = V;
// VO_LEAD/VO_PAD = 0 khi giong la mot dai lien mach cat san (tools/split_contig.py): do dai canh = do dai doan giong
const LEAD = window.VO_LEAD ?? .35, PAD = window.VO_PAD ?? .8;
const hash = (a, b) => { const x = Math.sin(a * 12.9898 + b * 78.233) * 43758.5453; return x - Math.floor(x); };
const lerp = (a, b, p) => a + (b - a) * p;
const out3 = x => 1 - Math.pow(1 - clamp(x), 3);
const back = x => { x = clamp(x); const c1 = 1.9, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };
const prog = (lt, a, d) => out3((lt - a) / d);
const fmt = (n, d = 0) => Number(n).toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d });
// thời điểm (giây trong cảnh) của chunk k / từ j trong câu thoại của cảnh i
const at = (i, k = 0, j) => LEAD + (j == null ? CAPS[i][k].a : CAPS[i][k].w[Math.min(j, CAPS[i][k].w.length - 1)]);

function pop(sel, lt, a, { dy = 46, d = .6, s0 = .92, blur = 10 } = {}) {
  const el = typeof sel === 'string' ? $(sel) : sel; if (!el) return;
  const p = clamp((lt - a) / d), e = back(p), o = out3(p * 1.6);
  op(el, o); el.style.transform = (el.dataset.tf || '') + ` translateY(${(1 - e) * dy}px) scale(${lerp(s0, 1, e)})`;
  el.style.filter = o < 1 ? `blur(${(1 - o) * blur}px)` : '';
}
// nhóm phần tử bật lần lượt
const popAll = (sel, lt, a, st = .12, o) => document.querySelectorAll(sel).forEach((e, i) => pop(e, lt, a + i * st, o));
function splitWords() { document.querySelectorAll('.kt').forEach(el => { el.innerHTML = el.innerHTML.split(/ (?![^<]*>)/).map(w => `<span class="w">${w}</span>`).join(' '); }); }
function reveal(sel, lt, a, st = .07) {
  op(sel, lt >= a ? 1 : 0);
  $(sel).querySelectorAll('.w').forEach((w, i) => {
    const p = clamp((lt - a - i * st) / .5), e = back(p), o = out3(p * 1.5);
    w.style.opacity = o; w.style.transform = `translateY(${(1 - e) * 36}px)`; w.style.filter = o < 1 ? `blur(${(1 - o) * 9}px)` : '';
  });
}
// thanh: width theo tỉ lệ, chạy từ a trong d giây
const grow = (sel, lt, a, frac, d = 1) => { $(sel).style.width = prog(lt, a, d) * frac * 100 + '%'; };
const count = (sel, lt, a, to, d = 1, dec = 0, pre = '', suf = '') => { $(sel).textContent = pre + fmt(to * out3((lt - a) / d), dec) + suf; };

let pc;
function background(t) {
  $('#b1').style.transform = `translate(${560 + Math.sin(t * .23) * 140}px, ${80 + Math.cos(t * .19) * 120}px)`;
  $('#b2').style.transform = `translate(${-120 + Math.cos(t * .17) * 150}px, ${1000 + Math.sin(t * .21) * 160}px)`;
  $('#b3').style.transform = `translate(${300 + Math.sin(t * .13 + 2) * 220}px, ${560 + Math.cos(t * .15 + 1) * 200}px)`;
  pc = pc || $('#pc').getContext('2d'); pc.clearRect(0, 0, 900, 1600);
  for (let i = 0; i < 46; i++) {
    const sp = 14 + hash(i, 3) * 30, y = ((hash(i, 2) * 1700 - t * sp) % 1700 + 1700) % 1700 - 50, x = hash(i, 1) * 900 + Math.sin(t * .4 + i) * 18;
    pc.beginPath(); pc.arc(x, y, 1.2 + hash(i, 4) * 2.6, 0, 7); pc.fillStyle = `rgba(${i % 3 ? '166,255,240' : '170,180,255'},${.12 + hash(i, 5) * .35})`; pc.fill();
  }
  const f = Math.floor(t * 30); $('#grain').style.backgroundPosition = `${Math.floor(hash(f, 1) * 260)}px ${Math.floor(hash(f, 2) * 260)}px`;
  document.documentElement.style.setProperty('--ang', `${(t * 140) % 360}deg`);
  document.documentElement.style.setProperty('--sh', `${100 - ((t * 45) % 160)}%`);
}
let kKey = '';
function karaoke(i, lt) {
  const caps = CAPS[i], u = lt - LEAD, K = $('#kara');
  let k = -1;
  if (caps) for (let j = 0; j < caps.length; j++) if (u >= caps[j].a - .12) k = j;
  if (k < 0 || u > caps[caps.length - 1].b + .55) { op(K, 0); return; }
  const ch = caps[k];
  if (kKey !== i + ':' + k) { kKey = i + ':' + k; K.innerHTML = ch.sub.split(' ').map(w => `<span class="kk">${esc(w)}</span>`).join(''); }
  K.querySelectorAll('.kk').forEach((w, j) => {
    const st = ch.w[j], nx = j + 1 < ch.w.length ? ch.w[j + 1] : ch.b;
    w.className = 'kk' + (u >= nx ? ' past' : u >= st - .03 ? ' now' : '');
    const p = clamp((u - st + .03) / .18); w.style.transform = u >= st - .03 && u < nx ? `translateY(${-4 * Math.sin(p * Math.PI)}px) scale(1.05)` : '';
  });
  const p = clamp((u - ch.a + .12) / .22); op(K, out3(p));
  K.style.transform = `translateY(${(1 - out3(p)) * 26}px)`; K.style.filter = p < 1 ? `blur(${(1 - p) * 6}px)` : '';
}

// đồng hồ tốc độ (SVG) — trả về hàm đặt kim + cung theo giá trị
function gauge(svgSel, { cx = 450, cy = 400, r = 290, max = 1200, labels = [300, 600, 900] } = {}) {
  const ang = v => (-210 + 240 * v / max) * Math.PI / 180, pt = (v, rr) => [cx + rr * Math.cos(ang(v)), cy + rr * Math.sin(ang(v))];
  const arc = (v0, v1, rr) => { const [x0, y0] = pt(v0, rr), [x1, y1] = pt(v1, rr); return `M${x0} ${y0} A${rr} ${rr} 0 ${240 * (v1 - v0) / max > 180 ? 1 : 0} 1 ${x1} ${y1}`; };
  const svg = $(svgSel), id = svgSel.slice(1);
  svg.innerHTML = `<defs><linearGradient id="${id}g" x1="0" x2="1"><stop offset="0" stop-color="#7c8cff"/><stop offset="1" stop-color="#2fe0c4"/></linearGradient>
    <filter id="${id}b"><feGaussianBlur stdDeviation="8"/></filter></defs>
    <path d="${arc(0, max, r)}" stroke="rgba(255,255,255,.08)" stroke-width="26" fill="none" stroke-linecap="round"/>
    <path class="band" stroke="#2fe0c4" stroke-width="40" fill="none" opacity="0"/>
    <path class="fg" stroke="url(#${id}g)" stroke-width="26" fill="none" stroke-linecap="round" filter="url(#${id}b)" opacity=".7"/>
    <path class="f" stroke="url(#${id}g)" stroke-width="26" fill="none" stroke-linecap="round"/>
    ${Array.from({ length: max / 100 + 1 }, (_, i) => { const [a, b] = pt(i * 100, r - 30), [c, d] = pt(i * 100, r - (i % 3 ? 44 : 56));
      return `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="rgba(255,255,255,${i % 3 ? .25 : .55})" stroke-width="${i % 3 ? 2 : 3}"/>`; }).join('')}
    ${labels.map(v => { const [x, y] = pt(v, r - 86); return `<text x="${x}" y="${y + 7}" fill="#8d99ab" font-family="Inter" font-weight="600" font-size="20" text-anchor="middle">${v}</text>`; }).join('')}
    <g class="mk" opacity="0"></g>
    <g class="nd"><path d="M${cx - 7} ${cy} L${cx} ${cy - r + 64} L${cx + 7} ${cy} Z" fill="#fff"/><circle cx="${cx}" cy="${cy}" r="16" fill="#fff"/><circle cx="${cx}" cy="${cy}" r="7" fill="#05070b"/></g>`;
  return {
    set(v) { v = Math.max(1, Math.min(v, max)); svg.querySelector('.nd').setAttribute('transform', `rotate(${-120 + 240 * v / max} ${cx} ${cy})`);
      svg.querySelector('.f').setAttribute('d', arc(0, v, r)); svg.querySelector('.fg').setAttribute('d', arc(0, v, r)); },
    band(v0, v1, o) { const b = svg.querySelector('.band'); b.setAttribute('d', arc(v0, v1, r)); b.setAttribute('opacity', o); },
    marker(v, label, o, color = '#ff8a65') { const [a, b] = pt(v, r + 22), [c, d] = pt(v, r - 22), [tx, ty] = pt(v, r - 92), g = svg.querySelector('.mk');
      g.innerHTML = `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="${color}" stroke-width="5" stroke-dasharray="6 5"/><text x="${tx}" y="${ty}" fill="${color}" font-family="Inter" font-weight="800" font-size="22" text-anchor="middle">${label}</text>`;
      g.setAttribute('opacity', o); },
  };
}

// gắn tất cả: makeVideo + lớp phủ theo thời gian + SFX (whoosh mỗi điểm cắt, fx/click theo cảnh)
function run(SCENES, sfxDir = 'sfx/') {
  splitWords();
  makeVideo(SCENES, { marks: 3, voLead: LEAD, pad: PAD });
  const base = window.render, S = window.SCENES;
  // SFX kept sparse on purpose: the user found a pop on every highlight + a whoosh on every cut too loud and too frequent.
  //   whoosh only when the chapter changes; pops at POP_GAIN (default .4) and at least POP_GAP s (default 15) apart
  const chapKey = sc => (sc.chap || [''])[0] + (sc.crit ? '!' : '');
  // accents = 'pop' and 'click' cues in scenes without a visible cursor (subagents put one on nearly every highlight: ~60 in 144 s)
  const POP_GAIN = window.POP_GAIN ?? .1, POP_GAP = window.POP_GAP ?? 20;
  let lastPop = -1e9;
  const fx = SCENES.flatMap((sc, i) => (sc.fx || []).map(([lt, n, v]) => ({ t: S[i].start + lt, n, v, acc: n === 'pop' || (n === 'click' && sc.cursor === false) })))
    .sort((a, b) => a.t - b.t)
    .filter(e => !e.acc || (e.t - lastPop >= POP_GAP && (lastPop = e.t, true)))
    .map(e => ({ t: e.t, file: `${sfxDir}${e.n}_s.wav`, vol: e.acc ? e.v * POP_GAIN : e.v }));
  window.SFX = [
    ...S.slice(1).map((s, k) => ({ s, k: k + 1 })).filter(({ k }) => chapKey(SCENES[k]) !== chapKey(SCENES[k - 1]))
      .map(({ s }) => ({ t: Math.max(0, s.start - .42), file: sfxDir + 'whoosh_s.wav', vol: window.WHOOSH_VOL ?? .05 })),
    ...fx,
    ...SCENES.flatMap((sc, i) => sc.cursor === false ? [] : (sc.clicks || []).map(c => ({ t: S[i].start + c, file: sfxDir + 'click_s.wav', vol: .45 }))),
  ];
  window.render = t => {
    base(t);
    const i = Math.max(0, S.findIndex(s => t < s.start + s.len)), s = S[i], lt = t - s.start, sc = SCENES[i];
    background(t);
    // scene 0 does NOT fade in: frame 0 is the TikTok cover (a fade from black gave 7 black covers in the series)
    const en = i === 0 ? 1 : out3(lt / .5), ex = clamp((s.len - lt) / .32), el = $('#s' + i);
    el.style.opacity = Math.min(en, ex);
    el.style.transform = `scale(${1 + (1 - en) * .05 - (1 - ex) * .04})`;
    el.style.filter = en < 1 || ex < 1 ? `blur(${(1 - en) * 12 + (1 - ex) * 10}px)` : '';
    let w = -1; S.forEach((x, k) => { if (k && Math.abs(t - x.start) < .3) w = (t - x.start + .3) / .6; });
    op('#wipe', w >= 0 ? Math.sin(w * Math.PI) : 0); if (w >= 0) $('#wipe').style.transform = `translateX(${lerp(-700, 1100, ease(w))}px) skewX(-16deg)`;
    op('#flash', w >= 0 ? Math.sin(w * Math.PI) * .1 : 0);
    const cp = sc.chap; op('#chap', cp ? Math.min(out3(lt / .45), ex) : 0);
    document.documentElement.style.setProperty('--chap', sc.crit ? 'var(--crit)' : 'var(--acc)');
    if (cp) { $('#chap b').textContent = cp[0]; $('#chap span').textContent = cp[1]; $('#chap').style.transform = `translateX(${(1 - out3(lt / .45)) * 30}px)`; }
    $('#prog b').style.width = clamp(t / window.T) * 100 + '%';
    karaoke(i, lt);
  };
  render(0);
}
