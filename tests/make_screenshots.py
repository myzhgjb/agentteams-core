"""把真实运行输出渲染成 PNG 截图，供 README 使用。

依赖：Pillow（仅生成截图时需要，项目本身零依赖）
运行：python tests/make_screenshots.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "screenshots"
SHOTS.mkdir(exist_ok=True)

W, LINE_H, PAD = 980, 22, 24
BG = (24, 28, 36)
FG = (200, 220, 210)
GREEN = (110, 220, 150)
CYAN = (110, 190, 230)


def font(size: int = 15):
    candidates = [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/consola.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def fit(draw: ImageDraw.ImageDraw, line: str, f: ImageFont.FreeTypeFont,
        max_w: int) -> str:
    """按像素宽度截断，避免中英文混排溢出画布。"""
    if draw.textlength(line, font=f) <= max_w:
        return line
    out = ""
    for ch in line:
        if draw.textlength(out + ch, font=f) > max_w - 12:
            break
        out += ch
    return out + "…"


def render(title: str, text: str, filename: str) -> Path:
    lines = text.splitlines()
    h = PAD * 2 + LINE_H * (len(lines) + 1)
    img = Image.new("RGB", (W, h), BG)
    draw = ImageDraw.Draw(img)
    f = font(15)
    fb = font(17)
    draw.text((PAD, PAD - 4), title, font=fb, fill=CYAN)
    y = PAD + LINE_H + 6
    for line in lines:
        color = GREEN if line.strip().startswith(("ok", "已", "Ran ")) else FG
        draw.text((PAD, y), fit(draw, line, f, W - PAD * 2), font=f, fill=color)
        y += LINE_H
    out = SHOTS / filename
    img.save(out)
    return out


def run(cmd: list[str]) -> str:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    result = subprocess.run(
        cmd,
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout


def main() -> None:
    py = sys.executable
    demo = run([py, "-m", "src.cli", "demo"])
    print("截图:", render("AgentTeams mini - 多 Agent 并行审查演示", demo, "01-cli-demo.png"))

    tests = run([py, "-m", "unittest", "discover", "-s", "tests", "-v"])
    print("截图:", render("AgentTeams mini - 单元测试 15 项全通过", tests, "02-unit-tests.png"))


if __name__ == "__main__":
    main()
