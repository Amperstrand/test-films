#!/usr/bin/python3
"""make_video_v2.py — the Standing-Bid Ladder video (storyboard v2).

Same pipeline as make_video.py (casts -> agg -> ffmpeg -> concat)
with TWO additions:
  - two-act transcript (out/transcript2.jsonl from water_demo_v2.py,
    phases act1-* / act2-happy / act2-dispute)
  - VOICE-OVER: each segment's cast is extended to at least its
    narration mp3 duration (out/narration/Nxx.mp3) and the audio is
    muxed in (aac). Captions still burned for silent viewing.

SMOKE=1 renders a seconds-long chain check. FRAMECHECK=1 extracts
frames at card times + mid-segment into out/frames2/ after render.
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
TMP = OUT / "tmp2"
NARR = OUT / "narration"
COLS, ROWS = 100, 30
SMOKE = os.environ.get("SMOKE") == "1"
FRAMECHECK = os.environ.get("FRAMECHECK") == "1"

TMP.mkdir(parents=True, exist_ok=True)
NARR_DUR = json.loads((NARR / "durations.json").read_text())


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

    @property
    def duration(self):
        return self.t


def center(line, width=COLS):
    if not line.strip():
        return ""
    return " " * max(0, (width - len(line)) // 2) + line


def card_cast(name, title, body, min_dur=0.0):
    c = Cast(name)
    scale = 0.05 if SMOKE else 1.0
    c.out("\x1b[2J\x1b[H", 0.2)
    c.out("\r\n" * 4, 0.4)
    for ln in title:
        c.out(center(ln) + "\r\n", 0.9 * scale)
    c.out("\r\n", 0.5)
    for ln in body:
        c.out(center(ln) + "\r\n", 0.65 * scale)
    c.wait(max(3.0 * scale, min_dur - c.duration))
    return c


def live_cast(name, rows, phases, min_dur=0.0):
    c = Cast(name)
    scale = 0.05 if SMOKE else 1.0
    prev_ts = rows[0][1] if rows else 0.0
    c.out("\x1b[2J\x1b[H", 0.2)
    c.out("\r\n", 0.3)
    for phase_, ts, line in rows:
        if phase_ not in phases:
            continue
        real_dt = max(0.0, ts - prev_ts)
        prev_ts = ts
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
    c.wait(max(1.2 * scale, min_dur - c.duration))
    return c


def render_segment(cast_path, caption, tag, narr_mp3, out_name):
    gif = TMP / f"{out_name}.gif"
    sh("agg", "--cols", str(COLS), "--rows", str(ROWS),
       str(cast_path), str(gif))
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
    cmd = ["ffmpeg", "-y", "-i", str(gif)]
    dur = None
    if narr_mp3:
        cmd += ["-i", str(narr_mp3)]
        cmd += ["-map", "0:v", "-map", "1:a"]
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    else:
        cmd += ["-map", "0:v"]
    cmd += ["-vf", ",".join(vf), "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-r", "12", str(mp4)]
    sh(*cmd)
    return mp4


def seg(cast, caption, tag, narr_id, name):
    narr = NARR / f"{narr_id}.mp3" if narr_id else None
    min_dur = (NARR_DUR[narr_id] + 0.6) if narr_id else 0.0
    if SMOKE and narr_id:
        min_dur = 1.0
    return (cast, caption, tag, narr, name, min_dur)


def main():
    transcript_path = OUT / os.environ.get("TRANSCRIPT", "transcript2.jsonl")
    transcript = [json.loads(l) for l in
                  transcript_path.read_text().splitlines() if l]
    bond_path = OUT / "transcript-bond.jsonl"
    bond_rows = ([json.loads(l) for l in bond_path.read_text().splitlines()
                  if l] if bond_path.exists() else [])

    def phases(*names):
        return set(n for n in names)

    act1a = phases("act1-intent")
    act1b = phases("act1-claim", "act1-accept", "act1-standdown")
    act1c = phases("act1-delivery", "act1-payment", "act1-receipt",
                   "act1-handoff", "act1-fill")
    live_phases = [p for p in dict.fromkeys(r[0] for r in transcript)
                   if p.startswith("act1-")]
    # bucket any unlisted act1 phase into the closest segment
    for p in live_phases:
        if p not in act1a | act1b | act1c:
            act1c.add(p)

    segs = []
    segs.append(seg(card_cast(
        "card-1",
        ["A GLASS OF WATER", "", "from intent to binding offer",
         "", "Amperstrand"],
        []),
        "the standing-bid ladder", "SYNTHETIC CARD", "N01", "card1"))
    segs.append(seg(card_cast(
        "card-2",
        ["THE CAST"],
        ["ALICE wants water — in a talk, trusts no one",
         "BOB runs the water cart",
         "DAVE could fetch water too — he'll stand down",
         "CHARLIE referees — a later rung",
         "THE REGISTER signs what it dispensed"]),
        "why each of them plays", "SYNTHETIC CARD", "N02", "card2"))
    segs.append(seg(live_cast("live-act1a", transcript, act1a),
                    "act 1: the intent — no money locked",
                    "LIVE TOOLING", "N03", "act1a"))
    segs.append(seg(live_cast("live-act1b", transcript, act1b),
                    "the handshake: claim, accept, everyone stands down",
                    "LIVE TOOLING", "N04", "act1b"))
    segs.append(seg(live_cast("live-act1c", transcript, act1c),
                    "delivery, payment at handoff, the fill receipt",
                    "LIVE TOOLING", "N05", "act1c"))
    segs.append(seg(card_cast(
        "card-3",
        ["WHAT IF ALICE WEREN'T", "IN THE ROOM?"],
        ["anonymous — or the item ships",
         "no handoff to sync payment, no reputation",
         "", "the ladder climbs: bond — escrow"]),
        "co-presence is what made the cheap rung safe",
        "SYNTHETIC CARD", "N06", "card3"))
    if bond_rows:
        segs.append(seg(live_cast("live-bond", bond_rows,
                                  phases("bond-lock", "bond-happy",
                                         "bond-abandon", "bond-reclaim")),
                        "the middle rung: a claim deposit — three endings",
                        "LIVE TOOLING", "N06b", "bond"))
    segs.append(seg(card_cast(
        "card-4",
        ["THE TOP RUNG"],
        ["THE BOX — three keyholes, two keys open it",
         "or one key + the code from the sealed envelope",
         "THE TIMER — no delivery? Alice's money returns",
         "the envelope's fingerprint predates the lock"]),
        "two of three keys — or one key plus the code",
        "SYNTHETIC CARD", "N07", "card4"))
    segs.append(seg(live_cast("live-happy", transcript,
                              phases("act2-intro", "act2-happy")),
                    "live: real 2-of-3 escrow lock, real verdict",
                    "LIVE TOOLING", "N08", "act2happy"))
    segs.append(seg(card_cast(
        "card-5",
        ["WHAT JUST HAPPENED"],
        ["Alice paid only on proof of delivery",
         "Bob collected without trusting her card",
         "the referee worked for milliseconds — stole nothing",
         "the register was honest by construction"]),
        "proof of delivery, guaranteed payment",
        "SYNTHETIC CARD", "N09", "card5"))
    segs.append(seg(live_cast("live-dispute", transcript,
                              phases("act2-dispute", "result")),
                    "live: the reject, and the timer refund",
                    "LIVE TOOLING", "N10", "act2dispute"))
    segs.append(seg(card_cast(
        "card-6",
        ["THE LADDER"],
        ["intents — for the co-present, the repeat player",
         "bonds and escrow — for anonymous and remote",
         "", "REAL: escrow math, signatures, verdicts (live run)",
         "STAND-INS: relays; the register is a design",
         "Amperstrand/bidbook · Amperstrand/cashu-audit"]),
        "scoped claims — see the description",
        "SYNTHETIC CARD", "N11", "card6"))

    if SMOKE:
        segs = segs[:1] + segs[2:3] + segs[-1:]

    rendered = []
    for cast, caption, tag, narr, name, min_dur in segs:
        print(f"render {name}…", flush=True)
        cast.wait(max(0.0, min_dur - cast.duration))
        path = cast.write()
        rendered.append(render_segment(path, caption, tag, narr, name))

    lst = TMP / "concat.txt"
    lst.write_text("\n".join(f"file '{p}'" for p in rendered) + "\n")
    final = OUT / ("video2-smoke.mp4" if SMOKE else "video2.mp4")
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
       "-c", "copy", str(final))
    dur = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries",
                          "format=duration", "-of", "csv=p=0", str(final)],
                         capture_output=True, text=True).stdout.strip()
    print(f"DONE {final} dur={float(dur):.1f}s "
          f"size={final.stat().st_size/1e6:.1f}MB", flush=True)

    if FRAMECHECK and not SMOKE:
        fdir = OUT / "frames2"
        fdir.mkdir(exist_ok=True)
        total = float(dur)
        for t in (4, 14, 20, 33, 55, 72, 90, 96, 120, 142, 155, 178):
            if t < total - 1:
                subprocess.run(["ffmpeg", "-y", "-v", "quiet", "-ss",
                                str(t), "-i", str(final), "-frames:v", "1",
                                str(fdir / f"f_{t}.png")])
        print(f"frames -> {fdir}", flush=True)


if __name__ == "__main__":
    main()
