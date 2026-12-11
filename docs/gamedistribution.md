# Offcut Alley - GameDistribution integration notes

- SDK: gd-defold extension vendored in gamedistribution/ (copied
  from pepper-plank). game.project [gamedistribution] game_id is
  PLACEHOLDER until a portal entry exists.
- Ads: pre-roll on the first Play tap, interstitial on Next after a
  won level/wave. Ads only fire as an immediate reaction to user
  input. SDK_GAME_PAUSE pauses the game and mutes audio;
  SDK_GAME_START / CONTENT_RESUME_REQUESTED resume; SDK_ERROR /
  AD_ERROR / AD_SDK_CANCELED resume if ad-paused. No timeout
  auto-resume. Mission banner is deleted directly on timer expiry
  even while paused. show_play resets the stale user_paused flag.
- Addons (pure Lua, from ~/workspace/defold/extensions/): tweener
  (insality) animations, audio (insality) grouped music/SFX,
  ludobits (britzl) save table + math helpers. No native addons.
- Original art only (PIL, tools/make_art.py), original synthesized
  audio (numpy, tools/synth_audio.py), English only, no outgoing
  links, no tracking, no branding beyond the title screen credit.
- Scales fullscreen (1136x640 stretch), mouse/touch and keyboard
  (Enter saw, Z undo, R restart, P pause, M mute).

## Known defects / honest gaps

- Level 1 is deliberately unlosable (tutorial slack); the lose path
  starts at level 2. Endless wave 1 reuses the level 1 def, so the
  first possible stranded wave is wave 2.
- Headless verification drives real clicks and keys; a real-browser
  click-through in the GD portal preview is still owed, same as
  every factory game. Audio output cannot be heard headless; the
  audio addon paths are exercised but not auditioned.
- Cross-reload save persistence over file:// is the known platform
  artifact; in-session save/unlock is verified.
- Thumbnails show small in-game labels and score popups from real
  gameplay; nothing was added to the 200x120 or 1280x550 crops.
