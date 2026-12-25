#!/usr/bin/env node
// Render a scene page (template/guide.html + engine.js) to MP4 frame by frame, with optional voice-over and music.
//   node render.mjs <page.html> --stills 1,5.5,12 [--dir out]         -> <dir>/<page>-<t>.png (check scenes first)
//   [--size 900x1600] for a vertical page (set window.STAGE_W/H before engine.js)
//   window.SFX = [{t, file, vol}] in the page adds sound effects (whoosh on cuts, clicks) on top of the mix
//   [--reuse-video old.mp4] re-mixes only the audio onto old.mp4's frames
//   [--workers 4] renders slices of the timeline in parallel tabs; [--draft] = 15 fps, 0.6 scale, fast x264 preview
//   node render.mjs <page.html> --out guide.mp4 [--vo out/vo.json] [--music bed.mp3] [--music-vol 0.16] [--gif guide.gif]
// --vo: written by narrate.py ([{i, dur, wav}]); scene lengths follow it and line k starts at VO_STARTS[k].
// Browser: Microsoft Edge via Playwright (PLAYWRIGHT=/path/to/playwright/index.mjs, else `playwright`, else a known install).
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';

const argv = process.argv.slice(2);
const page = argv.find(a => !a.startsWith('--') && /\.html?$/.test(a));
const opt = n => { const i = argv.indexOf(`--${n}`); return i >= 0 ? argv[i + 1] : undefined; };
if (!page) { console.error('usage: render.mjs <page.html> (--stills t,t,… | --out file.mp4) [--vo vo.json] [--music file] [--gif file.gif]'); process.exit(64); }
// --draft: quick full-length preview (15 fps, half resolution, fast x264) to check timing before the real render
const DRAFT = argv.includes('--draft');
const FPS = Number(opt('fps') || (DRAFT ? 15 : 30)), DPR = Number(opt('scale') || (DRAFT ? .6 : 1.2));   // 1600x1000 stage x 1.2 = 1920x1200
// --workers N: render N contiguous slices of the timeline in N tabs at once (render(t) is pure, so slices are independent),
// encode each to its own segment, then concat. 3-4 on a laptop; more mostly adds heat.
const WORKERS = Math.max(1, Number(opt('workers') || 1));
const X264 = DRAFT ? ['-preset', 'veryfast', '-crf', '28'] : ['-preset', opt('preset') || 'slow', '-crf', '20'];
const t0 = Date.now();
const [SW, SH] = (opt('size') || '1600x1000').split('x').map(Number);   // --size 900x1600 (STAGE_W/H in the page) x 1.2 = 1080x1920

async function playwright() {
  for (const m of [process.env.PLAYWRIGHT, 'playwright', path.join(os.homedir(), 'coding/js/ai-form-filler/test/node_modules/playwright/index.mjs')].filter(Boolean)) {
    try { return await import(m.startsWith('/') ? pathToFileURL(m).href : m); } catch {}
  }
  throw new Error('Playwright not found: npm i playwright somewhere and set PLAYWRIGHT=<that>/node_modules/playwright/index.mjs');
}
const { chromium } = await playwright();
const vo = opt('vo') ? JSON.parse(fs.readFileSync(opt('vo'), 'utf8')) : null;
const voDir = vo ? path.dirname(path.resolve(opt('vo'))) : null;

const launch = () => chromium.launch({ channel: 'msedge', headless: true });
const browser = await launch(), extra = [];
try {
  async function openTab(br = browser) {
    const tab = await (await br.newContext({ viewport: { width: SW, height: SH }, deviceScaleFactor: DPR })).newPage();
    // window.VO[scene] = voice length; scenes without a line (null in the lines file) keep their min length
    if (vo) await tab.addInitScript(d => { window.VO = d; }, vo.reduce((a, v) => (a[v.i] = v.dur, a), []));
    await tab.goto(pathToFileURL(path.resolve(page)).href);
    await tab.evaluate(() => window.ready);
    return tab;
  }
  const tab = await openTab();
  const T = await tab.evaluate(() => window.T);

  if (opt('stills')) {
    const dir = opt('dir') || path.join(path.dirname(path.resolve(page)), 'out'); fs.mkdirSync(dir, { recursive: true });
    const name = path.basename(page).replace(/\.html?$/, '');
    for (const t of opt('stills').split(',').map(Number)) {
      await tab.evaluate(t => render(t), t);
      await tab.screenshot({ path: path.join(dir, `${name}-${t}.png`) });
    }
    console.log(`stills in ${dir} (video length ${T.toFixed(1)} s)`);
  } else {
    const mp4 = path.resolve(opt('out') || page.replace(/\.html?$/, '.mp4'));
    const needAudio = opt('reuse-video') || vo || opt('music') || await tab.evaluate(() => (window.SFX || []).length > 0);
    // --reuse-video x.mp4: keep that file's frames and only re-mix the audio (seconds instead of minutes when tuning SFX/music)
    const reuse = opt('reuse-video') && path.resolve(opt('reuse-video'));
    const silent = reuse ? mp4.replace(/\.mp4$/, '.video.mp4') : needAudio ? mp4.replace(/\.mp4$/, '.silent.mp4') : mp4;
    if (reuse) fs.copyFileSync(reuse, silent);
    const n = Math.round(T * FPS);
    // frames [a, b) of the timeline -> one H.264 file (each slice starts on a keyframe, so they concat without re-encoding)
    async function slice(tb, a, b, file) {
      const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-',
        '-c:v', 'libx264', ...X264, '-pix_fmt', 'yuv420p', '-movflags', '+faststart', file], { stdio: ['pipe', 'inherit', 'inherit'] });
      for (let i = a; i < b; i++) {
        await tb.evaluate(t => render(t), i / FPS);
        // CDP capture with optimizeForSpeed: ~38 % less per frame than page.screenshot (measured 86.9 -> 53.6 ms).
        // clip is required: without it the capture follows the headless window, not the emulated viewport
        // (the Mercury 3 9:16 video came out 892x1516 instead of 1080x1920 and was cropped on phones)
        // a new CDP session drops Playwright's viewport emulation (layout fell back to the 1592x916 headless window:
        // a black band under every frame of the refigma videos, 2026-10-27), so set the metrics again on this session
        if (!tb._cdp) { tb._cdp = await tb.context().newCDPSession(tb); await tb._cdp.send('Emulation.setDeviceMetricsOverride', { width: SW, height: SH, deviceScaleFactor: DPR, mobile: false }); }
        const buf = Buffer.from((await tb._cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: DRAFT ? 80 : 92, optimizeForSpeed: true, clip: { x: 0, y: 0, width: SW, height: SH, scale: 1 } })).data, 'base64');
        if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
        if ((i - a) % 300 === 0) process.stdout.write(`${(i / FPS).toFixed(0)}s `);
      }
      ff.stdin.end(); await new Promise(r => ff.on('close', r));
    }
    if (reuse) {}
    else if (WORKERS === 1) await slice(tab, 0, n, silent);
    else {
      // one browser per worker: tabs of one browser share a compositor and gave no speed-up at all
      extra.push(...await Promise.all(Array.from({ length: WORKERS - 1 }, launch)));
      const tabs = [tab, ...await Promise.all(extra.map(br => openTab(br)))];
      const segs = tabs.map((_, k) => silent.replace(/\.mp4$/, `.part${k}.mp4`));
      await Promise.all(tabs.map((tb, k) => slice(tb, Math.floor(k * n / WORKERS), Math.floor((k + 1) * n / WORKERS), segs[k])));
      const list = silent.replace(/\.mp4$/, '.parts.txt');
      fs.writeFileSync(list, segs.map(f => `file '${f.replace(/'/g, "'\\''")}'`).join('\n'));
      const c = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', '-movflags', '+faststart', silent], { stdio: 'inherit' });
      [...segs, list].forEach(f => fs.rmSync(f, { force: true }));
      if (c.status !== 0) process.exit(1);
    }
    console.log(`\nframes: ${n} in ${((Date.now() - t0) / 1000).toFixed(1)} s (${WORKERS} worker${WORKERS > 1 ? 's' : ''}${DRAFT ? ', draft' : ''})`);

    if (needAudio) {
      const ins = [], parts = [];
      let voice = null;
      if (vo) {
        const starts = await tab.evaluate(() => window.VO_STARTS);
        vo.forEach((v, k) => { ins.push('-i', path.resolve(voDir, v.wav)); parts.push(`[${k + 1}:a]adelay=${Math.round(starts[v.i] * 1000)}:all=1,aresample=48000[a${k}]`); });
        // apad: full length, or the sidechain below ends the music when the last line ends
        parts.push(`${vo.map((_, k) => `[a${k}]`).join('')}amix=inputs=${vo.length}:normalize=0,apad=whole_dur=${T}[vo]`);
        voice = '[vo]';
      }
      if (opt('music')) {
        const m = ins.length / 2 + 1; ins.push('-i', path.resolve(opt('music')));
        parts.push(`[${m}:a]atrim=0:${T},asetpts=N/SR/TB,aresample=48000,aformat=channel_layouts=stereo,volume=${opt('music-vol') || 0.16},` +
          `afade=t=in:d=1.5,afade=t=out:st=${(T - 3.5).toFixed(2)}:d=3.5[bed]`);
        if (voice) {   // ducked while the voice speaks
          parts.push(`[vo]asplit[v1][key]`, `[bed][key]sidechaincompress=threshold=0.02:ratio=4:attack=30:release=600[duck]`, `[v1][duck]amix=inputs=2:normalize=0[mix]`);
          voice = '[mix]';
        } else voice = '[bed]';
      }
      // sound effects declared by the page: window.SFX = [{t, file, vol}] (file relative to the page); mixed after the ducking so
      // they never duck the music themselves
      const sfx = await tab.evaluate(() => window.SFX || []);
      if (sfx.length) {
        const labs = sfx.map((e, k) => {
          const n = ins.length / 2 + 1; ins.push('-i', path.resolve(path.dirname(path.resolve(page)), e.file));
          parts.push(`[${n}:a]aresample=48000,aformat=channel_layouts=stereo,volume=${e.vol ?? 0.4},adelay=${Math.round(e.t * 1000)}:all=1[fx${k}]`);
          return `[fx${k}]`;
        });
        if (!voice) { parts.push(`anullsrc=r=48000:cl=stereo,atrim=0:${T}[sil]`); voice = '[sil]'; }
        parts.push(`${voice}${labs.join('')}amix=inputs=${sfx.length + 1}:normalize=0:duration=first[withfx]`);
        voice = '[withfx]';
      }
      // two-pass LINEAR loudnorm: one-pass (dynamic) loudnorm starts with a high gain and blasted the music-only title
      // card ~3 dB above the voice; measured + linear=true applies one fixed gain to the whole mix
      const LN = 'I=-16:TP=-1.5:LRA=11';
      const m1 = spawnSync('ffmpeg', ['-hide_banner', '-nostats', '-i', silent, ...ins, '-filter_complex', [...parts, `${voice}loudnorm=${LN}:print_format=json[a]`].join(';'),
        '-map', '[a]', '-t', String(T), '-f', 'null', '-'], { encoding: 'utf8' });
      const js = JSON.parse(m1.stderr.match(/\{[^{}]*"input_i"[^{}]*\}/)[0]);
      parts.push(`${voice}loudnorm=${LN}:linear=true:measured_I=${js.input_i}:measured_TP=${js.input_tp}:measured_LRA=${js.input_lra}:measured_thresh=${js.input_thresh}:offset=${js.target_offset},aresample=48000[a]`);
      const r = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', silent, ...ins, '-filter_complex', parts.join(';'), '-map', '0:v:0', '-map', '[a]',
        '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-t', String(T), '-movflags', '+faststart', mp4], { stdio: 'inherit' });
      if (r.status !== 0) process.exit(1);
      fs.rmSync(silent);
    }
    if (opt('gif')) {   // README GIF (no sound): 10 fps, 860 px, shared palette — mp4 in a repo does not play inline on GitHub
      spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', mp4, '-vf',
        'fps=10,scale=860:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle', path.resolve(opt('gif'))], { stdio: 'inherit' });
      console.log(`\n${opt('gif')} ${(fs.statSync(opt('gif')).size / 1e6).toFixed(1)} MB`);
    }
    console.log(`\n${mp4} ${(fs.statSync(mp4).size / 1e6).toFixed(1)} MB, ${T.toFixed(1)} s · total ${((Date.now() - t0) / 1000).toFixed(1)} s`);
  }
} finally { await Promise.all([browser, ...extra].map(b => b.close())); }
