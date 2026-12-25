// Scene engine for re-enacted tutorial videos. The page is a pure function of time: render(t) puts every element
// where it is at second t, so render.mjs can screenshot frame by frame (crisp, deterministic, any fps).
//
//   makeVideo(scenes, { voLead: .45, pad: 1.1 })
//   scene = { min, caption: ['1', 'Do this', 'why / gotcha'] | null,
//             cur:  [[lt, pos]],            // cursor keyframes, scene time; pos = [x, y] | '#sel' | ['#sel', dx, dy]
//             cam:  [[lt, [scale, x, y]]],  // camera keyframes: zoom on stage point x, y (1 = whole stage)
//             clicks: [lt],                 // click ripples
//             draw(lt, ctx) }               // show this scene's elements: ctx.op / ctx.mark / ctx.key / ctx.typed
// Scene length = max(min, voice length + pad); voice line k starts at scene k start + voLead (window.VO_STARTS).
// Elements with class "el" are hidden at the start of every frame; draw() shows what the scene needs.
(() => {
  const W = window.STAGE_W || 1600, H = window.STAGE_H || 1000;   // set before loading engine.js for another stage (9:16: 900 x 1600)
  const $ = s => typeof s === 'string' ? document.querySelector(s) : s;
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const ease = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  function kf(t, fr) {
    if (t <= fr[0][0]) return fr[0][1];
    for (let i = 1; i < fr.length; i++) {
      const [t1, v1] = fr[i], [t0, v0] = fr[i - 1];
      if (t <= t1) { const p = ease(clamp((t - t0) / (t1 - t0 || 1))); return Array.isArray(v0) ? v0.map((a, j) => a + (v1[j] - a) * p) : v0 + (v1 - v0) * p; }
    }
    return fr.at(-1)[1];
  }
  const vis = (t, a, b, f = .18) => clamp(Math.min((t - a) / f, (b - t) / f));   // shown a → b with short fades
  const op = (el, o) => { el = $(el); if (!el) return; el.style.opacity = o; el.style.visibility = o <= 0 ? 'hidden' : 'visible'; };
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const blink = t => Math.floor(t * 2.2) % 2 === 0;
  // stage coordinates of an element's centre / box — only valid with the camera at rest (in setup, for cursor targets);
  // inside draw() use ctx.rectOf, which undoes the camera
  const P = (s, dx = 0, dy = 0) => { const r = $(s).getBoundingClientRect(); return [r.left + r.width / 2 + dx, r.top + r.height / 2 + dy]; };
  const R = (s, pad = 8) => { const r = $(s).getBoundingClientRect(); return [r.left - pad, r.top - pad, r.width + 2 * pad, r.height + 2 * pad]; };
  window.V = { W, H, $, clamp, ease, kf, vis, op, esc, blink, P, R };

  const CSS = `
    #cam { position: absolute; left: 0; top: 0; width: ${W}px; height: ${H}px; transform-origin: 0 0; }
    #v-cursor { position: absolute; left: 0; top: 0; width: 26px; height: 26px; z-index: 90; filter: drop-shadow(0 2px 3px rgba(0,0,0,.5)); }
    #v-rip { position: absolute; width: 44px; height: 44px; margin: -22px 0 0 -22px; border-radius: 22px; border: 3px solid #ffb37f; z-index: 89; opacity: 0; }
    .v-mark { position: absolute; border: 3px solid #ff4d4d; border-radius: 9px; box-shadow: 0 0 0 4px rgba(255,77,77,.18); z-index: 80; opacity: 0; }
    .v-mark span { position: absolute; background: #ff4d4d; color: #fff; font: 700 14px Inter, sans-serif; padding: 4px 10px; border-radius: 7px; white-space: nowrap; }
    #v-key { position: absolute; z-index: 85; background: rgba(20,20,22,.9); border: 1px solid rgba(255,255,255,.2); color: #fff; font: 600 30px Inter, sans-serif; padding: 10px 22px; border-radius: 14px; opacity: 0; }
    #v-cap { position: absolute; left: 50%; bottom: var(--cap-bottom, 30px); transform: translateX(-50%); z-index: 95; display: flex; align-items: center; gap: 14px;
      background: rgba(16,16,18,.93); border: 1px solid rgba(255,255,255,.14); border-radius: 16px; padding: 12px 22px 12px 12px; font: 500 21px Inter, sans-serif; color: #fff;
      box-shadow: 0 12px 40px rgba(0,0,0,.5); white-space: nowrap; opacity: 0; }
    #v-cap .n { min-width: 38px; height: 38px; border-radius: 11px; background: var(--accent, #d97757); display: grid; place-items: center; font-weight: 700; font-size: 18px; padding: 0 6px; }
    #v-cap small { display: block; font-size: 14.5px; color: #c4c1b9; font-weight: 400; }`;

  window.makeVideo = function (scenes, opts = {}) {
    const voLead = opts.voLead ?? .45, pad = opts.pad ?? 1.1, marks = opts.marks ?? 3;
    document.head.insertAdjacentHTML('beforeend', `<style>${CSS}</style>`);
    const cam = $('#cam');
    cam.insertAdjacentHTML('beforeend', Array.from({ length: marks }, (_, i) => `<div class="v-mark" id="v-mark${i}"><span></span></div>`).join('') +
      '<div id="v-key"></div><div id="v-rip"></div><svg id="v-cursor" viewBox="0 0 24 24"><path d="M3 2 L3 19 L7.6 14.9 L10.6 21.4 L13.6 20 L10.7 13.6 L17 13.4 Z" fill="#fff" stroke="#000" stroke-width="1.3" stroke-linejoin="round"/></svg>');
    $('#stage').insertAdjacentHTML('beforeend', '<div id="v-cap"><div class="n"></div><div><div class="t"></div><small></small></div></div>');

    const pos = p => typeof p === 'string' ? P(p) : typeof p[0] === 'string' ? P(p[0], p[1] || 0, p[2] || 0) : p;
    const VO = window.VO || [];
    let t0 = 0; const CUR = [], CAM = [], CLICKS = [];
    scenes.forEach((s, i) => {
      s.start = t0; s.len = Math.max(s.min || 0, VO[i] !== undefined && VO[i] !== null ? VO[i] + pad : 0);
      (s.cur || []).forEach(([t, p]) => CUR.push([t0 + Math.min(t, s.len - .001), pos(p)]));
      // giữ camera của cảnh tới hết cảnh (trước đây cảnh không có cam / cam kết thúc sớm sẽ trôi dần sang cam của cảnh SAU)
      { const ck = (s.cam || [[0, [1, W / 2, H / 2]]]).map(([t, p]) => [t0 + Math.min(t, s.len - .001), p]); ck.push([t0 + s.len - .001, ck.at(-1)[1]]); CAM.push(...ck); }
      (s.clicks || []).forEach(c => CLICKS.push(t0 + c));
      t0 += s.len;
    });
    if (!CUR.length) CUR.push([0, [W / 2, H / 2]]);
    window.T = t0;
    window.VO_STARTS = scenes.map(s => s.start + voLead);
    window.SCENES = scenes.map(s => ({ start: s.start, len: s.len, caption: s.caption }));

    window.render = function (t) {
      const i = Math.max(0, scenes.findIndex(s => t < s.start + s.len)), s = scenes[i], lt = t - s.start;
      const [k, fx, fy] = kf(t, CAM);
      const cx = clamp(fx, W / 2 / k, W - W / 2 / k), cy = clamp(fy, H / 2 / k, H - H / 2 / k);
      cam.style.transform = `translate(${W / 2 - cx * k}px, ${H / 2 - cy * k}px) scale(${k})`;
      const [x, y] = kf(t, CUR);
      Object.assign($('#v-cursor').style, { left: x - 4 + 'px', top: y - 3 + 'px' });
      const c = CLICKS.filter(c => t >= c && t < c + .45).at(-1);
      if (c !== undefined) { const p = (t - c) / .45; Object.assign($('#v-rip').style, { left: x + 'px', top: y + 'px', opacity: 1 - p, transform: `scale(${.4 + p})` }); }
      else $('#v-rip').style.opacity = 0;

      document.querySelectorAll('.el').forEach(e => op(e, 0));
      for (let m = 0; m < marks; m++) op(`#v-mark${m}`, 0);
      op('#v-key', 0);
      const camR = () => cam.getBoundingClientRect();
      const ctx = {
        t, lt, scene: i, op, vis: (a, b, f) => vis(lt, a, b, f),
        // box of an element as it is NOW (after layout changes this frame), in stage coordinates
        rectOf: (el, px = 6, py = 4) => { const b = $(el).getBoundingClientRect(), cr = camR(); return [(b.left - cr.left) / k - px, (b.top - cr.top) / k - py, b.width / k + 2 * px, b.height / k + 2 * py]; },
        // red box + label; r = [x, y, w, h] | selector; where = 'above' | 'right' | 'below'
        mark(n, r, label, a, b, where = 'above') {
          if (typeof r === 'string') r = ctx.rectOf(r, 8, 8);   // measured this frame, in stage coordinates (camera undone)
          if (!r) return;
          const el = $(`#v-mark${n}`); Object.assign(el.style, { left: r[0] + 'px', top: r[1] + 'px', width: r[2] + 'px', height: r[3] + 'px' }); op(el, vis(lt, a, b));
          const sp = el.firstChild; sp.textContent = label;
          Object.assign(sp.style, where === 'right' ? { left: 'calc(100% + 10px)', top: '0px' } : where === 'below' ? { left: '-3px', top: 'calc(100% + 6px)' } : { left: '-3px', top: '-34px' });
        },
        key(txt, [kx, ky], a, b) { Object.assign($('#v-key').style, { left: kx + 'px', top: ky + 'px' }); op('#v-key', vis(lt, a, b)); $('#v-key').textContent = txt; },
        // the first part of str typed between a and a + d
        typed: (str, a, d) => str.slice(0, Math.round(clamp((lt - a) / d) * str.length)),
      };
      s.draw && s.draw(lt, ctx);
      const cp = s.caption;
      op('#v-cap', cp ? vis(lt, .25, s.len - .1, .25) : 0);
      if (cp) { $('#v-cap .n').textContent = cp[0]; $('#v-cap .t').textContent = cp[1]; $('#v-cap small').textContent = cp[2] || ''; }
      op('#v-cursor', s.cursor === false ? 0 : 1);
    };
    render(0);
  };
})();
