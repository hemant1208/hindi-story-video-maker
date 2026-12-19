#!/usr/bin/env python3
"""Build a narrated Hindi story video from audio chunks and still images.

Input layout (a project folder):
    audio/chunks.json   [{"id", "title", "file", "sentences", "duration"}, ...]
    img/scene01.jpg ... scene images (any number; reused across chunks)

Output: a 1920x1080 MP4 with slow zoom on each scene, crossfades,
burned-in Hindi (Devanagari) subtitles, chapter title cards, and a low
background drone ducked under the narration with sidechain compression,
so the voice stays clearly audible.

Requires ffmpeg on PATH and a Devanagari font (e.g. Noto Sans Devanagari).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

PAUSE = 0.9          # silence between narration chunks, seconds
FPS = 30
XFADE = 0.8          # crossfade between scenes, seconds
SCENES_PER_CHUNK = 2


def ts(x: float) -> str:
    h = int(x // 3600)
    m = int(x % 3600 // 60)
    s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def load_chunks(base: Path) -> list:
    meta = json.loads((base / "audio" / "chunks.json").read_text(encoding="utf-8"))
    for c in meta:
        p = Path(c["file"])
        if not p.is_absolute():
            c["file"] = str(base / p)
    return meta


def plan(base: Path, meta: list):
    scenes = sorted((base / "img").glob("scene*.jpg"))
    if not scenes:
        sys.exit(f"No img/scene*.jpg images found in {base}")
    t = 0.0
    segments, ass_events, chapters = [], [], []
    for ci, c in enumerate(meta):
        chapters.append((t, c["title"]))
        picks = [scenes[(ci * SCENES_PER_CHUNK + k) % len(scenes)]
                 for k in range(SCENES_PER_CHUNK)]
        seg_dur = c["duration"] / len(picks)
        for sc in picks:
            segments.append((sc, seg_dur, len(segments) % 2 == 0))
        sents = c["sentences"]
        total_chars = sum(len(s) for s in sents) or 1
        ct = t
        for i, s in enumerate(sents):
            d = c["duration"] * len(s) / total_chars
            # First sentence of a middle chunk doubles as its title card.
            style = "Title" if i == 0 and 0 < ci < len(meta) - 1 else "Caption"
            text = c["title"] if style == "Title" else s
            ass_events.append((ct, ct + (max(d, 2.5) if style == "Title" else d),
                               style, text))
            ct += d
        t += c["duration"] + PAUSE
    return segments, ass_events, chapters, t - PAUSE


def write_subs(base: Path, ass_events) -> Path:
    ass = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Noto Sans Devanagari,52,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,3,2,2,140,140,64,1
Style: Title,Noto Serif Devanagari,84,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,4,3,5,120,120,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    for a, b, style, txt in ass_events:
        txt = txt.replace("\n", " ")
        if style == "Title":
            txt = "{\\fad(400,400)}" + txt
        ass += f"Dialogue: 0,{ts(a)},{ts(b)},{style},,0,0,0,,{txt}\n"
    out = base / "subs.ass"
    out.write_text(ass, encoding="utf-8")
    return out


def render(base: Path, meta, segments, total: float, subs: Path, output: Path):
    inputs, filters = [], []
    for i, (sc, dur, zin) in enumerate(segments):
        inputs += ["-loop", "1", "-t", f"{dur + 1:.2f}", "-i", str(sc)]
        frames = int((dur + 1) * FPS)
        zoom = (f"min(1+0.10*on/{frames},1.10)" if zin
                else f"max(1.10-0.10*on/{frames},1.0)")
        zp = (f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={frames}:s=1920x1080:fps={FPS}")
        filters.append(f"[{i}:v]scale=2560:1440,{zp},"
                       f"eq=brightness=-0.06:saturation=0.85,setsar=1[v{i}]")
    prev, offset = "v0", segments[0][1] - XFADE
    for i in range(1, len(segments)):
        filters.append(f"[{prev}][v{i}]xfade=transition=fade:"
                       f"duration={XFADE}:offset={offset:.2f}[x{i}]")
        offset += segments[i][1] - XFADE
        prev = f"x{i}"
    filters.append(f"[{prev}]trim=0:{total:.2f},subtitles={subs}[vout]")

    ainputs, afilters = [], []
    for i, c in enumerate(meta):
        ainputs += ["-i", c["file"]]
    n = len(meta)
    for i in range(n):
        pad = PAUSE if i < n - 1 else 0.3
        afilters.append(f"[{len(segments) + i}:a]aresample=48000,"
                        f"apad=pad_dur={pad}[a{i}]")
    afilters.append("".join(f"[a{i}]" for i in range(n)) +
                    f"concat=n={n}:v=0:a=1,volume=1.15[voice]")
    # Low drone, sidechain-ducked so narration stays clear.
    afilters.append(f"sine=frequency=55:duration={total:.2f},volume=0.5[dr1]")
    afilters.append(f"sine=frequency=82.41:duration={total:.2f},volume=0.32[dr2]")
    afilters.append(f"sine=frequency=110:duration={total:.2f},volume=0.18[dr3]")
    afilters.append("[dr1][dr2][dr3]amix=inputs=3:normalize=0,lowpass=f=300,"
                    "tremolo=f=0.1:d=0.5,afade=t=in:d=3,"
                    f"afade=t=out:st={total - 4:.2f}:d=4,volume=0.055[musicraw]")
    afilters.append("[voice]asplit=2[vmix][vkey]")
    afilters.append("[musicraw][vkey]sidechaincompress=threshold=0.015:"
                    "ratio=10:attack=150:release=900:makeup=1[music]")
    afilters.append("[vmix][music]amix=inputs=2:normalize=0:duration=first,"
                    "alimiter=limit=0.95[aout]")

    cmd = (["ffmpeg", "-y"] + inputs + ainputs +
           ["-filter_complex", ";".join(filters + afilters),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "26",
            "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", str(output)])
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stderr[-2000:])
    return r.returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", help="project folder with audio/ and img/")
    ap.add_argument("-o", "--output", default=None, help="output MP4 path")
    ap.add_argument("--dry-run", action="store_true",
                    help="write subs.ass + timeline.json and print the plan only")
    args = ap.parse_args()

    base = Path(args.project).expanduser().resolve()
    meta = load_chunks(base)
    segments, ass_events, chapters, total = plan(base, meta)
    subs = write_subs(base, ass_events)
    (base / "timeline.json").write_text(
        json.dumps({"total": total, "chapters": chapters}, ensure_ascii=False),
        encoding="utf-8")
    print(f"chunks={len(meta)} segments={len(segments)} "
          f"duration={total:.1f}s subtitles={subs}")
    if args.dry_run:
        return
    output = Path(args.output) if args.output else base / "output.mp4"
    sys.exit(render(base, meta, segments, total, subs, output))


if __name__ == "__main__":
    main()
