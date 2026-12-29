#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
玻璃拟态（Glassmorphism）GitHub 主页 SVG 卡片渲染器。

为什么必须画成 SVG 而不是写 CSS：
  GitHub README 会剥离所有 style 属性与 <style> 标签（已用 gh api markdown 实测），
  因此 backdrop-filter / rgba 背景等 CSS 玻璃效果无法存活。
  把毛玻璃质感直接画进 SVG 是唯一能稳定渲染的路径，再配合 <picture> +
  prefers-color-scheme 让同一张图在 GitHub 亮色 / 暗色主题下自动换配色。

玻璃质感构成（每张卡片）：
  · 画布四周留 10px 透明内边距，给投影留出空间（否则 feDropShadow 会被裁掉）
  · 对角渐变半透明底（左上亮 → 右下略暗）
  · 角落两团低饱和彩色光斑（被圆角 clip 裁切），模拟磨砂玻璃折射环境色
  · 1px 外描边 + 顶部边缘高光条
  · 18px 圆角统一

输出（均在 assets/ 下）：
  stats / langs / graph / stack / project-N / contact / snake，各含浅色与 -dark 两版
"""
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta

FONT = (
    "-apple-system,'Segoe UI','PingFang SC','Microsoft YaHei',"
    "'Noto Sans CJK SC',Roboto,Helvetica,Arial,sans-serif"
)
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

# 画布内边距：投影需要向外扩散约 16px，留 10px 才不会在边缘被硬切
PAD = 10
RADIUS = 18

THEMES = {
    "light": {
        "text": "#1f2328",
        "dim": "#57606a",
        "line": "#d0d7de",
        "accent": "#0969da",
        "glass_a": "#ffffff",
        "glass_a_op": 0.90,
        "glass_b": "#e6edf6",
        "glass_b_op": 0.86,
        "glass_edge": "#c2ccd9",
        "edge_hi_op": 0.55,
        "blob1": "#0969da",
        "blob2": "#8250df",
        "blob_op": 0.18,
        "shadow": "#1f2937",
        "shadow_op": 0.20,
        "inner": "#ffffff",
        "inner_op": 0.62,
        "inner_stroke": "#cfd8e3",
        "bar_track": "#e4e9f0",
        "grid": "#d5dce6",
        "ramp": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "snake_head": "#8250df",
        "snake_body": "#0969da",
        "accents": ["#0969da", "#8250df", "#1a7f37", "#9a6700", "#cf222e", "#0550ae", "#bf3989"],
        "chip_bg": "#0969da",
        "chip_op": 0.12,
        "chip_fg": "#0969da",
    },
    "dark": {
        "text": "#e6edf3",
        "dim": "#8b949e",
        "line": "#30363d",
        "accent": "#58a6ff",
        "glass_a": "#1c2333",
        "glass_a_op": 0.82,
        "glass_b": "#0d1117",
        "glass_b_op": 0.72,
        "glass_edge": "#3a4351",
        "edge_hi_op": 0.20,
        "blob1": "#58a6ff",
        "blob2": "#bc8cff",
        "blob_op": 0.16,
        "shadow": "#000000",
        "shadow_op": 0.55,
        "inner": "#ffffff",
        "inner_op": 0.06,
        "inner_stroke": "#30363d",
        "bar_track": "#21262d",
        "grid": "#21262d",
        "ramp": ["#161b22", "#0e4429", "#006d32", "#26a649", "#39d353"],
        "snake_head": "#bc8cff",
        "snake_body": "#58a6ff",
        "accents": ["#58a6ff", "#bc8cff", "#3fb950", "#d29922", "#f85149", "#79c0ff", "#f778ba"],
        "chip_bg": "#58a6ff",
        "chip_op": 0.18,
        "chip_fg": "#79c0ff",
    },
}


def esc(s):
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def human(n):
    n = int(float(n))
    if n >= 1000:
        return ("%.1fk" % (n / 1000.0)).replace(".0k", "k")
    return str(n)


# ------------------------------------------------------------------ 玻璃外壳
def glass_defs(t, uid, w, h):
    """渐变 / 光斑 / 投影 / 圆角裁切定义。w、h 为面板本体尺寸（不含 PAD）。"""
    return (
        "<defs>"
        '<linearGradient id="%s-pane" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="%s" stop-opacity="%.2f"/>'
        '<stop offset="1" stop-color="%s" stop-opacity="%.2f"/>'
        "</linearGradient>"
        '<linearGradient id="%s-edge" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#ffffff" stop-opacity="%.2f"/>'
        '<stop offset="0.35" stop-color="#ffffff" stop-opacity="0"/>'
        "</linearGradient>"
        '<radialGradient id="%s-blob1" cx="0.08" cy="0.05" r="0.75">'
        '<stop offset="0" stop-color="%s" stop-opacity="%.2f"/>'
        '<stop offset="1" stop-color="%s" stop-opacity="0"/>'
        "</radialGradient>"
        '<radialGradient id="%s-blob2" cx="0.95" cy="1.0" r="0.7">'
        '<stop offset="0" stop-color="%s" stop-opacity="%.2f"/>'
        '<stop offset="1" stop-color="%s" stop-opacity="0"/>'
        "</radialGradient>"
        '<filter id="%s-shadow" x="-15%%" y="-15%%" width="130%%" height="140%%">'
        '<feDropShadow dx="0" dy="5" stdDeviation="6" flood-color="%s" flood-opacity="%.2f"/>'
        "</filter>"
        '<clipPath id="%s-clip"><rect x="%d" y="%d" width="%d" height="%d" rx="%d"/></clipPath>'
        "</defs>"
        % (
            uid, t["glass_a"], t["glass_a_op"], t["glass_b"], t["glass_b_op"],
            uid, t["edge_hi_op"],
            uid, t["blob1"], t["blob_op"], t["blob1"],
            uid, t["blob2"], t["blob_op"], t["blob2"],
            uid, t["shadow"], t["shadow_op"],
            uid, PAD, PAD, w, h, RADIUS,
        )
    )


def glass_panel(t, uid, w, h):
    """投影 + 半透明底 + 彩色光斑 + 描边 + 顶部高光。"""
    x, y = PAD, PAD
    return (
        '<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="url(#%s-pane)" '
        'filter="url(#%s-shadow)"/>'
        '<g clip-path="url(#%s-clip)">'
        '<rect x="%d" y="%d" width="%d" height="%d" fill="url(#%s-blob1)"/>'
        '<rect x="%d" y="%d" width="%d" height="%d" fill="url(#%s-blob2)"/>'
        "</g>"
        '<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="none" '
        'stroke="%s" stroke-opacity="0.9" stroke-width="1"/>'
        '<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="url(#%s-edge)"/>'
        % (
            x, y, w, h, RADIUS, uid, uid,
            uid,
            x, y, w, h, uid,
            x, y, w, h, uid,
            x, y, w, h, RADIUS, t["glass_edge"],
            x + 1, y + 1, w - 2, h - 2, RADIUS - 1, uid,
        )
    )


def svg_doc(w, h, body, title, t, uid="g"):
    """w、h 为面板尺寸；最终画布在四周各扩 PAD，内容整体平移 PAD 保持原坐标。"""
    W, H = w + PAD * 2, h + PAD * 2
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img" aria-label="%s">'
        "<title>%s</title>"
        "%s"
        "%s"
        '<g transform="translate(%d,%d)" font-family="%s">%s</g>'
        "</svg>"
        % (W, H, W, H, esc(title), esc(title),
           glass_defs(t, uid, w, h), glass_panel(t, uid, w, h),
           PAD, PAD, esc(FONT), body)
    )


def header(w, label, sub, t):
    return (
        '<text x="22" y="30" font-size="13" font-weight="650" fill="%s">%s</text>'
        '<text x="%d" y="30" text-anchor="end" font-size="11" fill="%s">%s</text>'
        '<line x1="22" y1="42" x2="%d" y2="42" stroke="%s" stroke-opacity="0.6" stroke-width="1"/>'
        % (t["text"], esc(label), w - 22, t["dim"], esc(sub), w - 22, t["line"])
    )


def count(node, default=0):
    if isinstance(node, dict):
        return int(node.get("totalCount", default) or 0)
    try:
        return int(node if node is not None else default)
    except (TypeError, ValueError):
        return int(default)


def streaks(days):
    active = {}
    for d in days:
        active[d.get("date", "")] = int(d.get("contributionCount", 0))
    dates = sorted(active)
    longest = run = 0
    prev = None
    for ds in dates:
        if active[ds] > 0:
            if prev and (datetime.fromisoformat(ds) - datetime.fromisoformat(prev)).days == 1:
                run += 1
            else:
                run = 1
            longest = max(longest, run)
            prev = ds
        else:
            prev = None
    current = 0
    cur = date.today()
    for _ in range(400):
        iso = cur.isoformat()
        if active.get(iso, 0) > 0:
            current += 1
        elif iso in active:
            break
        cur -= timedelta(days=1)
    return current, longest, sum(1 for v in active.values() if v > 0)


def flat_days(user):
    return [
        d
        for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]
        for d in week["contributionDays"]
    ]


def week_max(days):
    return max((int(d.get("contributionCount", 0)) for d in days), default=1)


# ------------------------------------------------------------------ 指标卡
def stats_card(user, extras, theme):
    t = THEMES[theme]
    w, h = 860, 236
    cc = user["contributionsCollection"]
    _, longest, active_days = streaks(flat_days(user))
    total = cc["contributionCalendar"]["totalContributions"]
    public_repos = extras.get("public_repos") or count(user.get("repositories"))
    self_built = extras.get("non_fork_repos", 0)
    cells = [
        ("Total Contributions", total, t["accents"][0]),
        ("Active Days", active_days, t["accents"][1]),
        ("Best Streak", longest, t["accents"][2]),
        ("Public Repos", public_repos, t["accents"][3]),
        ("Self-built", self_built, t["accents"][4]),
        ("Curated Forks", max(public_repos - self_built, 0), t["accents"][5]),
    ]
    body = [header(w, "@%s  ·  GitHub 数据" % user["login"], "近 365 天", t)]
    cols = 6
    pad = 22
    gap = 12
    cw = (w - pad * 2 - gap * (cols - 1)) / float(cols)
    ch = 112
    cy = 58
    for i, (label, value, color) in enumerate(cells):
        x = pad + i * (cw + gap)
        body.append(
            '<rect x="%.1f" y="%d" width="%.1f" height="%d" rx="14" fill="%s" '
            'fill-opacity="%.2f" stroke="%s" stroke-opacity="0.85"/>'
            % (x, cy, cw, ch, t["inner"], t["inner_op"], t["inner_stroke"])
        )
        body.append(
            '<rect x="%.1f" y="%d" width="3" height="%d" rx="1.5" fill="%s"/>'
            % (x + 1, cy + 18, ch - 36, color)
        )
        body.append(
            '<text x="%.1f" y="%d" font-size="27" font-weight="700" fill="%s">%s</text>'
            % (x + 16, cy + 52, t["text"], human(value))
        )
        body.append(
            '<text x="%.1f" y="%d" font-size="10.5" fill="%s">%s</text>'
            % (x + 16, cy + 76, t["dim"], esc(label))
        )
    joined = extras.get("created_at") or ""
    foot = "加入 GitHub %s · 每日自动刷新" % joined if joined else "统计数据每日自动刷新"
    body.append(
        '<text x="%.1f" y="%d" text-anchor="middle" font-size="10.5" fill="%s">%s</text>'
        % (w / 2.0, h - 18, t["dim"], esc(foot))
    )
    return svg_doc(w, h, "".join(body), "GitHub stats", t)


# ------------------------------------------------------------------ 语言分布
def langs_card(langs, theme):
    t = THEMES[theme]
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:6] or [("暂无数据", 1)]
    w = 860
    h = 56 + len(top) * 34 + 36
    body = [header(w, "主力语言", "自研仓库", t)]
    peak = max(v for _, v in top) or 1
    y = 68
    for i, (name, size) in enumerate(top):
        pct = size * 100.0 / total
        color = t["accents"][i % len(t["accents"])]
        bar_w = max((w - 220) * size / peak, 6)
        body.append('<text x="22" y="%d" font-size="12.5" font-weight="550" fill="%s">%s</text>'
                    % (y + 12, t["text"], esc(name)))
        body.append(
            '<rect x="130" y="%d" width="%.0f" height="10" rx="5" fill="%s"/>'
            % (y + 3, w - 220, t["bar_track"])
        )
        body.append(
            '<rect x="130" y="%d" width="%.0f" height="10" rx="5" fill="%s"/>'
            % (y + 3, bar_w, color)
        )
        body.append(
            '<text x="%d" y="%d" text-anchor="end" font-size="11.5" fill="%s">%.1f%%</text>'
            % (w - 22, y + 12, t["dim"], pct)
        )
        y += 34
    body.append(
        '<text x="%.1f" y="%d" text-anchor="middle" font-size="10.5" fill="%s">'
        "按代码字节数统计 · 每日自动更新</text>" % (w / 2.0, h - 18, t["dim"])
    )
    return svg_doc(w, h, "".join(body), "Top languages", t)


# ------------------------------------------------------------------ 近期贡献
def graph_card(user, theme, days=28):
    t = THEMES[theme]
    flat = flat_days(user)[-days:]
    counts = [d.get("contributionCount", 0) for d in flat] or [0]
    peak = max(counts) or 1
    w, h = 860, 196
    left, right, top_y = 56, 24, 62
    plot_w = w - left - right
    plot_h = 78
    n = len(counts)
    slot = plot_w / float(n)
    bar_w = max(slot - 6, 4)
    body = [header(w, "近期贡献节奏", "近 %d 天" % n, t)]
    for row in range(5):
        gy = top_y + plot_h * row / 4.0
        tick = peak * (4 - row) / 4.0
        tick_label = ("%d" % tick) if float(tick).is_integer() else ("%.1f" % tick)
        body.append(
            '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s" '
            'stroke-width="1" stroke-dasharray="3 4"/>' % (left, gy, w - right, gy, t["grid"])
        )
        body.append(
            '<text x="%d" y="%.1f" text-anchor="end" font-size="9.5" fill="%s">%s</text>'
            % (left - 10, gy + 3.5, t["dim"], tick_label)
        )
    for i, c in enumerate(counts):
        # 零贡献也画 3px 矮桩，让 28 天节奏连续可见（否则大半为空的柱图会显得很空）
        bh = max(plot_h * float(c) / peak, 3)
        x = left + i * slot + (slot - bar_w) / 2.0
        y = top_y + plot_h - bh
        fill = t["accents"][0] if c else t["ramp"][0]
        body.append(
            '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" fill="%s">'
            "<title>%s: %d 次贡献</title></rect>"
            % (x, y, bar_w, bh, fill, esc(flat[i].get("date", "")), c)
        )
    step = max(n // 4, 1)
    for i in range(0, n, step):
        x = left + i * slot + slot / 2
        body.append(
            '<text x="%.1f" y="%d" text-anchor="middle" font-size="9.5" fill="%s">%s</text>'
            % (x, top_y + plot_h + 20, t["dim"], esc(str(flat[i].get("date", ""))[5:]))
        )
    avg = sum(counts) / float(n)
    body.append(
        '<text x="%d" y="%d" text-anchor="end" font-size="10.5" fill="%s">'
        "日均 %.1f 次 · 峰值 %d 次</text>" % (w - right, h - 18, t["dim"], avg, max(counts))
    )
    return svg_doc(w, h, "".join(body), "Contribution activity", t)


# ------------------------------------------------------------------ 技术栈图标墙
def stack_card(icons_svg, theme):
    """把 skillicons 返回的图标按 10 列等宽铺满整条 100% 宽度。"""
    t = THEMES[theme]
    w = 860
    items = []
    stack = []
    for m in re.finditer(r"<svg\b[^>]*>|</svg>", icons_svg):
        if m.group(0).startswith("</"):
            if not stack:
                continue
            start_tag, inner_start = stack.pop()
            if 'viewBox="0 0 256 256"' in start_tag:
                inner = icons_svg[inner_start:m.start()]
                if "<path" in inner or "<rect" in inner:
                    items.append(inner)
        else:
            stack.append((m.group(0), m.end()))
    body = [header(w, "技术栈", "%d 项" % len(items), t)]
    n = len(items) or 1
    pad = 22
    gap = 10
    size = (w - pad * 2 - gap * (n - 1)) / float(n)
    y = 56
    for i, inner in enumerate(items):
        x = pad + i * (size + gap)
        body.append(
            '<svg x="%.1f" y="%d" width="%.1f" height="%.1f" viewBox="0 0 256 256" '
            'fill="none" xmlns="http://www.w3.org/2000/svg">%s</svg>'
            % (x, y, size, size, inner)
        )
    return svg_doc(w, int(56 + size + 20), "".join(body), "Tech stack", t)


# ------------------------------------------------------------------ 精选项目卡
def project_card(repo, theme, index=0):
    """一行一个项目的玻璃长条卡：序号 + 仓库名 + 描述 + 指标行 + 右侧 topics 胶囊。"""
    t = THEMES[theme]
    w, h = 860, 142
    name = repo.get("name") or ""
    desc = repo.get("description") or "暂无描述"
    if len(desc) > 76:
        desc = desc[:75] + "…"
    lang = repo.get("language") or "—"
    stars = int(repo.get("stars") or 0)
    forks = int(repo.get("forks") or 0)
    pushed = (repo.get("pushed_at") or "")[:10]
    topics = (repo.get("topics") or [])[:3]

    body = []
    body.append(
        '<rect x="22" y="24" width="34" height="34" rx="11" fill="%s" fill-opacity="%.2f"/>'
        % (t["chip_bg"], t["chip_op"])
    )
    body.append(
        '<text x="39" y="46" text-anchor="middle" font-size="14" font-weight="700" fill="%s">%d</text>'
        % (t["chip_fg"], index + 1)
    )
    body.append(
        '<text x="70" y="40" font-size="15.5" font-weight="700" fill="%s">%s</text>'
        % (t["text"], esc(name))
    )
    body.append(
        '<text x="70" y="68" font-size="11.5" fill="%s">%s</text>'
        % (t["dim"], esc(desc))
    )
    meta = [
        ("语言", lang, t["accents"][0]),
        ("Star", str(stars), t["accents"][3]),
        ("Fork", str(forks), t["accents"][4]),
        ("最近更新", pushed or "—", t["dim"]),
    ]
    mx = 70
    my = 100
    for label, val, color in meta:
        body.append(
            '<circle cx="%.1f" cy="%.1f" r="3" fill="%s"/>' % (mx + 3, my - 4, color)
        )
        body.append(
            '<text x="%.1f" y="%.1f" font-size="11" fill="%s">%s</text>'
            % (mx + 12, my, t["text"], esc(val))
        )
        mx += 12 + len(str(val)) * 6.4 + 16
    # topics 胶囊：按实测字宽（font-size 10 约 4.9px/字符）估算，左右留白更均匀
    tx = w - 22
    for tp in reversed(topics):
        cw = 16 + len(tp) * 4.9
        tx -= cw
        body.append(
            '<rect x="%.1f" y="26" width="%.1f" height="20" rx="10" fill="%s" '
            'fill-opacity="0.12" stroke="%s" stroke-opacity="0.35"/>'
            % (tx, cw, t["accent"], t["accent"])
        )
        body.append(
            '<text x="%.1f" y="40" text-anchor="middle" font-size="10" fill="%s">%s</text>'
            % (tx + cw / 2.0, t["accent"], esc(tp))
        )
        tx -= 6
    return svg_doc(w, h, "".join(body), name, t)


# ------------------------------------------------------------------ 联系胶囊
def contact_card(items, theme):
    """三枚等高圆弧玻璃胶囊，颜色跟随主题。"""
    t = THEMES[theme]
    w, h = 860, 92
    n = max(len(items), 1)
    pad = 22
    gap = 12
    cw = (w - pad * 2 - gap * (n - 1)) / float(n)
    ch = 46
    y = 24
    body = []
    for i, it in enumerate(items):
        x = pad + i * (cw + gap)
        dot = t["accents"][i % len(t["accents"])]
        body.append(
            '<rect x="%.1f" y="%d" width="%.1f" height="%d" rx="23" fill="%s" '
            'fill-opacity="%.2f" stroke="%s" stroke-opacity="0.9"/>'
            % (x, y, cw, ch, t["inner"], t["inner_op"], t["inner_stroke"])
        )
        body.append(
            '<circle cx="%.1f" cy="%.1f" r="4" fill="%s"/>'
            % (x + 22, y + ch / 2.0, dot)
        )
        body.append(
            '<text x="%.1f" y="%.1f" font-size="12.5" font-weight="600" fill="%s">%s</text>'
            % (x + 36, y + ch / 2.0 + 4, t["text"], esc(it["label"]))
        )
        body.append(
            '<text x="%.1f" y="%.1f" text-anchor="end" font-size="11" fill="%s">%s</text>'
            % (x + cw - 18, y + ch / 2.0 + 4, t["dim"], esc(it["value"]))
        )
    return svg_doc(w, h, "".join(body), "Contact", t)


# ------------------------------------------------------------------ 小蛇（兜底版）
def snake_svg(days, dark=False):
    """自绘贡献热力小蛇（玻璃卡片版）。

    Actions 会用 Platane/snk 的动效版覆盖，这里作为兜底同时提供玻璃外框。
    网格为 53 列 × 7 行（≈ 近 53 周）。
    """
    t = THEMES["dark" if dark else "light"]
    weeks = {}
    for d in days:
        dt = datetime.fromisoformat(d["date"])
        weeks.setdefault(dt.isocalendar()[1], {})[dt.weekday()] = int(d.get("contributionCount", 0))
    cell, gap = 12, 3
    ncols, nrows = 53, 7
    w = 860
    grid_w = ncols * (cell + gap) - gap
    left = int((w - grid_w) / 2.0)
    top = 54
    h = top + nrows * (cell + gap) + 28
    ramp = t["ramp"]
    out = []
    order = []
    for wk in range(1, ncols + 1):
        rows = range(nrows) if wk % 2 else range(nrows - 1, -1, -1)
        for dow in rows:
            order.append((wk, dow))
    peak = week_max(days)
    head_pos = order[-1]
    trail = order[-10:-1]
    # 只画一遍：每格直接按贡献等级上色（旧版先画空底再覆盖一遍，白白多出 370 个矩形）
    for wk, dow in order:
        c = weeks.get(wk, {}).get(dow, 0)
        lvl = 0 if c <= 0 else 1 + min(3, int(3.99 * float(c) / peak))
        x = left + (wk - 1) * (cell + gap)
        y = top + dow * (cell + gap)
        out.append(
            '<rect x="%d" y="%d" width="%d" height="%d" rx="2.5" fill="%s"/>'
            % (x, y, cell, cell, ramp[lvl])
        )
    for wk, dow in trail:
        x = left + (wk - 1) * (cell + gap)
        y = top + dow * (cell + gap)
        out.append(
            '<rect x="%d" y="%d" width="%d" height="%d" rx="3" fill="%s"/>'
            % (x, y, cell, cell, t["snake_body"])
        )
    wk, dow = head_pos
    x = left + (wk - 1) * (cell + gap)
    y = top + dow * (cell + gap)
    out.append(
        '<rect x="%d" y="%d" width="%d" height="%d" rx="3" fill="%s"/>'
        % (x, y, cell, cell, t["snake_head"])
    )
    out.append(
        '<text x="22" y="30" font-size="13" font-weight="650" fill="%s">%s</text>'
        % (t["text"], esc("近 53 周贡献热力图"))
    )
    out.append(
        '<text x="%d" y="30" text-anchor="end" font-size="11" fill="%s">%s</text>'
        % (w - 22, t["dim"], esc("开图 @kaituai"))
    )
    out.append(
        '<line x1="22" y1="42" x2="%d" y2="42" stroke="%s" stroke-opacity="0.6" stroke-width="1"/>'
        % (w - 22, t["line"])
    )
    return svg_doc(w, h, "".join(out), "contribution snake", t)


def fetch_skillicons():
    url = ("https://skillicons.dev/icons?i=go,dart,flutter,python,js,html,css,shell,git,docker,linux"
           "&perline=12")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace")


def main():
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    build = os.environ.get("CARDS_BUILD", os.path.join(base, "build"))
    assets = os.environ.get("CARDS_ASSETS", os.path.join(base, "assets"))
    os.makedirs(assets, exist_ok=True)

    with open(os.path.join(build, "user.json"), encoding="utf-8-sig") as f:
        raw = json.load(f)
    user = raw["data"]["user"] if "data" in raw else raw.get("user", raw)

    extras = {}
    extras_path = os.path.join(build, "extras.json")
    if os.path.exists(extras_path):
        with open(extras_path, encoding="utf-8-sig") as f:
            extras = json.load(f)
    user["stars"] = int(extras.get("stars", 0))
    if not count(user.get("repositories")):
        user["repositories"] = {"totalCount": int(extras.get("non_fork_repos", 0))}

    langs = {}
    langs_path = os.path.join(build, "langs.json")
    if os.path.exists(langs_path):
        with open(langs_path, encoding="utf-8-sig") as f:
            langs = {k: int(v) for k, v in json.load(f).items()}

    projects = []
    proj_path = os.path.join(build, "projects.json")
    if os.path.exists(proj_path):
        with open(proj_path, encoding="utf-8-sig") as f:
            projects = json.load(f)

    contact = []
    contact_path = os.path.join(build, "contact.json")
    if os.path.exists(contact_path):
        with open(contact_path, encoding="utf-8-sig") as f:
            contact = json.load(f)

    try:
        icons_svg = fetch_skillicons()
    except Exception as e:
        print("skillicons fetch failed:", e)
        icons_svg = ""

    for theme in ("light", "dark"):
        suffix = "" if theme == "light" else "-dark"
        outs = {
            "stats%s.svg" % suffix: stats_card(user, extras, theme),
            "langs%s.svg" % suffix: langs_card(langs, theme),
            "graph%s.svg" % suffix: graph_card(user, theme),
            "snake%s.svg" % suffix: snake_svg(flat_days(user), dark=(theme == "dark")),
        }
        if icons_svg:
            outs["stack%s.svg" % suffix] = stack_card(icons_svg, theme)
        if contact:
            outs["contact%s.svg" % suffix] = contact_card(contact, theme)
        for idx, repo in enumerate(projects):
            outs["project-%d%s.svg" % (idx + 1, suffix)] = project_card(repo, theme, idx)
        for name, svg in outs.items():
            with open(os.path.join(assets, name), "w", encoding="utf-8") as f:
                f.write(svg)
            print("wrote assets/%s (%d bytes)" % (name, len(svg)))


if __name__ == "__main__":
    sys.exit(main())
