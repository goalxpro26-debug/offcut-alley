# Offcut Alley — GamePix conversion notes

GamePix build: `dist/html5/Offcut Alley/` + upload pack
`dist/gpx-upload/` (zip 4,367,688 bytes, cover 1360x850, icon
256x256, description/instructions/tags). GamePix SDK v3, manual
lifecycle. Offcut Alley has NO GameDistribution portal entry yet
(game_id was PLACEHOLDER; the GD pack in `dist/gd-upload/` is ready
but unlisted), so the GD lane for this game is just the local pack —
untouched here, except that the save-file fix below also needs to
reach the GD build before it is ever uploaded.

## What the conversion changed (GamePix SDK v3, no native extension)

- `main/gpx.lua` + `tools/inject_gamepix.py`: copied verbatim from
  Night Bell (diff-verified identical). Pure-Lua bridge over
  `html5.run` (`pcall(require, "html5")`, so the game runs fully
  without the SDK). `loaded()` (once: `lifecycle.loading(100)` +
  `loaded()`, sets `window.__gpx_loaded_called=1`), `game_start()`
  (once, sets `window.__gpx_started=1`), `show_interstitial()`
  (fire-and-forget `GamePix.ads.interstitial()`), `happy_moment(kind)`
  / `sad_moment(kind)`, `poll_paused()` (true when `__gpx_paused` or
  `__gpx_hidden` is 1), `sdk_present()`. All calls guarded.
- `main/game.script`: GD listener block (`gd_ads.init` with the
  SDK_GAME_PAUSE / SDK_GAME_START callbacks) removed; NEW `update()`
  added (the game had none) polling `gpx.poll_paused()` once per
  frame and applying ad-pause transitions (mute via sfx +
  `ad_pause` / `ad_resume` GUI messages); `gpx.show_interstitial()`
  for the pre-roll on first Play tap and on Next Level / NEXT WAVE;
  `gpx.loaded()` in `show_title` (once-only guard inside);
  `gpx.game_start()` in `start_level`;
  `happy_moment("level_complete")` on `ui_level_won`;
  `sad_moment("game_over")` (endless) / `"level_failed"` (normal)
  on `ui_level_lost`. No message rename was needed: the GUI already
  handles `ad_pause` / `ad_resume`.
- `main/gd_ads.lua`: deleted (nothing references it after the
  game.script edit).
- `game.project`: `gamedistribution` removed from
  `[library] include_dirs` (now `audio,tweener,ludobits`) and the
  `[gamedistribution] game_id = PLACEHOLDER` section removed.
- `gamedistribution/` folder moved OUT of the project to sibling
  backup `~/workspace/defold/projects/offcut-alley-gd-extension/`
  (Defold discovers extensions by scanning for `ext.manifest`;
  removing the game.project lines alone does NOT stop bob from using
  it). The backup holds the extension contents at its top level
  (`api/`, `ext.manifest`, `include/`, `lib/`, `manifests/`, `src/`).
- `tools/inject_gamepix.py`: post-processes the built `index.html` —
  inserts `window.GamePixConfig = { lifecycle: 'manual' }` + the SDK
  script (`https://integration.gamepix.com/sdk/v3/gamepix.sdk.js`) +
  glue JS as the first scripts in `<head>`; glue registers
  pause/resume handlers setting `window.__gpx_paused`, tracks
  visibility in `window.__gpx_hidden`, calls `lifecycle.loading(0)`;
  adds `body{touch-action:none}`; verifies SDK present and NO
  GameDistribution residue; idempotent. Run after every rebuild.
- Ads: pre-roll interstitial on first Play tap, interstitial on
  Next Level / NEXT WAVE (level complete). Pause during ads is
  automatic (SDK calls our pause handler before the ad, resume
  after); the game also mutes audio while paused. No rewarded ads
  (no reward flow in the game).

## Vendored addons (kept intact, all pure Lua)

- `audio/` (insality/defold-audio): folder MUST stay named `audio/`
  (`require("audio.audio")` in `main/sfx.lua`); game sounds live in
  `sounds/`. Grouped music/SFX, fades, random saw pitch — exercised
  in verify (mute toggles flip state in play and endless; audio not
  auditioned headless, standing gap).
- `tweener/` (insality/defold-tweener): saw slide + cut-piece flight
  animations in the GUI — exercised by every cut in verify/sweep.
- `ludobits/` (britzl): `ludobits.m.util` clamp in the GUI. The
  savetable persistence call was replaced by the explicit
  `sys.get_save_file` path below (savetable FORMAT_SYS was exactly
  `sys.load`/`sys.save` under the hood); the addon folder itself is
  untouched and still in `include_dirs`.

## Bug fixed: save file path made explicit + persistent

`SAVE_FILE` was the bare filename `"offcutalley"` handed to ludobits
savetable, which wraps it via `file.get_save_file_path` into
`sys.get_save_file("Offcut_Alley", "offcutalley")`. The conversion
makes the path explicit and matches the proven GamePix pattern:
`sys.get_save_file("offcut_alley", "offcut_alley.save")`, loaded /
saved with `pcall(sys.load, ...)` / `pcall(sys.save, ...)` (the
same calls savetable FORMAT_SYS made). Verified across an actual
page reload two ways: the verify battery's save/load check (muted
forced to 1, 5s IDBFS sync wait, reload reads muted=1; IndexedDB
keys `["/data/.Defold", "/data/.offcut_alley",
"/data/.offcut_alley/offcut_alley.save"]`) and the standalone
`verify/gpx/probe_save.js` (PROBE PASS, muted 0 -> 1 -> reload 1,
same IndexedDB keys). **The GD build still uses the bare-filename
savetable call — the GD pack needs this fix before GD upload.**

## Audits: banner fix already in place, no missing-self calls

- The mission banner (2.5s timer) was ALREADY fixed before this
  conversion: the banner node is tracked as `self.banner_node` and
  deleted directly on timer expiry, paused or not (the timer
  decrement runs before the `if self.paused then return end` gate
  in the GUI update). Verify confirms it: shot 06 shows no banner
  mid-level after cuts; shot 04/09 still show it only because they
  were taken inside the 2.5s window.
- Colon-defined functions: NONE in `main/`
  (`grep 'function [A-Za-z_]*:' main/` empty), so no missing-self
  call site of the Pigeon Post DELIVER kind exists.

## Build (canonical, proven Nov 24, 2026)

From the project dir, with the egress truststore in JAVA_TOOL_OPTIONS:

```
export JAVA_TOOL_OPTIONS="-Djava.net.preferIPv4Stack=true -Djavax.net.ssl.trustStore=$HOME/workspace/tools/egress-truststore.jks -Djavax.net.ssl.trustStorePassword=changeit"
export _JAVA_OPTIONS="-Djava.io.tmpdir=$HOME/workspace/tmp-bob"
~/workspace/defold/run-bob.sh --platform wasm-web --variant release --archive --bundle-output dist/html5 resolve build bundle
python3 tools/inject_gamepix.py "dist/html5/Offcut Alley"
```

No `--build-server` needed (no native extensions in the GamePix
build; the three vendored addons are pure Lua). The
`resolve build bundle` verbs are REQUIRED. `build/`, `.internal/`
and `dist/html5/` were cleaned before the build (extension removed
— bob's incremental build reuses the cached GD template otherwise).
Engine name for manual load: `OffcutAlley` (no space).

## Verify — Chrome 157 LNA lesson (Nov 24, 2026)

Headless Chrome 157 blocks navigation to ANY loopback http origin
with `ERR_BLOCKED_BY_LOCAL_NETWORK_ACCESS_CHECKS`. The working route
is **file://**: load
`file:///.../dist/html5/Offcut%20Alley/index.html` directly and call
`EngineLoader.load("canvas", "OffcutAlley")` manually. The GamePix
SDK script loads fine from file:// (https CDN via the 3129
forwarding proxy). Harness: `verify/verify_gpx.js` (adapted from the
GD `verify.js` plus the GamePix checks: SDK load/API,
loaded()/gameStart() flags, pre-roll on first PLAY, level-complete
and endless NEXT interstitials observed with sawPause, no GD
residue, save/load across reload with IndexedDB key check), full
12-level sweep in `verify/gpx/sweep_gpx.js`, save probe
`verify/gpx/probe_save.js`. WebGL policy file in
`verify/gpx/webgl-policy-all.txt`. Screenshots + results in
`verify/gpx/`. NOTE: the pre-roll check runs BEFORE the U unlock,
because PLAY starts at `min(save.unlocked, 12)` — after U it would
start L12, not L1.

Verify run 1 (Dec 11, 2026, final build with save fix): **57/57
PASS**, no flakes — GamePix SDK loads, lifecycle/ads/events API,
loaded()/gameStart() from Lua, pre-roll + level-complete (L1->L2) +
endless NEXT WAVE interstitials pause then resume with
sawPause=true, no GD residue, no errors; gameplay: how-to overlay,
click select board+piece, SAW exact remainder math (80/200 to 120o,
score 100), shared-offcut +40 (240), exact fit +25+40 (405), Z undo,
too-short refuse, UNDO button, waste -2/cm (340, waste 20), R
restart, pause/mute in play, autoplay wins L1 at exact 770 (3
stars, mission met), NEXT LEVEL, MENU, level select, save unlock,
DFS-driven stranded lose on L2 (need 90 > maxboard 70) + TRY AGAIN,
endless wave 1 won (770) + NEXT WAVE, pause/mute in endless, fails
on waves 2/3/4 + run-over + NEW RUN, save/load across reload
(muted 1 -> 1, IndexedDB `/data/.offcut_alley/offcut_alley.save`).
See `verify/gpx/results.json` + `verify/gpx/verify-run1.log`.

Sweep run 1 (Dec 11, 2026, final build): **12/12 levels won by
autoplay at EXACT bot score, all 3 stars, all missions met, 0 real
errors** — L1 770, L2 770, L3 910, L4 1035, L5 1035, L6 1035,
L7 1175, L8 1175, L9 1175, L10 1295 (waste 10), L11 1300,
L12 1440, matching the GD sweep exactly.
See `verify/gpx/sweep_results.json` + `verify/gpx/sweep-run1.log`.

Save probe (Dec 11, 2026): `node verify/gpx/probe_save.js
offcut-alley "Offcut Alley" OffcutAlley` — **PROBE PASS**: boot
muted=0, M sets muted=1, 20s IDBFS wait, IndexedDB keys
`["/data/.Defold", "/data/.offcut_alley",
"/data/.offcut_alley/offcut_alley.save"]`, reload boot muted=1.
See `verify/gpx/probe-save.log`.

## Assets (all from real GamePix-build gameplay, verify/gpx/)

- Cover 1360x850 (`dist/gpx-upload/cover_1360x850.jpg`, 185,516
  bytes): shot 06 (mid-level: two orders checked off with a star,
  board rack top right, woven rug centre, saw on the bench; mission
  banner expired). Crop (0,40,1024,640) cards + rack + rug below
  the HUD; title low at 0.90 over the bench strip.
- Icon 256x256 (`dist/gpx-upload/icon_256x256.jpg`, 24,281 bytes):
  same shot, crop (0,20,620,640) mirroring the GD 512x512 crop,
  order cards + rack edge, title low.
- Built with `~/workspace/defold/projects/tools/make_gpx_assets.py
  offcut-alley` (scoped run; the offcut-alley job was appended to
  the tool in this conversion).

## Listing (GamePix dashboard)

- Title: Offcut Alley (12 chars, no colon; check not taken
  globally at submission).
- Description: `dist/gpx-upload/description.txt` (447 chars, no
  em-dashes) — reused verbatim from the GD listing copy.
  Instructions: `dist/gpx-upload/instructions.txt` (442 chars) —
  also reused verbatim from GD. Tags: `dist/gpx-upload/tags.txt` —
  puzzle (main), brain, casual, arcade. All from the verified
  GamePix tag vocabulary; the GD tags (logic, thinking, relaxing,
  matching) do NOT exist on GamePix and were dropped.
- Orientation: Landscape (1136x640). Engine: HTML5-JS. SDK
  integration: checked. Desktop + Mobile friendly: both checked.
- "Allow Distribution": ON.
- REVIEW LOCK: submit only the verified final build.
- Owed preview tests: NONE specific to this game — every
  click-through was verified headless and all three interstitials
  were observed pausing then resuming. The dashboard preview still
  gets its normal play-test. Headless gaps (standing, all factory
  games): real-browser / real-device input, the live GamePix Player
  ad fill, and audio audition (exercised headless, not heard) are
  not proven by the local SDK simulation.

## Re-enable GameDistribution (GD lane, do NOT do this for GamePix)

1. Copy the contents of
   `~/workspace/defold/projects/offcut-alley-gd-extension/` back
   into the project as `gamedistribution/` (api/, ext.manifest,
   include/, lib/, manifests/, src/).
2. Restore `game.project`: `[library] include_dirs =
   gamedistribution,audio,tweener,ludobits` +
   `[gamedistribution] game_id = PLACEHOLDER` (no GD portal entry
   exists yet — get the real HEX ID from the portal Upload tab when
   one is created).
3. Restore `main/gd_ads.lua` and the GD listener block in
   `main/game.script` from the GD-era code (the GamePix edit
   replaced the `gd_ads.init` block with the `update()` poll and
   deleted gd_ads.lua). KEEP the `sys.get_save_file` save fix — the
   GD pack needs it before upload.
4. Rebuild with the extender reverse proxy + `--build-server
   http://127.0.0.1:8080` (GD extension needs the extender), verbs
   `resolve build bundle`, then re-zip into `dist/gd-upload/`.
5. The GamePix files (`main/gpx.lua`, injector, verify_gpx.js) stay
   in the repo unused by the GD build.
