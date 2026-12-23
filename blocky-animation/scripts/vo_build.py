"""Tight voice track from per-line ElevenLabs takes.

    python3 vo_build.py <episode dir> [--tempo 1.12] [--gap 0.12] [--line-gap 0.08]

Reads <dir>/vo/l<n>.mp3 + l<n>.json (with-timestamps alignment). Every pause inside a line
longer than --gap is cut down to --gap, then the whole line is sped up by --tempo. Lines are
laid end to end with --line-gap between them. Writes vo/voice.wav, vo/words.json (every word
with its time in the final track, for captions) and vo/timing.json (line starts = shot starts).
"""
import argparse
import json
import os
import re
import subprocess

ap = argparse.ArgumentParser()
ap.add_argument("dir")
ap.add_argument("--tempo", type=float, default=1.12)
ap.add_argument("--gap", type=float, default=0.12)
ap.add_argument("--line-gap", type=float, default=0.08)
ap.add_argument("--lead", type=float, default=0.1)
ap.add_argument("--pad", type=float, default=0.06, help="kept around each cut")
ap.add_argument("--edge", type=float, default=0.06, help="kept before the first and after the last word of a line")
ap.add_argument("--no-silence", dest="silence", action="store_false", help="cut on the ElevenLabs alignment (clips words: v3 timings run late)")
ap.add_argument("--keep", default="", help="comma list of line numbers to leave uncut (bad alignment)")
a = ap.parse_args()
KEEP = {int(x) for x in a.keep.split(",") if x}
V = os.path.join(a.dir, "vo")
n = len([f for f in os.listdir(V) if re.fullmatch(r"l\d+\.mp3", f)])

words_out, starts, t = [], [], a.lead
for i in range(1, n + 1):
    al = json.load(open(f"{V}/l{i}.json"))
    ch, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    text = "".join(ch)
    k0 = text.index("]") + 2 if text.startswith("[") else 0
    words = [(st[k0 + m.start()], en[k0 + m.end() - 1], m.group(0)) for m in re.finditer(r"\S+", text[k0:])]
    # speech segments: words joined while the pause between them is short
    segs, cur = [], [words[0][0], words[0][1]]
    for (s, e, _), (ps, pe, _) in zip(words[1:], words[:-1]):
        if s - pe > a.gap:
            segs.append(cur)
            cur = [s, e]
        else:
            cur[1] = e
    segs.append(cur)
    if i in KEEP:
        segs = [[0.0, max(words[-1][1], float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"{V}/l{i}.mp3"])) - 0.05)]]
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"{V}/l{i}.mp3"]))
    if a.silence and i not in KEEP:
        log = subprocess.run(["ffmpeg", "-i", f"{V}/l{i}.mp3", "-af", f"silencedetect=n=-40dB:d={a.gap}", "-f", "null", "-"], capture_output=True, text=True).stderr
        ss = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", log)]
        se = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", log)] + [dur] * 9
        speech, t0 = [], 0.0
        for a0, a1 in zip(ss, se):
            if a0 > t0 + 0.01:
                speech.append([t0, a0])
            t0 = a1
        if t0 < dur - 0.01:
            speech.append([t0, dur])
        segs = speech or [[0.0, dur]]
        # alignment from v3 runs late after a tag: snap each word that follows a pause to the measured onset
        onsets = [sp[0] for sp in segs]
        fixed, used = [], set()
        for k, (ws, we, w) in enumerate(words):
            near = [o for o in onsets if abs(o - ws) < 0.5 and (not fixed or o > fixed[-1][0] + 0.08) and o not in used]
            if k == 0:
                ws = onsets[0]; used.add(ws)
            elif near and (ws - words[k - 1][1]) > 0.04:
                ws = min(near, key=lambda o: abs(o - ws)); used.add(ws)
            fixed.append((ws, max(we, ws + 0.05), w))
        for k in range(len(fixed) - 1):
            if fixed[k][1] > fixed[k + 1][0]:
                fixed[k] = (fixed[k][0], fixed[k + 1][0], fixed[k][2])
        words = fixed
    segs = [(max(0, s - (a.edge if j == 0 else a.pad)), min(dur, e + (a.edge if j == len(segs) - 1 else a.pad))) for j, (s, e) in enumerate(segs)]
    # map an original time to the cut timeline (before tempo)
    offs, acc = [], 0.0
    for j, (s, e) in enumerate(segs):
        offs.append(acc - s)
        acc += (e - s) + (a.gap if j < len(segs) - 1 else 0)
    cut_len = acc

    def remap(x):
        for (s, e), o in zip(segs, offs):
            if x <= e:
                return max(x, s) + o
        return segs[-1][1] + offs[-1]
    # build the cut audio with silence between segments, then tempo
    parts = "".join(f"[0]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS[s{j}];" for j, (s, e) in enumerate(segs))
    sil = "".join(f"anullsrc=r=44100:cl=mono,atrim=0:{a.gap},asetpts=PTS-STARTPTS[g{j}];" for j in range(len(segs) - 1))
    order = "".join(f"[s{j}]" + (f"[g{j}]" if j < len(segs) - 1 else "") for j in range(len(segs)))
    cnt = 2 * len(segs) - 1
    filt = (f"[0]aresample=44100,aformat=channel_layouts=mono,asplit={len(segs)}" + "".join(f"[i{j}]" for j in range(len(segs))) + ";"
            + "".join(f"[i{j}]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS[s{j}];" for j, (s, e) in enumerate(segs))
            + sil + order + f"concat=n={cnt}:v=0:a=1,atempo={a.tempo}[o]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{V}/l{i}.mp3", "-filter_complex", filt, "-map", "[o]",
                    "-ar", "44100", "-ac", "1", f"{V}/t{i}.wav"], check=True)
    starts.append(round(t, 3))
    for s, e, w in words:
        words_out.append({"t0": round(t + remap(s) / a.tempo, 3), "t1": round(t + remap(e) / a.tempo, 3), "w": w, "line": i})
    t += cut_len / a.tempo + a.line_gap

end = round(t + 0.5, 2)
ins = sum([["-i", f"{V}/t{i}.wav"] for i in range(1, n + 1)], [])
flt = ";".join(f"[{i}]adelay={int(s * 1000)}:all=1[a{i}]" for i, s in enumerate(starts)) + ";" + "".join(f"[a{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,apad=whole_dur={end}[o]"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", flt, "-map", "[o]", "-ar", "44100", f"{V}/voice.wav"], check=True)
json.dump(words_out, open(f"{V}/words.json", "w"), indent=0)
json.dump({"line_starts": starts, "shots": [0] + starts[1:] + [end], "tempo": a.tempo, "gap": a.gap}, open(f"{V}/timing.json", "w"))
print("length", end, "line starts", starts)
