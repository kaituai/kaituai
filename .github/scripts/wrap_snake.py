#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给 Platane/snk 生成的动效小蛇套上统一的玻璃外框。

render_cards.py 会先输出一张自绘的玻璃版 snake.svg 作为兜底；
随后 workflow 里的 Platane/snk 会把 snake.svg / snake-dark.svg 覆盖成带动效的版本
（透明底、没有圆角卡片）。本脚本检测到「已是 Platane 输出」时，把它的内容
嵌入我们统一的玻璃卡片里，这样全站视觉仍然一致，同时保留小蛇动画。
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render_cards as rc  # noqa: E402


def wrap_one(path, theme):
    if not os.path.exists(path):
        return False
    text = io.open(path, encoding="utf-8").read()
    if 'id="g-pane"' in text or "g-pane" in text:
        return False  # 已是玻璃版（Platane 步骤未覆盖），无需处理
    m = re.search(r"<svg\b[^>]*>", text)
    if not m:
        return False
    root = m.group(0)
    vb = re.search(r'viewBox="([^"]+)"', root)
    if not vb:
        return False
    vb_vals = [float(x) for x in vb.group(1).split()]
    if len(vb_vals) != 4:
        return False
    inner = text[m.end(): text.rindex("</svg>")]

    t = rc.THEMES[theme]
    w = 860
    pad_x = 22
    inner_w = w - pad_x * 2
    vb_w = vb_vals[2] if len(vb_vals) > 2 and vb_vals[2] else 880.0
    inner_h = inner_w * vb_vals[3] / vb_w if len(vb_vals) > 3 and vb_w else 180.0
    y0 = 50
    h = int(round(y0 + inner_h + 14))

    body = [
        rc.header(w, "贡献热力图", "近 53 周 · 每日自动刷新", t),
        '<svg x="%d" y="%d" width="%d" height="%.1f" viewBox="%s" '
        'preserveAspectRatio="xMidYMid meet">%s</svg>'
        % (pad_x, y0, inner_w, inner_h, vb.group(1), inner),
    ]
    out = rc.svg_doc(w, h, "".join(body), "contribution snake", t)
    io.open(path, "w", encoding="utf-8").write(out)
    return True


def main():
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assets = os.environ.get("CARDS_ASSETS", os.path.join(base, "assets"))
    for name, theme in (("snake.svg", "light"), ("snake-dark.svg", "dark")):
        p = os.path.join(assets, name)
        done = wrap_one(p, theme)
        print("%s: %s" % (name, "wrapped in glass frame" if done else "skipped (already glass or missing)"))


if __name__ == "__main__":
    sys.exit(main())
