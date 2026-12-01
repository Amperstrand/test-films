# The cast pipeline (from the bidbook glass-of-water film)

The second tool family in this repo: films rendered from
asciinema CASTS (scripted terminal transcripts) rather than
screen-recorded chrome. Added 2026-12-01, extracted from
Amperstrand/bidbook's 13-minute standing-bid explainer —
five runnable drivers, one film. Complements
tools/narrate-film.sh (which narrates a RECORDED film; this
family renders from casts and narrates in the same pass).

## The pieces

- `tools/cast-pipeline/make_video.py` — the v1 renderer: casts →
  per-scene PNG frames (via agg), textfile captions, ffmpeg
  concat. Simple, no audio.
- `tools/cast-pipeline/make_video_v2.py` — the audio-aware
  renderer: narration bank (per-segment mp3s + durations.json) →
  scene timelines driven by REAL audio lengths; captions
  wrap-to-width; TRANSCRIPT env param to point at any cast
  JSONL; provenance tags burned into the film's last frames.

## The conventions (earned, keep them)

1. **Frozen expectations before the first run** — the drivers
   commit their expected assertions before the camera ever
   rolls; the film then documents a passing suite.
2. **Frame verification after every render** — extract frames
   at scene boundaries (ffmpeg -ss … frames.png) and EYEBALL
   them before shipping; a film that renders is not a film that
   reads.
3. **Narration as a bank, not a stream** — synthesize
   per-segment mp3s first (edge-tts works; voice
   en-US-AriaNeural, rate -8%), measure their real durations,
   THEN build scene timelines from the measurements. Never
   schedule scenes around guessed lengths.
4. **Clear-per-scene** — each scene starts from a cleared
   terminal; captions are textfiles wrapped to terminal width,
   never overflow.
5. **Transcripts are the source** — the cast JSONL (with
   timestamps and typed lines) is the film's source of truth;
   re-rendering with a different transcript is a TRANSCRIPT
   env change, not a code change.
6. **Provenance in the film** — the last frames burn in what
   produced it (repo, commit, transcript hashes, render date).
7. **Output lives with its project** — this repo holds the
   TOOLING only; every film's final mp4, casts, and narration
   bank live in the project the film documents (the rule from
   the org consolidation 2026-12-01: videos belong to their
   projects; the video tooling belongs to the video project).

## Dependencies

agg (asciinema gif renderer) + ffmpeg + a venv with edge-tts;
python3 stdlib otherwise.
