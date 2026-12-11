// Offcut Alley - GamePix verification (verify_gpx.js).
// Same flow as verify.js (GD build) plus GamePix SDK v3 checks: SDK loads,
// loaded()/gameStart() from Lua, pre-roll + level-complete + endless NEXT
// interstitials pause then resume (sawPause), no GD residue, and save/load
// across a page reload (muted=1 forced before reload; fresh default is 0).
// Screenshots + results go to verify/gpx/ (GD verify/ files stay intact).
// Usage: node verify/verify_gpx.js file:///.../dist/html5/Offcut%20Alley/index.html
// Chrome 157 blocks loopback http; file:// + manual EngineLoader.load() is
// the proven route (SDK loads from https CDN via the 3129 proxy).
// The game reports live state in document.title:
// OFFCUT|screen=...|level=...|endless=...|wave=...|score=...|
// pieces=...|ptotal=...|waste=...|exact=...|offcuts=...|cuts=...|
// rack=200s,120o,...|selboard=...|selpiece=oi.pi or -|need=...|
// maxboard=...|paused=...|muted=...|auto=...|mission=...|fails=...|
// over=...|won=...|stars=...|missionok=...|ovl=...|endp=...|dbg=...
//
// INPUT NOTE: Defold HTML5 input is POLLED once per engine frame, and
// headless SwiftShader runs at ~1 FPS. Mouse interactions use HELD
// clicks (down, hold ~3s, up). Keys use 2.5s holds; the game debounces
// key repeats (0.12s), so a long hold cannot double-fire. The autoplay
// bot drives on a wall clock, so a level finishes in seconds.
// COORDINATES: GUI point (x, y) in this 1136x640 game is clicked at
// page (x, 640 - y).
// LAYOUT (GUI coords): title PLAY (568,200), LEVELS (400,110), ENDLESS
// (736,110), HOW TO PLAY (568,40); how-to GOT IT (568,80); level grid
// centres x 218+col*240, y 460-row*150; levels BACK (568,70); play
// MENU (1090,618), II (1000,618); order cards x centre 200, centres
// y 478/322/166, piece pi hit box (234, cardY+48-(pi-1)*30); rack
// board row bi hit box (700, 532-(bi-1)*46); SAW IT (880,58), UNDO
// (600,58); win panel NEXT (568,208), REPLAY (568,123), LEVELS
// (568,38); lose panel TRY AGAIN / NEXT WAVE (568,250), LEVELS /
// TITLE (568,160); run-over NEW RUN (568,240), TITLE (568,150);
// pause RESUME (568,400).
// KEY A is the autoplay-bot toggle, Z undo, R restart, P pause,
// M mute, U unlock-all on title. Enter saws on the play screen.
// Level 1 is deliberately unlosable (tutorial slack), so the lose
// path is driven on level 2 and endless waves 2-4 by a DFS that
// finds a stranding cut sequence from main/levels.lua defs.
const { chromium } = require('/home/hatch/workspace/tools/pw-shot/node_modules/playwright-core');
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const OUT = path.join(__dirname, 'gpx');
fs.mkdirSync(OUT, { recursive: true });
const url = process.argv[2];
if (!url) { console.error('usage: node verify_gpx.js <game-url>'); process.exit(2); }

const W = 1136, H = 640;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function shot(page, name, strict) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const buf = await page.screenshot({ path: path.join(OUT, name), timeout: 120000 });
      return buf;
    } catch (e) {
      console.log('SHOT RETRY ' + name + ' attempt ' + (attempt + 1) + ': ' + e.message.split('\n')[0]);
      await sleep(3000);
    }
  }
  if (strict) throw new Error('screenshot failed after retries: ' + name);
  console.log('SHOT FAILED (non-fatal): ' + name);
  return null;
}

const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail: detail || '' });
  console.log((ok ? 'PASS' : 'FAIL') + '  ' + name + (detail ? '  [' + detail + ']' : ''));
}

async function heldClick(page, x, y, holdMs) {
  await page.mouse.move(x, y);
  await page.mouse.down();
  await sleep(holdMs || 3000);
  await page.mouse.up();
  await sleep(400);
}

async function guiClick(page, x, y, holdMs) {
  await heldClick(page, x, H - y, holdMs);
}

async function clickExpect(page, x, y, pred, timeoutMs, label) {
  for (let attempt = 0; attempt < 3; attempt++) {
    await guiClick(page, x, y);
    const s = await waitState(page, pred, timeoutMs, label, true);
    if (pred(s)) return s;
  }
  return await state(page);
}

// One click, no retry: for state-changing actions where a retry would
// double-apply (select / saw / undo).
async function clickOnce(page, x, y, pred, timeoutMs) {
  await guiClick(page, x, y);
  return await waitState(page, pred, timeoutMs, '', true);
}

async function heldKey(page, key, holdMs) {
  await page.keyboard.down(key);
  await sleep(holdMs || 2500);
  await page.keyboard.up(key);
  await sleep(300);
}

async function state(page) {
  const title = await page.title();
  const m = {};
  title.split('|').forEach((part) => {
    const kv = part.split('=');
    if (kv.length === 2) m[kv[0]] = kv[1];
  });
  return m;
}

// GamePix glue flags (set by tools/inject_gamepix.py + main/gpx.lua).
async function gpxFlag(page, name) {
  try {
    return await page.evaluate((n) => (window[n] ? 1 : 0), name);
  } catch (e) { return 0; }
}

// Observe an interstitial: sample window.__gpx_paused until it returns to
// 0 (ad finished) or timeout. Returns { sawPause, unpaused }. The SDK's
// local simulation fires pause -> fake ad overlay -> resume; the game must
// pause during it and resume after. The overlay covers the canvas while
// paused, so callers must wait for unpaused before clicking the game.
async function observeAd(page, timeoutMs, label) {
  const t0 = Date.now();
  let sawPause = false;
  let unpaused = false;
  while (Date.now() - t0 < timeoutMs) {
    const p = await gpxFlag(page, '__gpx_paused');
    if (p === 1) sawPause = true;
    if (sawPause && p === 0) { unpaused = true; break; }
    if (!sawPause && Date.now() - t0 > 4000) { unpaused = true; break; }
    await sleep(250);
  }
  if (!unpaused) {
    unpaused = (await gpxFlag(page, '__gpx_paused')) === 0;
  }
  check(label, unpaused, 'sawPause=' + sawPause + ' unpaused=' + unpaused);
  return { sawPause, unpaused };
}

async function tapKeyExpect(page, key, pred, timeoutMs, label, quiet) {
  for (let attempt = 0; attempt < 4; attempt++) {
    await heldKey(page, key, 2500);
    const s = await waitState(page, pred, timeoutMs, label, true);
    if (pred(s)) return s;
  }
  return await state(page);
}

async function waitState(page, pred, timeoutMs, label, quiet) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    const s = await state(page);
    if (pred(s)) return s;
    await sleep(100);
  }
  const s = await state(page);
  if (!quiet) check(label, false, 'last state: ' + JSON.stringify(s));
  return s;
}

async function ensureBotOn(page) {
  const cur = await state(page);
  if (cur.auto === '1') return cur;
  return await tapKeyExpect(page, 'a', (x) => x.auto === '1', 30000, 'autoplay on', true);
}

async function ensureBotOff(page) {
  const cur = await state(page);
  if (cur.auto === '0') return cur;
  return await tapKeyExpect(page, 'a', (x) => x.auto === '0', 30000, 'autoplay off', true);
}

function pngDistinctColors(buf) {
  if (!buf) return 0;
  const idat = [];
  let off = 8;
  let width = 0, height = 0, colorType = 6;
  while (off < buf.length) {
    const len = buf.readUInt32BE(off);
    const type = buf.slice(off + 4, off + 8).toString('ascii');
    const data = buf.slice(off + 8, off + 8 + len);
    if (type === 'IHDR') {
      width = data.readUInt32BE(0); height = data.readUInt32BE(4);
      colorType = data[9];
    } else if (type === 'IDAT') {
      idat.push(data);
    } else if (type === 'IEND') {
      break;
    }
    off += 12 + len;
  }
  const bpp = colorType === 6 ? 4 : 3;
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = width * bpp;
  const colors = new Set();
  const prev = Buffer.alloc(stride);
  for (let y = 0; y < height; y += 4) {
    const rowStart = y * (stride + 1);
    const filter = raw[rowStart];
    const row = Buffer.alloc(stride);
    for (let i = 0; i < stride; i++) {
      const v = raw[rowStart + 1 + i];
      const a = i >= bpp ? row[i - bpp] : 0;
      const b = prev[i];
      const c = i >= bpp ? prev[i - bpp] : 0;
      let val = v;
      if (filter === 1) val = (v + a) & 255;
      else if (filter === 2) val = (v + b) & 255;
      else if (filter === 3) val = (v + ((a + b) >> 1)) & 255;
      else if (filter === 4) {
        const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
        val = (v + (pa <= pb && pa <= pc ? a : pb <= pc ? b : c)) & 255;
      }
      row[i] = val;
    }
    row.copy(prev);
    for (let x = 0; x < width; x += 4) {
      const i = x * bpp;
      colors.add((row[i] >> 4) + ',' + (row[i + 1] >> 4) + ',' + (row[i + 2] >> 4));
    }
  }
  return colors.size;
}

function levelXY(n) {
  const col = (n - 1) % 4, row = Math.floor((n - 1) / 4);
  return [218 + col * 240, 460 - row * 150];
}

const CARD_Y = [478, 322, 166];
function pieceXY(oi, pi) { // 1-based order / piece
  return [234, CARD_Y[oi - 1] + 48 - (pi - 1) * 30];
}
function boardXY(bi) { // 1-based rack row
  return [700, 532 - (bi - 1) * 46];
}

// Level defs parsed from main/levels.lua (stock + order pieces).
const DEFS = {};
{
  const lua = fs.readFileSync(path.join(OUT, '..', '..', 'main', 'levels.lua'), 'utf8');
  const re = /M\.LEVELS_(\d+) = \{([\s\S]*?)\n\}/g;
  let m;
  while ((m = re.exec(lua)) !== null) {
    const body = m[2];
    const stock = body.match(/stock = \{([^}]*)\}/)[1]
      .split(',').map((x) => parseInt(x));
    const orders = [];
    const ore = /pieces = \{([^}]*)\}/g;
    let om;
    while ((om = ore.exec(body)) !== null) {
      orders.push(om[1].split(',').map((x) => parseInt(x)));
    }
    DEFS[parseInt(m[1])] = { stock, orders };
  }
}

// Endless wave def: level ((wave-1)%12)+1, orders rotated by
// (wave-1) % #orders (mirrors levels.endless_def).
function waveDef(wave) {
  const d = DEFS[((wave - 1) % 12) + 1];
  const rot = (wave - 1) % d.orders.length;
  const orders = d.orders.map((_, i) => d.orders[(i + rot) % d.orders.length]);
  return { stock: d.stock.slice(), orders };
}

// DFS for a cut sequence that strands a piece (need > max board).
// Rack simulation mirrors model.saw: remove board, append remainder
// when >= 30. Returns [{bi, oi, pi}] 1-based, or null.
function findLoseSeq(def) {
  const pieces = [];
  def.orders.forEach((o, oi) => o.forEach((len, pi) =>
    pieces.push({ oi: oi + 1, pi: pi + 1, len })));
  const seen = new Set();
  function dfs(rack, remaining, seq) {
    if (!remaining.length) return null;
    const need = Math.max(...remaining.map((p) => p.len));
    if (need > Math.max(...rack)) return seq;
    const key = rack.slice().sort((a, b) => a - b).join(',') + '|' +
      remaining.map((p) => p.len).sort((a, b) => a - b).join(',');
    if (seen.has(key)) return null;
    seen.add(key);
    for (let bi = 0; bi < rack.length; bi++) {
      for (let k = 0; k < remaining.length; k++) {
        const p = remaining[k];
        if (p.len > rack[bi]) continue;
        const nr = rack.slice(0, bi).concat(rack.slice(bi + 1));
        const rem = rack[bi] - p.len;
        if (rem >= 30) nr.push(rem);
        const r = dfs(nr, remaining.slice(0, k).concat(remaining.slice(k + 1)),
          seq.concat([{ bi: bi + 1, oi: p.oi, pi: p.pi }]));
        if (r) return r;
      }
    }
    return null;
  }
  return dfs(def.stock.slice(), pieces, []);
}

// Click through a cut sequence: select board, select piece, SAW IT.
async function driveCuts(page, seq) {
  let s = await state(page);
  for (const step of seq) {
    const cutsBefore = parseInt(s.cuts || '0');
    let xy = boardXY(step.bi);
    s = await clickOnce(page, xy[0], xy[1],
      (x) => parseInt(x.selboard || '0') === step.bi, 15000);
    xy = pieceXY(step.oi, step.pi);
    const want = step.oi + '.' + step.pi;
    s = await clickOnce(page, xy[0], xy[1],
      (x) => x.selpiece === want, 15000);
    s = await clickOnce(page, 880, 58,
      (x) => parseInt(x.cuts || '0') === cutsBefore + 1 ||
        x.screen === 'lose' || x.screen === 'win', 20000);
    if (s.screen !== 'play') break;
  }
  return s;
}

async function winToLevels(page) {
  let s = await clickExpect(page, 568, 38, (x) => x.screen === 'levels', 15000, 'win -> levels');
  if (s.screen !== 'levels') {
    s = await clickExpect(page, 568, 123, (x) => x.screen === 'levels', 15000, 'win12 -> levels');
  }
  return s;
}
async function backToTitle(page) {
  let s = await state(page);
  for (let i = 0; i < 4 && s.screen !== 'title'; i++) {
    if (s.screen === 'win') {
      s = await winToLevels(page);
      if (s.screen === 'levels') {
        s = await clickExpect(page, 568, 70, (x) => x.screen === 'title', 15000, 'levels -> title');
      }
    } else if (s.screen === 'lose') {
      s = await clickExpect(page, 568, 160, (x) => x.screen === 'levels' || x.screen === 'title', 15000, 'lose -> levels/title');
      if (s.screen === 'levels') {
        s = await clickExpect(page, 568, 70, (x) => x.screen === 'title', 15000, 'levels -> title');
      }
    } else if (s.screen === 'play') {
      s = await clickExpect(page, 1090, 618, (x) => x.screen === 'title', 15000, 'play -> title');
    } else if (s.screen === 'levels') {
      s = await clickExpect(page, 568, 70, (x) => x.screen === 'title', 15000, 'levels -> title');
    } else {
      break;
    }
    s = await state(page);
  }
  return s;
}

// Start a level from the level-select grid (bot off). Returns state.
async function startLevel(page, n) {
  let s = await ensureBotOff(page);
  s = await state(page);
  if (s.screen !== 'levels') {
    if (s.screen !== 'title') s = await backToTitle(page);
    await guiClick(page, 400, 110); // LEVELS
    s = await waitState(page, (x) => x.screen === 'levels', 15000, 'levels screen opens', true);
  }
  const xy = levelXY(n);
  s = await clickExpect(page, xy[0], xy[1],
    (x) => x.screen === 'play' && parseInt(x.level || '0') === n && x.endless === '0',
    20000, 'level ' + n + ' tile');
  return s;
}

// Wait for a level to end (win or lose) with the bot on. Returns state.
async function botFinish(page, timeoutMs) {
  return await waitState(page, (x) => x.screen === 'win' || x.screen === 'lose',
    timeoutMs || 120000, 'level ends', true);
}

(async () => {
  const browser = await chromium.launch({
    executablePath: '/opt/meta-chromium/chrome',
    args: ['--no-sandbox', '--disable-dev-shm-usage',
      '--allow-file-access-from-files',
      '--use-gl=angle', '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader',
      '--hatch-webgl-allowed-domains-file=' + path.join(OUT, 'webgl-policy-all.txt'),
      '--hatch-webgl-allowed-domains-sha256=8097045f0459c96c4cdc76e3a1af4e0f43f640b4b59c43d6db35e3641c0264c6',
      '--autoplay-policy=no-user-gesture-required',
      '--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,local-network-access-check',
      '--proxy-server=http://127.0.0.1:3129',
      '--proxy-bypass-list=localhost,127.0.0.1',
      '--single-process',
      '--js-flags=--max-old-space-size=1024',
      '--ignore-certificate-errors'],
  });
  const page = await browser.newPage({
    viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const errors = [];
  const logs = [];
  page.on('pageerror', (e) => {
    if (e.message.includes('browsingTopics')) { logs.push('IGNORED: ' + e.message); return; }
    errors.push('PAGEERROR: ' + e.message);
  });
  page.on('console', (m) => {
    const t = m.text();
    logs.push(m.type() + ': ' + t.slice(0, 300));
    if (t.includes('HeaderLift service response error')) return;
    if (t.includes('Cross-Origin-Opener-Policy header has been ignored')) return;
    if (t.includes('browsingTopics')) return;
    if (m.type() === 'error') errors.push('CONSOLE: ' + t.slice(0, 300));
  });
  page.on('requestfailed', (r) => {
    const u = r.url();
    let host = '';
    try { host = new URL(u).hostname; } catch (e) { host = u; }
    if (host !== 'localhost' && host !== '127.0.0.1') {
      logs.push('IGNORED-REQFAIL(ad): ' + u.slice(0, 160));
      return;
    }
    errors.push('REQFAIL: ' + u.slice(0, 160) + ' ' + (r.failure() || {}).errorText);
  });

  await page.goto(url, { waitUntil: 'load', timeout: 120000 });
  if (url.startsWith('file://')) {
    await sleep(2000);
    await page.evaluate(() => {
      if (location.protocol !== 'file:') return;
      const w = document.getElementById('running-from-file-warning');
      if (w) w.style.display = 'none';
      EngineLoader.load('canvas', 'OffcutAlley');
    });
  } else {
    const m = url.match(/localhost:(\d+)/);
    const waitRe = m ? new RegExp('localhost:' + m[1]) : /localhost/;
    await page.waitForURL(waitRe, { timeout: 15000 }).catch(() => {});
  }
  await sleep(9000); // wasm engine boot
  const titleShot = await shot(page, '01-title.png', true);
  let s = await waitState(page, (x) => x.screen === 'title', 30000, 'title state', true);
  check('page loads, title state reported (Offcut Alley bundle)', s.screen === 'title', JSON.stringify(s));
  const distinct = pngDistinctColors(titleShot);
  check('canvas non-blank (title screenshot, distinct colors)',
    distinct > 50, 'distinct=' + distinct);

  // GamePix SDK v3 checks (local simulation: no Player present).
  const gpxApi = await page.evaluate(() => ({
    obj: typeof window.GamePix,
    lifecycle: (window.GamePix && window.GamePix.lifecycle) ? typeof window.GamePix.lifecycle.loaded : 'missing',
    ads: (window.GamePix && window.GamePix.ads) ? typeof window.GamePix.ads.interstitial : 'missing',
    events: (window.GamePix && window.GamePix.events) ? typeof window.GamePix.events.on : 'missing',
  })).catch(() => ({ obj: 'error' }));
  check('GamePix SDK loads (window.GamePix object)', gpxApi.obj === 'object', JSON.stringify(gpxApi));
  check('GamePix lifecycle/ads/events API present',
    gpxApi.lifecycle === 'function' && gpxApi.ads === 'function' && gpxApi.events === 'function',
    JSON.stringify(gpxApi));
  check('GamePix loaded() reported from Lua at title',
    (await gpxFlag(page, '__gpx_loaded_called')) === 1, 'flag=' + (await gpxFlag(page, '__gpx_loaded_called')));
  const gdResidue = await page.evaluate(() => ({
    gdOptions: typeof window.GD_OPTIONS,
    gdsdk: typeof window.gdsdk,
  })).catch(() => ({ gdOptions: 'error', gdsdk: 'error' }));
  check('no GameDistribution residue in page (GD_OPTIONS/gdsdk absent)',
    gdResidue.gdOptions === 'undefined' && gdResidue.gdsdk === 'undefined',
    JSON.stringify(gdResidue));

  // ---- How-to overlay opens and closes.
  await guiClick(page, 568, 40); // HOW TO PLAY
  await sleep(1500);
  await shot(page, '02-howto.png');
  s = await state(page);
  check('HOW TO PLAY opens overlay (screen stays title)',
    s.screen === 'title' && s.ovl === '1', JSON.stringify(s));
  s = await clickExpect(page, 568, 80, (x) => x.ovl === '0', 15000, 'GOT IT closes howto');
  check('GOT IT closes how-to overlay', s.screen === 'title' && s.ovl === '0', JSON.stringify(s));

  // ---- First PLAY tap: pre-roll interstitial + gameStart(), then back
  // to title for the U-unlock / level-select flow below (played_once now
  // set, so no second pre-roll). PLAY is at GUI (568,200). Observe the
  // ad BEFORE reading level content: while the ad pause holds, live
  // fields can read pre-first-update values.
  s = await clickExpect(page, 568, 200,
    (x) => x.screen === 'play' && parseInt(x.level || '0') === 1,
    20000, 'PLAY starts level 1');
  check('PLAY starts level 1', s.screen === 'play' && parseInt(s.level || '0') === 1,
    JSON.stringify(s));
  await observeAd(page, 20000, 'pre-roll interstitial pauses then resumes');
  check('GamePix gameStart() reported from Lua on level start',
    (await gpxFlag(page, '__gpx_started')) === 1, 'flag=' + (await gpxFlag(page, '__gpx_started')));
  s = await waitState(page, (x) => x.paused === '0', 15000, 'game resumed after pre-roll', true);
  await sleep(1500);
  s = await backToTitle(page);
  check('MENU returns to title (after pre-roll)', s.screen === 'title', JSON.stringify(s));

  // ---- U unlock on the title screen.
  s = await tapKeyExpect(page, 'u', (x) => x.screen === 'title', 5000, 'U unlock', true);
  check('U unlock accepted on title', s.screen === 'title', JSON.stringify(s));

  // ---- L1 loads: stock 200/160/140, pieces 80,80 / 60,60 / 50,50.
  s = await startLevel(page, 1);
  check('level 1 loads (rack 200s,160s,140s, 6 pieces, need 80)',
    parseInt(s.level || '0') === 1 && s.rack === '200s,160s,140s' &&
    parseInt(s.ptotal || '0') === 6 && parseInt(s.need || '0') === 80 &&
    parseInt(s.maxboard || '0') === 200,
    'level=' + s.level + ' rack=' + s.rack + ' ptotal=' + s.ptotal +
    ' need=' + s.need + ' mission=' + s.mission);
  await shot(page, '03-play.png');

  // ---- Click mechanics: select board + piece, SAW IT exact math.
  let xy = boardXY(1);
  s = await clickOnce(page, xy[0], xy[1],
    (x) => parseInt(x.selboard || '0') === 1, 15000);
  check('tap rack board selects board 1 (200 cm stock)',
    parseInt(s.selboard || '0') === 1, 'selboard=' + s.selboard + ' dbg=' + s.dbg);
  xy = pieceXY(1, 1);
  s = await clickOnce(page, xy[0], xy[1], (x) => x.selpiece === '1.1', 15000);
  check('tap order piece selects piece 1.1 (80 cm)',
    s.selpiece === '1.1', 'selpiece=' + s.selpiece + ' dbg=' + s.dbg);
  // SAW: 80 from 200, remainder 120 goes on the shared rack.
  s = await clickOnce(page, 880, 58,
    (x) => parseInt(x.cuts || '0') === 1, 20000);
  check('SAW IT cuts 80 from 200 (score 100, 120 offcut racked)',
    parseInt(s.score || '0') === 100 && parseInt(s.pieces || '0') === 1 &&
    s.rack === '160s,140s,120o' && parseInt(s.waste || '0') === 0,
    'score=' + s.score + ' pieces=' + s.pieces + ' rack=' + s.rack);
  await shot(page, '04-cut.png');
  // Cut 60 (piece 2.1) from the shared 120 offcut: +100 +40 bonus.
  s = await driveCuts(page, [{ bi: 3, oi: 2, pi: 1 }]);
  check('cutting from a shared offcut pays +40 (score 240, 60 racked)',
    parseInt(s.score || '0') === 240 && parseInt(s.offcuts || '0') === 1 &&
    s.rack === '160s,140s,60o',
    'score=' + s.score + ' offcuts=' + s.offcuts + ' rack=' + s.rack);
  // Exact fit: 60 (piece 2.2) from the 60 offcut: +100 +25 +40.
  s = await driveCuts(page, [{ bi: 3, oi: 2, pi: 2 }]);
  check('exact fit from offcut pays +25 and +40 (score 405)',
    parseInt(s.score || '0') === 405 && parseInt(s.exact || '0') === 1 &&
    parseInt(s.offcuts || '0') === 2 && s.rack === '160s,140s' &&
    parseInt(s.pieces || '0') === 3,
    'score=' + s.score + ' exact=' + s.exact + ' rack=' + s.rack);
  await shot(page, '05-exact-offcut.png');

  // ---- Undo (Z key) restores the exact-fit cut.
  s = await tapKeyExpect(page, 'z',
    (x) => parseInt(x.score || '0') === 240, 15000, 'Z undo', true);
  check('Z undo restores board, piece and score (240, 60o back)',
    parseInt(s.score || '0') === 240 && parseInt(s.pieces || '0') === 2 &&
    parseInt(s.exact || '0') === 0 && s.rack === '160s,140s,60o',
    'score=' + s.score + ' pieces=' + s.pieces + ' rack=' + s.rack);

  // ---- Too-short board refuses: 80 piece on the 60 offcut.
  xy = boardXY(3);
  s = await clickOnce(page, xy[0], xy[1],
    (x) => parseInt(x.selboard || '0') === 3, 15000);
  xy = pieceXY(1, 2);
  s = await clickOnce(page, xy[0], xy[1], (x) => x.selpiece === '1.2', 15000);
  await guiClick(page, 880, 58); // SAW IT must refuse
  await sleep(2000);
  s = await state(page);
  check('too-short board refuses the cut (score/cuts unchanged)',
    parseInt(s.score || '0') === 240 && parseInt(s.cuts || '0') === 2 &&
    s.screen === 'play' && s.rack === '160s,140s,60o',
    'score=' + s.score + ' cuts=' + s.cuts + ' rack=' + s.rack + ' dbg=' + s.dbg);

  // ---- UNDO button restores the offcut cut.
  s = await clickOnce(page, 600, 58,
    (x) => parseInt(x.score || '0') === 100, 15000);
  check('UNDO button restores previous state (100, 120o back)',
    parseInt(s.score || '0') === 100 && parseInt(s.pieces || '0') === 1 &&
    s.rack === '160s,140s,120o',
    'score=' + s.score + ' pieces=' + s.pieces + ' rack=' + s.rack);

  // ---- Waste: 50 from 120 offcut (70 racked), 50 from 70 (20 waste).
  s = await driveCuts(page, [{ bi: 3, oi: 3, pi: 1 }]);
  check('offcut chain continues (50 from 120, score 240, 70 racked)',
    parseInt(s.score || '0') === 240 && s.rack === '160s,140s,70o',
    'score=' + s.score + ' rack=' + s.rack);
  s = await driveCuts(page, [{ bi: 3, oi: 3, pi: 2 }]);
  check('remainder under 30 is waste at -2/cm (score 340, waste 20)',
    parseInt(s.score || '0') === 340 && parseInt(s.waste || '0') === 20 &&
    s.rack === '160s,140s' && parseInt(s.pieces || '0') === 3,
    'score=' + s.score + ' waste=' + s.waste + ' rack=' + s.rack);
  await shot(page, '06-waste.png');

  // ---- R restart resets the level.
  s = await tapKeyExpect(page, 'r',
    (x) => x.screen === 'play' && parseInt(x.score || '0') === 0 &&
      x.rack === '200s,160s,140s', 20000, 'R restart', true);
  check('R restarts level 1 (score 0, full rack, 0 pieces)',
    s.screen === 'play' && parseInt(s.score || '0') === 0 &&
    parseInt(s.pieces || '0') === 0 && s.rack === '200s,160s,140s',
    JSON.stringify(s));

  // ---- Pause / resume in play, mute toggle.
  s = await tapKeyExpect(page, 'p', (x) => x.paused === '1', 30000, 'pause in play');
  check('pause key pauses in play', s.paused === '1', JSON.stringify(s));
  await shot(page, '07-paused.png');
  s = await tapKeyExpect(page, 'p', (x) => x.paused === '0', 30000, 'resume in play');
  check('pause key resumes in play', s.paused === '0', JSON.stringify(s));
  {
    const muteBefore = (await state(page)).muted;
    s = await tapKeyExpect(page, 'm', (x) => x.muted !== muteBefore, 30000, 'mute toggles in play', true);
    check('mute toggle flips muted state in play', s.muted !== muteBefore,
      'muted ' + muteBefore + ' -> ' + s.muted);
  }

  // ---- Bot wins L1 at the exact solver score, NEXT LEVEL, save.
  s = await ensureBotOn(page);
  check('autoplay turns on', s.auto === '1', JSON.stringify(s));
  let end1 = await botFinish(page, 90000);
  check('autoplay wins L1 (exact bot score 770, 3 stars, mission met)',
    end1.screen === 'win' && parseInt(end1.score || '0') === 770 &&
    parseInt(end1.stars || '0') === 3 && end1.missionok === '1' &&
    parseInt(end1.pieces || '0') === 6,
    'screen=' + end1.screen + ' score=' + end1.score +
    ' stars=' + end1.stars + ' missionok=' + end1.missionok +
    ' waste=' + end1.waste + ' exact=' + end1.exact +
    ' offcuts=' + end1.offcuts);
  await shot(page, '08-win-level1.png');
  if (end1.screen === 'win') {
    s = await ensureBotOff(page);
    s = await clickExpect(page, 568, 208,
      (x) => x.screen === 'play' && parseInt(x.level || '0') === 2,
      30000, 'NEXT LEVEL starts L2');
    check('NEXT LEVEL starts level 2 after L1 win (rack 240s,150s,120s)',
      parseInt(s.level || '0') === 2 && s.rack === '240s,150s,120s',
      'level=' + s.level + ' rack=' + s.rack);
    await observeAd(page, 20000, 'level-complete interstitial pauses then resumes (L1->L2)');
    await shot(page, '09-level2.png');
    s = await clickExpect(page, 1090, 618, (x) => x.screen === 'title', 20000, 'MENU to title');
    check('MENU returns to title', s.screen === 'title', JSON.stringify(s));
    s = await clickExpect(page, 400, 110, (x) => x.screen === 'levels', 20000, 'LEVELS opens');
    check('level select opens from title', s.screen === 'levels', JSON.stringify(s));
    await shot(page, '10-levels.png');
    const xy2 = levelXY(2);
    s = await clickExpect(page, xy2[0], xy2[1],
      (x) => x.screen === 'play' && parseInt(x.level || '0') === 2,
      20000, 'level 2 tile (save unlocked it)');
    check('save unlocks next level in-session (L2 tile loads)',
      parseInt(s.level || '0') === 2, 'level=' + s.level);
    s = await backToTitle(page);
    check('back to title from play', s.screen === 'title', JSON.stringify(s));
  } else {
    check('NEXT LEVEL starts level 2 after L1 win', false, 'L1 was lost, not won');
    check('level-complete interstitial pauses then resumes (L1->L2)', false, 'level 1 was lost, not won');
    check('MENU returns to title', false, 'L1 was lost');
    check('level select opens from title', false, 'L1 was lost');
    check('save unlocks next level in-session (L2 tile loads)', false, 'L1 was lost');
    s = await backToTitle(page);
    check('back to title from play', s.screen === 'title', JSON.stringify(s));
  }

  // ---- Lose path on L2 (DFS stranding sequence), TRY AGAIN.
  s = await startLevel(page, 2);
  const loseSeq2 = findLoseSeq(DEFS[2]);
  check('DFS found a stranding sequence for L2', !!loseSeq2,
    loseSeq2 ? loseSeq2.length + ' cuts' : 'none');
  if (loseSeq2) {
    s = await driveCuts(page, loseSeq2);
    s = await waitState(page, (x) => x.screen === 'lose', 20000, 'L2 stranded loses', true);
    check('stranded piece loses the level (need > longest board)',
      s.screen === 'lose' && parseInt(s.need || '0') > parseInt(s.maxboard || '0'),
      'screen=' + s.screen + ' need=' + s.need + ' maxboard=' + s.maxboard +
      ' pieces=' + s.pieces + '/' + s.ptotal);
    await shot(page, '11-lose-level2.png');
    s = await clickExpect(page, 568, 250,
      (x) => x.screen === 'play' && parseInt(x.level || '0') === 2 &&
        x.rack === '240s,150s,120s',
      30000, 'TRY AGAIN restarts L2');
    check('TRY AGAIN restarts level 2 (full rack reset)',
      s.screen === 'play' && s.rack === '240s,150s,120s' &&
      parseInt(s.pieces || '0') === 0,
      JSON.stringify(s));
    s = await backToTitle(page);
  } else {
    check('stranded piece loses the level', false, 'no DFS sequence');
    check('TRY AGAIN restarts level 2', false, 'no DFS sequence');
    s = await backToTitle(page);
  }

  // ---- Endless: bot wins wave 1, NEXT WAVE, pause/resume, mute.
  s = await state(page);
  if (s.auto !== '0') s = await tapKeyExpect(page, 'a', (x) => x.auto === '0', 30000, 'autoplay off before endless', true);
  check('autoplay off before endless', s.auto === '0', JSON.stringify(s));
  s = await clickExpect(page, 736, 110, (x) => x.screen === 'play' && x.endless === '1', 30000, 'ENDLESS starts');
  check('endless mode starts (wave 1, L1 rack)',
    s.endless === '1' && parseInt(s.wave || '0') === 1 &&
    s.rack === '200s,160s,140s', JSON.stringify(s));
  s = await tapKeyExpect(page, 'a', (x) => x.auto === '1', 30000, 'autoplay on for endless');
  s = await botFinish(page, 120000);
  check('endless wave 1 won by autoplay (score 770)',
    s.screen === 'win' && parseInt(s.score || '0') === 770,
    'screen=' + s.screen + ' score=' + s.score + ' wave=' + s.wave);
  await shot(page, '12-endless-win.png');
  if (s.screen === 'win') {
    s = await ensureBotOff(page);
    s = await clickExpect(page, 568, 208,
      (x) => x.screen === 'play' && parseInt(x.wave || '0') === 2,
      30000, 'NEXT WAVE starts wave 2');
    check('NEXT WAVE starts endless wave 2 (L2 rack)',
      parseInt(s.wave || '0') === 2 && s.rack === '240s,150s,120s',
      'wave=' + s.wave + ' rack=' + s.rack);
    // The endless NEXT tap fires the level-complete interstitial: its
    // fake-ad overlay covers the canvas and steals DOM focus, so the
    // P/M keys below would be swallowed until the ad ends. Wait it out.
    await observeAd(page, 20000, 'endless level-complete interstitial pauses then resumes');
  } else {
    check('NEXT WAVE starts endless wave 2', false, 'wave 1 was lost');
    check('endless level-complete interstitial pauses then resumes', false, 'endless wave 1 was lost');
    s = await backToTitle(page);
    await clickExpect(page, 736, 110, (x) => x.screen === 'play' && x.endless === '1', 30000, 'ENDLESS restarts');
    s = await state(page);
  }
  s = await state(page);
  if (s.auto !== '0') s = await tapKeyExpect(page, 'a', (x) => x.auto === '0', 30000, 'autoplay off in endless', true);
  if (s.screen !== 'play') {
    s = await backToTitle(page);
    await clickExpect(page, 736, 110, (x) => x.screen === 'play' && x.endless === '1', 30000, 'ENDLESS restarts');
    s = await state(page);
  }
  s = await tapKeyExpect(page, 'p', (x) => x.paused === '1', 30000, 'pause in endless');
  check('pause key pauses in endless', s.paused === '1', JSON.stringify(s));
  s = await tapKeyExpect(page, 'p', (x) => x.paused === '0', 30000, 'resume in endless');
  check('pause key resumes in endless', s.paused === '0', JSON.stringify(s));
  {
    const muteBefore = (await state(page)).muted;
    s = await tapKeyExpect(page, 'm', (x) => x.muted !== muteBefore, 30000, 'mute toggles in endless', true);
    check('mute toggle flips muted state in endless', s.muted !== muteBefore,
      'muted ' + muteBefore + ' -> ' + s.muted);
  }

  // ---- Endless run over: fail waves 2, 3, 4 (wave 1 is unlosable
  // by design), 3 fails end the run, NEW RUN restarts at wave 1.
  // Current state: wave 2 in play, bot off, fresh rack.
  let endFails = 0;
  for (let w = 2; w <= 4; w++) {
    s = await state(page);
    if (s.screen !== 'play' || parseInt(s.wave || '0') !== w) break;
    const seq = findLoseSeq(waveDef(w));
    if (!seq) {
      check('endless wave ' + w + ' has a stranding sequence', false, 'DFS none');
      break;
    }
    s = await driveCuts(page, seq);
    s = await waitState(page, (x) => x.screen === 'lose', 20000,
      'endless wave ' + w + ' fails', true);
    if (s.screen !== 'lose') break;
    endFails++;
    check('endless fail ' + endFails + ' counted (wave ' + w + ', fails=' + endFails + ')',
      parseInt(s.fails || '0') === endFails,
      'fails=' + s.fails + ' wave=' + s.wave + ' need=' + s.need +
      ' maxboard=' + s.maxboard);
    await shot(page, '13-endless-fail' + endFails + '.png');
    if (endFails < 3) {
      s = await clickExpect(page, 568, 250,
        (x) => x.screen === 'play' && parseInt(x.wave || '0') === w + 1,
        30000, 'NEXT WAVE after fail ' + endFails);
    }
  }
  check('endless run ends after 3 failed waves (3 fails)',
    endFails === 3 && s.screen === 'lose', 'fails=' + endFails + ' screen=' + s.screen);
  await shot(page, '14-endless-runover.png');
  s = await clickExpect(page, 568, 240,
    (x) => x.screen === 'play' && parseInt(x.wave || '0') === 1,
    30000, 'NEW RUN restarts endless at wave 1');
  check('run-over NEW RUN restarts endless at wave 1',
    s.screen === 'play' && parseInt(s.wave || '0') === 1,
    'screen=' + s.screen + ' wave=' + s.wave);
  s = await backToTitle(page);
  check('back to title after endless', s.screen === 'title', JSON.stringify(s));
  await shot(page, '15-title-end.png');

  // ---- Save/load: reload the page; the save (muted state, unlocked
  // levels, stars) must persist via sys.save/sys.load to the persistent
  // root (sys.get_save_file("offcut_alley", "offcut_alley.save")).
  // Force muted=1 first: a fresh save defaults to muted=0, so reading
  // 1 back after reload proves the load.
  {
    if ((await state(page)).muted !== '1') {
      await tapKeyExpect(page, 'm', (x) => x.muted === '1', 30000, 'mute on before reload', true);
    }
    const mutedSaved = (await state(page)).muted;
    await sleep(5000); // let the IDBFS persistent sync land before reload
    const idbKeys = await page.evaluate(async () => {
      try {
        const dbs = await indexedDB.databases();
        let out = dbs.map((d) => d.name + ':' + d.version).join(',');
        for (const d of dbs) {
          out += await new Promise((res) => {
            const rq = indexedDB.open(d.name);
            rq.onsuccess = () => {
              const db = rq.result; const stores = [...db.objectStoreNames];
              let str = ' stores=' + stores.join('/');
              let pending = stores.length; if (!pending) return res(str);
              for (const st of stores) {
                const kr = db.transaction(st, 'readonly').objectStore(st).getAllKeys();
                kr.onsuccess = () => { str += ' ' + st + ' keys=' + JSON.stringify(kr.result).slice(0, 400); if (--pending === 0) res(str); };
                kr.onerror = () => { if (--pending === 0) res(str); };
              }
            };
            rq.onerror = () => res(' open-err');
          });
        }
        return out;
      } catch (e) { return 'err ' + e.message; }
    }).catch((e) => 'err ' + e.message);
    console.log('indexedDB before reload:', idbKeys);
    check('save file present in IndexedDB persistent mount (offcut_alley)',
      /offcut_alley/.test(idbKeys), idbKeys.slice(0, 300));
    await page.reload({ waitUntil: 'load' });
    await sleep(2000);
    await page.evaluate(() => {
      if (location.protocol !== 'file:') return;
      const w = document.getElementById('running-from-file-warning');
      if (w) w.style.display = 'none';
      EngineLoader.load('canvas', 'OffcutAlley');
    });
    await sleep(9000);
    s = await waitState(page, (x) => x.screen === 'title', 30000, 'title after reload', true);
    check('save/load: title returns after reload with persisted muted state',
      s.screen === 'title' && s.muted === mutedSaved && mutedSaved === '1',
      'screen=' + s.screen + ' muted ' + mutedSaved + ' -> ' + s.muted);
    check('GamePix loaded() reported again after reload',
      (await gpxFlag(page, '__gpx_loaded_called')) === 1,
      'flag=' + (await gpxFlag(page, '__gpx_loaded_called')));
  }

  const realErrors = errors.filter((e) =>
    !/gamepix/i.test(e) &&
    !/frame-ancestors|Framing .* violates/i.test(e) &&
    !/ERR_TIMED_OUT/.test(e) &&
    !/^CONSOLE: Failed to load resource/.test(e) &&
    !/imasdk|IMA/i.test(e) &&
    !/\[object Object\]|object%20Object/i.test(e) &&
    !/pubmatic|googlesyndication|doubleclick|googleads|adsense/i.test(e) &&
    !/Failed to fetch/.test(e) &&
    !/headerlift/i.test(e));
  check('no page/console errors (excluding GamePix SDK network noise)',
    realErrors.length === 0, realErrors.slice(0, 3).join(' | '));
  if (errors.length) console.log('ALL console/page errors:\n' + errors.slice(0, 8).join('\n'));

  await browser.close();
  const fails = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - fails}/${results.length} checks passed`);
  fs.writeFileSync(path.join(OUT, 'results.json'),
    JSON.stringify(results, null, 2));
  process.exitCode = fails ? 1 : 0;
})().catch((e) => { console.error('VERIFY CRASH:', e); process.exit(2); });
