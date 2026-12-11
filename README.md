# Offcut Alley

Neighbors bring wordless pictogram order cards to your timber stall
on a colorful street: a shelf, a bench, a loom, each with the board
lengths it needs. Tap a board, tap a piece, preview the cut on the
saw bench, then saw it. Leftovers of 30 cm or more go on the shared
offcut rack for the next neighbor, exact fits pay a bonus, and
cutting from a shared offcut pays extra. Plan every cut so no piece
is stranded with no board long enough. Measure twice, cut once.

Category: Puzzle (DIY). Slug: offcut-alley. Defold 1.14.0, HTML5
(wasm-web), 1136x640, stretch scaling. GameDistribution SDK vendored
in gamedistribution/ with game_id PLACEHOLDER (pre-roll on first Play
tap, interstitial on Next after a level, SDK_GAME_PAUSE pauses and
mutes, ad errors resume).

First DIY game of the factory (owner direction Dec 11, 2026), built
with three pure-Lua addons from the installed library in
~/workspace/defold/extensions/: tweener (insality) for saw and piece
flight animations, audio (insality) for grouped music/SFX with
fades and random pitch, and ludobits (britzl) for save-table
persistence and math helpers. All art is drawn in code with PIL
(tools/make_art.py), all audio is synthesized with numpy
(tools/synth_audio.py), and levels are generated and solver-verified
by tools/gen_levels.py (exact subset DP; the in-game autoplay bot
mirrors the solver and lands on the exact bot score every level).

## How to play

- Tap a board on the rack, then tap a piece on an order card.
- The bench previews the remainder: green joins the shared offcut
  rack, gold is an exact fit, red is waste.
- Tap SAW IT to cut. +100 per piece, +25 exact fit, +40 cutting
  from a shared offcut, waste costs 2 points per cm.
- UNDO (or Z) takes back a cut. P pauses, M mutes, R restarts.
- Finish every order to win. If the longest piece left fits no
  board, the order is stranded and the level is lost.
- 12 levels with rotating missions (waste cap, offcut reuse, exact
  fits, uncut stock, rack size), stars, saved progress, level
  select, and endless street waves (3 stranded waves end the run).

## Build

    export JAVA_TOOL_OPTIONS="-Djava.net.preferIPv4Stack=true -Djavax.net.ssl.trustStore=$HOME/workspace/tools/egress-truststore.jks -Djavax.net.ssl.trustStorePassword=changeit -Dhttp.proxyHost=127.0.0.1 -Dhttp.proxyPort=3129 -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort=3129 -Dhttp.nonProxyHosts=localhost|127.0.0.1"
    ~/workspace/defold/run-bob.sh --build-server http://127.0.0.1:8080 --platform wasm-web --variant release --archive --bundle-output dist/html5 resolve build bundle

## Verify

Serve the bundle and run the headless battery plus the 12-level
autoplay sweep (exact bot scores, 3 stars, missions met):

    cd "dist/html5/Offcut Alley" && python3 -m http.server 8909
    node verify/verify.js "file://$PWD/verify/redirect.html"
    node verify/sweep_levels.js

## Pack

    python3 tools/make_thumbnails.py
    python3 tools/pack_gd_upload.py

Pack lands in dist/gd-upload/ (zip with index.html at root, 5 JPG
thumbnails from real gameplay, listing copy, activation notes).
