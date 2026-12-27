"""Render install-terminal.gif from the REAL output of the quick-start commands.

This is NOT a live screen recording: the commands below are executed for real (in a throw-away clone,
with Docker project name `sdf-docs`), their stdout/stderr is captured, and Pillow draws a terminal-looking
animation from that text. Long `docker compose up --build` output is shortened to its first and last lines
and the cut is shown explicitly as `[... N lines of image build output omitted ...]`. Nothing is invented.

    python docs/assets/capture/capture_terminal.py --repo . --branch master [--keep]
Run with the stack stopped (ports 80/8000 must be free). Cleans up the containers/volume/temp clone at the end.
"""

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageDraw, ImageFont

W, H, PAD = 960, 540, 16
BG, FG, PROMPT, DIM = (24, 26, 33), (220, 223, 228), (120, 220, 140), (140, 146, 158)
FONT_CANDIDATES = ["C:/Windows/Fonts/consola.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                   "/System/Library/Fonts/Menlo.ttc"]
KEEP_HEAD, KEEP_TAIL = 6, 14

STEPS = [
    "git clone '{repo}' SynthDataFactory",
    "cd SynthDataFactory",
    "cp .env.example .env",
    "sed -i \"s|^REDIS_PASSWORD=.*|REDIS_PASSWORD=$(openssl rand -hex 32)|\" .env",
    "docker compose up -d --build",
    "docker compose ps --format 'table {{.Service}}\\t{{.Status}}\\t{{.Ports}}'",
    "curl -s -o /dev/null -w 'HTTP %{http_code}\\n' http://localhost",
]
SHOWN = {0: "git clone https://github.com/JesusRosaB/SynthDataFactory.git"}  # displayed instead of the local path


def _bash():
    """On Windows `bash` may resolve to WSL; prefer Git Bash."""
    for c in ("C:/Program Files/Git/bin/bash.exe", "C:/Program Files (x86)/Git/bin/bash.exe"):
        if os.name == "nt" and os.path.exists(c):
            return c
    return "bash"


def run_all(repo, branch, workdir):
    env = dict(os.environ, COMPOSE_PROJECT_NAME="sdf-docs", NO_COLOR="1", COMPOSE_ANSI="never")
    transcript = []
    cwd = workdir
    for i, cmd in enumerate(STEPS):
        real = cmd.replace("{repo}", repo)
        if i == 0:
            real += f" -b {branch}" if branch else ""
        if cmd.startswith("cd "):
            cwd = os.path.join(workdir, cmd.split()[1])
            transcript.append((cmd, ""))
            continue
        p = subprocess.run([_bash(), "-c", real], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        out = (p.stdout + p.stderr).replace("\r", "")
        lines = [ln.rstrip() for ln in out.split("\n") if ln.strip()]
        if i == 4 and len(lines) > KEEP_HEAD + KEEP_TAIL:
            cut = len(lines) - KEEP_HEAD - KEEP_TAIL
            lines = lines[:KEEP_HEAD] + [f"[... {cut} lines of image build output omitted ...]"] + lines[-KEEP_TAIL:]
        transcript.append((SHOWN.get(i, cmd), "\n".join(lines)))
        print(f"$ {SHOWN.get(i, cmd)}\n{transcript[-1][1]}\n(exit {p.returncode})")
        if p.returncode != 0 and i != 6:
            raise SystemExit(f"step failed: {cmd}")
    return transcript


def font():
    for f in FONT_CANDIDATES:
        if os.path.exists(f):
            return ImageFont.truetype(f, 15)
    return ImageFont.load_default()


def render(transcript, out):
    fnt = font()
    lh = 19
    maxlines = (H - 2 * PAD) // lh
    cols = (W - 2 * PAD) // 9
    frames, durs = [], []
    screen = []  # list of (text, color)

    def draw(cursor_line=None):
        im = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(im)
        view = screen[-maxlines:]
        for n, (t, c) in enumerate(view):
            d.text((PAD, PAD + n * lh), t, font=fnt, fill=c)
        return im.quantize(colors=32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)

    def snap(ms):
        frames.append(draw())
        durs.append(ms)

    for cmd, output in transcript:
        prompt = "$ "
        screen.append((prompt, PROMPT))
        for k in range(0, len(cmd) + 1, 4):  # typing effect (4 chars per frame)
            screen[-1] = (prompt + cmd[:k], FG)
            snap(60)
        screen[-1] = (prompt + cmd, FG)
        snap(350)
        for ln in output.split("\n") if output else []:
            for part in [ln[i:i + cols] for i in range(0, max(len(ln), 1), cols)]:
                screen.append((part, DIM if part.startswith("[...") else FG))
            if len(screen) % 3 == 0:
                snap(90)
        snap(700)
    snap(3000)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=durs, loop=0, optimize=True, disposal=1)
    print(f"{out}: {len(frames)} frames, {os.path.getsize(out) / 1024 / 1024:.2f} MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--branch", default="")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "install-terminal.gif"))
    ap.add_argument("--keep", action="store_true", help="leave the stack running (default: tear down)")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="sdf-term-")
    try:
        transcript = run_all(pathlib.Path(a.repo).resolve().as_posix() if os.path.isdir(a.repo) else a.repo, a.branch, tmp)
        render(transcript, os.path.abspath(a.out))
    finally:
        if not a.keep:
            clone = os.path.join(tmp, "SynthDataFactory")
            if os.path.isdir(clone):
                subprocess.run(["docker", "compose", "-p", "sdf-docs", "down", "-v"], cwd=clone, capture_output=True)
            time.sleep(1)
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
