#!/usr/bin/env python3
"""Render demo/demo.mp4 from the REAL recorded terminal sessions.

The video is a genuine replay: every terminal line shown is a verbatim
line from demo/run-a.typescript / demo/run-b.typescript (recorded with
`script`), replayed in order at compressed pacing. Title/result/outro
cards and the narration captions frame it; nothing is faked as a run.

Narration: gTTS (Google TTS) — edge-tts is blocked in this sandbox
(SSL error to speech.platform.bing.com). If TTS is unavailable the
script still renders, with captions only.

Usage: python3 demo/render_video.py   (needs ffmpeg, PIL, gTTS)
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "demo")
FRAMES = os.path.join(DEMO, "frames")
W, H, FPS = 1280, 720, 10

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def clean_typescript(path):
    raw = open(path, "rb").read().decode("utf-8", "replace")
    raw = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", raw)
    raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", raw)
    lines = []
    in_json = False
    for line in raw.splitlines():
        if line.startswith("Script started") or line.startswith("Script done"):
            continue
        if line.strip() == "{":
            in_json = True
            continue
        if in_json:
            continue
        if not line.strip():
            continue
        lines.append(line.rstrip())
    return lines


def wrap(text, font, max_w, draw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def base_frame():
    img = Image.new("RGB", (W, H), (13, 17, 23))
    return img, ImageDraw.Draw(img)


def caption_bar(draw, text):
    if not text:
        return
    draw.rectangle([0, H - 78, W, H], fill=(22, 27, 34))
    draw.rectangle([0, H - 78, W, H - 76], fill=(48, 209, 88))
    font = ImageFont.truetype(FONT_SANS, 22)
    for i, line in enumerate(wrap(text, font, W - 80, draw)[:2]):
        draw.text((40, H - 66 + i * 28), line, font=font, fill=(230, 237, 243))


def terminal_frame(lines, shown, caption):
    img, draw = base_frame()
    # header bar
    draw.rectangle([0, 0, W, 44], fill=(22, 27, 34))
    f_head = ImageFont.truetype(FONT_SANS_BOLD, 20)
    draw.text((24, 10), "●  inbox-guardian — live monitor  (real run, replayed)",
              font=f_head, fill=(230, 237, 243))
    f_mono = ImageFont.truetype(FONT_MONO, 16)
    y = 58
    visible = lines[max(0, shown - 26):shown]
    for line in visible:
        txt = line[:118]
        if "STOPPED" in txt:
            fill = (255, 123, 114)
        elif "GUARDRAIL" in txt or "QUARANTINED" in txt:
            fill = (255, 214, 102)
        elif "book_slot" in txt or "send_reply" in txt:
            fill = (121, 192, 255)
        else:
            fill = (201, 209, 217)
        draw.text((24, y), txt, font=f_mono, fill=fill)
        y += 21
    caption_bar(draw, caption)
    return img


def card_frame(title_lines, sub_lines, caption, accent=(48, 209, 88)):
    img, draw = base_frame()
    draw.rectangle([0, 0, W, 6], fill=accent)
    y = 150
    for t in title_lines:
        f = ImageFont.truetype(FONT_SANS_BOLD, 64)
        tw = draw.textlength(t, font=f)
        draw.text(((W - tw) / 2, y), t, font=f, fill=(230, 237, 243))
        y += 84
    y += 20
    for s in sub_lines:
        f = ImageFont.truetype(FONT_SANS, 28)
        tw = draw.textlength(s, font=f)
        draw.text(((W - tw) / 2, y), s, font=f, fill=(139, 148, 158))
        y += 44
    caption_bar(draw, caption)
    return img


def save_frames(frames):
    os.makedirs(FRAMES, exist_ok=True)
    for old in os.listdir(FRAMES):
        os.remove(os.path.join(FRAMES, old))
    for i, img in enumerate(frames):
        img.save(os.path.join(FRAMES, f"{i:05d}.png"))


def tts(text, out):
    try:
        from gtts import gTTS
        gTTS(text=text, lang="en").save(out)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"TTS failed ({e}); continuing without narration for: {text[:40]}")
        return False


def audio_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def main():
    run_a = clean_typescript(os.path.join(DEMO, "run-a.typescript"))
    run_b = clean_typescript(os.path.join(DEMO, "run-b.typescript"))
    print(f"run A: {len(run_a)} lines; run B: {len(run_b)} lines")

    # ---- narration segments (scene, text) ----
    segs = [
        ("title", "Inbox Guardian. An inbox and calendar agent you can walk away from."),
        ("runa", "Four mails land. Nobody touches the keyboard. The agent reads the thread, "
                 "checks the calendar, books the free slot, sends the reply, and files the "
                 "follow-up. The renewal is noted, never paid. The newsletter is archived."),
        ("result", "One meeting booked. Two replies sent. Zero dollars spent, zero keys needed. "
                   "Every step is in the trace."),
        ("kill", "Now the kill switch. A slow run starts. I create one file called kill dot switch. "
                 "Within a second the loop halts. The pending booking is cancelled, not finished, "
                 "and the trace proves it."),
        ("outro", "Inbox Guardian. Track: inbox and calendar. Agentware 2026."),
    ]
    audio_files, offsets, frames = [], [], []
    t_cursor = 0.0

    def scene_duration(narration_s, minimum):
        return max(narration_s + 1.0, minimum)

    # Pre-generate narration to know durations.
    narr = {}
    for name, text in segs:
        mp3 = os.path.join(DEMO, f"narr-{name}.mp3")
        if tts(text, mp3):
            narr[name] = (text, audio_duration(mp3), mp3)
        else:
            narr[name] = (text, 0.0, None)

    captions = {
        "title": "Inbox Guardian — an inbox & calendar agent you can walk away from.",
        "runa": "One real unattended run — trigger to result. No human touches the keyboard.",
        "result": "1 meeting booked · 2 replies sent · $0.00 · every step in the trace.",
        "kill": "Kill switch: one file stops everything mid-run. Pending calls are cancelled.",
        "outro": "github.com/trapjack212-spec/agentware-inbox-guardian",
    }

    # Scene 1: title
    dur = scene_duration(narr["title"][1], 4.0)
    audio_files.append(narr["title"][2]); offsets.append(t_cursor)
    n = int(dur * FPS)
    for _ in range(n):
        frames.append(card_frame(["INBOX GUARDIAN"],
                                 ["Agentware 2026  ·  Track: Inbox & Calendar",
                                  "An agent you can walk away from"],
                                 captions["title"]))
    t_cursor += dur

    # Scene 2: run A replay (0.5 s per line + 2 s hold)
    dur = len(run_a) * 0.5 + 2.0
    dur = max(dur, scene_duration(narr["runa"][1], 0))
    audio_files.append(narr["runa"][2]); offsets.append(t_cursor)
    for i in range(len(run_a)):
        for _ in range(int(0.5 * FPS)):
            frames.append(terminal_frame(run_a, i + 1, captions["runa"]))
    for _ in range(int(2.0 * FPS)):
        frames.append(terminal_frame(run_a, len(run_a), captions["runa"]))
    # pad to narration length if needed
    while len(frames) / FPS < t_cursor + dur:
        frames.append(terminal_frame(run_a, len(run_a), captions["runa"]))
    t_cursor += dur

    # Scene 3: result card
    dur = scene_duration(narr["result"][1], 4.0)
    audio_files.append(narr["result"][2]); offsets.append(t_cursor)
    for _ in range(int(dur * FPS)):
        frames.append(card_frame(["1 booked  ·  2 replied  ·  0 humans"],
                                 ["Cost: $0.00  ·  No keys needed",
                                  "Every step logged in traces/<run_id>.jsonl"],
                                 captions["result"]))
    t_cursor += dur

    # Scene 4: kill-switch replay (0.6 s per line + 2 s hold)
    dur = len(run_b) * 0.6 + 2.0
    dur = max(dur, scene_duration(narr["kill"][1], 0))
    audio_files.append(narr["kill"][2]); offsets.append(t_cursor)
    for i in range(len(run_b)):
        for _ in range(int(0.6 * FPS)):
            frames.append(terminal_frame(run_b, i + 1, captions["kill"]))
    for _ in range(int(2.0 * FPS)):
        frames.append(terminal_frame(run_b, len(run_b), captions["kill"]))
    while len(frames) / FPS < t_cursor + dur:
        frames.append(terminal_frame(run_b, len(run_b), captions["kill"]))
    t_cursor += dur

    # Scene 5: outro
    dur = scene_duration(narr["outro"][1], 4.0)
    audio_files.append(narr["outro"][2]); offsets.append(t_cursor)
    for _ in range(int(dur * FPS)):
        frames.append(card_frame(["INBOX GUARDIAN"],
                                 ["github.com/trapjack212-spec/agentware-inbox-guardian",
                                  "MIT  ·  Demo: one real unattended run"],
                                 captions["outro"]))
    t_cursor += dur

    total = len(frames) / FPS
    print(f"frames: {len(frames)}  total video: {total:.1f}s")
    save_frames(frames)

    # ---- audio mix: delay each narration to its scene offset ----
    audio_inputs, filters = [], []
    for af, off in zip(audio_files, offsets):
        if af is None:
            continue
        audio_inputs += ["-i", af]
        filters.append(f"[{len(filters)}:a]adelay={int(off*1000)}:all=1[a{len(filters)}];")
    if audio_inputs:
        mix = "".join(filters) + "".join(f"[a{i}]" for i in range(len(filters))) + \
            f"amix=inputs={len(filters)}:normalize=0[aout]"
        cmd = ["ffmpeg", "-y", *audio_inputs, "-filter_complex", mix,
               "-map", "[aout]", "-t", str(total),
               os.path.join(DEMO, "narr-mix.mp3")]
        subprocess.run(cmd, check=True, capture_output=True)
        audio_arg = ["-i", os.path.join(DEMO, "narr-mix.mp3"), "-c:a", "aac",
                     "-b:a", "128k", "-shortest"]
    else:
        audio_arg = []

    cmd = ["ffmpeg", "-y", "-framerate", str(FPS), "-i",
           os.path.join(FRAMES, "%05d.png"), *audio_arg,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           os.path.join(DEMO, "demo.mp4")]
    subprocess.run(cmd, check=True, capture_output=True)
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration", "-of", "csv=p=0",
                        os.path.join(DEMO, "demo.mp4")],
                       capture_output=True, text=True)
    print("demo.mp4 duration:", r.stdout.strip(), "s")
    print("done:", os.path.join(DEMO, "demo.mp4"))


if __name__ == "__main__":
    sys.exit(main())
