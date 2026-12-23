---
name: blocky-animation
description: Make short vertical (9:16) narrated parody videos with blocky, cube-built 3D characters in Blender, the Minecraft-style look, all drawn in code with no game assets. Use when asked for a blocky / Minecraft-style animation, sports roast, meme short or explainer video for TikTok, Reels or Shorts: script, AI voice, scene, render, captions, bleeped and music versions.
---

# Blocky animation

A ~25-40 s vertical video: one narrator, one shot per script line, word-timed captions, a bleeped
copy, and optionally music under it. Everything on screen is cubes and pixel textures built by
`scripts/blocky_kit.py`; nothing comes from the game, so no Minecraft assets, logos or names on screen.

## Needs

- Blender 4.2+ (made on 5.3), run headless: `blender -b -P scene.py -- ...`
- ffmpeg + ffprobe, Python 3 with Pillow
- An ElevenLabs key for the voice (`ELEVENLABS_API_KEY` env var or a `.env` next to the episode folders). Ask the user to put it there; never ask them to paste it into chat.
- The Impact font for captions (macOS and Windows have it)

## Steps

0. **Check the setup first, every time the skill is used for the first time on a machine.** Before
   writing anything, run these and show the user a short checklist of what is there and what is missing:
   - Blender: `blender --version`, or on a Mac `/Applications/Blender.app/Contents/MacOS/Blender --version`
     (remember whichever path works and use it for every render).
   - ffmpeg: `ffmpeg -version` and `ffprobe -version`
   - Pillow: `python3 -c "import PIL; print(PIL.__version__)"`
   - ElevenLabs key: only check that one exists (`[ -n "$ELEVENLABS_API_KEY" ]` or a `.env` containing
     `ELEVENLABS_API_KEY=`). Never print, read out or ask for the key itself.
   For anything missing, tell the user how to get it and wait for their OK before installing:
   Blender is a free download from blender.org (~350 MB); ffmpeg is `brew install ffmpeg` on a Mac,
   `winget install ffmpeg` on Windows; Pillow is `pip3 install pillow`; the key comes from
   elevenlabs.io (Profile, API keys) and the user puts it in `.env` themselves.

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
3. **Scene.** Copy `scripts/scene_template.py` next to `blocky_kit.py` as `<episode>.py` and replace
   its placeholder shot with the shot list. Shots cut on words: `line(i)` is when line i starts, `word(i, "fishes")` is when a
   word is said. Keep the kit untouched; add helpers in the scene file.
   - Read the kit first: `box`, `image`, `material`, pixel text, terrain, characters, lights.
   - Jersey colours and numbers come from the real team; no logos.
   - No camera zooms or shakes; cuts only (a slow orbit is fine when asked for).
4. **Check before the full render.**
   - `blender -b -P scene.py -- --out stills --timing <episode>/vo --scale 40 --midstills` renders
     one low-res still per shot. Look at every still; fix anything unreadable or off-frame.
   - `--check` prints where each sign and name tag lands. Keep text inside x 160-920 (clear of
     the TikTok/Reels buttons) and away from the caption band around y 1250.
5. **Render.** `blender -b -P scene.py -- --out frames --timing <episode>/vo` writes
   `frames/f_0001.jpg`... at 1080x1920, 30 fps (EEVEE; a few minutes on a mid GPU).
6. **Finish.** `sh scripts/finish.sh <episode> frames [music.wav]` makes `picture.mp4`, then
   `final.mp4` (uncensored) and `final-bleeped.mp4` (1 kHz tone over swears, starred in captions),
   and with a music file `final-music.mp4` + `final-music-bleeped.mp4` (music at 22%, 1.5 s
   fade-out). Trim leading silence off the music first so it starts with the video. Only use music
   the user has the rights to.
7. **Verify.** Durations match `vo/voice.wav`; pull a contact sheet
   (`ffmpeg -i final.mp4 -vf "fps=1/2,scale=216:384,tile=7x2" -frames:v 1 sheet.jpg`) and look at it.

## Rules that save time

- Run ffmpeg encodes one at a time; several at once can crash a laptop.
- Stills first, always: a full render is minutes, a still pass is seconds.
- Re-voicing one line: delete `vo/l<n>.mp3` and `.json`, run `voice.py` again (other lines are kept).
- A sign that only half shows in a close-up is worse than no sign: hide it for that shot.

## Files

- `scripts/blocky_kit.py`: the kit (textures, cubes, characters, pixel text, render setup).
- `scripts/scene_template.py`: the helpers every scene uses (characters, poses, signs, lights,
  cameras, shot cuts, day/night/room/underwater looks, safe-zone check) and one placeholder shot.
- `scripts/voice.py`, `scripts/vo_build.py`: voice track and word timings.
- `scripts/captions.py`: caption overlay, bleep track, final encodes.
- `scripts/finish.sh`: frames to finished videos, music optional.
