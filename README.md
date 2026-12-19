# Hindi Story Video Maker

Turn a Hindi story script into a narrated YouTube video — voiceover chunks,
cinematic stills, burned-in Devanagari subtitles, chapter title cards and
background music kept low under a clear voice. Built for Hindi creators who
don't have a production setup; used daily for the
[12 Baje Ki Kahani](https://www.youtube.com/@12BajeKiKahaniOfficial) channel.

## How it works

1. Split your script into narration chunks and record / generate one audio
   file per chunk.
2. Describe the chunks in `audio/chunks.json` (see `examples/chunks.json`):
   each entry has an `id`, a chapter `title`, the audio `file`, the chunk's
   `sentences` (used for subtitle timing) and its `duration` in seconds.
3. Put scene images in `img/` as `scene01.jpg`, `scene02.jpg`, …
4. Render:

```bash
python3 build_video.py path/to/project -o story.mp4
python3 build_video.py path/to/project --dry-run   # subtitles + timeline only
```

The render is 1920×1080 at 30 fps: slow zoom on every scene, crossfades,
subtitle timing proportional to sentence length, and a low drone that ducks
under the narration (sidechain compression) so the story stays easy to hear.

## Requirements

- Python 3.9+
- `ffmpeg` on PATH
- A Devanagari font, e.g. Noto Sans / Noto Serif Devanagari

## Roadmap

- Script-to-chunks helper (split a Hindi script, estimate timings)
- Thumbnail generation from a title + scene image
- YouTube metadata (title, description, chapters, tags) from the timeline
