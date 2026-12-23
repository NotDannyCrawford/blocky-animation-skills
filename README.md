# Blocky animation skills

Two Claude Code skills for short vertical (9:16) narrated videos with blocky, cube-built characters.
Everything on screen is drawn in code: no game assets.

| Skill | Renders with | Needs |
| --- | --- | --- |
| [`blocky-animation`](blocky-animation/SKILL.md) | Blender (EEVEE) | Blender, ffmpeg, Python + Pillow |
| [`blocky-animation-lite`](blocky-animation-lite/SKILL.md) | its own small Python 3D renderer | ffmpeg, Python + Pillow + numpy |

Both do the same job: script, AI voice (ElevenLabs), one shot per line, word-timed captions,
a bleeped copy, and optional background music.

## Install

Copy a skill folder into `~/.claude/skills/`:

```bash
git clone https://github.com/NotDannyCrawford/blocky-animation-skills
cp -r blocky-animation-skills/blocky-animation ~/.claude/skills/        # needs Blender
cp -r blocky-animation-skills/blocky-animation-lite ~/.claude/skills/   # no Blender
```

Then ask Claude Code for a blocky animation. On first use it checks the setup and lists anything missing.

The voice step needs your own ElevenLabs key in a `.env` file (`ELEVENLABS_API_KEY=...`) next to
your episode folders. Never commit it.

## License

MIT
