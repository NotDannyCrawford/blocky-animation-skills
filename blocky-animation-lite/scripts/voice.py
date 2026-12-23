"""Voice an episode with ElevenLabs, one take per script line, then build the tight track.

    python3 voice.py <episode dir> [--voice <voice id>] [--tag "[annoyed]"] [--tempo 1.15]

Reads the last column of every numbered row in <episode dir>/script.md. Writes <dir>/vo/l<n>.mp3
and l<n>.json (word alignment), then runs vo_build.py, which writes vo/voice.wav, vo/words.json and
vo/timing.json. Lines already voiced are not voiced again (delete vo/l<n>.* to redo one).

The key is read from the ELEVENLABS_API_KEY environment variable or a .env file in the episode's
parent folder. It is never printed.
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("dir")
ap.add_argument("--voice", default="pNInz6obpgDQGcFmaJgB", help="ElevenLabs voice id (default: Adam)")
ap.add_argument("--tag", default="[annoyed]", help="eleven_v3 audio tag put before every line")
ap.add_argument("--tempo", default="1.15")
ap.add_argument("--model", default="eleven_v3")
a = ap.parse_args()
D = os.path.abspath(a.dir)


def key():
    if os.environ.get("ELEVENLABS_API_KEY"):
        return os.environ["ELEVENLABS_API_KEY"].strip()
    for env in (os.path.join(os.path.dirname(D), ".env"), os.path.join(D, ".env")):
        if os.path.exists(env):
            m = re.search(r"^\s*ELEVENLABS_API_KEY\s*=\s*[\"']?([^\"'\s]+)", open(env).read(), re.M)
            if m:
                return m.group(1)
    sys.exit("No ElevenLabs key: set ELEVENLABS_API_KEY or put ELEVENLABS_API_KEY=... in a .env file.")


rows = [l for l in open(os.path.join(D, "script.md")) if re.match(r"\|\s*\d+[a-z]?\s*\|", l)]
lines = [r.strip().strip("|").split("|")[-1].strip() for r in rows]
V = os.path.join(D, "vo")
os.makedirs(V, exist_ok=True)
K = None
for i, text in enumerate(lines, 1):
    if os.path.exists(f"{V}/l{i}.mp3"):
        continue
    K = K or key()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{a.voice}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps({"text": f"{a.tag} {text}".strip(), "model_id": a.model}).encode(),
        headers={"xi-api-key": K, "content-type": "application/json"})
    j = json.load(urllib.request.urlopen(req))
    open(f"{V}/l{i}.mp3", "wb").write(base64.b64decode(j["audio_base64"]))
    json.dump(j.get("alignment") or j.get("normalized_alignment"), open(f"{V}/l{i}.json", "w"))
    print("voiced line", i)

subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vo_build.py"), D, "--tempo", a.tempo], check=True)
