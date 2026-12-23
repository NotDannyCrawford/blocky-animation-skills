---
name: blocky-animation-lite
description: Make short vertical (9:16) narrated parody videos with blocky, cube-built 3D characters, the Minecraft-style look, all drawn in code with no game assets, using a small pure-Python renderer. Needs no Blender, no GPU, no Node and no browser, only Python 3 with Pillow + numpy and ffmpeg. Use when asked for a blocky / Minecraft-style animation, sports roast, meme short or explainer video for TikTok, Reels or Shorts: script, AI voice, scene, render, captions, bleeped and music versions.
---

# Blocky animation (lite)

A ~25-40 s vertical video: one narrator, one shot per script line, word-timed captions, a bleeped
copy, and optionally music under it. Everything on screen is cubes and pixel textures drawn by
`scripts/blocky_lite.py`, a small software 3D renderer (numpy + Pillow); nothing comes from the
game, so no Minecraft assets, logos or names on screen.

## Needs

- Python 3.9+ with Pillow and numpy
- ffmpeg + ffprobe
- An ElevenLabs key for the voice (`ELEVENLABS_API_KEY` env var or a `.env` next to the episode folders). Ask the user to put it there; never ask them to paste it into chat.
- The Impact font for captions (macOS and Windows have it)

## Steps

0. **Check the setup first, every time the skill is used for the first time on a machine.** Before
   writing anything, run these and show the user a short checklist of what is there and what is missing:
   - Python packages: `python3 -c "import numpy, PIL; print(numpy.__version__, PIL.__version__)"`.
     If `python3` lacks one, another interpreter on the machine may have both (on a Mac,
     `/usr/bin/python3` often does); use whichever works for every command below.
   - ffmpeg: `ffmpeg -version` and `ffprobe -version`
   - ElevenLabs key: only check that one exists (`[ -n "$ELEVENLABS_API_KEY" ]` or a `.env` containing
     `ELEVENLABS_API_KEY=`). Never print, read out or ask for the key itself.
   For anything missing, tell the user how to get it and wait for their OK before installing:
   numpy and Pillow are `pip3 install numpy pillow`; ffmpeg is `brew install ffmpeg` on a Mac,
   `winget install ffmpeg` on Windows; the key comes from elevenlabs.io (Profile, API keys) and the
   user puts it in `.env` themselves.

1. **Script.** Write `<episode>/script.md` as a table, one row per shot:
   `| 1 | what is on screen | what the narrator says |`. The last column is voiced, the middle one is
   the shot brief.
   - Open on the hook: the question or the punchline premise, said in the first line.
   - Short lines (2-4 s each); one joke per line; end with a call-out like "Who's next?".
   - Real people: check every fact (score, stat, team, number) before writing it. No invented quotes
     that could pass as real. Roast the performance, never injuries or personal crises.
   - Get the user's OK on the script before voicing: voicing spends credits.
2. **Voice.** `python3 scripts/voice.py <episode> [--voice <id>] [--tag "[annoyed]"] [--tempo 1.15]`.
   Writes `vo/voice.wav`, `vo/words.json` (every word's time) and `vo/timing.json` (line starts =
   shot starts). Pauses are cut on measured silence, not on the ElevenLabs alignment, which runs
   late and clips words. Default voice is Adam; `/v1/shared-voices?search=` finds others, and
   library voice ids work directly.
3. **Scene.** Copy `scripts/scene_template.py` next to `blocky_lite.py` as `<episode>.py` and replace
   its placeholder shots with the shot list (API below). Cut on line starts: `line(i)` is when line
   i starts; when a line holds two pictures, cut on `word(i, "fishes")`, when that word is said.
   Keep `blocky_lite.py` untouched; add helpers in the scene file.
   - Jersey colours and numbers come from the real team; no logos.
   - No camera zooms or shakes; cuts only (a slow orbit is fine when asked for: pass `cam` as a
     function of t).
4. **Check before the full render.**
   - `python3 <episode>.py --out stills --timing <episode>/vo --scale 40 --midstills` renders one
     low-res still per shot in a second or two. Look at every still; fix anything unreadable or off-frame.
   - `--check` prints where each sign and name tag lands. Keep text inside x 160-920 (clear of
     the TikTok/Reels buttons) and away from the caption band around y 1250.
5. **Render.** `python3 <episode>.py --out frames --timing <episode>/vo` writes `frames/f_0001.jpg`...
   at 1080x1920, 30 fps. About 0.2 s a frame per core; it uses half the cores by default
   (`--jobs N` to change), so a 30 s video takes a minute or two on a laptop. `--aa 2` gives
   smoother edges at ~4x the time.
6. **Finish.** `sh scripts/finish.sh <episode> frames [music.wav]` makes `picture.mp4`, then
   `final.mp4` (uncensored) and `final-bleeped.mp4` (1 kHz tone over swears, starred in captions),
   and with a music file `final-music.mp4` + `final-music-bleeped.mp4` (music at 22%, 1.5 s
   fade-out). Trim leading silence off the music first so it starts with the video. Only use music
   the user has the rights to.
7. **Verify.** Durations match `vo/voice.wav`; pull a contact sheet
   (`ffmpeg -i final.mp4 -vf "fps=1/2,scale=216:384,tile=7x2" -frames:v 1 sheet.jpg`) and look at it.

## The renderer in brief (`blocky_lite.py`)

World units are metres, z up, a block is 1 m, one texture pixel `PX` = 1/16 m. Characters face -y,
so cameras usually sit at -y looking toward +y. Rotations are Euler XYZ in **degrees**. Hidden
surfaces use a z-buffer, so boxes may intersect. Faces are flat-shaded from the look's key + fill
light and ambient; `emit` makes a face ignore light.

- **Materials:** `flat("#hex", emit=0)`; `texmat(fn, w, h, tile=None, emit=0)` where
  `fn(x, y) -> "#hex" or (r, g, b)` with y = 0 the top row; `noisy(base, amt, seed)` for the voxel
  grain; `T["grass_top"]` etc. are the stock block textures; `block(name, fn)` adds a block type.
- **Geometry:** `Box(size_m, faces, pos, rot, pivot, scale, label)`, `pbox(sx, sy, sz, ...)` (sizes in
  texture pixels); faces is a Mat or a dict keyed `+x -x +y -y +z -z side top bottom all` (None
  hides a face). `Node(pos, rot, kids, scale)` groups and transforms; scale 0 hides.
- **Sets:** `World()` with `put(x, y, z, "grass")`, `fill(...)`, `tree(...)`, `house(w, x0, y0)`;
  `bake(world.mesh(), boxes...)` merges everything static into a few big faces once. Also
  `skyline(...)`, `night_sky(cx)`, `clouds(cx, t=t)`, `win_tex(seed)`. The template adds
  `field_set`, `pier_set`, `street_set`, `room_set`, `table`, `chair`, `street_lamp`.
- **People:** `Person(skin, torso, front, back, sleeve, pants, shoe, head, armx, torso_scale, extras)`,
  then call it per frame: `p(pos, rot, head=, body=, arms=(a0, a1), legs=(l0, l1), add={"arm1": [...]})`.
  Arm `(-90, 0, 0)` points forward, `(-180, 0, 0)` up; `SIT` + `seat_z(h)` sit; `walk_pose(t, speed, amp)`
  swings; `aim(pos, rot, side, target)` points an arm at a world point; `blob(pos)` is a contact
  shadow. `face_img(...)` (helmet, mask, shades, brows, mouth, stubble) and `jersey_img(col, num)`
  draw faces and numbers. The template adds `player`, `suit_guy`, `referee`, `robe_guy`.
- **Text:** `board(rows, pos, sc, bg, back=..., rot=..., post=..., scale=...)`, rows like
  `[[("SCORE ", "#FFF"), ("23", "#FFD23C")]]`; `back` text reads after a 180 degree flip about x.
- **Time:** `TM = timing()`, `line(i)`, `word(i, "w", k)`, `ramp`, `ease`, `lerp`, `keys(t, [(t0, v0), ...])`,
  `pop(t, t0)` (pop-in scale), `wave(t, period, amp)`, `fr(t)` (frame number).
- **Shots:** `shot(start, Cam(pos, target, lens), look, draw, name)` where `draw(t)` returns the list of
  things on screen; looks `"day" "night" "room" "deep"` (or `look("night", amb=...)`). End the file
  with `run(TM.end)`.

## Rules that save time

- Run ffmpeg encodes one at a time; several at once can crash a laptop.
- Stills first, always: a full render is minutes, a still pass is seconds.
- Re-voicing one line: delete `vo/l<n>.mp3` and `.json`, run `voice.py` again (other lines are kept).
- A sign that only half shows in a close-up is worse than no sign: leave it out of that shot.
- Bake every set; build only what moves inside `draw(t)`. Draw only the set the shot looks at.

## Files

- `scripts/blocky_lite.py`: the renderer (textures, boxes, voxel worlds, characters, pixel text, run loop).
- `scripts/scene_template.py`: the helpers every scene uses (characters, props, sets, splash, fish,
  signs, name tags) and one placeholder shot.
- `scripts/voice.py`, `scripts/vo_build.py`: voice track and word timings.
- `scripts/captions.py`: caption overlay, bleep track, final encodes.
- `scripts/finish.sh`: frames to finished videos, music optional.
