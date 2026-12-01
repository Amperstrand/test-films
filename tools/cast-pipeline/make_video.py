#!/usr/bin/python3
"""make_video.py — render the Glass of Water video.

Terminal-demo-videos pipeline (deterministic): transcript -> casts
(cards + live segments) -> agg GIFs -> ffmpeg H.264 with burned
captions + provenance corner tags -> concat -> out/video.mp4.

The live segments' TEXT is captured from the real demo run
(water_demo.py -> out/transcript.jsonl); display pacing is re-timed
for readability (noted in provenance.json). Cards are synthetic and
tagged as such. SMOKE=1 renders a seconds-long cut to validate the
whole chain.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
TMP = OUT / "tmp"
COLS, ROWS = 100, 30
SMOKE = os.environ.get("SMOKE") == "1"

TMP.mkdir(parents=True, exist_ok=True)


def sh(*args, **kw):
    r = subprocess.run(list(args), capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print(f"FAILED: {' '.join(args[:3])}…\n{r.stderr[-600:]}", flush=True)
        raise SystemExit(1)
    return r


def find_font():
    for pat in ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"):
        if Path(pat).exists():
            return pat
    hits = sorted(Path("/usr/share/fonts").rglob("*Mono*.ttf"))
    if hits:
        return str(hits[0])
    raise SystemExit("no monospace ttf found for drawtext")


FONT = find_font()


# --- cast writing (asciinema v2; CRLF event lines, time first) --------
class Cast:
    def __init__(self, name):
        self.path = TMP / f"{name}.cast"
        self.rows = []
        self.t = 0.0

    def wait(self, dt):
        self.t += dt

    def out(self, text, dt=0.0):
        self.t += dt
        self.rows.append([round(self.t, 3), "o", text])

    def write(self):
        lines = ['{"version": 2, "width": %d, "height": %d}' % (COLS, ROWS)]
        lines += [json.dumps(r) for r in self.rows]
        self.path.write_bytes(("\r\n".join(lines) + "\r\n").encode())
        return self.path


def center(line, width=COLS):
    if not line.strip():
        return ""
    return " " * max(0, (width - len(line)) // 2) + line


def card_cast(name, title, body, hold=4.0):
    """Clear screen, print a centered card, hold."""
    c = Cast(name)
    scale = 0.05 if SMOKE else 1.0
    c.out("\x1b[2J\x1b[H", 0.2)
    c.out("\r\n" * 4, 0.4)
    for ln in title:
        c.out(center(ln) + "\r\n", 0.9 * scale)
    c.out("\r\n", 0.5)
    for ln in body:
        c.out(center(ln) + "\r\n", 0.65 * scale)
    c.wait(hold * scale)
    return c


def live_cast(name, rows, phase):
    """Re-time real captured lines for readability. Long lines wrap
    to 92 cols (right-edge clip fix); every actor banner clears the
    screen so content never scrolls under the caption band."""
    c = Cast(name)
    scale = 0.05 if SMOKE else 1.0
    prev_ts = rows[0][1] if rows else 0.0
    phase_line = {
        "live-happy": "— the happy glass: real escrow, live —",
        "live-dispute": "— the bad glass: one flipped fact —",
    }.get(phase, "")
    if phase_line:
        c.out("\x1b[2J\x1b[H", 0.2)
        c.out(center(phase_line) + "\r\n", 0.8)
        c.out("\r\n", 0.3)
    for phase_, ts, line in rows:
        if phase_ != phase:
            continue
        real_dt = max(0.0, ts - prev_ts)
        prev_ts = ts
        # new scene: clear the terminal so we never scroll
        if line.startswith("=" * 10):
            c.out("\x1b[2J\x1b[H", 0.35)
        if not line.strip():
            dt = 0.12
        else:
            dt = min(2.8, 0.032 * len(line) + 0.38)
        for i, wl in enumerate(textwrap.wrap(line, width=92,
                                             subsequent_indent="    ")
                               or [""]):
            c.out(wl + "\r\n", max(real_dt, dt) * scale if i == 0
                  else 0.25 * scale)
    c.wait(1.2 * scale)
    return c


# --- render one cast -> gif -> mp4 with caption + provenance tag -------
def render_segment(cast_path, caption, tag, dur_hint, out_name):
    gif = TMP / f"{out_name}.gif"
    sh("agg", "--cols", str(COLS), "--rows", str(ROWS),
       str(cast_path), str(gif))
    # captions/tags go through textfiles: commas/colons inside drawtext
    # text= break ffmpeg's filter parser (frame check caught it)
    cap_file = TMP / f"{out_name}.caption.txt"
    cap_file.write_text(caption)
    tag_file = TMP / f"{out_name}.tag.txt"
    tag_file.write_text(tag)
    mp4 = TMP / f"{out_name}.mp4"
    vf = [
        "fps=12",
        "scale=1600:-2:flags=lanczos",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2",
        f"drawtext=fontfile={FONT}:textfile={tag_file}:fontsize=26:"
        "fontcolor=white:box=1:boxcolor=0x222222@0.85:boxborderw=10:"
        "x=w-tw-24:y=22",
        f"drawtext=fontfile={FONT}:textfile={cap_file}:fontsize=30:"
        "fontcolor=white:box=1:boxcolor=black@0.70:boxborderw=14:"
        "x=(w-text_w)/2:y=h-th-46",
    ]
    sh("ffmpeg", "-y", "-i", str(gif), "-vf", ",".join(vf),
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "12",
       str(mp4))
    return mp4


def main():
    transcript = [json.loads(l) for l in
                  (OUT / "transcript.jsonl").read_text().splitlines() if l]
    phases = [p for _, _, p in [(0, 0, r[0]) for r in transcript]]
    live_phases = [p for p in dict.fromkeys(r[0] for r in transcript)
                   if p.startswith("live-")]

    segs = []  # (cast_path, caption, tag, out_name)
    segs.append((card_cast(
        "card-1",
        ["A GLASS OF WATER,",
         "THREE KEYS, AND A REFEREE"],
        ["how consumers post binding offers",
         "instead of hunting for deals",
         "",
         "Amperstrand"]).write(),
        "binding offers, not deal hunting", "SYNTHETIC CARD", "card1"))
    segs.append((card_cast(
        "card-2",
        ["THE CAST"],
        ["ALICE wants water on her terms — trusts no one",
         "BOB wants payment he cannot be cheated out of",
         "CHARLIE referees — only when they argue",
         "THE REGISTER signs what it actually dispensed"]).write(),
        "why each of them plays", "SYNTHETIC CARD", "card2"))
    segs.append((card_cast(
        "card-3",
        ["THE MECHANISM"],
        ["THE BOX — 500 sats, three keyholes",
         "two of three keys open it — or one key + the code",
         "THE TIMER — no delivery? the money returns to Alice",
         "THE ENVELOPE — the referee's code, fingerprinted",
         "before the box was ever locked"]).write(),
        "two of three keys — or one key plus the code",
        "SYNTHETIC CARD", "card3"))

    caps = {"live-happy": "live: real 2-of-3 escrow lock, real verdict",
            "live-dispute": "live: the reject, and the timer refund"}
    for ph in live_phases:
        name = "live-" + ph.split("-", 1)[1]
        segs.append((live_cast(name, transcript, ph).write(),
                     caps.get(ph, ""), "LIVE TOOLING", name))

    segs.append((card_cast(
        "card-4",
        ["WHAT JUST HAPPENED"],
        ["Alice paid only on proof of delivery",
         "Bob collected without trusting her card",
         "Charlie worked for milliseconds — stole nothing",
         "the register was honest by construction"]).write(),
        "proof of delivery, guaranteed payment",
        "SYNTHETIC CARD", "card4"))
    segs.append((card_cast(
        "card-5",
        ["WHAT IS REAL HERE"],
        ["REAL: escrow math, preimage settle, refund, verdicts",
         "STAND-INS: nostr publication, key signing (hmac)",
         "one machine plays all roles — local test mint",
         "",
         "Amperstrand/bidbook  ·  Amperstrand/cashu-audit"]).write(),
        "scoped claims — see video description", "SYNTHETIC CARD",
        "card5"))

    if SMOKE:
        segs = segs[:1] + segs[3:4] + segs[-1:]

    rendered = []
    for cast_path, caption, tag, out_name in segs:
        print(f"render {out_name}…", flush=True)
        rendered.append(render_segment(cast_path, caption, tag,
                                       0, out_name))

    lst = TMP / "concat.txt"
    lst.write_text("\n".join(f"file '{p}'" for p in rendered) + "\n")
    final = OUT / ("video-smoke.mp4" if SMOKE else "video.mp4")
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
       "-c", "copy", str(final))
    dur = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries",
                          "format=duration", "-of", "csv=p=0", str(final)],
                         capture_output=True, text=True).stdout.strip()
    size = final.stat().st_size
    print(f"DONE {final} dur={float(dur):.1f}s size={size/1e6:.1f}MB",
          flush=True)


if __name__ == "__main__":
    main()
