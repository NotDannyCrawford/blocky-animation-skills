"""Captions, bleep track and final encodes for one episode.
Yellow active word, up to 3 words a chunk, inside x 160-920, each chunk held until the next one starts.
Every ffmpeg run waits until no other ffmpeg is running (parallel encodes can crash a laptop).

    python3 captions.py <episode dir>

    python3 mahomes-cutlets/captions.py mahomes-cutlets/b

Word-timed captions + PARODY tag as a transparent overlay, then the final mixes.

    python3 caption_overlay.py <episode dir>

Reads vo/l*.json (ElevenLabs alignment), vo/timing.json, lines.json, picture.mp4, vo/voice.wav.
If vo/words.json exists (final-track word times from voice/vo_build.py) it is used instead of
vo/l*.json and the tempo, which only apply to the older per-line alignment.
Writes final.mp4 (voice uncensored) and final-bleeped.mp4. On screen, swears are starred
either way (f*cking), which platforms read as less explicit than the spelled word.
"""
import json
import os
import re
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont

D = sys.argv[1]
TEMPO = 1.08
W, H = 1080, 1920
IMPACT = next((f for f in ("/System/Library/Fonts/Supplemental/Impact.ttf", "C:/Windows/Fonts/impact.ttf", "/usr/share/fonts/truetype/msttcorefonts/Impact.ttf") if os.path.exists(f)), None)
FONT = ImageFont.truetype(IMPACT, 96) if IMPACT else ImageFont.load_default()
SWEAR = re.compile(r"(?i)\b(motherfuck\w*|fuck\w*|shit\w*)")


def star(w):
    w = re.sub(r"(?i)(f)u(ck)", r"\1*\2", w)
    return re.sub(r"(?i)(sh)i(t)", r"\1*\2", w)


timing = json.load(open(f"{D}/vo/timing.json"))
words = []  # (start, end, text, swear)
WORDS_JSON = f"{D}/vo/words.json"
if os.path.exists(WORDS_JSON):
    # words.json mode: every word already carries its time in the final track (voice/vo_build.py).
    # Audio tags like "[angry][fast-paced]" survive as tokens such as "fast-paced]": drop them.
    for w in json.load(open(WORDS_JSON)):
        if w["w"].startswith("[") or w["w"].endswith("]"):
            continue
        words.append((w["t0"], w["t1"], w["w"], bool(SWEAR.search(w["w"]))))
for i, ls in enumerate([] if words else timing["line_starts"]):
    a = json.load(open(f"{D}/vo/l{i + 1}.json"))
    chars, st, en = a["characters"], a["character_start_times_seconds"], a["character_end_times_seconds"]
    text = "".join(chars)
    k0 = text.index("]") + 2
    base = st[k0]
    for m in re.finditer(r"\S+", text[k0:]):
        s, e = k0 + m.start(), k0 + m.end() - 1
        words.append((ls + (st[s] - base) / TEMPO, ls + (en[e] - base) / TEMPO, m.group(0), bool(SWEAR.search(m.group(0)))))

# chunks of up to 3 words, never across a sentence end
chunks, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) == 3 or w[2][-1] in ".?!":
        chunks.append(cur)
        cur = []
if cur:
    chunks.append(cur)


SAFE_L, SAFE_R = 160, 920  # centred on the frame, narrow enough to clear the right-hand buttons
SAFE_W = SAFE_R - SAFE_L


def frame(chunk, active):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # safe zone for TikTok + Reels: clear of the top tabs, the right-hand buttons and the bottom caption
    if chunk:
        texts = [star(w[2]).upper() for w in chunk]
        size = 96
        while True:
            font = ImageFont.truetype(IMPACT, size) if IMPACT else ImageFont.load_default(size)
            sizes = [d.textlength(t + " ", font=font) for t in texts]
            if sum(sizes) - d.textlength(" ", font=font) <= SAFE_W or size <= 60:
                break
            size -= 4
        total = sum(sizes) - d.textlength(" ", font=font)
        x = SAFE_L + (SAFE_W - total) / 2
        for j, t in enumerate(texts):
            col = "#FFE14A" if j == active else "white"
            d.text((x, 1250), t, font=font, fill=col, stroke_width=max(6, size // 11), stroke_fill="black")
            x += sizes[j]
    return im


os.makedirs(f"{D}/cap", exist_ok=True)
events = [(0.0, None, -1)]
for n, c in enumerate(chunks):
    for j, w in enumerate(c):
        events.append((w[0], c, j))
    nxt = chunks[n + 1][0][0] if n + 1 < len(chunks) else None
    if nxt is None:  # each chunk stays up until the next one; blank only after the last
        events.append((c[-1][1] + 0.25, None, -1))
events.sort(key=lambda e: e[0])
end = timing["shots"][-1]
lst = []
for n, (t, c, j) in enumerate(events):
    p = f"{D}/cap/c{n:04d}.png"
    frame(c, j).save(p)
    t1 = events[n + 1][0] if n + 1 < len(events) else end
    if t1 > t:
        lst.append(f"file '{os.path.abspath(p)}'\nduration {t1 - t:.3f}")
lst.append(f"file '{os.path.abspath(p)}'")
open(f"{D}/cap/list.txt", "w").write("\n".join(lst) + "\n")

def wait_ffmpeg():
    while subprocess.run(["pgrep", "-x", "ffmpeg"], capture_output=True).returncode == 0:
        time.sleep(5)


# bleep track: a 1 kHz tone over every swear, voice ducked under it
wait_ffmpeg()
sw = [(w[0], w[1]) for w in words if w[3]]
duck = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in sw)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{D}/vo/voice.wav", "-f", "lavfi", "-i", f"sine=f=1000:d={end}",
                "-filter_complex", f"[0]volume='if({duck},0,1)':eval=frame[v];[1]volume='if({duck},0.25,0)':eval=frame[b];[v][b]amix=inputs=2:normalize=0[o]",
                "-map", "[o]", f"{D}/vo/voice-bleeped.wav"], check=True)

for name, voice in (("final.mp4", "voice.wav"), ("final-bleeped.mp4", "voice-bleeped.wav")):
    wait_ffmpeg()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{D}/picture.mp4", "-f", "concat", "-safe", "0", "-i", f"{D}/cap/list.txt",
                    "-i", f"{D}/vo/{voice}", "-filter_complex", "[1]format=rgba[c];[0][c]overlay=0:0:shortest=1[v]",
                    "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-color_range", "tv", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", "-shortest", f"{D}/{name}"], check=True)
    print("wrote", name)
